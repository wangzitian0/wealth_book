"""Every action of a person from a screen, on a phone: on a note and on a row of a file, and on a deleted file."""

import pytest
from playwright.sync_api import expect
from test_every_action import HOUSEHOLD, PNG
from test_screens import (  # noqa: F401
    PHONE,
    assert_no_sideways_scroll,
    booked,
    drop,
    from_line,
    from_menu,
    open_history,
    open_sheet,
    page,
    pick,
    sign_up,
    web,
)
from test_to_confirm import a_model_of_these_files


@pytest.mark.uc("UC-52", "UC-26")
def test_a_person_does_every_action_on_a_phone(page, work, model, rates):  # noqa: F811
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
    made = page.request.post("/api/accounts", data={"name": "Wallet", "type": "asset", "currency": "SGD"})
    assert made.ok, made.text()
    page.set_viewport_size(PHONE)

    # Two notes, neither with a category: the person has not said yet.
    page.goto("/journal")
    form = page.get_by_role("form", name="New entry")
    for memo, day, amount in (("Climbing pass", "2026-01-10", "50"), ("Noodles", "2026-01-11", "30")):
        form.get_by_label("Date").fill(day)
        form.get_by_label("Memo").fill(memo)
        form.get_by_label("Account of line 1").select_option(label="What for: not said yet")
        form.get_by_label("Amount of line 1").fill(amount)
        form.get_by_label("Account of line 2").select_option(label="Wallet (SGD)")
        form.get_by_label("Amount of line 2").fill(amount)
        form.get_by_role("button", name="Book entry").click()
        expect(page.get_by_role("listitem", name=memo)).to_be_visible()
    assert_no_sideways_scroll(page)

    page.goto("/transactions")
    page.get_by_role("link", name="Climbing pass").click()
    subject = page.get_by_role("region", name="Category")
    expect(subject).to_contain_text("To confirm")

    subject.get_by_role("button", name="Change category").click()
    form = page.get_by_role("form", name="Change category")
    form.get_by_role("button", name="Entertainment", exact=True).click()
    form.get_by_role("button", name="Save").click()
    expect(subject).to_contain_text("Entertainment")

    from_menu(page, "Split")
    form = page.get_by_role("form", name="Split")
    pick(page, form, "Category of part 1", "Entertainment")
    form.get_by_label("Amount of part 1").fill("35")
    pick(page, form, "Category of part 2", "Dining")
    form.get_by_label("Amount of part 2").fill("15")
    expect(form.get_by_role("button", name="Category of part 2", exact=True)).to_have_text("Dining")
    form.get_by_role("button", name="Save").click()
    expect(subject).to_contain_text("SGD 35.00")
    expect(subject).to_contain_text("SGD 15.00")
    assert_no_sideways_scroll(page)
    # One part is changed by itself, out of the same tree, which holds what is neither income nor spending too.
    subject.get_by_role("button", name="Change the part Dining SGD 15.00").click()
    sheet = page.get_by_role("dialog", name="Category of the part Dining")
    expect(sheet).to_contain_text("Neither income nor spending")
    sheet.get_by_role("button", name="Loan principal", exact=True).click()
    expect(sheet).to_have_count(0)
    expect(subject).to_contain_text("Loan principal")
    page.context.add_cookies([{"name": "locale", "value": "zh", "url": page.url}])
    page.reload()
    page.get_by_role("button", name="更多操作").click()
    page.get_by_role("dialog", name="更多操作").get_by_role("button", name="再拆一份", exact=True).click()
    form = page.get_by_role("form", name="拆分")
    form.get_by_role("button", name="第 1 项科目", exact=True).click()
    sheet = page.get_by_role("dialog", name="第 1 项科目")
    expect(sheet).to_contain_text("不算收支")
    expect(sheet.get_by_role("button", name="餐饮", exact=True)).to_be_visible()
    expect(sheet.get_by_role("button", name="贷款本金", exact=True)).to_be_visible()
    sheet.get_by_role("button", name="关闭").click()
    page.context.clear_cookies(name="locale")
    page.reload()

    from_menu(page, "Add evidence")
    form = page.get_by_role("form", name="Add evidence")
    form.get_by_label("Text").fill("Paid at the desk")
    form.get_by_role("button", name="Save").click()
    added = page.get_by_role("region", name="Added evidence")
    expect(added).to_contain_text("Paid at the desk")

    from_menu(page, "Add a photo")
    form = page.get_by_role("form", name="Add a photo")
    form.get_by_label("Picture").set_input_files({"name": "pass.png", "mimeType": "image/png", "buffer": PNG})
    form.get_by_label("Text").fill("The pass")
    form.get_by_role("button", name="Save").click()
    picture = added.get_by_role("img", name="The pass")
    expect(picture).to_be_visible()
    expect(picture).to_have_js_property("naturalWidth", 1)  # the picture itself is shown
    assert_no_sideways_scroll(page)

    from_menu(page, "Merge")
    picker = page.get_by_role("dialog", name="Merge another transaction into this one")
    picker.get_by_label("Search").fill("Noodles")
    picker.get_by_role("button", name="Noodles").click()
    expect(picker).to_have_count(0)
    expect(subject).to_contain_text("SGD 30.00")
    from_menu(page, "Take apart")
    expect(subject).not_to_contain_text("SGD 30.00")

    from_menu(page, "Strike out")
    expect(subject).to_contain_text("This entry is struck out")
    page.get_by_role("button", name="Restore").click()
    expect(subject).to_contain_text("Entertainment")
    assert_no_sideways_scroll(page)

    # What was struck out in the journal is restored there.
    page.goto("/journal")
    page.get_by_role("button", name="Strike out Noodles").click()
    page.get_by_label("Why Noodles is struck out").fill("Never happened")
    page.get_by_role("button", name="Strike out entry").click()
    page.get_by_role("group", name="Entries shown").get_by_role("button", name="Struck out").click()
    page.get_by_role("button", name="Restore Noodles").click()
    expect(page.get_by_role("listitem", name="Noodles")).to_have_count(0)
    page.get_by_role("group", name="Entries shown").get_by_role("button", name="Typed").click()
    expect(page.get_by_role("listitem", name="Noodles")).to_be_visible()
    assert_no_sideways_scroll(page)

    # The money of a withdrawal is in hand: it goes to a cash account, which can be made there.
    page.goto("/transactions")
    page.get_by_role("link", name="ATM 0001").click()
    rows = page.get_by_role("region", name="Original records")
    from_line(page, rows, "To a cash account")
    form = page.get_by_role("form", name="To a cash account")
    form.get_by_label("Cash account").select_option(label="Wallet (SGD)")
    form.get_by_role("button", name="Save").click()
    expect(subject).to_contain_text("A transfer between own accounts")
    open_history(page)
    expect(page.get_by_role("region", name="Changes")).to_contain_text("Put into cash Wallet")
    assert_no_sideways_scroll(page)

    # A deleted file is restored, or purged with its original once the person confirms.
    page.goto("/files")
    detail = open_sheet(page, "january.csv")
    page.once("dialog", lambda dialog: dialog.accept())
    detail.get_by_role("button", name="Delete january.csv", exact=True).click()
    gone = page.get_by_role("region", name="Deleted files")
    gone.get_by_role("button", name="Restore january.csv").click()
    expect(gone).to_have_count(0)
    expect(files.get_by_text("january.csv")).to_be_visible()
    detail = open_sheet(page, "january.csv")
    page.once("dialog", lambda dialog: dialog.accept())
    detail.get_by_role("button", name="Delete january.csv", exact=True).click()
    assert_no_sideways_scroll(page)
    asked: list[str] = []
    page.once("dialog", lambda dialog: (asked.append(dialog.message), dialog.dismiss()))
    gone.get_by_role("button", name="Delete january.csv for good").click()
    expect(gone).to_contain_text("january.csv")  # nothing without the yes
    assert asked[0].endswith("This cannot be undone.")
    page.once("dialog", lambda dialog: dialog.accept())
    gone.get_by_role("button", name="Delete january.csv for good").click()
    expect(gone).to_have_count(0)
    assert page.request.get("/api/files?deleted=true").json()["items"] == []


@pytest.mark.uc("UC-50")
def test_a_person_confirms_on_a_card_what_the_chat_proposes_to_undo_too(page, work, model, rates):  # noqa: F811
    a_model_of_these_files(model)
    work(**model.settings, **rates.settings)
    page.set_viewport_size(PHONE)
    sign_up(page)
    drop(page, {"january.csv": HOUSEHOLD})
    files = page.get_by_role("list", name="Files", exact=True)
    expect(booked(files)).to_have_count(1, timeout=120_000)
    found = page.request.get("/api/transactions").json()["items"]
    ids = {of["memo"]: of["id"] for of in found}
    one = ids["XK 4471"]

    def ask(question: str, *turns) -> None:
        model.turns = list(turns)
        page.get_by_role("textbox", name="Question").fill(question)
        expect(page.get_by_role("button", name="Ask", exact=True)).to_be_enabled()
        page.get_by_role("textbox", name="Question").press("Enter")

    page.goto("/chat")
    shares = [{"category": "DINING", "amount": "25"}]
    proposed = [
        ("propose_change", {"transaction_id": one, "shares": shares}),
        ("propose_change", {"transaction_id": one, "other_id": ids["QR 7F3K"]}),
        ("propose_change", {"transaction_id": ids["ZB 1180"], "void": True}),
    ]
    ask("Put these right.", proposed, "Confirm them on the cards below.")
    cards = page.get_by_role("region", name="Proposed change")
    expect(cards).to_have_count(3)
    assert_no_sideways_scroll(page)
    # Calls of one turn run beside each other, so their cards have no fixed order.
    for shown in ("Split: Dining 25", "Put the two transactions together", "Strike it out"):
        card = cards.filter(has_text=shown)
        card.get_by_role("button", name="Confirm").click()
        expect(card).to_contain_text("Done.")

    def said(transaction_id: str) -> list[str]:
        changes = page.request.get(f"/api/transactions/{transaction_id}").json()["changes"]
        return [of["aspect"] for of in changes if not of["undone"]]

    assert said(one) == ["split", "merge"]
    assert said(ids["ZB 1180"]) == ["void"]

    ask("Take the last one back.", [("propose_change", {"transaction_id": one, "undo": True})], "Confirm it.")
    expect(cards).to_have_count(4)
    expect(cards.nth(3)).to_contain_text("Take the last change back")
    cards.nth(3).get_by_role("button", name="Confirm").click()
    expect(cards.nth(3)).to_contain_text("Done.")
    assert said(one) == ["split"]
