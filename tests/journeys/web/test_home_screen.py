"""Home in a browser: the three statements of a period, the buttons that choose it, and from a figure to the file."""

import re
from datetime import date
from pathlib import Path

import household_books as books
import pytest
from playwright.sync_api import Page, expect
from test_holdings import EXPORT as HOLDINGS
from test_holdings import MARCH_FIRST
from test_screens import (  # noqa: F401 (the fixtures of the browser journeys)
    PHONE,
    STATEMENTS,
    assert_no_sideways_scroll,
    drop,
    money,
    page,
    show,
    sign_up,
    web,
)
from test_statements import reader, reading_of
from test_to_confirm import FILES, a_model_of_these_files

from common.testing.household_ledger import balance_sheet_key, expected_reports

LEDGER = books.LEDGER


def signed(value) -> str:
    """A change, as a page writes it."""
    return f"{'+' if value > 0 else ''}{money(value)}"


def written(value: date) -> str:
    """A day, as a page writes it."""
    return f"{value:%b} {value.day}, {value.year}"


def card(screen: Page, statement: str, figure: str):
    return screen.get_by_role("article", name=statement).get_by_text(figure, exact=True).locator("..").locator("dd")


def period_is(screen: Page, days: str, *, pressed: str) -> None:
    expect(screen.get_by_test_id("period-range")).to_have_text(days)
    expect(screen.get_by_role("button", name=f"Period {pressed}")).to_have_attribute("aria-pressed", "true")


def downloaded(screen: Page, name: str) -> bytes:
    with screen.expect_download() as download:
        screen.get_by_role("dialog").get_by_role("link", name=f"Download {name}").first.click()
    return Path(download.value.path()).read_bytes()


@pytest.mark.uc("UC-40", "UC-48")
def test_home_shows_a_period_and_a_figure_leads_to_the_file(page, work, model, rates):  # noqa: F811
    model.sees = reader(reading_of)
    books.a_model_of_the_books(model)
    rates.closes["USDSGD"] = str(LEDGER.rates["USD"])
    work(**model.settings, **rates.settings)
    sign_up(page)
    drop(page, STATEMENTS)
    listed = page.get_by_role("list", name="Files", exact=True)
    expect(listed.get_by_text("In the books", exact=True)).to_have_count(len(STATEMENTS), timeout=240_000)
    truth = expected_reports(LEDGER)
    ends = (date(2026, 1, 31), date(2026, 2, 28), LEDGER.end)
    worth = {day: truth[balance_sheet_key(day), "net worth"] for day in ends}

    # Home is the three statements together, over all of the books.
    page.goto("/?end=2026-03-31")
    period_is(page, "Jan 1, 2026 – Mar 31, 2026", pressed="All")
    sheet = balance_sheet_key(LEDGER.end)
    expect(card(page, "Balance sheet", "Net worth")).to_have_text(money(worth[LEDGER.end]))
    expect(card(page, "Balance sheet", "Total assets")).to_have_text(money(truth[sheet, "total assets"]))
    expect(card(page, "Balance sheet", "Total liabilities")).to_have_text(money(truth[sheet, "total liabilities"]))
    expect(card(page, "Income statement", "Income")).to_have_text(money(truth["income statement", "total income"]))
    expect(card(page, "Income statement", "Expenses")).to_have_text(money(truth["income statement", "total expenses"]))
    expect(card(page, "Income statement", "Net income")).to_have_text(signed(truth["income statement", "net income"]))
    expect(card(page, "Income statement", "Savings rate")).to_have_text(re.compile(r"^-?\d+%$"))
    expect(card(page, "Cash flow", "Net change")).to_have_text(signed(truth["cash flow", "net change in cash"]))

    # A period button shows the period of that length that ends today.
    today = date.today()
    page.get_by_role("button", name="Period 1M").click()
    period_is(page, f"{written(today.replace(day=1))} – {written(today)}", pressed="1M")
    expect(page).to_have_url("/?period=1M")

    # One month, the month before it, and the quarter. The address holds the choice.
    page.goto("/?period=1M&end=2026-03-31")
    period_is(page, "Mar 1, 2026 – Mar 31, 2026", pressed="1M")
    expect(page.get_by_role("article", name="Balance sheet")).to_contain_text("Change since the end of Feb 28, 2026.")
    change = worth[LEDGER.end] - worth[date(2026, 2, 28)]
    expect(card(page, "Balance sheet", "Change")).to_have_text(signed(change))
    page.get_by_role("button", name="Previous period").click()
    period_is(page, "Feb 1, 2026 – Feb 28, 2026", pressed="1M")
    expect(card(page, "Balance sheet", "Net worth")).to_have_text(money(worth[date(2026, 2, 28)]))
    page.reload()
    period_is(page, "Feb 1, 2026 – Feb 28, 2026", pressed="1M")
    page.get_by_role("button", name="Next period").click()
    period_is(page, "Mar 1, 2026 – Mar 31, 2026", pressed="1M")
    page.goto("/?period=1Q&end=2026-03-31")
    period_is(page, "Jan 1, 2026 – Mar 31, 2026", pressed="1Q")

    # Two days of one's own.
    page.get_by_role("button", name="Custom period").click()
    show(page, From="2026-02-01", To="2026-03-31")
    expect(page).to_have_url("/?end=2026-03-31&start=2026-02-01")
    change = worth[LEDGER.end] - worth[date(2026, 1, 31)]
    expect(card(page, "Balance sheet", "Change")).to_have_text(signed(change))

    # The largest lines of a statement are at hand, and each opens what it is made of.
    page.get_by_role("button", name="Period All").click()
    expect(page).to_have_url("/")
    page.goto("/?end=2026-03-31")
    largest = page.get_by_role("region", name="Largest lines")
    largest.get_by_role("button", name="Income", exact=True).click()
    largest.get_by_role("listitem").first.get_by_role("button").click()
    expect(page.get_by_role("dialog").get_by_role("list", name="Entries behind the figure")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.get_by_role("dialog")).to_have_count(0)

    # From a line of the income statement to its entries, their source rows, and a file as it was sent.
    page.get_by_role("link", name="Open the income statement").click()
    spent = [row for row in LEDGER.rows if row.category == "GROCERIES"]
    figure = money(-sum(row.amount for row in spent))
    line = page.get_by_role("button", name="Expense - Groceries")
    expect(line).to_contain_text(figure)
    line.click()
    drawer = page.get_by_role("dialog", name="Behind Expense - Groceries")
    expect(drawer).to_contain_text(f"{len(spent)} entries, adding up to{figure}")
    entries = drawer.get_by_role("list", name="Entries behind the figure").locator(":scope > li")
    expect(entries).to_have_count(len(spent))
    names = [name for name in STATEMENTS if drawer.get_by_role("link", name=name, exact=True).count()]
    assert any(name.endswith(".pdf") for name in names) and any(name.endswith(".csv") for name in names), names
    for name in (names[0], next(name for name in names if name.endswith(".csv"))):
        assert downloaded(page, name) == STATEMENTS[name], name

    page.set_viewport_size(PHONE)
    assert_no_sideways_scroll(page)
    drawer.get_by_role("button", name="Close").click()
    expect(page.get_by_role("dialog")).to_have_count(0)
    page.goto("/?period=1M&end=2026-03-31")
    expect(card(page, "Balance sheet", "Net worth")).to_have_text(money(worth[LEDGER.end]))
    assert_no_sideways_scroll(page)

    # A security of the holdings opens what is behind it alone, not all that its account holds.
    securities = LEDGER.holdings(LEDGER.end)
    page.goto("/?report=holdings&end=2026-03-31")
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
    expect(listed.get_by_text("In the books", exact=True)).to_have_count(4, timeout=120_000)

    nav = page.get_by_role("navigation", name="Main")
    nav.get_by_role("link", name="Reports").click()
    brief = page.get_by_role("region", name="Advisor brief")
    card = brief.get_by_role("listitem")
    titles = ["Package not ready", "Needs review", "Refresh market data", "Holdings", "Cash flow"]
    expect(brief.get_by_role("heading", level=3)).to_have_text(titles)
    unready, stale, flow = (card.filter(has_text=titles[at]) for at in (0, 2, 4))
    # The words of GET /reports/packages/status, which the card shows as they are.
    expect(unready).to_contain_text(
        "The report package is not ready. No exchange rate for USD/SGD: those amounts are in no total."
    )
    expect(unready.get_by_role("link", name="Open")).to_have_attribute("href", "/?report=packages")
    expect(stale).to_contain_text("Market prices are out of date for 2 of your holdings.")
    expect(stale.get_by_role("link", name="Open")).to_have_attribute("href", "/portfolio")
    expect(flow).to_contain_text("4 movements of money have no category.")
    expect(flow.get_by_role("link", name="Open")).to_have_attribute("href", "/to-confirm")

    # A newer price is no longer out of date.
    nav.get_by_role("link", name="Portfolio").click()
    price = page.get_by_role("form", name="State a price")
    price.get_by_label("Price of").select_option("QZX")
    price.get_by_label("One unit").fill("600")
    price.get_by_role("button", name="Save price").click()
    expect(page.get_by_role("region", name="Unrealized gain")).to_contain_text("SGD 6,000.00")
    nav.get_by_role("link", name="Reports").click()
    expect(stale).to_contain_text("Market prices are out of date for 1 of your holdings.")

    # The card leads to the button that asks the market for the rest.
    rates.closes["QZY"], rates.currencies["QZY"] = "26", "SGD"
    stale.get_by_role("link", name="Open").click()
    expect(page).to_have_url("/portfolio")
    page.get_by_role("button", name="Refresh market prices").click()
    fetched = page.get_by_role("status").filter(has_text="Prices fetched: 1.")
    expect(fetched).to_contain_text("The market gave none for QZW, QZX")
    nav.get_by_role("link", name="Reports").click()
    expect(brief.get_by_role("heading", level=3)).to_have_text([of for of in titles if of != "Refresh market data"])


def test_home_asks_a_new_person_for_a_first_file_and_says_which_wait(page, work, model):  # noqa: F811
    a_model_of_these_files(model)
    sign_up(page)
    nav = page.get_by_role("navigation", name="Main")
    nav.get_by_role("link", name="Reports").click()
    banner = page.get_by_role("note", name="Your files")
    expect(banner).to_contain_text("Upload your first statement")
    banner.get_by_role("link", name="Upload statements").click()
    expect(page).to_have_url("/files")

    # No worker has taken it yet: it waits.
    drop(page, {"january.csv": FILES["january.csv"]})
    listed = page.get_by_role("list", name="Files", exact=True)
    expect(listed.get_by_text("Waiting to be read", exact=True)).to_have_count(1)
    nav.get_by_role("link", name="Reports").click()
    expect(banner).to_contain_text("Your files: 1 waiting to be read")
    # The worker takes it, and the model does not answer yet: it is being read.
    model.holds = 1
    work(**model.settings)
    expect(banner).to_contain_text("Your files: 1 being read", timeout=60_000)
    model.released.set()
    # Once it is done with, Home says no more of it.
    expect(page.get_by_text("being read")).to_have_count(0, timeout=120_000)
    expect(page.get_by_text("Upload your first statement")).to_have_count(0)
    assert_no_sideways_scroll(page)
