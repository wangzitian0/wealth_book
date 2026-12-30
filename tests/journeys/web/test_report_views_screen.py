"""The reports in a browser: with something left out, and a package on paper. The export and every figure are
invented."""

import re

import pypdfium2
import pytest
from playwright.sync_api import expect
from test_in_transit import TRANSFER, a_model_of_the_transfer
from test_reports import LAYOUT
from test_screens import (  # noqa: F401 (the journeys' fixtures)
    assert_no_sideways_scroll,
    drop,
    page,
    sign_up,
    total,
    web,
)
from test_values_screen import type_value

EVERYDAY = (
    b"Everyday account of,555-000-888\n"
    b"From,2026-03-01,To,2026-03-31,Opening,100.00,Closing,3090.00\n"
    b"Date,Details,Amount\n"
    b"2026-03-20,SERVICE CHARGE,-10.00\n"
    b"2026-03-31,SALARY ACME,3000.00\n"
)
MARCH = "start=2026-03-01&end=2026-03-31"


def book(page, work, model) -> None:  # noqa: F811
    said = {"SALARY ACME": "SALARY", "SERVICE CHARGE": "FEES"}
    model.judges = lambda payers: [
        {"index": of["index"], "category": said[of["text"]], "why": "as printed"} for of in payers
    ]
    model.says("Everyday account of", LAYOUT | {"currency": "SGD"})
    work(**model.settings)
    sign_up(page)
    drop(page, {"everyday.csv": EVERYDAY})
    files = page.get_by_role("list", name="Files", exact=True)
    expect(files.get_by_text("In the books", exact=True)).to_have_count(1, timeout=120_000)


@pytest.mark.uc("UC-31")
def test_a_person_reads_one_side_or_one_category_of_the_income_statement(page, work, model):  # noqa: F811
    book(page, work, model)
    page.goto(f"/?report=income-statement&{MARCH}")
    earned = page.get_by_role("region", name="Income", exact=True)
    spent = page.get_by_role("region", name="Expenses", exact=True)
    expect(earned).to_contain_text("Salary")
    expect(spent).to_contain_text("Fees")

    page.get_by_label("Account type").select_option("expense")
    expect(earned).not_to_contain_text("Salary")
    expect(spent).to_contain_text("SGD 10.00")
    page.get_by_label("Account type").select_option("")
    chips = page.get_by_role("group", name="Categories")
    chips.get_by_role("button", name="Salary", exact=True).click()
    expect(spent).not_to_contain_text("Fees")
    expect(earned).to_contain_text("SGD 3,000.00")
    # The address keeps the choice, and the CSV is of what is shown.
    page.reload()
    expect(chips.get_by_role("button", name="Salary", exact=True)).to_have_attribute("aria-pressed", "true")
    expect(page.get_by_role("link", name="Download CSV")).to_have_attribute("href", re.compile("tags=SALARY"))
    chips.get_by_role("button", name="Clear all").click()
    expect(spent).to_contain_text("Fees")
    assert_no_sideways_scroll(page)


@pytest.mark.uc("UC-37")
def test_a_person_leaves_what_cannot_be_had_out_of_the_reports(page, work, model):  # noqa: F811
    book(page, work, model)
    page.get_by_role("navigation", name="Main").get_by_role("link", name="Values").click()
    type_value(page, "Restricted stock units (restricted)", "Pelican grant", "2026-01-15", "625")

    page.goto(f"/?report=balance-sheet&{MARCH}")
    assets = page.get_by_role("region", name="Assets", exact=True)
    switch = page.get_by_label("Include restricted holdings")
    expect(switch).to_be_checked()
    expect(total(page, "Total assets")).to_have_text("SGD 3,715.00")
    switch.click()
    expect(switch).not_to_be_checked()
    expect(total(page, "Total assets")).to_have_text("SGD 3,090.00")
    expect(assets).not_to_contain_text("Pelican grant")
    expect(page.get_by_text("Balanced")).to_be_visible()
    left = page.get_by_role("note", name="Left out")
    expect(left.get_by_role("listitem")).to_have_text(["Restricted compensation SGD 625.00"])
    href = re.compile("include_restricted=false")
    expect(page.get_by_role("link", name="Download CSV")).to_have_attribute("href", href)
    # The choice stays on the other report that it changes.
    page.get_by_role("navigation", name="Reports").get_by_role("link", name="Overview").click()
    expect(switch).not_to_be_checked()
    expect(left).to_contain_text("Restricted compensation SGD 625.00")
    sheet = page.get_by_role("article", name="Balance sheet")
    expect(sheet).to_contain_text("Liquid net worth")
    expect(sheet).not_to_contain_text("SGD 3,715.00")
    # And on the allocation of the portfolio, which has a switch of its own.
    page.get_by_role("navigation", name="Main").get_by_role("link", name="Portfolio").click()
    allocation = page.get_by_role("region", name="Allocation", exact=True)
    expect(allocation.get_by_role("note", name="Left out")).to_have_count(0)
    allocation.get_by_label("Include restricted and illiquid").click()
    expect(allocation.get_by_role("note", name="Left out")).to_contain_text("Restricted compensation SGD 625.00")
    assert_no_sideways_scroll(page)


def printed(page) -> str:  # noqa: F811
    """The words of the PDF that the browser makes of the page."""
    pdf = pypdfium2.PdfDocument(page.pdf(format="A4"))
    return " ".join(" ".join(sheet.get_textpage().get_text_range() for sheet in pdf).split())


@pytest.mark.uc("UC-46")
def test_a_person_prints_a_package_or_saves_it_as_pdf(page, work, model):  # noqa: F811
    book(page, work, model)
    page.goto(f"/?report=packages&{MARCH}")
    page.get_by_role("button", name="Freeze Mar 1, 2026").click()
    page.get_by_role("list", name="Packages", exact=True).get_by_role("link").click()
    package = page.get_by_role("article", name="Frozen package")
    expect(package).to_be_visible()
    page.evaluate("window.print = () => { window.asked = true }")
    package.get_by_role("button", name="Print / Save as PDF").click()
    assert page.evaluate("window.asked")

    words = printed(page)
    parts = ("Mar 1, 2026 to Mar 31, 2026", "Balance sheet", "Income statement", "SGD 3,000.00")
    for part in (*parts, "Investment performance", "Realized gain in the period"):
        assert part in words, part
    # The sources of a line, shut on the screen, are open on paper.
    appendix = package.get_by_role("region", name="Traceability appendix")
    sources = appendix.get_by_role("list", name="Sources of Expense - Fees")
    expect(sources.first).to_be_hidden()
    assert "everyday.csv" in words and "SERVICE CHARGE" in words
    appendix.get_by_role("button", name="Expense - Fees").first.click()
    expect(sources.first).to_contain_text("everyday.csv")
    expect(sources.first).to_contain_text("SERVICE CHARGE")
    # The paper holds the package alone: no menu, no choice of period, no button.
    for part in ("Sign out", "Custom", "Freeze Mar", "Download ZIP", "Print / Save as PDF", "owner@example.com"):
        assert part not in words, part
    # Dark letters on paper, whatever the theme of the screen.
    page.evaluate("document.documentElement.dataset.theme = 'dark'")
    page.emulate_media(media="print")
    assert page.evaluate("getComputedStyle(document.body).color") == "rgb(9, 9, 11)"


@pytest.mark.uc("UC-28")
def test_a_person_sees_the_money_that_is_on_its_way_at_the_end_of_a_month(page, work, model):  # noqa: F811
    a_model_of_the_transfer(model)
    work(**model.settings)
    sign_up(page)
    drop(page, TRANSFER)
    files = page.get_by_role("list", name="Files", exact=True)
    expect(files.get_by_text("In the books", exact=True)).to_have_count(2, timeout=120_000)

    page.goto("/?report=balance-sheet&end=2026-01-31")
    expect(total(page, "Money in transit")).to_have_text("SGD 500.00")
    expect(total(page, "Total assets")).to_have_text("SGD 1,200.00")
    page.goto("/?report=balance-sheet&end=2026-02-28")
    expect(total(page, "Total assets")).to_have_text("SGD 1,200.00")
    expect(page.get_by_text("Money in transit", exact=True)).to_have_count(0)
