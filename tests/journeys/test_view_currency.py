"""A report read in another currency than the books are kept in. The books are those of `test_reports`: every figure
is their arithmetic over the rates below."""

from decimal import Decimal

import pytest
from household_books import booked, report
from test_csv import upload
from test_journal import type_entry
from test_reports import (
    DOLLARS,
    DOLLARS_IN_FEBRUARY,
    HOME,
    HOME_IN_FEBRUARY,
    JANUARY,
    a_model_of_both_accounts,
    figures,
    lines_of,
    to_cash,
)

# A list of a broker that names no currency: it is in the one that the books are kept in.
HELD = b"Holdings of,555-000-9999,As of,2026-01-31\nSymbol,Units,Price,Market Value\nQZX,10,32.00,320.00\n"
EXPORT = {
    "header_line": 1,
    "account_cell": [0, 1],
    "holdings": {"symbol": 0, "units": 1, "price": 2, "value": 3, "date_cell": [0, 3]},
}
END = {"as_of_date": "2026-01-31"}
# The closes before the days of the movements and of the end of January.
RATES = {"2025-12-31": "1.3", "2026-01-09": "1.4", "2026-01-19": "1.5", "2026-01-29": "1.6"}


def near(found: str, expected: float) -> bool:
    return abs(Decimal(found) - Decimal(str(expected))) < Decimal("0.001")


@pytest.mark.uc("UC-42")
def test_a_report_is_read_in_a_currency_that_is_chosen_for_it(start, sign_in, work, model, read_files, rates):
    a_model_of_both_accounts(model)
    model.says("Holdings of", EXPORT)
    rates.closes["USDSGD"] = dict(RATES)
    app = sign_in(start(**rates.settings))
    work(**model.settings, **rates.settings)
    upload(app, "home.csv", HOME)
    upload(app, "dollars.csv", DOLLARS)
    read_files(app)
    booked(app)
    in_base = report(app, "balance-sheet", **END)
    assert (in_base["currency"], Decimal(in_base["total_assets"])) == ("SGD", 2068)  # 980 dollars at 1.6, and 500
    assert app.get("/reports/currencies").json() == {"items": ["SGD", "USD"]}

    # In dollars: what is held in dollars is exactly that, and the rest is at the rate of the day.
    sheet = report(app, "balance-sheet", currency="USD", **END)
    assert sheet["currency"] == "USD" and sheet["is_balanced"] and sheet["fx_warnings"] == []
    assert lines_of(sheet["assets"]) == [("2333", "USD", 980, 980), ("5666", "SGD", Decimal("312.5"), 500)]
    assert Decimal(sheet["total_assets"]) == Decimal("1292.5")
    # Equity at the rate of the day it was booked: 510 at 1.3, and the 1000 dollars.
    assert near(sheet["total_equity"], 1000 + 510 / 1.3)
    # The dollars seen in dollars gained nothing: what is unrealized is what the rate did to the money at home.
    assert near(sheet["unrealized_fx_gain_loss"], 312.5 - (510 / 1.3 - 10 / 1.5))

    # The 10 spent at home on Jan 20 is said at the close before that day.
    income = report(app, "income-statement", currency="usd", **JANUARY)
    assert income["currency"] == "USD" and figures(income, "total_income") == [10]
    assert near(income["total_expenses"], 30 + 10 / 1.5)
    assert near(sheet["net_income"], 10 - 30 - 10 / 1.5)

    flow = report(app, "cash-flow", currency="USD", **JANUARY)
    assert flow["currency"] == "USD" and flow["cash_bridge"]["reconciles"]
    assert near(flow["summary"]["beginning_cash"], 1000 + 510 / 1.3)
    assert Decimal(flow["summary"]["ending_cash"]) == Decimal("1292.5")
    assert near(flow["cash_bridge"]["classified_activity"], 10 - 30 - 10 / 1.5)

    overview = report(app, "overview", currency="USD", **JANUARY)
    assert overview["balance_sheet"]["total_assets"] == sheet["total_assets"]
    assert overview["income_statement"]["total_expenses"] == income["total_expenses"]
    # What was held over the period is in the currency of the view too.
    worth = report(app, "net-worth", currency="USD", **JANUARY)
    assert worth["currency"] == "USD" and worth["points"][-1]["net_assets"] == sheet["net_assets"]
    # A line leads to the same entries, in its own currency.
    line = next(of for of in sheet["assets"] if of["source_currency"] == "SGD")
    behind = report(app, "balance-sheet/entries", account_id=line["account_id"], currency="SGD", **END)
    assert Decimal(behind["total"]) == 500

    # Holdings, also of a list that names no currency, and a package that is frozen in dollars.
    upload(app, "broker.csv", HELD)
    read_files(app)
    booked(app)
    held = report(app, "holdings", currency="USD", **END)
    assert [(of["currency"], Decimal(of["value"]), Decimal(of["amount"])) for of in held["holdings"]] == [
        ("SGD", 320, 200)
    ]
    # Its shares by sector and by country are in the currency of the view too; this list says neither.
    for shares in (held["by_sector"], held["by_geography"]):
        assert [(of["name"], Decimal(of["amount"]), of["count"]) for of in shares] == [(None, 200, 1)]
    package = app.post("/reports/packages", json=JANUARY | {"currency": "USD"}).json()
    assert package["currency"] == "USD"
    assert Decimal(package["document"]["balance_sheet"]["total_assets"]) == Decimal("1492.5")
    exported = app.get(f"/reports/packages/{package['id']}/export", params={"format": "csv"}).text
    assert "Total assets,1492.5" in exported and ",SGD," in exported

    # The view changes no book, and a currency that there is no rate for is in no total.
    assert Decimal(report(app, "balance-sheet", **END)["total_assets"]) == 2388
    none = report(app, "balance-sheet", currency="JPY", **END)
    assert Decimal(none["total_assets"]) == 0
    assert sorted(of["base_currency"] for of in none["fx_warnings"]) == ["SGD", "USD"]
    refused = app.get("/reports/balance-sheet", params={"currency": "XXQ", **END})
    assert (refused.status_code, refused.json()["error_id"]) == (422, "unprocessable_entity")

    # An exchange has three lines. At 7 to one, each rounded by itself would leave the sheet a ten-thousandth off.
    rates.closes["USDSGD"]["2026-02-09"] = "1.5"
    rates.closes["CHFSGD"] = "7"
    upload(app, "dollars-february.csv", DOLLARS_IN_FEBRUARY)
    upload(app, "home-february.csv", HOME_IN_FEBRUARY)
    read_files(app)
    booked(app)
    sheet = report(app, "balance-sheet", currency="CHF", as_of_date="2026-02-28")
    assert sheet["is_balanced"] and Decimal(sheet["equation_delta"]) == 0, sheet["equation_delta"]
    flow = report(app, "cash-flow", currency="CHF", start_date="2026-02-01", end_date="2026-02-28")
    assert flow["cash_bridge"]["reconciles"], flow["cash_bridge"]


def booked_by_hand(app, day: str, memo: str, debit: str, credit: str, amount: str) -> None:
    sent = type_entry(app, day, memo, (debit, "debit", amount), (credit, "credit", amount))
    assert sent.status_code == 201, sent.text


def account_of(app, name: str, type_: str, kind: str | None = None) -> str:
    body = {"name": name, "type": type_, "currency": "SGD"} | ({"kind": kind} if kind else {})
    made = app.post("/accounts", json=body)
    assert made.status_code == 201, made.text
    return made.json()["id"]


@pytest.mark.uc("UC-30", "UC-42")
def test_profit_comes_to_cash_to_the_last_digit_in_another_currency(start, sign_in):
    app = sign_in(start())
    for day, rate in (("2025-12-30", "1.31"), ("2026-01-31", "1.37"), ("2026-02-28", "1.29")):
        body = {"currency": "USD", "day": day, "rate": rate}
        assert app.put("/exchange-rates", json=body).status_code == 204
    bank = account_of(app, "Everyday", "asset", "bank")
    meals, fee = account_of(app, "Meals out", "expense"), account_of(app, "Card fee", "expense")
    opened = app.put("/accounts/opening-balances", json={"day": "2025-12-31", "balances": {bank: "90000"}})
    assert opened.status_code == 204, opened.text
    # Many lines, each rounded by itself into dollars.
    for number in range(150):
        day = f"2026-{1 + number % 3:02}-{1 + number % 27:02}"
        booked_by_hand(app, day, f"Meal {number}", meals, bank, f"{7 + number}.{number % 97:02}")
    # A fee that is charged and given back at another rate: nothing in its own currency, and something in dollars.
    booked_by_hand(app, "2026-01-05", "Annual fee", fee, bank, "18.00")
    booked_by_hand(app, "2026-02-05", "Annual fee given back", bank, fee, "18.00")
    days = {"start_date": "2026-01-01", "end_date": "2026-03-31", "currency": "USD"}

    to_cash(app, **days)
    income = report(app, "income-statement", **days)
    (given_back,) = [of for of in income["expenses"] if of["name"] == "Card fee"]
    assert Decimal(given_back["native_amount"]) == 0 and Decimal(given_back["amount"]) > 0
    # The lines add up to the total, the months to the lines, and the sheet has the same profit.
    assert sum(Decimal(of["amount"]) for of in income["expenses"]) == Decimal(income["total_expenses"])
    assert sum(Decimal(of["total_expenses"]) for of in income["trends"]) == Decimal(income["total_expenses"])
    sheet = report(app, "balance-sheet", as_of_date="2026-03-31", currency="USD")
    assert sheet["is_balanced"] and Decimal(sheet["net_income"]) == Decimal(income["net_income"]), sheet
    flow = report(app, "cash-flow", **days)
    assert flow["cash_bridge"]["reconciles"]
