"""The accounts in a browser: a person adds one, sorts a file's account under it, types what it held before its
files, and deletes what they added."""

import re
from decimal import Decimal

import pytest
from playwright.sync_api import expect
from test_accounts import REISSUED
from test_every_action import HOUSEHOLD
from test_screens import (  # noqa: F401
    PHONE,
    assert_no_sideways_scroll,
    booked,
    drop,
    go,
    page,
    preference,
    sign_up,
    web,
)
from test_to_confirm import JANUARY, a_model_of_these_files


def open_account(screen, side: str = "Assets"):
    """The form of a new account, opened on a side of the list. It closes once the account is there."""
    screen.get_by_role("region", name=side).get_by_role("button", name="＋ Open an account").click()
    return screen.get_by_role("form", name="New account")


@pytest.mark.uc("UC-03", "UC-04")
def test_a_person_adds_accounts_and_sorts_one_under_another(page, work, model, rates):  # noqa: F811
    a_model_of_these_files(model)
    work(**model.settings, **rates.settings)
    sign_up(page)
    drop(page, {"january.csv": JANUARY})
    listed = page.get_by_role("list", name="Files", exact=True)
    expect(booked(listed)).to_have_count(1, timeout=120_000)

    go(page, "Accounts")
    assets = page.get_by_role("region", name="Assets")
    expect(assets.get_by_role("listitem", name="2333")).to_contain_text("SGD 1,870.00")
    # An account opens on its latest transactions.
    assets.get_by_role("button", name="Open 2333").click()
    recent = page.get_by_role("dialog", name="2333").get_by_role("list", name="Recent transactions")
    expect(recent.get_by_role("listitem").filter(has_text="PAY ACME")).to_contain_text("+SGD 1,000.00")
    page.get_by_role("dialog").get_by_role("button", name="Close").click()
    # The list stands first: the form of a new account opens from it.
    expect(page.get_by_role("form", name="New account")).to_have_count(0)
    form = open_account(page)
    form.get_by_label("Name").fill("Savings")
    form.get_by_role("button", name="Add account").click()
    expect(assets.get_by_role("listitem", name="Savings")).to_be_visible()
    expect(form).to_have_count(0)
    form = open_account(page)
    form.get_by_label("Name").fill("Rainy day jar")
    form.get_by_label("What is this account?").select_option("bank")
    form.get_by_label("Part of").select_option(label="Savings (SGD)")
    form.get_by_role("button", name="Add account").click()
    jar = assets.get_by_role("listitem", name="Rainy day jar")
    expect(jar).to_contain_text("SGD 0.00")

    assets.get_by_role("button", name="Edit 2333").click()
    edit = page.get_by_role("form", name="Edit 2333")
    edit.get_by_label("Name").fill("Everyday")
    edit.get_by_label("Part of").select_option(label="Savings (SGD)")
    edit.get_by_role("button", name="Save").click()
    everyday = assets.get_by_role("listitem", name="Everyday")
    expect(everyday).to_contain_text("SGD 1,870.00")
    # What two accounts held before their files, typed in one step.
    page.get_by_role("button", name="Set opening balances").click()
    before = page.get_by_role("form", name="Opening balances")
    before.get_by_label("Date").fill("2025-12-15")
    before.get_by_label("Opening balance of Everyday").fill("400")
    # A zero is no balance: it is said so, and nothing is recorded.
    before.get_by_label("Opening balance of Rainy day jar").fill("0.00")
    before.get_by_role("button", name="Record").click()
    expect(before.get_by_role("alert")).to_have_text(
        "Balances must be positive amounts. Leave an account empty if nothing was there."
    )
    before.get_by_label("Opening balance of Rainy day jar").fill("2,500")
    expect(before.get_by_role("alert")).to_have_count(0)
    before.get_by_role("button", name="Record").click()
    expect(before).to_have_count(0)
    expect(jar).to_contain_text("SGD 2,500.00")
    wide = page.viewport_size
    page.set_viewport_size(PHONE)
    assert_no_sideways_scroll(page)
    # On a phone the name of an account keeps its width: the balance and the buttons go below it.
    name = jar.get_by_role("button", name="Open Rainy day jar").locator("xpath=..")  # the column that holds the name
    assert name.bounding_box()["width"] > 0.8 * jar.bounding_box()["width"], name.bounding_box()
    page.set_viewport_size(wide)

    # One that holds nothing but what was typed is deleted once that is struck out.
    go(page, "Journal")
    jars = page.get_by_role("listitem", name="Opening balance").filter(has_text="Rainy day jar")
    jars.get_by_role("button", name="Strike out Opening balance").click()
    jars.get_by_label("Why Opening balance is struck out").fill("The jar was empty")
    jars.get_by_role("button", name="Strike out entry").click()
    expect(jars).to_have_count(0)
    go(page, "Accounts")
    page.once("dialog", lambda dialog: dialog.accept())
    jar.get_by_role("button", name="Delete Rainy day jar").click()
    expect(jar).to_have_count(0)
    page.goto("/balance-sheet?start=2026-01-01&end=2026-01-31")
    held = page.get_by_role("region", name="Total assets")
    # The sheet is a tree: what is under an account counts into it, so the one that holds nothing itself shows all of it.
    expect(held.get_by_role("button", name=re.compile("^Savings"))).to_contain_text("SGD 1,870.00")
    expect(held.get_by_role("link", name=re.compile("^Everyday"))).to_contain_text("SGD 1,870.00")
    # Before its first statement, what the person typed is what there was.
    page.goto("/balance-sheet?start=2025-12-01&end=2025-12-31")
    expect(held.get_by_role("link", name=re.compile("^Everyday"))).to_contain_text("SGD 400.00")

    # Money on an account of which nobody said what kind it is, is open: counted, listed, and said on Accounts.
    go(page, "Accounts")
    form = open_account(page)
    form.get_by_label("Name").fill("Flat deposit")
    form.get_by_role("button", name="Add account").click()
    page.get_by_role("button", name="Set opening balances").click()
    before = page.get_by_role("form", name="Opening balances")
    before.get_by_label("Date").fill("2026-01-02")
    before.get_by_label("Opening balance of Flat deposit").fill("800")
    before.get_by_role("button", name="Record").click()
    expect(before).to_have_count(0)
    go(page, "To do")
    point = page.get_by_role("list", name="To do").locator(":scope > li").filter(has_text="Flat deposit")
    expect(point).to_contain_text("Say what this account is.")
    point.get_by_role("link", name="Flat deposit").click()
    assets.get_by_role("button", name="Edit Flat deposit").click()
    edit = page.get_by_role("form", name="Edit Flat deposit")
    edit.get_by_label("What is this account?").select_option("bank")
    edit.get_by_role("button", name="Save").click()
    go(page, "To do")
    expect(page.get_by_role("heading", level=1)).to_have_text("To do")
    expect(point).to_have_count(0)

    # A code and a description of one's own, and an account that is no longer in use is offered for nothing new.
    go(page, "Accounts")
    assets.get_by_role("button", name="Edit Flat deposit").click()
    edit = page.get_by_role("form", name="Edit Flat deposit")
    edit.get_by_label("Code").fill("1500")
    edit.get_by_label("Description").fill("Held by the landlord")
    edit.get_by_label("Active").uncheck()
    edit.get_by_role("button", name="Save").click()
    deposit = assets.get_by_role("listitem", name="Flat deposit")
    for shown in ("1500", "Held by the landlord", "Inactive"):
        expect(deposit).to_contain_text(shown)
    page.get_by_role("button", name="Set opening balances").click()
    expect(before.get_by_label("Opening balance of Everyday")).to_be_visible()
    expect(before.get_by_label("Opening balance of Flat deposit")).to_have_count(0)
    go(page, "Journal")
    offered = page.get_by_label("Account of line 1").locator("option")
    expect(offered.filter(has_text="Everyday (SGD)")).to_have_count(1)
    expect(offered.filter(has_text="Flat deposit")).to_have_count(0)

    # The kind of an account that nobody knows is suggested by the AI, and the person can change it.
    go(page, "Accounts")
    form = open_account(page)
    form.get_by_label("Name").fill("Holiday fund")
    form.get_by_role("button", name="Add account").click()
    unknown = page.get_by_role("region", name="Unknown kinds")
    expect(unknown).to_contain_text("2 accounts are of no known kind.")

    def classification(on: bool) -> None:
        go(page, "Preferences")
        preference(page, "AI")
        page.get_by_label("Enable AI classification").set_checked(on)
        page.get_by_role("button", name="Save AI settings").click()
        expect(page.get_by_text("Saved your AI settings.")).to_be_visible()
        page.get_by_role("dialog").get_by_role("button", name="Close", exact=True).click()
        go(page, "Accounts")

    # With the classification of the AI off, it is not offered.
    classification(False)
    expect(unknown).to_contain_text("2 accounts are of no known kind.")
    expect(unknown.get_by_role("button", name="Suggest with AI")).to_have_count(0)
    classification(True)
    model.says("Say what each account", [{"index": 0, "kind": "bank"}, {"index": 1, "kind": None}])
    unknown.get_by_role("button", name="Suggest with AI").click()
    expect(unknown).to_contain_text("The AI made 1 suggestion.")
    expect(unknown).to_contain_text("1 account is of no known kind.")
    # What the model said is marked as its guess, and nothing else is.
    expect(assets.get_by_role("listitem", name="Holiday fund")).to_contain_text("Kind guessed by AI")
    expect(assets.get_by_text("Kind guessed by AI")).to_have_count(1)
    assets.get_by_role("button", name="Edit Holiday fund").click()
    expect(page.get_by_role("form", name="Edit Holiday fund").get_by_label("What is this account?")).to_have_value(
        "bank"
    )


@pytest.mark.uc("UC-03")
def test_a_person_says_that_two_accounts_are_one_and_takes_it_back_on_a_phone(page, work, model, rates):  # noqa: F811
    a_model_of_these_files(model)
    work(**model.settings, **rates.settings)
    sign_up(page)
    drop(page, {"january.csv": JANUARY, "february.csv": REISSUED})
    listed = page.get_by_role("list", name="Files", exact=True)
    expect(booked(listed)).to_have_count(2, timeout=120_000)
    page.set_viewport_size(PHONE)
    page.goto("/accounts")
    assets = page.get_by_role("region", name="Assets")

    assets.get_by_role("button", name="Merge 8999 into…").click()
    dialog = page.get_by_role("dialog", name="Merge 8999 into…")
    expect(dialog).to_contain_text("You can take it back.")
    dialog.get_by_role("button", name="2333").click()
    one = assets.get_by_role("listitem", name="2333 (also 8999)")
    expect(one).to_contain_text("SGD 1,800.00")
    expect(assets.get_by_role("listitem", name="8999", exact=True)).to_have_count(0)
    assert_no_sideways_scroll(page)

    one.get_by_role("button", name="Take the merged account out of 2333 (also 8999)").click()
    expect(assets.get_by_role("listitem", name="8999", exact=True)).to_contain_text("SGD 1,800.00")
    expect(assets.get_by_role("listitem", name="2333", exact=True)).to_contain_text("SGD 1,870.00")


@pytest.mark.uc("UC-03", "UC-26")
def test_a_person_opens_a_cash_account_under_assets_and_spends_the_cash_taken_out(page, work, model, rates):  # noqa: F811
    a_model_of_these_files(model)
    model.judges = lambda payers: [
        {"index": of["index"], "category": "CASH_WITHDRAWAL" if of["text"].startswith("ATM") else "TO_CONFIRM"}
        | {"why": "printed"}
        for of in payers
    ]
    work(**model.settings, **rates.settings)
    sign_up(page)
    drop(page, {"january.csv": HOUSEHOLD})
    files = page.get_by_role("list", name="Files", exact=True)
    expect(booked(files)).to_have_count(1, timeout=120_000)
    page.set_viewport_size(PHONE)

    def spent() -> str:
        of = page.request.get("/api/reports/income-statement?start_date=2026-01-01&end_date=2026-01-31")
        return of.json()["total_expenses"]

    before = spent()

    # The ＋ of a level of the assets opens an account on it.
    page.goto("/classification")
    tree = page.get_by_role("region", name="Categories")
    tree.get_by_role("button", name="Assets").click()
    tree.get_by_role("button", name="Open an account under Cash and cash equivalents").click()
    form = page.get_by_role("dialog").get_by_role("form", name="New account")
    expect(form.get_by_label("What is this account?")).to_have_value("bank")
    form.get_by_label("Name").fill("Cash")
    form.get_by_role("button", name="Add account").click()
    expect(page.get_by_role("dialog")).to_have_count(0)
    expect(tree.get_by_role("status")).to_contain_text("Cash is open.")
    # It stands under the level at once, and on the balance sheet, before any money is on it.
    expect(tree.get_by_role("listitem").filter(has_text=re.compile("^Cash$"))).to_be_visible()
    assert_no_sideways_scroll(page)
    held = page.request.get("/api/reports/balance-sheet?as_of_date=2026-01-31").json()["assets"]
    assert [Decimal(of["amount"]) for of in held if of["name"] == "Cash"] == [0]

    # It is offered at once to a record, and the cash that it paid is not spent twice.
    page.get_by_role("navigation", name="Main").get_by_role("button", name="Add").click()
    sheet = page.get_by_role("dialog")
    sheet.get_by_role("button", name="Record one").click()
    record = sheet.get_by_role("form", name="Record one")
    record.get_by_label("Date").fill("2026-01-22")
    record.get_by_label("Amount").fill("20")
    record.get_by_role("group", name="Account").get_by_role("button", name="Cash (SGD)").click()
    record.get_by_label("What it was").fill("Laksa at the market")
    record.get_by_text("More details").click()
    record.get_by_label("Payee").fill("Noodles")
    record.get_by_role("button", name="Dining").click()
    record.get_by_role("button", name="Record", exact=True).click()
    expect(page).to_have_url(re.compile("/transactions/"))
    expect(page.get_by_role("heading", name="Laksa at the market")).to_be_visible()
    assert spent() == before
