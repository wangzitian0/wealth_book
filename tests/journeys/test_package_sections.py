"""What a package holds beside the statements: how the investments did, and each line with its sources. Every name,
symbol and number is invented; the figures of the investments are the arithmetic of what follows:

- 10 units of QZK bought for 1000 and 10 more for 1100; 5 of the first sold for 650, so 150 gained on them.
- 15 units listed at 1800 on 2026-01-01: they cost 500 and 1100, so 200 more is gained and not yet realized.
- A dividend of 30 in between.
"""

from decimal import Decimal

import pytest
from household_books import booked, report
from test_csv import upload
from test_holdings import EXPORT as HOLDINGS
from test_journal import type_entry
from test_packages import JANUARY, a_month_of_books, amounts, export, freeze, table
from test_performance import BANK, held
from test_reports import LAYOUT
from test_trades import trade
from test_valuations import typed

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
    of_it = {
        (row["section"], row["line"]): row["amount"] for row in rows if row["statement"] == "investment_performance"
    }
    assert Decimal(of_it["Returns", "Money-weighted return a year (XIRR), %"]) == Decimal(found["xirr"])
    assert [Decimal(of_it["Gains and income", line]) for line in ("Realized gain", "Unrealized gain", "Dividends")] == [
        150,
        200,
        30,
    ]
    assert [Decimal(of_it["QZK", line]) for line in ("Market value", "Cost", "Realized gain")] == [1800, 1600, 150]
    assert amounts(rows, "investment_performance")

    # A line that is valued from a list adds up too.
    of_sheet = [of for of in package["document"]["traceability"]["lines"] if of["statement"] == "balance_sheet"]
    assert any("january.csv" in s["file_name"] for of in of_sheet for e in of["entries"] for s in e["sources"])
    for of in of_sheet:
        assert sum((Decimal(entry["amount"]) for entry in of["entries"]), Decimal(0)) == Decimal(of["amount"]), of

    # The security is from the lists that hold it and from the trades that were typed.
    (of_fund,) = [
        of for of in package["document"]["traceability"]["lines"] if of["statement"] == "investment_performance"
    ]
    assert (of_fund["line"], of_fund["basis"]) == ("QZK", "files")
    assert [(of["day"], of["typed"], [s["file_name"] for s in of["sources"]]) for of in of_fund["entries"]] == [
        ("2026-01-01", False, ["january.csv"]),
        ("2025-01-01", True, []),
        ("2025-10-01", True, []),
        ("2025-12-01", True, []),
    ]

    # What was sold without a purchase on record has no known gain: the package says so and gives no total.
    drawer = app.post("/accounts", json={"name": "Cash in the drawer", "type": "asset", "currency": "SGD"}).json()
    trade(app, "QZM", "SELL", "2025-11-01", "1", "50", cash_account_id=drawer["id"])
    again = freeze(app, PERIOD)["document"]["investment_performance"]
    assert again["realized_gain"] is None
    assert "No purchase is recorded for what was sold of QZM: its gain is not known." in again["notes"]


# Each report that has lines, its lists of them, and what a line is called there.
LINES = (
    ("balance_sheet", ("assets", "liabilities", "equity"), "name"),
    ("income_statement", ("income", "expenses"), "name"),
    ("cash_flow", ("operating", "investing", "financing"), "description"),
)


@pytest.mark.uc("UC-46")
def test_a_package_holds_each_line_of_its_reports_with_its_sources(start, sign_in, work, model, read_files):
    app, dollars = a_month_of_books(start, sign_in, work, model, read_files)
    day = JANUARY["end_date"]
    typed(app, kind="rsu", name="Orchard grant", day=day, currency="SGD", value="400")
    drawer = app.post("/accounts", json={"name": "Cash in the drawer", "type": "asset", "currency": "SGD"}).json()
    lent = app.post("/accounts", json={"name": "Lent to a friend", "type": "asset", "currency": "SGD"}).json()
    moved = type_entry(app, day, "Lent", (lent["id"], "debit", "20"), (drawer["id"], "credit", "20"))
    assert moved.status_code == 201, moved.text

    package = freeze(app, JANUARY | {"include_restricted": True})  # the typed stock is a line of its sheet
    document = package["document"]
    appendix = {
        (of["statement"], of["section"], of["line"], of["currency"]): of for of in document["traceability"]["lines"]
    }
    # Every line of the three statements is there, and its entries add up to it.
    for statement, sections, name in LINES:
        for section in sections:
            for line in document[statement][section]:
                of = appendix[statement, section, line[name], line["source_currency"]]
                total = sum((Decimal(entry["amount"]) for entry in of["entries"]), Decimal(0))
                assert Decimal(of["amount"]) == Decimal(line["native_amount"]) == total, of
                assert sorted({s["file_name"] for entry in of["entries"] for s in entry["sources"]}) == line["files"]

    fees = appendix["income_statement", "expenses", "Expense - Fees (USD)", "USD"]
    ((source,),) = [entry["sources"] for entry in fees["entries"]]
    assert (fees["basis"], source["file_name"], source["file_id"]) == ("files", "dollars.csv", dollars)
    assert source["text"] == "SERVICE CHARGE" and source["position"] is not None
    # What a person typed is named as that, and no file is made up for it.
    assert appendix["balance_sheet", "assets", "Orchard grant (restricted stock units)", "SGD"]["basis"] == "typed"
    assert appendix["balance_sheet", "assets", "Lent to a friend", "SGD"]["basis"] == "typed"
    assert appendix["annualized_income", "restricted", "Orchard grant", "SGD"]["basis"] == "typed"
    assert appendix["annualized_income", "income", "Income - Interest", "USD"]["basis"] == "files"

    rows = table(export(app, package["id"], "csv").text)
    of_fees = [
        (row["line"], Decimal(row["native_amount"]), row["day"], row["files"], row["source_row"])
        for row in rows
        if row["statement"] == "traceability"
        and row["section"] == "income_statement / expenses / Expense - Fees (USD)"
        and row["native_currency"] == "USD"
    ]
    assert of_fees == [("SERVICE CHARGE", 30, "2026-01-20", "dollars.csv", f"{source['position']}: SERVICE CHARGE")]
    assert [row["source_row"] for row in rows if row["line"] == "Lent"] == ["typed by hand"] * 2
