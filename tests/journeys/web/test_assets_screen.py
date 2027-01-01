"""The assets in a browser: a person adds a car that the account paid, a let property and money lent, opens each from the
list, says how the property is used, and lends more and is paid back. Every name and figure is invented."""

import re

import pytest
from playwright.sync_api import expect
from test_assets import EVERYDAY
from test_screens import (  # noqa: F401 (the journeys' fixtures)
    PHONE,
    assert_no_sideways_scroll,
    booked,
    drop,
    go,
    page,
    sign_up,
    web,
)
from test_to_confirm import a_model_of_these_files


def open_add(screen, kind: str):
    screen.get_by_role("main").get_by_role("button", name="＋ Add an asset").click()
    sheet = screen.get_by_role("dialog")
    sheet.get_by_role("group", name="Kind").get_by_role("button", name=kind, exact=True).click()
    return sheet, sheet.get_by_role("form", name="Add an asset")


def add(screen, sheet, form) -> None:
    form.get_by_role("button", name="Add", exact=True).click()
    expect(sheet.get_by_role("status")).to_contain_text("Added.")
    screen.keyboard.press("Escape")
    expect(sheet).to_have_count(0)


@pytest.mark.uc("UC-36")
def test_a_person_adds_things_and_opens_each_from_the_list(page, work, model, rates):  # noqa: F811
    a_model_of_these_files(model)
    work(**model.settings, **rates.settings)
    sign_up(page)
    drop(page, {"january.csv": EVERYDAY})
    files = page.get_by_role("list", name="Files", exact=True)
    expect(booked(files)).to_have_count(1, timeout=120_000)
    page.set_viewport_size(PHONE)
    page.goto("/assets")

    # Before a car that an account paid is added, the form says what becomes of the payment.
    sheet, form = open_add(page, "Car")
    form.get_by_label("Name").fill("Old sedan")
    form.get_by_label("Value now").fill("40,000")
    form.get_by_label("Date").fill("2026-01-15")
    form.get_by_text("More details").click()
    expect(form).to_contain_text("No money moves: you had it already.")
    form.get_by_role("group", name="Paid from").get_by_role("button", name="2333").click()
    expect(form).to_contain_text(re.compile("The statement lists this payment: Jan 15, 2026, MOTOR DEALER"))
    form.get_by_label("Value now").fill("123")
    expect(form).to_contain_text("no such payment")
    form.get_by_label("Value now").fill("40,000")
    expect(form).to_contain_text("The statement lists this payment")
    assert_no_sideways_scroll(page)
    add(page, sheet, form)

    # A property is let or lived in.
    sheet, form = open_add(page, "Property")
    form.get_by_label("Name").fill("Harbour flat")
    form.get_by_label("Value now").fill("500,000")
    form.get_by_label("Date").fill("2020-03-01")
    form.get_by_text("More details").click()
    form.get_by_role("group", name="Used as").get_by_role("button", name="Let out").click()
    add(page, sheet, form)

    # Money lent is an amount alone.
    sheet, form = open_add(page, "Money lent")
    expect(form.get_by_label("Quantity")).to_have_count(0)
    expect(form.get_by_label("Price of one")).to_have_count(0)
    form.get_by_label("Name").fill("Lent to Lee")
    form.get_by_label("Amount").fill("1,000")
    form.get_by_label("Lent on").fill("2026-01-10")
    add(page, sheet, form)

    # Each of them opens from the list on its own page.
    listed = page.get_by_role("main")
    # The car was paid by a line of the statement; the flat was had before the books.
    added = (("Old sedan", "SGD 40,000.00", "Matched"), ("Harbour flat", "SGD 500,000.00", "Had before"))
    for name, worth, how in added:
        listed.get_by_role("link", name=re.compile(name)).click()
        expect(page.get_by_role("heading", level=1)).to_have_text(name)
        expect(page.get_by_role("region", name="Value", exact=True)).to_contain_text(worth)
        expect(page.get_by_role("region", name="Records")).to_contain_text(how)
        assert_no_sideways_scroll(page)
        page.get_by_role("button", name="Previous page").click()

    # The use of a property is said on its page too.
    listed.get_by_role("link", name=re.compile("Harbour flat")).click()
    use = page.get_by_role("group", name="Used as")
    expect(use.get_by_role("button", name="Let out")).to_have_attribute("aria-pressed", "true")
    use.get_by_role("button", name="Own home").click()
    expect(use.get_by_role("button", name="Own home")).to_have_attribute("aria-pressed", "true")
    page.get_by_role("button", name="Previous page").click()
    expect(listed.get_by_role("link", name=re.compile("Harbour flat"))).to_contain_text("Own home")

    # More is lent, and some of it is paid back into the account.
    listed.get_by_role("link", name=re.compile("Lent to Lee")).click()
    value = page.get_by_role("region", name="Value", exact=True)
    expect(value).to_contain_text("SGD 1,000.00")
    page.get_by_role("button", name="＋ Lent").click()
    lent = page.get_by_role("form", name="Lent")
    lent.get_by_label("Amount (SGD)").fill("200")
    lent.get_by_label("Date").fill("2026-02-02")
    lent.get_by_role("button", name="Lent", exact=True).click()
    expect(value).to_contain_text("SGD 1,200.00")
    page.get_by_role("button", name="＋ Paid back").click()
    back = page.get_by_role("form", name="Paid back")
    back.get_by_label("Amount (SGD)").fill("500")
    back.get_by_label("Date").fill("2026-02-10")
    back.get_by_role("group", name="Into").get_by_role("button", name="2333").click()
    expect(back.get_by_role("region", name="What will happen")).to_be_visible()
    back.get_by_role("button", name="Paid back", exact=True).click()
    expect(value).to_contain_text("SGD 700.00")
    records = page.get_by_role("region", name="Records").get_by_role("listitem")
    expect(records).to_have_count(3)
    expect(records.filter(has_text="Paid back Feb 10, 2026")).to_contain_text("SGD 500.00")
    assert_no_sideways_scroll(page)

    # Accounts lists where money is: a thing is folded away there, and listed here.
    page.goto("/accounts")
    held = page.get_by_role("region", name="Assets", exact=True)
    expect(held.get_by_role("listitem", name="2333")).to_be_visible()
    expect(page.get_by_role("listitem", name="Harbour flat")).to_be_hidden()
    page.get_by_text("Bookkeeping accounts").click()
    expect(
        page.get_by_role("region", name="Things you own").get_by_role("listitem", name="Harbour flat")
    ).to_be_visible()
    assert_no_sideways_scroll(page)

    # What was typed is a list of its own, beside the files.
    page.goto("/files")
    expect(files.get_by_role("listitem")).to_have_count(1)
    expect(page.get_by_role("list", name="Typed by hand").get_by_role("listitem").first).to_be_visible()

    # In Chinese the car and the home are not there to be had at any time, and nothing is left in English.
    page.context.add_cookies([{"name": "locale", "value": "zh", "url": page.url}])
    page.goto("/portfolio")
    flat = page.get_by_role("region", name="资产构成").get_by_role("listitem").filter(has_text="Harbour flat")
    expect(flat).to_contain_text("难变现")
    page.context.clear_cookies(name="locale")
    page.goto("/assets")

    # On a wide screen the page of one asset stands under the tab of the assets.
    page.set_viewport_size({"width": 1280, "height": 800})
    tabs = page.get_by_role("navigation", name="Open tabs")
    expect(tabs.get_by_role("link", name="Other assets")).to_have_attribute("aria-current", "page")
    expect(tabs).not_to_contain_text("/assets")


@pytest.mark.uc("UC-36")
def test_an_asset_of_another_currency_is_added_with_its_amount(page, work, model, rates):  # noqa: F811
    rates.closes["USDSGD"] = "1.35"
    work(**model.settings, **rates.settings)
    sign_up(page)
    go(page, "Other assets")
    sheet, form = open_add(page, "Money lent")
    form.get_by_label("Name").fill("Lent to Ng")
    form.get_by_text("More details").click()
    form.get_by_role("group", name="Currency", exact=True).get_by_role("button", name="Another").click()
    form.get_by_label("Currency code").fill("usd")
    form.get_by_label("Amount").fill("1,000")
    form.get_by_label("Lent on").fill("2026-01-10")
    add(page, sheet, form)
    row = page.get_by_role("main").get_by_role("link", name=re.compile("Lent to Ng"))
    expect(row).to_contain_text("USD 1,000.00")
    expect(row).to_contain_text("SGD 1,350.00")


@pytest.mark.uc("UC-36")
def test_a_person_changes_a_past_price_and_a_trade_and_deletes_it(page, work, model, rates):  # noqa: F811
    work(**model.settings, **rates.settings)
    sign_up(page)
    page.set_viewport_size(PHONE)
    page.goto("/assets")
    sheet, form = open_add(page, "Fund")
    form.get_by_label("Symbol").fill("QZF")
    form.get_by_label("Quantity").fill("20")
    form.get_by_label("Price of one").fill("100")
    form.get_by_label("Date").fill("2026-01-05")
    add(page, sheet, form)
    page.get_by_role("main").get_by_role("link", name=re.compile("QZF")).click()
    value = page.get_by_role("region", name="Value", exact=True)
    expect(value).to_contain_text("SGD 2,000.00")

    # The price of a past day is typed, and then typed again.
    page.get_by_role("button", name="Prices", exact=True).click()
    page.get_by_role("button", name="＋ Record a price").click()
    typed = page.get_by_role("form", name="Record a price")
    typed.get_by_label("Day of the close").fill("2026-02-02")
    typed.get_by_label("Price of one unit").fill("110")
    typed.get_by_role("button", name="Save").click()
    expect(value).to_contain_text("SGD 2,200.00")
    page.get_by_role("button", name="Change the close of Feb 2, 2026").click()
    typed.get_by_label("Price of one unit").fill("120")
    typed.get_by_role("button", name="Save").click()
    expect(value).to_contain_text("SGD 2,400.00")
    assert_no_sideways_scroll(page)

    # The trade is changed where it stands, and with the last one gone the list is shown.
    page.get_by_role("button", name="Records", exact=True).click()
    records = page.get_by_role("region", name="Records")
    records.get_by_role("button", name=re.compile("Bought 20 units")).click()
    trade = page.get_by_role("dialog").get_by_role("form", name="Record a trade")
    trade.get_by_label("Units").fill("25")
    trade.get_by_role("button", name="Save trade").click()
    expect(page.get_by_role("dialog")).to_have_count(0)
    expect(value).to_contain_text("SGD 3,000.00")
    expect(records).to_contain_text("Bought 25 units")
    records.get_by_role("button", name=re.compile("Bought 25 units")).click()
    page.once("dialog", lambda asked: asked.accept())
    page.get_by_role("dialog").get_by_role("button", name="Delete the trade").click()
    expect(page).to_have_url(re.compile("/assets$"))
    expect(page.get_by_role("main").get_by_role("link", name=re.compile("QZF"))).to_have_count(0)
