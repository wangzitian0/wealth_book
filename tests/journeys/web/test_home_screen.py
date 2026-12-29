"""Home in a browser: the three statements of a period, the buttons that choose it, and from a figure to the file."""

import re
from datetime import date
from pathlib import Path

import household_books as books
import pytest
from playwright.sync_api import Page, expect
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

    # A security of the holdings opens the line of the balance sheet that it is part of.
    securities = LEDGER.holdings(LEDGER.end)
    page.goto("/?report=holdings&end=2026-03-31")
    listed_there = page.get_by_role("region", name="Moomoo 9021")
    listed_there.get_by_role("button").filter(has_text=securities[0].symbol).click()
    drawer = page.get_by_role("dialog", name="Behind Moomoo 9021 holdings")
    entries = drawer.get_by_role("list", name="Entries behind the figure").locator(":scope > li")
    expect(entries).to_have_count(len(securities))
    expect(entries.first).to_contain_text("The holdings that this file lists")
    assert_no_sideways_scroll(page)
