"""The portfolio in a browser: a person reads what net worth is made of and what the holdings have gained, states a newer price, and types the tax
that was withheld from a dividend that a file lists."""

import pytest
from playwright.sync_api import expect
from test_dividends import EXPORT, a_model
from test_holdings import COLUMNS, PAID
from test_holdings import EXPORT as HOLDINGS
from test_screens import assert_no_sideways_scroll, drop, page, sign_up, web  # noqa: F401 (the journeys' fixtures)
from test_values_screen import type_value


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


@pytest.mark.uc("UC-38")
def test_a_person_reads_what_net_worth_is_made_of_with_and_without_the_restricted(page):  # noqa: F811
    sign_up(page)
    page.get_by_role("navigation", name="Main").get_by_role("link", name="Values").click()
    type_value(page, "Other asset", "Coin collection", "2026-02-01", "3000")
    type_value(page, "Restricted stock units (restricted)", "Orchard grant", "2026-02-01", "9000")

    page.get_by_role("navigation", name="Main").get_by_role("link", name="Portfolio").click()
    allocation = page.get_by_role("region", name="Allocation")
    grant = allocation.get_by_role("listitem").filter(has_text="Restricted compensation")
    expect(grant).to_contain_text("Orchard grant")
    expect(grant).to_contain_text("75.00%")
    expect(allocation).to_contain_text("SGD 12,000.00")
    assert_no_sideways_scroll(page)

    allocation.get_by_label("Include restricted and illiquid").uncheck()
    expect(grant).to_have_count(0)
    expect(allocation).to_contain_text("Liquid net worth")
    expect(allocation.get_by_role("listitem").filter(has_text="Coin collection")).to_contain_text("100.00%")


@pytest.mark.uc("UC-33")
def test_a_person_records_trades_and_reads_the_lots_and_what_a_sale_gained(page):  # noqa: F811
    sign_up(page)
    page.get_by_role("navigation", name="Main").get_by_role("link", name="Portfolio").click()
    trades = page.get_by_role("region", name="Trades")
    form = trades.get_by_role("form", name="Record a trade")
    typed = trades.get_by_role("list", name="Typed trades").get_by_role("listitem")
    for count, (side, day, price, method) in enumerate(
        [
            ("Buy", "2026-01-05", "100", "FIFO"),
            ("Buy", "2026-02-05", "130", "FIFO"),
            ("Sell", "2026-03-05", "150", "LIFO"),
        ],
        start=1,
    ):
        form.get_by_label("Side").select_option(label=side)
        form.get_by_label("Security").fill("qzx")
        form.get_by_label("Day").fill(day)
        form.get_by_label("Units").fill("10")
        form.get_by_label("Price of one").fill(price)
        form.get_by_label("Currency").fill("sgd")
        form.get_by_label("A sale takes").select_option(value=method)
        form.get_by_role("button", name="Save trade").click()
        expect(typed).to_have_count(count)

    expect(typed.filter(has_text="Sold 10 QZX")).to_contain_text("Cost SGD 1,300.00, gain +SGD 200.00")
    lots = trades.get_by_role("list", name="Open lots")
    expect(lots).to_contain_text("QZX · 10 units held since Jan 5, 2026")
    expect(lots).to_contain_text("Cost SGD 1,000.00")
    assert_no_sideways_scroll(page)

    trades.get_by_role("button", name="Delete the trade of QZX of Mar 5, 2026").click()
    expect(typed).to_have_count(2)
    expect(lots).to_contain_text("QZX · 20 units")
