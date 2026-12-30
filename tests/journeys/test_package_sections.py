"""What a package holds beside the statements: how the investments did. Every name, symbol and number is invented; the
figures are the arithmetic of what follows:

- 10 units of QZK bought for 1000 and 10 more for 1100; 5 of the first sold for 650, so 150 gained on them.
- 15 units listed at 1800 on 2026-01-01: they cost 500 and 1100, so 200 more is gained and not yet realized.
- A dividend of 30 in between.
"""

from decimal import Decimal

import pytest
from household_books import booked, report
from test_csv import upload
from test_holdings import EXPORT as HOLDINGS
from test_packages import amounts, export, freeze, table
from test_performance import BANK, held
from test_reports import LAYOUT
from test_trades import trade

PERIOD = {"start_date": "2025-04-01", "end_date": "2026-01-01"}


def figures(found: dict, *names: str) -> list:
    return [None if found[name] is None else Decimal(found[name]) for name in names]


def a_year_of_one_fund(start, sign_in, work, model, read_files):
    model.judges = lambda payers: [{"index": of["index"], "category": "INVESTMENT_INCOME", "why": "x"} for of in payers]
    model.says("Holdings of", HOLDINGS)
    model.says("Everyday account of", LAYOUT | {"currency": "SGD"})
    app = sign_in(start())
    work(**model.settings)
    for name, content in (
        ("april.csv", held("2025-04-01", 10, "105.00", "1050.00")),
        ("january.csv", held("2026-01-01", 15, "120.00", "1800.00")),
        ("bank.csv", BANK),
    ):
        upload(app, name, content)
        read_files(app)
    booked(app)
    trade(app, "QZK", "BUY", "2025-01-01", "10", "100")
    trade(app, "QZK", "BUY", "2025-10-01", "10", "110")
    trade(app, "QZK", "SELL", "2025-12-01", "5", "130")
    return app


@pytest.mark.uc("UC-39", "UC-46")
def test_a_package_says_how_the_investments_did(start, sign_in, work, model, read_files):
    app = a_year_of_one_fund(start, sign_in, work, model, read_files)

    package = freeze(app, PERIOD)
    found = package["document"]["investment_performance"]
    assert figures(found, "value", "realized_gain", "unrealized_gain", "dividends") == [1800, 150, 200, 30]
    # The returns are those of the report of the same days.
    live = report(app, "performance", **PERIOD)
    names = ("xirr", "time_weighted_return", "dividend_yield", "value_at_start", "bought", "sold")
    assert [found[name] for name in names] == [live[name] for name in names] and found["xirr"] is not None
    (fund,) = found["securities"]
    assert fund["security"] == "QZK"
    assert figures(fund, "units", "value", "cost", "unrealized_gain", "realized_gain", "dividends") == [
        15,
        1800,
        1600,
        200,
        150,
        30,
    ]
    assert [Decimal(of["amount"]) for of in found["by_sector"]] == [1800]

    rows = table(export(app, package["id"], "csv", PERIOD["end_date"]).text)
    of_it = {(row["section"], row["line"]): row["amount"] for row in rows if row["statement"] == "investment_performance"}
    assert Decimal(of_it["Returns", "Money-weighted return a year (XIRR), %"]) == Decimal(found["xirr"])
    assert [Decimal(of_it["Gains and income", line]) for line in ("Realized gain", "Unrealized gain", "Dividends")] == [
        150,
        200,
        30,
    ]
    assert [Decimal(of_it["QZK", line]) for line in ("Market value", "Cost", "Realized gain")] == [1800, 1600, 150]
    assert amounts(rows, "investment_performance")

    # What was sold without a purchase on record has no known gain: the package says so and gives no total.
    trade(app, "QZM", "SELL", "2025-11-01", "1", "50")
    again = freeze(app, PERIOD)["document"]["investment_performance"]
    assert again["realized_gain"] is None
    assert "No purchase is recorded for what was sold of QZM: its gain is not known." in again["notes"]
