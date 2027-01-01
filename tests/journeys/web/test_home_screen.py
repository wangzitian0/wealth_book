"""Home in a browser: the three statements of a period in short, how it is chosen, and from a figure to the file."""

import re
from datetime import date

import household_books as books
import pytest
from playwright.sync_api import expect
from test_holdings import EXPORT as HOLDINGS
from test_holdings import MARCH_FIRST
from test_screens import (  # noqa: F401 (the fixtures of the browser journeys)
    PHONE,
    STATEMENTS,
    assert_no_sideways_scroll,
    booked,
    drop,
    go,
    money,
    page,
    show,
    sign_up,
    total,
    web,
)
from test_statements import reader, reading_of
from test_to_confirm import FILES, a_model_of_these_files
from test_values_screen import add_asset

from common.testing.household_ledger import balance_sheet_key, expected_reports

LEDGER = books.LEDGER


def signed(value) -> str:
    """A change, as a page writes it."""
    return f"{'+' if value > 0 else ''}{money(value)}"


def figure(card, label: str):
    """The amount under a label of a card."""
    return card.get_by_text(label, exact=True).locator("..").locator(":scope > :last-child")


@pytest.mark.uc("UC-40", "UC-48")
def test_home_shows_a_period_and_a_figure_leads_to_the_file(page, work, model, rates):  # noqa: F811
    model.sees = reader(reading_of)
    books.a_model_of_the_books(model)
    rates.closes["USDSGD"] = str(LEDGER.rates["USD"])
    work(**model.settings, **rates.settings)
    sign_up(page)
    drop(page, STATEMENTS)
    listed = page.get_by_role("list", name="Files", exact=True)
    expect(booked(listed)).to_have_count(len(STATEMENTS), timeout=240_000)
    truth = expected_reports(LEDGER)
    february = date(2026, 2, 28)
    worth = {day: truth[balance_sheet_key(day), "net worth"] for day in (february, LEDGER.end)}
    quarter = "start=2026-01-01&end=2026-03-31"

    # Home shows the month of the latest file: net worth with what it changed by, and the statements in short.
    page.goto("/")
    expect(page.get_by_role("button", name="Mar 2026")).to_be_visible()
    sheet = page.get_by_role("region", name="Balance sheet")
    expect(sheet).to_contain_text(money(worth[LEDGER.end]))
    expect(sheet).to_contain_text(f"{signed(worth[LEDGER.end] - worth[february])} since the start")

    # The quarter holds all of the books. The address holds the choice.
    page.get_by_role("button", name="Mar 2026").click()
    chooser = page.get_by_role("dialog", name="Choose a period")
    chooser.get_by_role("button", name="Quarter", exact=True).click()
    chooser.get_by_role("button", name=re.compile(r"^Q1")).click()
    expect(page).to_have_url(f"/?{quarter}")
    income = page.get_by_role("region", name="Income statement")
    expect(figure(income, "Income")).to_have_text(money(truth["income statement", "total income"]))
    expect(figure(income, "Spending")).to_have_text(money(truth["income statement", "total expenses"]))
    # With them, what the change of value adds and the profit that follows, as the income statement below has them.
    change = figure(income, "Fair value change").inner_text()
    profit = figure(income, "Net profit").inner_text()
    cash = page.get_by_role("region", name="Cash flow")
    expect(cash).to_contain_text(f"Net cash flow {signed(truth['cash flow', 'net change in cash'])}")
    expect(page.get_by_role("region", name="Statement coverage")).to_contain_text("/12 months complete")

    # A step back and forth, and a month chosen from the list of the year.
    page.get_by_role("button", name="Previous period").click()
    expect(page).to_have_url("/?start=2025-10-01&end=2025-12-31")
    page.get_by_role("button", name="Next period").click()
    page.get_by_role("button", name="Q1 2026").click()
    chooser.get_by_role("button", name="Month", exact=True).click()
    chooser.get_by_role("region", name="By month").get_by_role("button", name=re.compile(r"^Feb")).click()
    expect(page).to_have_url("/?start=2026-02-01&end=2026-02-28")
    expect(sheet).to_contain_text(money(worth[february]))
    page.reload()
    expect(page.get_by_role("button", name="Feb 2026")).to_be_visible()

    # From a line of the income statement to its entries, their source rows, and a file as it was sent.
    page.goto(f"/income-statement?{quarter}")
    expect(total(page, "Fair value change")).to_have_text(change)
    expect(page.get_by_role("region", name="Net profit", exact=True)).to_contain_text(profit.lstrip("+"))
    spent = [row for row in LEDGER.rows if row.category == "GROCERIES"]
    paid = money(-sum(row.amount for row in spent))
    # Each side stands under the upper levels of the standard; the one with most of the side is open.
    for side, level in (("Total income", "Revenue"), ("Total spending", "Operating expenses")):
        expect(page.get_by_role("region", name=side).get_by_role("button", name=level)).to_have_attribute(
            "aria-expanded", "true"
        )
    # A figure of a card on Home leads to what makes it up: a side of the income statement, a group of the sheet.
    page.goto(f"/?{quarter}")
    page.get_by_role("region", name="Income statement").get_by_role("link", name=re.compile("^Spending")).click()
    expect(page.get_by_role("heading", level=1)).to_have_text("Total spending")
    expect(
        page.get_by_role("list", name="What it is made of").get_by_role("link", name=re.compile("Groceries"))
    ).to_be_visible()
    page.goto(f"/?{quarter}")
    page.get_by_role("region", name="Balance sheet").get_by_role("link", name=re.compile("^Cash and deposits")).click()
    expect(page.get_by_role("list", name="What it is made of").get_by_role("link").first).to_be_visible()
    page.goto(f"/income-statement?{quarter}")
    line = page.get_by_role("region", name="Total spending").get_by_role("link", name="Groceries")
    expect(line).to_contain_text(paid)
    line.click()
    expect(page.get_by_role("heading", name="Groceries")).to_be_visible()
    expect(page.get_by_role("region", name="Groceries, in all")).to_contain_text(paid)
    entries = page.get_by_role("list", name="What it is made of").locator(":scope > li")
    expect(entries).to_have_count(len(spent))
    # Each leads to its transaction, and its original records to the file, byte for byte.
    listing = page.url
    names = set()
    for at in range(len(spent)):
        entries.nth(at).get_by_role("link").click()
        sources = page.get_by_role("main").locator('a[href^="/files/"]')
        expect(sources.first).to_be_visible()
        if at == 0:  # its statement stands over the page, with the line of this transaction marked
            sources.first.click()
            sheet = page.get_by_role("dialog")
            expect(sheet.locator('li[aria-current="true"]')).to_have_count(1)
            sheet.get_by_role("button", name="Close").click()
        for source in sources.all():
            name = source.inner_text().split(" row ")[0].strip()
            if name not in names and name in STATEMENTS:
                file_id = source.get_attribute("href").rsplit("/", 1)[1]
                assert page.request.get(f"/api/files/{file_id}/content").body() == STATEMENTS[name], name
                names.add(name)
        page.goto(listing)
    assert any(name.endswith(".pdf") for name in names) and any(name.endswith(".csv") for name in names), names

    page.set_viewport_size(PHONE)
    assert_no_sideways_scroll(page)
    for address in (f"/?{quarter}", f"/balance-sheet?{quarter}", f"/income-statement?{quarter}"):
        page.goto(address)
        expect(page.get_by_text(re.compile("SGD")).first).to_be_visible()
        assert_no_sideways_scroll(page)

    # A security of the holdings opens what is behind it alone, not all that its account holds.
    securities = LEDGER.holdings(LEDGER.end)
    page.goto("/reports?report=holdings&end=2026-03-31")
    listed_there = page.get_by_role("region", name="Moomoo 9021")
    listed_there.get_by_role("button").filter(has_text=securities[0].symbol).click()
    drawer = page.get_by_role("dialog", name=f"Behind {securities[0].symbol} in Moomoo 9021")
    entries = drawer.get_by_role("list", name="Entries behind the figure").locator(":scope > li")
    assert len(securities) > 1
    expect(entries).to_have_count(1)
    expect(entries).to_contain_text(securities[0].symbol)
    expect(entries).to_contain_text("The holdings that this file lists")
    expect(drawer).to_contain_text(f"1 entry, adding up toUSD {securities[0].market_value:,.2f}")
    assert_no_sideways_scroll(page)


def test_the_advisor_brief_warns_of_what_not_to_rely_on(page, work, model, rates):  # noqa: F811
    a_model_of_these_files(model)
    model.says("Holdings of", HOLDINGS)
    work(**model.settings, **rates.settings)  # no rate from USD to SGD is to be had
    sign_up(page)
    drop(page, FILES | {"held.csv": MARCH_FIRST})
    listed = page.get_by_role("list", name="Files", exact=True)
    expect(booked(listed)).to_have_count(4, timeout=120_000)

    nav = page.get_by_role("navigation", name="Main")
    nav.get_by_role("link", name="Chat").click()
    brief = page.get_by_role("region", name="Advisor brief")
    fold = brief.get_by_text("Advisor brief")
    fold.click()
    card = brief.get_by_role("listitem")
    titles = ["Package not ready", "Needs review", "Refresh market data", "Holdings", "Cash flow"]
    expect(brief.get_by_role("heading", level=3)).to_have_text(titles)
    unready, stale, flow = (card.filter(has_text=titles[at]) for at in (0, 2, 4))
    # The words of GET /reports/packages/status, which the card shows as they are.
    expect(unready).to_contain_text(
        "The report package is not ready. No exchange rate for USD/SGD: those amounts are in no total."
    )
    expect(unready.get_by_role("link", name="Open")).to_have_attribute("href", "/reports?report=packages")
    expect(stale).to_contain_text("Market prices are out of date for 2 of your holdings.")
    expect(stale.get_by_role("link", name="Open")).to_have_attribute("href", "/portfolio")
    expect(flow).to_contain_text("4 movements of money have no category.")
    expect(flow.get_by_role("link", name="Open")).to_have_attribute("href", "/todo")

    # A newer price is no longer out of date.
    go(page, "Portfolio")
    price = page.get_by_role("form", name="State a price")
    price.get_by_label("Price of").select_option("QZX")
    price.get_by_label("One unit").fill("600")
    price.get_by_role("button", name="Save price").click()
    expect(page.get_by_role("region", name="Unrealized gain")).to_contain_text("SGD 6,000.00")
    nav.get_by_role("link", name="Chat").click()
    fold.click()
    expect(stale).to_contain_text("Market prices are out of date for 1 of your holdings.")

    # The card leads to the button that asks the market for the rest.
    rates.closes["QZY"], rates.currencies["QZY"] = "26", "SGD"
    stale.get_by_role("link", name="Open").click()
    expect(page).to_have_url("/portfolio")
    page.get_by_role("button", name="Refresh market prices").click()
    fetched = page.get_by_role("status").filter(has_text="Prices fetched: 1.")
    expect(fetched).to_contain_text("The market gave none for QZW, QZX")
    nav.get_by_role("link", name="Chat").click()
    fold.click()
    expect(brief.get_by_role("heading", level=3)).to_have_text([of for of in titles if of != "Refresh market data"])


def test_home_asks_a_new_person_for_a_first_file_and_says_which_wait(page, work, model):  # noqa: F811
    a_model_of_these_files(model)
    sign_up(page)
    nav = page.get_by_role("navigation", name="Main")
    nav.get_by_role("link", name="Home").click()
    empty = page.get_by_role("region", name="Get started")
    expect(empty).to_contain_text("Upload two months of statements")
    empty.get_by_role("link", name="Upload statements").click()
    expect(page).to_have_url("/files")

    # No worker has taken it yet: it waits, and Home says that a file is not read yet.
    drop(page, {"january.csv": FILES["january.csv"]})
    listed = page.get_by_role("list", name="Files", exact=True)
    expect(listed.get_by_text("Waiting to be read", exact=True)).to_have_count(1)
    nav.get_by_role("link", name="Home").click()
    waiting = page.get_by_role("status").filter(has_text="still being read")
    expect(waiting).to_have_text("1 file is still being read. The reports will update when it is done.")
    # The worker takes it, and the model does not answer yet: it is still being read.
    model.holds = 1
    work(**model.settings)
    expect(waiting).to_be_visible()
    model.released.set()
    # Once it is done with, Home says no more of it, and shows what the file says.
    expect(waiting).to_have_count(0, timeout=120_000)
    expect(empty).to_have_count(0)
    expect(page.get_by_role("region", name="Balance sheet")).to_contain_text("SGD 1,870.00")
    assert_no_sideways_scroll(page)


@pytest.mark.uc("UC-40", "UC-44")
def test_large_lines_stay_in_sight_and_a_figure_has_one_name(page, work, model, rates):  # noqa: F811
    model.sees = reader(reading_of)
    books.a_model_of_the_books(model)
    rates.closes["USDSGD"] = str(LEDGER.rates["USD"])
    work(**model.settings, **rates.settings)
    sign_up(page)
    drop(page, STATEMENTS)
    listed = page.get_by_role("list", name="Files", exact=True)
    expect(booked(listed)).to_have_count(len(STATEMENTS), timeout=240_000)
    # A home and a car that were had already, many times as large as all the accounts together.
    for kind, name, value in (("Property", "Harbour flat", "900,000"), ("Car", "Blue car", "80,000")):
        page.goto("/assets")
        add_asset(page, kind, name, value, "2026-02-10")
    page.set_viewport_size(PHONE)
    quarter = "start=2026-01-01&end=2026-03-31"

    # Home leads with the change without what was added, which is said apart.
    page.goto(f"/?{quarter}")
    sheet = page.get_by_role("region", name="Balance sheet")
    profit = figure(page.get_by_role("region", name="Income statement"), "Net profit").inner_text()
    expect(sheet).to_contain_text(f"{profit} since the start")
    expect(sheet).to_contain_text(re.compile(r"Assets added later: \+SGD\s9\d\d,"))

    # Each account of the cash is in sight beside the large things: none stands among "other items".
    page.goto(f"/balance-sheet?{quarter}")
    assets = page.get_by_role("region", name="Total assets")
    for account in ("DBS 4175", "DBS 0823", "OCBC 3006", "Citibank 4166"):
        expect(assets.get_by_role("link", name=re.compile(account))).to_be_visible()
    # The chart says round amounts with their currency and names its periods; the three numbers are one row.
    chart = page.get_by_role("region", name="Assets, liabilities and net worth")
    expect(chart.locator("[data-tick]").filter(has_text="SGD").first).to_be_visible()
    assert chart.locator("[data-period]").count() >= 3
    tops = {round(of.bounding_box()["y"]) for of in page.get_by_label("Summary", exact=True).locator("dt").all()}
    assert len(tops) == 1, tops
    assert_no_sideways_scroll(page)
    # Before the books begin there is no figure, which is not zero.
    page.goto("/balance-sheet?start=2025-01-01&end=2025-12-31")
    expect(page.get_by_label("Summary", exact=True).locator("dd")).to_have_text(["—", "—", "—"])
    expect(chart).to_contain_text("The books have nothing by this date.")
    expect(page.get_by_role("main").get_by_text("SGD 0.00")).to_have_count(0)

    # What Home lists as spent has the names that the income statement has.
    page.set_viewport_size({"width": 1400, "height": 900})
    page.goto(f"/?{quarter}")
    spending = page.get_by_role("region", name="Spending by category").get_by_role("listitem")
    expect(spending.first).to_be_visible()
    names = [of.locator("p > span").first.inner_text() for of in spending.all()]
    page.goto(f"/income-statement?{quarter}")
    spent = page.get_by_role("region", name="Total spending")
    others = spent.get_by_role("button", name=re.compile(r"other items?\b"))
    expect(others.first).to_be_visible()
    for other in others.all():
        other.click()
    for name in names:
        expect(spent.get_by_text(name, exact=True).first).to_be_visible()
