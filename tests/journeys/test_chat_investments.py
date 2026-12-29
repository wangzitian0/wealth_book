"""The chat counts a sale, a dividend and a typed value as the reports do: what is asserted is what the app gave the
stand-in model, beside what the reports say. Every name, symbol and number is invented."""

from decimal import Decimal

import pytest
from chat_client import answered, ask, tool_results
from household_books import booked, report
from test_csv import upload
from test_reports import LAYOUT
from test_trades import trade

# 1000 buys units, two sales bring 600 and 480, and 70 of a dividend arrives.
BANK = (
    b"Everyday account of,555-000-777\n"
    b"From,2026-01-01,To,2026-03-31,Opening,5000.00,Closing,5150.00\n"
    b"Date,Details,Amount\n"
    b"2026-01-05,HARBOUR BROKERS BUY QZM,-1000.00\n"
    b"2026-02-10,HARBOUR BROKERS SELL QZM,600.00\n"
    b"2026-03-10,HARBOUR BROKERS SELL QZM,480.00\n"
    b"2026-03-20,DIVIDEND QZM,70.00\n"
)
PERIOD = {"start_date": "2026-01-01", "end_date": "2026-03-31"}


@pytest.mark.uc("UC-50")
def test_the_chat_counts_a_sale_a_dividend_and_a_typed_value_as_the_reports_do(start, sign_in, work, model, read_files):
    model.judges = lambda payers: [
        {
            "index": of["index"],
            "category": "INVESTMENT_INCOME" if "DIVIDEND" in of["text"] else "INVESTMENT_TRADE",
            "why": "as printed",
        }
        for of in payers
    ]
    model.says("Everyday account of", LAYOUT | {"currency": "SGD"})
    app = sign_in(start(**model.settings))
    work(**model.settings)
    upload(app, "bank.csv", BANK)
    read_files(app)
    booked(app)
    trade(app, "QZM", "BUY", "2026-01-05", "10", "100")
    trade(app, "QZM", "SELL", "2026-02-10", "4", "150")  # a gain of 200
    trade(app, "QZM", "SELL", "2026-03-10", "6", "80")  # a loss of 120
    withheld = {"day": "2026-03-20", "currency": "SGD", "net": "70", "tax": "30", "security": "QZM"}
    assert app.put("/dividends", json=withheld).status_code == 204
    flat = {"kind": "property_value", "name": "Harbour flat", "day": "2026-01-15", "currency": "SGD", "value": "900"}
    assert app.put("/valuations", json=flat).status_code == 204

    model.turns = [
        [
            ("search_transactions", {}),
            ("get_payer_history", {}),
            ("get_accounts", {"as_of_date": "2026-03-31"}),
            ("get_income_statement", PERIOD),
            ("get_balance_sheet", {"as_of_date": "2026-03-31"}),
        ],
        "You gained 80.",
    ]
    answered(ask(app, "What did my investments bring?"))
    got = tool_results(model.chats[-1])

    income = report(app, "income-statement", **PERIOD)
    totals = {
        of["direction"]: Decimal(of["total"])
        for of in got["search_transactions"]["totals"]
        if not of["between_own_accounts"]
    }
    # 70 and the 30 withheld of the dividend, and the 80 that the sales gained together; the tax of 30 is spent. The
    # loss of 120 is less income, as the report has it, and no spending.
    assert totals == {"in": 180, "out": 30}
    assert totals == {"in": Decimal(income["total_income"]), "out": Decimal(income["total_expenses"])}
    assert Decimal(got["get_income_statement"]["net_income"]) == 150
    worked_out = [of for of in got["search_transactions"]["rows"] if of.get("worked_out_by_the_app")]
    assert sorted((of["date"], of["direction"], Decimal(of["amount"]), of["category"]) for of in worked_out) == [
        ("2026-02-10", "in", 200, "INVESTMENT_INCOME"),
        ("2026-03-10", "in", -120, "INVESTMENT_INCOME"),
        ("2026-03-20", "in", 30, "INVESTMENT_INCOME"),
        ("2026-03-20", "out", 30, "INCOME_TAX"),
    ]

    # To the history of payers these are no payments: each is marked, and the totals by side are the same.
    payers = [of for of in got["get_payer_history"]["items"] if not of["between_own_accounts"]]
    marked = sorted((of["direction"], Decimal(of["total"])) for of in payers if of["worked_out_by_the_app"])
    assert marked == [("in", 30), ("in", 80), ("out", 30)]  # the two sales are of one payer: 200 less 120
    assert {way: sum(Decimal(of["total"]) for of in payers if of["direction"] == way) for way in totals} == totals

    # An account holds what the report says it holds: all the units are sold, so no cost is left in the investments.
    balances = {of["name"]: [Decimal(each["amount"]) for each in of["balances"]] for of in got["get_accounts"]["items"]}
    assert balances["Investments"] == [0]
    assert balances["Income - Investment"] == [100]
    assert balances["Income - Realized Capital Gains"] == [80]
    assert balances["Expense - Dividend Withholding Tax"] == [30]
    sheet = report(app, "balance-sheet", as_of_date="2026-03-31")
    assert Decimal(got["get_balance_sheet"]["net_assets"]) == Decimal(sheet["net_assets"]) == 6050
    typed = [of for of in got["get_balance_sheet"]["assets"] if of["name"].startswith("Harbour flat")]
    assert [(Decimal(of["amount"]), of["liquidity"]) for of in typed] == [(900, "illiquid")]
