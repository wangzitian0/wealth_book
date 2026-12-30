"""The reports in a browser with something left out. The export and every figure are invented."""

import re

import pytest
from playwright.sync_api import expect
from test_reports import LAYOUT
from test_screens import assert_no_sideways_scroll, drop, page, sign_up, web  # noqa: F401 (the journeys' fixtures)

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
