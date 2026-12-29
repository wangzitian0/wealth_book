"""The portfolio in a browser: a person types the tax that was withheld from a dividend that a file lists."""

import pytest
from playwright.sync_api import expect
from test_dividends import EXPORT, a_model
from test_screens import assert_no_sideways_scroll, drop, page, sign_up, web  # noqa: F401 (the journeys' fixtures)


@pytest.mark.uc("UC-34")
def test_a_person_types_the_tax_withheld_from_a_dividend(page, work, model, rates):  # noqa: F811
    a_model(model)
    rates.closes["USDSGD"] = "2"
    work(**model.settings, **rates.settings)
    sign_up(page)
    drop(page, {"dollars.csv": EXPORT})
    listed = page.get_by_role("list", name="Files", exact=True)
    expect(listed.get_by_text("In the books", exact=True)).to_have_count(1, timeout=120_000)

    page.get_by_role("navigation", name="Main").get_by_role("link", name="Portfolio").click()
    dividends = page.get_by_role("region", name="Dividends")
    dividends.get_by_label("Tax withheld from DIVIDEND QZX FUND of Jan 20, 2026").fill("30")
    dividends.get_by_role("button", name="Save tax").click()
    expect(dividends.get_by_text("Gross USD 100.00, tax withheld USD 30.00")).to_be_visible()
    assert_no_sideways_scroll(page)

    page.goto("/?report=income-statement&start=2026-01-01&end=2026-01-31")
    expect(page.get_by_role("region", name="Expenses")).to_contain_text("Expense - Dividend Withholding Tax")
