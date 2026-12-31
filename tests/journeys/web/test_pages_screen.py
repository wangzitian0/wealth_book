"""Record one, Files, Coverage, Rows, Other assets, Export and the price switch in a browser: each is opened as a person
opens it, and used. Every name, number and amount is invented."""

import re
import zipfile
from datetime import datetime

import pytest
from playwright.sync_api import Page, expect
from test_holdings import EXPORT
from test_prices import BROKER
from test_screens import (  # noqa: F401 (the fixtures of the browser journeys)
    AREA,
    PHONE,
    assert_fields_stand_apart,
    assert_no_sideways_scroll,
    drop,
    go,
    page,
    sign_up,
    web,
)
from test_to_confirm import FILES, a_model_of_these_files, export

# The month that the other files leave out: 1870 at the end of January, 1500 at the start of March.
FEBRUARY = export(
    "Everyday account of", "111-222-333", "2026-02-01", "2026-02-28", "1870.00", "1500.00",
    "2026-02-10,QR 7F3K,-370.00",
)  # fmt: skip


def open_coverage(screen: Page) -> None:
    """Coverage is a part of Home: its card leads to it."""
    screen.get_by_role("navigation", name="Main").get_by_role("link", name="Home").click()
    card = screen.get_by_role("region", name="Statement coverage")
    card.get_by_role("link", name=re.compile("^(View|Fill the gaps)")).click()
    expect(screen).to_have_url("/coverage")


def downloaded(screen: Page, link: str) -> bytes:
    with screen.expect_download() as found:
        screen.get_by_role("link", name=link).click()
    return found.value.path().read_bytes()


def fits_a_phone(screen: Page) -> None:
    wide = screen.viewport_size
    screen.set_viewport_size(PHONE)
    assert_no_sideways_scroll(screen)
    screen.set_viewport_size(wide)


@pytest.mark.uc("UC-36")
def test_each_page_that_was_missing_opens_from_the_menu_and_is_used(page, work, model, rates):  # noqa: F811
    a_model_of_these_files(model)
    model.says("Holdings of", EXPORT)
    rates.closes |= {"USDSGD": "2", "QZM": "100", "987": "20"}
    rates.currencies |= {"QZM": "SGD", "987": "SGD"}
    work(**model.settings, **rates.settings)
    page.clock.set_fixed_time(datetime(2026, 4, 15))  # which months are missing hangs on today
    sign_up(page)
    listed = page.get_by_role("list", name="Files", exact=True)
    drop(page, FILES | {"broker.csv": BROKER})
    expect(listed.get_by_text("In the books", exact=True)).to_have_count(4, timeout=120_000)

    # Files: how much was read of each one and by how much one is off; a filter and an order.
    files = listed.get_by_role("listitem")
    march = files.filter(has_text="march.csv")
    expect(march).to_contain_text("2 rows")
    expect(march).to_contain_text("Off by SGD 10.00")
    expect(files.filter(has_text="broker.csv")).to_contain_text("3 holdings")
    shown = page.get_by_role("group", name="Show")
    shown.get_by_role("button", name="To act on (1)").click()
    expect(files).to_have_count(1)
    expect(files).to_contain_text("march.csv")
    shown.get_by_role("button", name="Done (3)").click()
    expect(files.filter(has_text="march.csv")).to_have_count(0)
    shown.get_by_role("button", name="All (4)").click()
    page.get_by_label("Sort").select_option(label="Latest period")
    expect(files.first).to_contain_text("march.csv")
    fits_a_phone(page)

    # Record one: the line of a statement that it is of is shown before it is saved, and the money is not added again.
    page.get_by_role("navigation", name="Main").get_by_role("button", name="Add").click()
    page.get_by_role("dialog").get_by_role("button", name="Record one").click()
    form = page.get_by_role("form", name="Record one")
    form.get_by_label("Date").fill("2026-01-09")
    form.get_by_label("Amount").fill("40")
    form.get_by_label("Account").select_option(label="2333 (SGD)")
    form.get_by_label("Payee").fill("Corner stall")
    form.get_by_label("Category (optional)").select_option(label="Dining")
    form.get_by_label("Use (optional)").select_option(label="Groceries")  # a label of one's own choosing
    foreseen = form.get_by_role("region", name="What will happen")
    expect(foreseen).to_contain_text("A statement lists it: Jan 9, 2026, QR 7F3K, SGD 40.00, in january.csv.")
    page.set_viewport_size(PHONE)
    assert_fields_stand_apart(form)
    assert_no_sideways_scroll(page)
    page.set_viewport_size({"width": 1280, "height": 720})
    form.get_by_role("button", name="Record", exact=True).click()
    form.get_by_role("status").get_by_role("link", name="See it").click()
    expect(page).to_have_url(re.compile("/transactions/"))
    expect(page.get_by_text("Corner stall").first).to_be_visible()
    expect(page.get_by_role("region", name="Category")).to_contain_text("Dining")
    expect(page.get_by_role("region", name="Labels")).to_contain_text("Groceries")

    # Coverage: an account by month grid. The month that is missing opens the upload.
    open_coverage(page)
    covered = page.get_by_role("region", name="Statement coverage")
    expect(covered).to_contain_text("1 month is missing · 4 of 5 held")
    expect(covered.get_by_role("img", name="2333 SGD, Jan 2026: held")).to_be_visible()
    fits_a_phone(page)
    covered.get_by_role("button", name="Upload Feb 2026 of 2333").click()
    sheet = page.get_by_role("dialog", name="Upload Feb 2026 of 2333")
    expect(sheet.get_by_text(AREA)).to_be_visible()
    drop(page, {"february.csv": FEBRUARY})
    expect(page).to_have_url("/files")
    expect(listed.get_by_text("In the books", exact=True)).to_have_count(5, timeout=120_000)
    open_coverage(page)
    expect(covered).to_contain_text("No month is missing · 5 of 5 held")

    # Rows: the lines of all files, under whose account, who is on the other side, which file or whether they count.
    go(page, "Rows")
    by = page.get_by_role("group", name="Group by")
    expect(page.get_by_role("region", name="Salary")).to_contain_text("2 rows")
    by.get_by_role("button", name="Account").click()
    expect(page.get_by_role("region", name="2333 SGD")).to_contain_text("6 rows")
    by.get_by_role("button", name="Counterparty").click()
    expect(page.get_by_role("region", name="PAY ACME")).to_contain_text("2 rows")
    by.get_by_role("button", name="Source").click()
    expect(page.get_by_role("region", name="february.csv")).to_contain_text("SGD 370.00")
    by.get_by_role("button", name="State").click()
    expect(page.get_by_role("region", name="Counted")).to_contain_text("7 rows")
    fits_a_phone(page)

    # Other assets: a security has its value, records and prices, and a price can be typed.
    go(page, "Other assets")
    securities = page.get_by_role("region", name="Securities")
    expect(securities.get_by_role("listitem")).to_have_count(3)
    securities.get_by_role("link", name=re.compile("QZM")).click()
    expect(page.get_by_role("heading", level=1)).to_have_text("Quartz Meadow Fund")
    expect(page.get_by_role("region", name="Records")).to_contain_text("A statement lists 10 units")
    typed = page.get_by_role("form", name="Record a price")
    typed.get_by_label("Day of the price").fill("2026-04-10")
    typed.get_by_label("Price of one unit").fill("130")
    typed.get_by_role("button", name="Save price").click()
    prices = page.get_by_role("region", name="Prices")
    expect(prices.get_by_role("listitem").filter(has_text="Apr 10, 2026")).to_contain_text("SGD 130")
    expect(page.get_by_role("region", name="Value")).to_contain_text("SGD 1,300.00")
    fits_a_phone(page)

    # A thing that no statement says is typed, and has its own page.
    page.get_by_role("link", name="All assets").click()
    value = page.get_by_role("form", name="Add a value")
    value.get_by_label("Kind").select_option(label="Property")
    value.get_by_label("Name").fill("Harbour flat")
    value.get_by_label("Worth on").fill("2026-01-15")
    value.get_by_role("textbox", name="Value or amount owed").fill("500,000")
    value.get_by_role("button", name="Save value").click()
    page.get_by_role("list", name="Property").get_by_role("link", name=re.compile("Harbour flat")).click()
    expect(page.get_by_role("region", name="Value")).to_contain_text("SGD 500,000.00")
    expect(page.get_by_role("list", name="Typed values").get_by_role("listitem")).to_have_count(1)
    fits_a_phone(page)

    # Export: all of the data as one file, and the three statements.
    go(page, "Export")
    with page.expect_download() as found:
        page.get_by_role("link", name="Download all data").click()
    with zipfile.ZipFile(found.value.path()) as made:
        names = made.namelist()
    assert "data/typed_entries.json" in names and any(of.endswith("/february.csv") for of in names)
    page.get_by_label("From").fill("2026-01-01")
    page.get_by_label("To", exact=True).fill("2026-03-31")
    assert b"Total assets" in downloaded(page, "Balance sheet CSV")
    assert downloaded(page, "Income statement CSV")
    assert downloaded(page, "Cash flow CSV")
    fits_a_phone(page)

    # The switch for fetching prices is kept.
    go(page, "Preferences")
    switch = page.get_by_role("switch", name="Fetch prices and exchange rates automatically")
    expect(switch).to_be_checked()
    switch.click()
    expect(switch).not_to_be_checked()
    page.reload()
    expect(switch).not_to_be_checked()
