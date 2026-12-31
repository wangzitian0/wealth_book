"""The portfolio in a browser: a person reads what net worth is made of, what the holdings have gained and returned,
states a newer price, records trades, and types the tax that was withheld from a dividend that a file lists."""

from datetime import date, timedelta

import pytest
from playwright.sync_api import expect
from test_dividends import EXPORT, a_model
from test_holdings import CLASSIFIED, CLASSIFIED_LAYOUT, COLUMNS, PAID
from test_holdings import EXPORT as HOLDINGS
from test_reports import LAYOUT
from test_screens import (  # noqa: F401 (the journeys' fixtures)
    PHONE,
    assert_fields_stand_apart,
    assert_no_sideways_scroll,
    drop,
    page,
    sign_up,
    web,
)
from test_trades import JANUARY_BANK, TEN, meadow, of_account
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
    dividends.get_by_label("Tax withheld from DIVIDEND QZX FUND of Jan 20, 2026").fill("1,030")
    dividends.get_by_role("button", name="Save tax").click()
    expect(dividends.get_by_text("Gross USD 1,100.00, tax withheld USD 1,030.00")).to_be_visible()
    assert_no_sideways_scroll(page)

    # What was said of it is removed only when the person confirms it.
    remove = dividends.get_by_role("button", name="Remove what was said of DIVIDEND QZX FUND of Jan 20, 2026")
    asked: list[str] = []
    page.once("dialog", lambda dialog: (asked.append(dialog.message), dialog.dismiss()))
    remove.click()
    assert asked == [
        "Remove what you said of DIVIDEND QZX FUND of Jan 20, 2026? Your books and reports are worked out again without it."
    ]
    expect(remove).to_be_visible()
    page.once("dialog", lambda dialog: dialog.accept())
    remove.click()
    expect(remove).to_have_count(0)
    dividends.get_by_label("Tax withheld from DIVIDEND QZX FUND of Jan 20, 2026").fill("30")
    dividends.get_by_role("button", name="Save tax").click()
    expect(dividends.get_by_text("Gross USD 100.00, tax withheld USD 30.00")).to_be_visible()

    page.goto("/income-statement?start=2026-01-01&end=2026-01-31")
    expect(page.get_by_role("region", name="Total spending")).to_contain_text("Income taxSGD 60.00")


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
    form.get_by_label("Price of").select_option("QZX")  # the form is empty again
    form.get_by_label("One unit").fill("1,600")  # an amount may be grouped in threes
    form.get_by_label("Currency").fill("sgd")
    form.get_by_role("button", name="Save price").click()
    expect(fund).to_contain_text("+SGD 12,000.00 (300.00%)")
    assert_no_sideways_scroll(page)


@pytest.mark.uc("UC-38")
def test_a_person_reads_what_net_worth_is_made_of_with_and_without_the_restricted(page):  # noqa: F811
    sign_up(page)
    page.get_by_role("navigation", name="Main").get_by_role("link", name="Other assets").click()
    type_value(page, "Other asset", "Coin collection", "2026-02-01", "3000")
    type_value(page, "Restricted stock units (restricted)", "Orchard grant", "2026-02-01", "9000")

    page.get_by_role("navigation", name="Main").get_by_role("link", name="Portfolio").click()
    allocation = page.get_by_role("region", name="Allocation")
    grant = allocation.get_by_role("listitem").filter(has_text="Restricted compensation")
    expect(grant).to_contain_text("Orchard grant")
    expect(grant).to_contain_text("75.00%")
    expect(allocation).to_contain_text("SGD 12,000.00")
    assert_no_sideways_scroll(page)

    # What a row is made of opens on its entries.
    grant.get_by_role("button", name="What makes up Orchard grant (restricted stock units)").click()
    behind = page.get_by_role("dialog")
    expect(behind).to_contain_text("1 entry, adding up to")
    expect(behind.get_by_role("list", name="Entries behind the figure")).to_contain_text("Orchard grant, typed")
    expect(behind).to_contain_text("SGD 9,000.00")
    page.keyboard.press("Escape")
    expect(behind).to_have_count(0)

    allocation.get_by_label("Include restricted and illiquid").uncheck()
    # No row of it any more, and what is left out is named with its amount.
    expect(allocation.get_by_role("button", name="What makes up Orchard grant (restricted stock units)")).to_have_count(
        0
    )
    left = allocation.get_by_role("note", name="Left out").get_by_role("listitem")
    expect(left).to_have_text(["Restricted compensation SGD 9,000.00"])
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
        # The list is read again before the form is made anew: what is measured or typed next is of the new, empty form.
        expect(form.get_by_label("Units")).to_have_value("")

    expect(typed.filter(has_text="Sold 10 QZX")).to_contain_text("Cost SGD 1,300.00, gain +SGD 200.00")
    lots = trades.get_by_role("list", name="Open lots")
    expect(lots).to_contain_text("QZX · 10 units held since Jan 5, 2026")
    expect(lots).to_contain_text("Cost SGD 1,000.00")
    # The method of the holding can be changed afterwards: the gain of the sale and the lots that are left follow.
    method = trades.get_by_label("Cost basis of QZX")
    expect(method).to_have_value("LIFO")
    method.select_option(value="FIFO")
    expect(typed.filter(has_text="Sold 10 QZX")).to_contain_text("Cost SGD 1,000.00, gain +SGD 500.00")
    expect(lots).to_contain_text("QZX · 10 units held since Feb 5, 2026")
    expect(lots).to_contain_text("Cost SGD 1,300.00")
    expect(method).to_have_value("FIFO")
    assert_no_sideways_scroll(page)
    # The fields of the form of a trade stand apart, on a wide screen and on a phone, which does not scroll sideways.
    wide = page.viewport_size
    assert_fields_stand_apart(form)
    page.set_viewport_size(PHONE)
    assert_fields_stand_apart(form)
    assert_no_sideways_scroll(page)
    page.set_viewport_size(wide)

    # A trade is deleted only when the person confirms it.
    delete = trades.get_by_role("button", name="Delete the trade of QZX of Mar 5, 2026")
    asked: list[str] = []
    page.once("dialog", lambda dialog: (asked.append(dialog.message), dialog.dismiss()))
    delete.click()
    assert asked == ["Delete the trade of QZX of Mar 5, 2026? The lots and the gains are worked out again without it."]
    expect(typed).to_have_count(3)
    page.once("dialog", lambda dialog: dialog.accept())
    delete.click()
    expect(typed).to_have_count(2)
    expect(lots).to_contain_text("QZX · 20 units")

    # Units, a price and fees may be grouped in threes.
    form.get_by_label("Side").select_option(label="Buy")
    form.get_by_label("Security").fill("qzk")
    form.get_by_label("Day").fill("2026-04-05")
    form.get_by_label("Units").fill("1,000")
    form.get_by_label("Price of one").fill("1,250.5")
    form.get_by_label("Fees").fill("1,500")
    form.get_by_label("Currency").fill("sgd")
    form.get_by_role("button", name="Save trade").click()
    large = typed.filter(has_text="Bought 1000 QZK")
    expect(large).to_contain_text("at 1250.5 SGD · fees SGD 1,500.00")


@pytest.mark.uc("UC-33")
def test_a_trade_noted_by_hand_is_to_reconcile_and_net_worth_says_how_many_are(page):  # noqa: F811
    sign_up(page)
    page.get_by_role("navigation", name="Main").get_by_role("link", name="Portfolio").click()
    form = page.get_by_role("form", name="Record a trade")
    form.get_by_label("Security").fill("qzw")
    form.get_by_label("Day").fill(str(date.today()))
    form.get_by_label("Units").fill("4")
    form.get_by_label("Price of one").fill("50")
    form.get_by_label("Currency").fill("sgd")
    form.get_by_role("button", name="Save trade").click()

    typed = page.get_by_role("list", name="Typed trades")
    expect(typed.get_by_role("listitem")).to_contain_text("To reconcile")
    page.get_by_role("navigation", name="Main").get_by_role("link", name="Home").click()
    waiting = page.get_by_role("link", name="1 trade to reconcile")
    expect(waiting).to_be_visible()
    assert_no_sideways_scroll(page)
    waiting.click()
    expect(typed.get_by_role("listitem")).to_contain_text("Bought 4 QZW")


@pytest.mark.uc("UC-39")
def test_a_person_reads_how_the_investments_did(page, work, model):  # noqa: F811
    model.says("Holdings of", HOLDINGS)
    work(**model.settings)
    sign_up(page)
    now = date.today()
    listed_now = (
        f"Holdings of,555-000-4444,As of,{now}\n"
        "Symbol,Name,Units,Price,Market Value,Currency\n"
        "QZK,Quartz Kite Fund,10,110.00,1100.00,SGD\n"
    )
    drop(page, {"now.csv": listed_now.encode()})
    files = page.get_by_role("list", name="Files", exact=True)
    expect(files.get_by_text("In the books", exact=True)).to_have_count(1, timeout=120_000)

    page.get_by_role("navigation", name="Main").get_by_role("link", name="Portfolio").click()
    performance = page.get_by_role("region", name="Performance")
    expect(performance).to_contain_text("A return needs the trades that bought what is held.")

    form = page.get_by_role("form", name="Record a trade")
    form.get_by_label("Security").fill("qzk")
    form.get_by_label("Day").fill(str(now - timedelta(days=365)))
    form.get_by_label("Units").fill("10")
    form.get_by_label("Price of one").fill("100")
    form.get_by_label("Currency").fill("sgd")
    form.get_by_role("button", name="Save trade").click()

    # 1000 became 1100 in 365 days.
    expect(performance.get_by_text("10.00%", exact=True)).to_be_visible()
    assert_no_sideways_scroll(page)

    # The bank names no security for a dividend: a person says which one it is of, and it is in the yield.
    bank = (
        f"Everyday account of,555-000-111\nFrom,{now - timedelta(days=30)},To,{now},Opening,5000.00,Closing,5022.00\n"
        f"Date,Details,Amount\n{now - timedelta(days=10)},DIVIDEND PAYMENT 0001,22.00\n"
    )
    a_model(model)
    model.says("Everyday account of", LAYOUT | {"currency": "SGD"})
    page.get_by_role("navigation", name="Main").get_by_role("link", name="Files").click()
    drop(page, {"bank.csv": bank.encode()})
    expect(files.get_by_text("In the books", exact=True)).to_have_count(2, timeout=120_000)
    page.get_by_role("navigation", name="Main").get_by_role("link", name="Portfolio").click()
    dividends = page.get_by_role("region", name="Dividends")
    dividends.get_by_label("Security that paid DIVIDEND PAYMENT 0001").select_option("QZK")
    dividends.get_by_role("button", name="Save tax or security").click()
    expect(dividends.get_by_text("of QZK")).to_be_visible()
    expect(performance.get_by_text("2.00%", exact=True)).to_be_visible()
    assert_no_sideways_scroll(page)


@pytest.mark.uc("UC-38")
def test_a_person_reads_the_holdings_by_sector_and_by_country(page, work, model):  # noqa: F811
    model.says("Holdings of", CLASSIFIED_LAYOUT)
    work(**model.settings)
    sign_up(page)
    drop(page, {"classified.csv": CLASSIFIED})
    listed = page.get_by_role("list", name="Files", exact=True)
    expect(listed.get_by_text("In the books", exact=True)).to_have_count(1, timeout=120_000)

    page.get_by_role("navigation", name="Main").get_by_role("link", name="Portfolio").click()
    sectors = page.get_by_role("region", name="Holdings by sector")
    expect(sectors.get_by_role("listitem").filter(has_text="Technology")).to_contain_text("85.71%")
    expect(sectors.get_by_role("listitem").filter(has_text="Unclassified sector")).to_contain_text("SGD 1,000.00")
    countries = page.get_by_role("region", name="Holdings by geography")
    expect(countries.get_by_role("listitem").filter(has_text="United States")).to_contain_text("71.43%")
    assert_no_sideways_scroll(page)


@pytest.mark.uc("UC-33")
def test_a_person_says_which_account_sold_what_two_accounts_hold(page, work, model):  # noqa: F811
    model.says("Holdings of", HOLDINGS)
    work(**model.settings)
    sign_up(page)
    held = {
        f"{number}.csv": (
            f"Holdings of,555-000-{number},As of,2026-01-31\nSymbol,Name,Units,Price,Market Value,Currency\n"
            "QZM,Quartz Meadow Fund,10,100.00,1000.00,SGD\n"
        ).encode()
        for number in ("1111", "2222")
    }
    drop(page, held)
    files = page.get_by_role("list", name="Files", exact=True)
    expect(files.get_by_text("In the books", exact=True)).to_have_count(2, timeout=120_000)

    page.get_by_role("navigation", name="Main").get_by_role("link", name="Portfolio").click()
    form = page.get_by_role("form", name="Record a trade")
    form.get_by_label("Side").select_option("SELL")
    form.get_by_label("Security").fill("qzm")
    sold_from = form.get_by_label("Sold from")
    expect(sold_from).to_have_attribute("required", "")
    sold_from.select_option(index=1)
    form.get_by_label("Day").fill("2026-02-10")
    form.get_by_label("Units").fill("10")
    form.get_by_label("Price of one").fill("150")
    form.get_by_label("Currency").fill("sgd")
    form.get_by_role("button", name="Save trade").click()

    typed = page.get_by_role("list", name="Typed trades")
    expect(typed.get_by_role("listitem")).to_contain_text("1111")
    assert_no_sideways_scroll(page)


@pytest.mark.uc("UC-33")
def test_a_person_says_what_paid_a_purchase_and_sees_one_that_has_no_money(page, work, model):  # noqa: F811
    model.judges = lambda payers: [
        {"index": of["index"], "category": "INVESTMENT_TRADE", "why": "as printed"} for of in payers
    ]
    model.says("Everyday account of", LAYOUT | {"currency": "SGD"})
    model.says("Holdings of", HOLDINGS)
    work(**model.settings)
    sign_up(page)
    bank = b"Everyday account of,555-000-333\n" + JANUARY_BANK
    drop(page, {"bank.csv": bank, "list.csv": of_account("1111", "2026-01-31", TEN)})
    files = page.get_by_role("list", name="Files", exact=True)
    expect(files.get_by_text("In the books", exact=True)).to_have_count(2, timeout=120_000)

    page.get_by_role("navigation", name="Main").get_by_role("link", name="Portfolio").click()
    form = page.get_by_role("form", name="Record a trade")
    typed = page.get_by_role("list", name="Typed trades").get_by_role("listitem")

    def buy(day: str, paid_from: bool, count: int) -> None:
        form.get_by_label("Security").fill("qzm")
        form.get_by_label("Day").fill(day)
        form.get_by_label("Units").fill("10")
        form.get_by_label("Price of one").fill("160")
        form.get_by_label("Currency").fill("sgd")
        if paid_from:
            form.get_by_label("Money paid from").select_option(index=1)
        form.get_by_role("button", name="Save trade").click()
        expect(typed).to_have_count(count)
        # The list is read again before the form is made anew: what is measured or typed next is of the new, empty form.
        expect(form.get_by_label("Units")).to_have_value("")

    buy("2026-02-10", paid_from=False, count=1)
    expect(typed.first).to_contain_text("To reconcile")
    buy("2026-02-12", paid_from=True, count=2)
    expect(typed.filter(has_text="Feb 12, 2026")).to_contain_text("paid from")
    expect(typed.filter(has_text="Feb 12, 2026")).not_to_contain_text("To reconcile")
    assert_no_sideways_scroll(page)


@pytest.mark.uc("UC-33")
def test_a_person_reads_a_holdings_lots_as_of_a_day_and_what_is_disposed(page, work, model):  # noqa: F811
    model.says("Holdings of", HOLDINGS)
    work(**model.settings)
    sign_up(page)
    kite = "QZK,Quartz Kite Fund,3,10.00,30.00,SGD"
    held = {
        "jan.csv": meadow("2026-01-31", "QZM,Quartz Meadow Fund,10,150.00,1500.00,SGD", kite),
        "mar.csv": meadow("2026-03-31", kite),
    }
    drop(page, held)
    files = page.get_by_role("list", name="Files", exact=True)
    expect(files.get_by_text("In the books", exact=True)).to_have_count(2, timeout=120_000)

    page.get_by_role("navigation", name="Main").get_by_role("link", name="Portfolio").click()
    form = page.get_by_role("form", name="Record a trade")
    typed = page.get_by_role("list", name="Typed trades").get_by_role("listitem")
    for count, (side, day, price) in enumerate([("BUY", "2026-01-05", "100"), ("SELL", "2026-03-10", "150")], start=1):
        form.get_by_label("Side").select_option(side)
        form.get_by_label("Security").fill("qzm")
        form.get_by_label("Day").fill(day)
        form.get_by_label("Units").fill("10")
        form.get_by_label("Price of one").fill(price)
        form.get_by_label("Currency").fill("sgd")
        form.get_by_role("button", name="Save trade").click()
        expect(typed).to_have_count(count)

    gains = page.get_by_role("region", name="Unrealized gain")
    fund = gains.get_by_role("listitem").filter(has_text="QZM")
    as_of = page.get_by_label("As of")
    as_of.fill("2026-02-28")
    fund.get_by_text("Lots of QZM").click()
    open_lots = fund.get_by_role("list", name="Open lots of QZM")
    expect(open_lots).to_contain_text("Bought Jan 5, 2026 · 10 units")
    page.get_by_label("Show disposed").check()
    expect(gains).to_contain_text("Nothing is disposed of.")

    as_of.fill("2026-03-31")
    disposed = page.get_by_role("list", name="Disposed positions").get_by_role("listitem").filter(has_text="QZM")
    expect(disposed).to_contain_text("held from Jan 5, 2026 to Mar 10, 2026")
    disposed.get_by_text("Lots of QZM").click()
    expect(disposed.get_by_role("list", name="Disposed lots of QZM")).to_contain_text("gain +SGD 500.00")
    assert_no_sideways_scroll(page)


@pytest.mark.uc("UC-34")
def test_a_person_records_a_dividend_that_no_file_lists(page):  # noqa: F811
    sign_up(page)
    page.get_by_role("navigation", name="Main").get_by_role("link", name="Portfolio").click()
    form = page.get_by_role("form", name="Record a dividend")
    form.get_by_label("Security that paid").fill("qzx")
    form.get_by_label("Paid on").fill("2026-02-10")
    form.get_by_label("Currency of the dividend").fill("sgd")
    form.get_by_label("Gross amount").fill("100")
    form.get_by_label("Tax withheld").fill("30")
    form.get_by_role("button", name="Record dividend").click()

    dividends = page.get_by_role("region", name="Dividends")
    recorded = dividends.get_by_role("listitem").filter(has_text="Dividend QZX")
    expect(recorded).to_contain_text("SGD 70.00 arrived")
    expect(recorded).to_contain_text("Gross SGD 100.00, tax withheld SGD 30.00")
    assert_no_sideways_scroll(page)


@pytest.mark.uc("UC-39")
def test_a_person_reads_the_years_realized_gain_and_dividend_income(page):  # noqa: F811
    sign_up(page)
    page.get_by_role("navigation", name="Main").get_by_role("link", name="Portfolio").click()
    performance = page.get_by_role("region", name="Performance")
    expect(performance).to_contain_text(f"Realized gain in {date.today().year}")
    expect(performance).to_contain_text(f"Dividend income in {date.today().year}")
    assert_no_sideways_scroll(page)


@pytest.mark.uc("UC-39")
def test_a_person_reads_a_stale_price_and_what_the_figures_are_from(page, work, model):  # noqa: F811
    model.says("Holdings of", HOLDINGS)
    work(**model.settings)
    sign_up(page)
    drop(page, {"meadow.csv": meadow("2026-01-31", "QZM,Quartz Meadow Fund,10,150.00,1500.00,SGD")})
    files = page.get_by_role("list", name="Files", exact=True)
    expect(files.get_by_text("In the books", exact=True)).to_have_count(1, timeout=120_000)

    page.get_by_role("navigation", name="Main").get_by_role("link", name="Portfolio").click()
    fund = page.get_by_role("region", name="Unrealized gain").get_by_role("listitem").filter(has_text="QZM")
    expect(fund).to_contain_text("of Jan 31, 2026, from a list")
    expect(fund).to_contain_text("Stale price")

    performance = page.get_by_role("region", name="Performance")
    expect(performance).to_contain_text("Money-weighted return a year (XIRR)")
    performance.get_by_text("What the figures are from").click()
    held = performance.get_by_role("list", name="Sources: Held at the end")
    expect(held).to_contain_text("holdings listed on 2026-01-31")
    expect(held.get_by_role("link", name="meadow.csv")).to_be_visible()
    assert_no_sideways_scroll(page)
