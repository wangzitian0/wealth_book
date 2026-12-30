"""What net worth is made of: a bank statement, a broker's list and typed values go in, and the allocation adds them by
class, by whether they can be had, and by currency. Every name and number is invented; the figures are their sums."""

from decimal import Decimal

import pytest
from household_books import booked, report
from test_csv import upload
from test_holdings import COLUMNS, PAID
from test_holdings import EXPORT as HOLDINGS
from test_reports import HOME, LAYOUT, judges
from test_valuations import typed


def allocated(app, **asked) -> tuple[list, list[tuple]]:
    found = report(app, "allocation", as_of_date="2026-03-31", **asked)
    totals = [Decimal(found[key]) for key in ("total_assets", "total_liabilities", "net_worth")]
    rows = [
        (
            row["asset_class"],
            row["liquidity"],
            row["source_currency"],
            Decimal(row["value"]),
            Decimal(row["percent"]),
            sorted(of["name"] for of in row["lines"]),
        )
        for row in found["rows"]
    ]
    assert sum(row[3] for row in rows) == totals[2]
    return totals, rows


def left_out(app, name: str, **asked) -> list[tuple]:
    """What a report says it leaves out: each class with its value, what is owed on it and what is left of the two."""
    days = (
        {"start_date": "2026-03-01", "end_date": "2026-03-31"} if name == "overview" else {"as_of_date": "2026-03-31"}
    )
    found = report(app, name, **days, **asked)
    found = found["balance_sheet"] if name == "overview" else found
    figures = ("total_assets", "total_liabilities", "net_worth")
    return [
        (
            of["asset_class"],
            *(None if of[key] is None else Decimal(of[key]) for key in figures),
            of["without_rate"],
        )
        for of in found["excluded_holdings"]
    ]


@pytest.mark.uc("UC-38")
def test_the_allocation_adds_what_is_held_and_owed_by_class_liquidity_and_currency(
    start, sign_in, work, model, rates, read_files
):
    model.judges = judges
    model.says("Home account of", LAYOUT | {"currency": "SGD"})
    model.says("Holdings of", HOLDINGS | {"holdings": COLUMNS | {"date_cell": [0, 3], "cost": 6}})
    rates.closes["USDSGD"] = "2"
    app = sign_in(start(**rates.settings))
    work(**model.settings, **rates.settings)
    upload(app, "home.csv", HOME)
    upload(app, "paid.csv", PAID)
    read_files(app)
    booked(app)
    said = {"day": "2026-03-01", "currency": "SGD"}
    typed(app, kind="property_value", name="Harbour flat", value="500000", **said)
    typed(app, kind="mortgage_balance", name="Harbour flat loan", value="300000", **said)
    typed(app, kind="rsu", name="Orchard grant", value="42000", **said)
    typed(app, kind="tax_payable", name="Income tax", value="900", **said)

    # The bank account is 500 and the broker's list 6400: SGD 6000, and USD 200 at 2.
    totals, rows = allocated(app)
    assert totals == [548900, 300900, 248000]
    flat_and_loan = [
        ("liability", "liability", "SGD", -900, Decimal("-0.36"), ["Income tax (tax payable)"]),
        ("public_equity", "liquid", "SGD", 6000, Decimal("2.42"), ["Harbour Brokers 3333 holdings (SGD)"]),
        ("public_equity", "liquid", "USD", 400, Decimal("0.16"), ["Harbour Brokers 3333 holdings (USD)"]),
        ("real_estate", "illiquid", "SGD", 500000, Decimal("201.61"), ["Harbour flat (property)"]),
        ("real_estate", "liability", "SGD", -300000, Decimal("-120.97"), ["Harbour flat loan (mortgage balance)"]),
        ("restricted_comp", "restricted", "SGD", 42000, Decimal("16.94"), ["Orchard grant (restricted stock units)"]),
    ]
    assert [row for row in rows if row[0] != "cash"] == flat_and_loan
    assert [row[:4] for row in rows if row[0] == "cash"] == [("cash", "liquid", "SGD", 500)]

    # Each thing of a row opens on what it is made of, which adds up to it, down to the file.
    seen = set()
    for row in report(app, "allocation", as_of_date="2026-03-31")["rows"]:
        for of in row["lines"]:
            query = {"account_id": of["account_id"], "currency": row["source_currency"], "as_of_date": "2026-03-31"}
            found = app.get("/reports/balance-sheet/entries", params=query | {"holdings": of["holdings"]})
            assert found.status_code == 200, (of, found.text)
            total = Decimal(found.json()["total"])
            assert sum(Decimal(each["amount"]) for each in found.json()["items"]) == total
            # In the currency of the row: the dollars are worth twice as much in the books' own.
            assert total * (2 if row["source_currency"] == "USD" else 1) == abs(Decimal(of["value"])), of
            seen |= {source["file_name"] for each in found.json()["items"] for source in each["sources"]}
    assert seen == {"home.csv", "paid.csv"}

    # Without what cannot be had, and what is owed on it: the flat with its loan, and the grant.
    assert left_out(app, "allocation") == []
    assert left_out(app, "allocation", include_restricted="false") == [
        ("real_estate", 500000, 300000, 200000, []),
        ("restricted_comp", 42000, 0, 42000, []),
    ]
    # Home and the balance sheet name the same. A class with a currency that has no rate has no amount.
    typed(app, kind="retirement_account", name="Pelican pension", value="10", day="2026-03-01", currency="EUR")
    for name in ("allocation", "balance-sheet", "overview"):
        assert left_out(app, name, include_restricted="false") == [
            ("real_estate", 500000, 300000, 200000, []),
            ("restricted_comp", 42000, 0, 42000, []),
            ("retirement_and_benefit_assets", None, None, None, ["EUR"]),
        ], name
    totals, rows = allocated(app, include_restricted="false")
    assert totals == [6900, 900, 6000]
    assert [row[:4] for row in rows] == [
        ("cash", "liquid", "SGD", 500),
        ("liability", "liability", "SGD", -900),
        ("public_equity", "liquid", "SGD", 6000),
        ("public_equity", "liquid", "USD", 400),
    ]
