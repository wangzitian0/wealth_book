"""The portfolio in a browser: a person reads what the holdings have gained, states a newer price, and types the tax
that was withheld from a dividend that a file lists."""

import pytest
from playwright.sync_api import expect
from test_dividends import EXPORT, a_model
from test_holdings import COLUMNS, PAID
from test_holdings import EXPORT as HOLDINGS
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


@pytest.mark.uc("UC-35")
def test_a_person_reads_the_unrealized_gain_and_states_a_newer_price(page, work, model, rates):  # noqa: F811
    model.says("Holdings of", HOLDINGS | {"holdings": COLUMNS | {"date_cell": [0, 3], "cost": 6}})
    rates.closes["USDSGD"] = "2"
    work(**model.settings, **rates.settings)
    sign_up(page)
    drop(page, {"paid.csv": PAID})
    listed = page.get_by_role("list", name="Files", exact=True)
    expect(listed.get_by_text("In the books", exact=True)).to_have_count(1, timeout=120_000)

    page.get_by_role("navigation", name="Main").get_by_role("link", name="Portfolio").click()
    gains = page.get_by_role("region", name="Unrealized gain")
    fund = gains.get_by_role("listitem").filter(has_text="QZX")
    expect(fund).to_contain_text("Cost SGD 4,000.00")
    expect(fund).to_contain_text("+SGD 1,000.00 (25.00%)")
    expect(gains).to_contain_text("+SGD 900.00 (16.36%)")

    form = gains.get_by_role("form", name="State a price")
    form.get_by_label("Price of").select_option("QZX")
    form.get_by_label("One unit").fill("600")
    expect(form.get_by_label("Currency")).to_have_value("SGD")
    form.get_by_role("button", name="Save price").click()
    expect(fund).to_contain_text("+SGD 2,000.00 (50.00%)")
    expect(gains).to_contain_text("+SGD 1,900.00 (34.55%)")
    assert_no_sideways_scroll(page)
