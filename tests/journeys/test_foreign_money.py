"""Money in another currency: the close that prices a day, where what the rate did stands, and what was paid for a card
in another currency. The statements and the closes are invented; every figure is their arithmetic."""

from decimal import Decimal

import pytest
from household_books import MERIDIAN_LAYOUT, report
from test_file_page import judged_as
from test_holdings import EXPORT as HOLDINGS
from test_to_confirm import LAYOUT, export, upload_all

JANUARY = {"start_date": "2026-01-01", "end_date": "2026-01-31"}
FEBRUARY = {"start_date": "2026-02-01", "end_date": "2026-02-28"}
DOLLARS = LAYOUT | {"currency": "USD"}
# Nothing moves in February.
INTEREST = export(
    "Dollar account of", "777-888-999", "2026-01-01", "2026-02-28", "1000.00", "1010.00",
    "2026-01-05,INTEREST,10.00",
)  # fmt: skip
CLOSES = {"2025-12-31": "1.3", "2026-01-30": "1.4", "2026-02-27": "1.5"}


def figures(found: dict, *names: str) -> list[Decimal]:
    return [Decimal(found[name]) for name in names]


def sheet_of(app, day: str) -> dict:
    sheet = report(app, "balance-sheet", as_of_date=day)
    assert sheet["is_balanced"], sheet
    return sheet


def held(app, day: str) -> dict[str, tuple]:
    """Each line of the assets: its amount, its currency, and the close and its day that price it."""
    return {
        of["name"]: (Decimal(of["amount"]), of["source_currency"], of["rate"] and Decimal(of["rate"]), of["rate_day"])
        for of in sheet_of(app, day)["assets"]
    }


def close(app, currency: str, day: str, rate: str) -> None:
    assert app.put("/exchange-rates", json={"currency": currency, "day": day, "rate": rate}).status_code == 204


@pytest.mark.uc("UC-30", "UC-45")
def test_a_day_is_priced_by_the_close_before_it_and_a_month_of_rate_moves_alone_is_exchange_gain(
    start, sign_in, work, model, read_files, rates
):
    model.says("Dollar account of", DOLLARS)
    model.judges = judged_as({"INTEREST": "INTEREST_INCOME"})
    rates.closes["USDSGD"] = CLOSES
    app = sign_in(start(**rates.settings))
    work(**model.settings, **rates.settings)
    upload_all(app, read_files, {"dollars.csv": INTEREST})

    # The interest of Jan 5 is priced by the close of Dec 31, the sheet of Jan 31 by that of Jan 30.
    income = report(app, "income-statement", **JANUARY)
    assert figures(income, "total_income", "exchange_gain") == [13, 101]
    assert held(app, "2026-01-31") == {"8999": (1414, "USD", Decimal("1.4"), "2026-01-30")}

    # February: the rate alone moved. The same amount is the exchange gain and the line of the rates in the cash flow.
    income = report(app, "income-statement", **FEBRUARY)
    assert figures(income, "total_income", "total_expenses", "exchange_gain", "net_profit") == [0, 0, 101, 101]
    flow = report(app, "cash-flow", **FEBRUARY)
    assert flow["lines"] == []
    assert figures(flow["summary"], "beginning_cash", "ending_cash") == [1414, 1515]
    assert figures(flow["cash_bridge"], "fx_effect", "discrepancy") == [101, 0]

    # A close of the day of a movement is of a later moment than the movement: it is never used for it.
    close(app, "USD", "2026-01-05", "9")
    assert figures(report(app, "income-statement", **JANUARY), "total_income") == [13]
    # A close that a person sets takes the place of the fetched one of its day, and of that day alone.
    close(app, "USD", "2026-02-27", "1.6")
    assert held(app, "2026-02-28")["8999"] == (1616, "USD", Decimal("1.6"), "2026-02-27")
    assert held(app, "2026-01-31")["8999"] == (1414, "USD", Decimal("1.4"), "2026-01-30")

    found = app.get("/exchange-rates")
    assert found.status_code == 200, found.text
    [dollar] = found.json()["items"]
    assert (found.json()["currency"], dollar["currency"], dollar["used_by"]) == ("SGD", "USD", ["8999"])
    assert (dollar["current"]["day"], Decimal(dollar["current"]["rate"]), dollar["current"]["stated"]) == (
        "2026-02-27",
        Decimal("1.6"),
        True,
    )
    listed = [(of["day"], Decimal(of["rate"]), of["stated"]) for of in dollar["closes"]]
    assert ("2026-01-05", 9, True) in listed and ("2026-01-30", Decimal("1.4"), False) in listed
    other = sign_in(start(REGISTRATION_OPEN="true", **rates.settings), "other@example.com")
    assert other.get("/exchange-rates").json()["items"] == []


@pytest.mark.uc("UC-30")
def test_a_past_quarter_does_not_move_when_a_day_with_another_rate_is_looked_at(
    start, sign_in, work, model, read_files, rates
):
    model.says("Dollar account of", DOLLARS)
    model.judges = judged_as({"INTEREST": "INTEREST_INCOME"})
    # A dollar closes at 7, and at 8 in February.
    rates.closes["USDSGD"] = {"2025-12-31": "7", "2026-01-15": "7", "2026-01-30": "7", "2026-02-19": "8"}
    app = sign_in(start(**rates.settings))
    work(**model.settings, **rates.settings)
    january = export(
        "Dollar account of", "777-888-999", "2026-01-01", "2026-01-31", "1000.00", "1100.00",
        "2026-01-16,INTEREST,100.00",
    )  # fmt: skip
    upload_all(app, read_files, {"january.csv": january})

    def quarter() -> tuple:
        income = report(app, "income-statement", start_date="2026-01-01", end_date="2026-03-31")
        return figures(income, "total_income"), [Decimal(of["total_income"]) for of in income["trends"]]

    assert quarter() == ([700], [700])
    assert held(app, "2026-02-20")["8999"] == (8800, "USD", 8, "2026-02-19")
    assert quarter() == ([700], [700])


@pytest.mark.uc("UC-30")
def test_an_exchange_is_one_transaction_and_on_its_way_it_is_in_the_currency_that_it_left_in(
    start, sign_in, work, model, read_files
):
    model.says("Dollar account of", DOLLARS)
    model.says("Home account of", LAYOUT)
    model.judges = judged_as({"TRANSFER TO HOME": "TRANSFER", "TRANSFER FROM DOLLARS": "TRANSFER"})
    app = sign_in(start())
    work(**model.settings)
    for day, rate in (("2025-12-31", "1.3"), ("2026-01-29", "1.35"), ("2026-01-30", "1.4"), ("2026-02-27", "1.5")):
        close(app, "USD", day, rate)
    days = ("2026-01-01", "2026-02-28")
    sent = export("Dollar account of", "777-888-999", *days, "500.00", "400.00", "2026-01-30,TRANSFER TO HOME,-100.00")
    got = export("Home account of", "444-555-666", *days, "200.00", "336.00", "2026-02-02,TRANSFER FROM DOLLARS,136.00")
    upload_all(app, read_files, {"dollars.csv": sent, "home.csv": got})

    listed = app.get("/transactions", params={"start": "2026-01-01", "end": "2026-02-28"}).json()["items"]
    assert [of["transfer"] for of in listed] == [True]
    # At the end of January the money is on its way, still in dollars, and worth what dollars are then.
    assert held(app, "2026-01-31")["Money in transit"] == (140, "USD", Decimal("1.4"), "2026-01-30")
    for span in (JANUARY, FEBRUARY):
        income = report(app, "income-statement", **span)
        assert (income["income"], income["expenses"]) == ([], [])
        flow = report(app, "cash-flow", **span)
        assert flow["lines"] == [] and flow["cash_bridge"]["reconciles"]
        assert Decimal(flow["cash_bridge"]["fx_effect"]) == Decimal(income["exchange_gain"])


SHOPS = {
    "BOOKSHOP HARBOUR": "EDUCATION",
    "GREENLEAF GROCER": "SHOPPING",
    "PAYMENT RECEIVED - THANK YOU": "CARD_REPAYMENT",
    "PAYMENT TO DOLLAR CARD": "CARD_REPAYMENT",
}
DOLLAR_CARD = (
    b"Dollar Card export,Opening,0.00,Closing,0.00\n"
    b"From,2026-01-01,To,2026-01-31\n"
    b"Date,Details,Amount\n"
    b"2026-01-05,BOOKSHOP HARBOUR,-60.00\n"
    b"2026-01-09,GREENLEAF GROCER,-40.00\n"
    b"2026-01-25,PAYMENT RECEIVED - THANK YOU,100.00\n"
)
PAID_AT_HOME = export(
    "Home account of", "444-555-666", "2026-01-01", "2026-01-31", "500.00", "367.00",
    "2026-01-25,PAYMENT TO DOLLAR CARD,-133.00",
)  # fmt: skip


@pytest.mark.uc("UC-45")
def test_a_card_paid_in_the_base_currency_has_what_was_paid_in_the_cash_flow(start, sign_in, work, model, read_files):
    model.says("Dollar Card export", MERIDIAN_LAYOUT | {"currency": "USD", "institution": "Quartz"})
    model.says("Home account of", LAYOUT)
    model.judges = judged_as(SHOPS)
    app = sign_in(start())
    work(**model.settings)
    close(app, "USD", "2025-12-31", "1.3")
    upload_all(app, read_files, {"card.csv": DOLLAR_CARD, "home.csv": PAID_AT_HOME})

    flow = report(app, "cash-flow", **JANUARY)
    # 133 paid for 100 dollars of purchases, 60 and 40 of them: no rate of the books is in what was paid.
    lines = sorted((Decimal(of["amount"]), of["source_currency"], Decimal(of["native_amount"])) for of in flow["lines"])
    assert lines == [(Decimal("-79.8"), "SGD", Decimal("-79.8")), (Decimal("-53.2"), "SGD", Decimal("-53.2"))]
    assert figures(flow["cash_bridge"], "classified_activity", "fx_effect", "discrepancy") == [-133, 0, 0]
    # The purchases are spending at their rates, and the 3 that the bank took beyond the rate of the day is exchange.
    income = report(app, "income-statement", **JANUARY)
    assert figures(income, "total_expenses", "exchange_gain") == [130, -3]
    sheet_of(app, "2026-01-31")


# A payment of before the first close of Hong Kong dollars, and then 780 of them for the 100 dollars of the card.
PAID_IN_HONG_KONG_DOLLARS = export(
    "Harbour account of", "888-777-666", "2025-12-01", "2026-01-31", "1000.00", "210.00",
    "2025-12-15,STATIONER,-10.00",
    "2026-01-25,PAYMENT TO DOLLAR CARD,-780.00",
)  # fmt: skip


@pytest.mark.uc("UC-45")
def test_a_card_paid_in_a_currency_that_lacks_a_close_is_listed_and_in_no_total(
    start, sign_in, work, model, read_files
):
    model.says("Dollar Card export", MERIDIAN_LAYOUT | {"currency": "USD", "institution": "Quartz"})
    model.says("Harbour account of", LAYOUT | {"currency": "HKD"})
    model.judges = judged_as(SHOPS | {"STATIONER": "SHOPPING"})
    app = sign_in(start())
    work(**model.settings)
    close(app, "USD", "2025-12-31", "1.3")
    close(app, "HKD", "2025-12-31", "0.17")  # nothing prices Dec 1 and Dec 15
    upload_all(app, read_files, {"card.csv": DOLLAR_CARD, "harbour.csv": PAID_IN_HONG_KONG_DOLLARS})

    flow = report(app, "cash-flow", **JANUARY)
    lines = sorted((Decimal(of["amount"]), of["source_currency"], Decimal(of["native_amount"])) for of in flow["lines"])
    assert lines == [(0, "HKD", -468), (0, "HKD", -312)]
    assert [of["base_currency"] for of in flow["fx_warnings"]] == ["HKD"]
    assert flow["cash_bridge"]["reconciles"]


@pytest.mark.uc("UC-42", "UC-45")
def test_what_no_statement_says_of_dollars_is_in_dollars_and_said_at_the_rate_of_the_last_day(
    start, sign_in, work, model, read_files
):
    model.says("Dollar account of", DOLLARS)
    model.judges = judged_as({"INTEREST": "INTEREST_INCOME"})
    app = sign_in(start())
    work(**model.settings)
    for day, rate in (("2025-12-31", "1.3"), ("2026-02-27", "1.5"), ("2026-03-30", "1.6")):
        close(app, "USD", day, rate)
    # February is in no file: 1010 became 900.
    march = export(
        "Dollar account of", "777-888-999", "2026-03-01", "2026-03-31", "900.00", "905.00",
        "2026-03-05,INTEREST,5.00",
    )  # fmt: skip
    january = export(
        "Dollar account of", "777-888-999", "2026-01-01", "2026-01-31", "1000.00", "1010.00",
        "2026-01-05,INTEREST,10.00",
    )  # fmt: skip
    upload_all(app, read_files, {"january.csv": january, "march.csv": march})

    quarter = {"start_date": "2026-01-01", "end_date": "2026-03-31"}
    income = report(app, "income-statement", **quarter)
    assert figures(income, "unexplained") == [-176]  # 110 dollars at 1.6
    flow = report(app, "cash-flow", **quarter)
    assert figures(flow["cash_bridge"], "unexplained", "discrepancy") == [-176, 0]
    assert Decimal(flow["cash_bridge"]["fx_effect"]) == Decimal(income["exchange_gain"])
    [line] = sheet_of(app, "2026-03-31")["assets"]
    assert Decimal(line["unexplained"]) == -176


SECURITIES = (
    b"Holdings of,555-000-8888,As of,2026-01-31\n"
    b"Symbol,Name,Units,Price,Market Value,Currency\n"
    b"QZN,Quartz Ridge Fund,20,30.00,600.00,USD\n"
)


@pytest.mark.uc("UC-35")
def test_a_security_of_one_price_and_another_rate_changed_in_value_and_made_no_exchange_gain(
    start, sign_in, work, model, read_files
):
    model.says("Holdings of", HOLDINGS)
    app = sign_in(start())
    work(**model.settings)
    close(app, "USD", "2026-01-30", "2")
    close(app, "USD", "2026-02-27", "3")
    upload_all(app, read_files, {"dollars.csv": SECURITIES})

    income = report(app, "income-statement", **FEBRUARY)
    assert figures(income, "fair_value_change", "exchange_gain", "net_income", "net_profit") == [600, 0, 0, 600]
    [line] = [of for of in sheet_of(app, "2026-02-28")["assets"] if of["holdings"]]
    assert (Decimal(line["amount"]), Decimal(line["rate"]), line["rate_day"]) == (1800, 3, "2026-02-27")
