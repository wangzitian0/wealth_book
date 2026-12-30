"""The reports in a browser with something left out. The export and every figure are invented."""

import re

import pytest
from playwright.sync_api import expect
from test_reports import LAYOUT
from test_screens import assert_no_sideways_scroll, drop, page, sign_up, total, web  # noqa: F401 (the journeys' fixtures)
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
    href = re.compile("include_restricted=false")
    expect(page.get_by_role("link", name="Download CSV")).to_have_attribute("href", href)
    # The choice stays on the other report that it changes.
    page.get_by_role("navigation", name="Reports").get_by_role("link", name="Overview").click()
    expect(switch).not_to_be_checked()
    sheet = page.get_by_role("article", name="Balance sheet")
    expect(sheet).to_contain_text("Liquid net worth")
    expect(sheet).not_to_contain_text("SGD 3,715.00")
    assert_no_sideways_scroll(page)
