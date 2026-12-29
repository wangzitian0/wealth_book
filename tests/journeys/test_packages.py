"""A report package: the reports of a period frozen, read again and exported after the books have changed. The
exports are invented; every figure is their arithmetic."""

import csv
import io
import uuid
from decimal import Decimal

import pytest
from household_books import booked, report
from test_csv import upload
from test_reports import DOLLARS, HOME, a_model_of_both_accounts

JANUARY = {"start_date": "2026-01-01", "end_date": "2026-01-31"}
# One dollar at 1.25: 980 dollars and 500 are held, 1760 was there at first, and fees were more than the interest.
FIGURES = {"total_assets": 1725, "total_equity": 1760, "net_income": -35}


def state_rate(app, rate: str) -> None:
    body = {"currency": "USD", "day": "2026-01-01", "rate": rate}
    assert app.put("/exchange-rates", json=body).status_code == 204


def freeze(app, period: dict) -> dict:
    made = app.post("/reports/packages", json=period)
    assert made.status_code == 201, made.text
    return made.json()


def export(app, package_id: str, kind: str):
    found = app.get(f"/reports/packages/{package_id}/export", params={"format": kind})
    assert found.status_code == 200, found.text
    assert (
        found.headers["content-disposition"] == f'attachment; filename="report-package-2026-01-31-{package_id}.{kind}"'
    )
    return found


def table(text: str) -> list[dict]:
    return list(csv.DictReader(io.StringIO(text)))


def amounts(rows: list[dict], statement: str) -> list[tuple[str, Decimal, str]]:
    """The lines of one report of an export: what each amounts to, and the files that it names."""
    return [(row["line"], Decimal(row["amount"]), row["files"]) for row in rows if row["statement"] == statement]


def figures(sheet: dict) -> dict:
    return {name: Decimal(sheet[name]) for name in FIGURES}


def a_month_of_books(start, sign_in, work, model, read_files):
    a_model_of_both_accounts(model)
    app = sign_in(start())
    work(**model.settings)
    state_rate(app, "1.25")
    upload(app, "home.csv", HOME)
    dollars = upload(app, "dollars.csv", DOLLARS)
    read_files(app)
    booked(app)
    return app, dollars


@pytest.mark.uc("UC-46")
def test_a_package_keeps_the_reports_of_its_period_while_the_books_change(start, sign_in, work, model, read_files):
    app, dollars = a_month_of_books(start, sign_in, work, model, read_files)
    assert app.get("/reports/packages").json() == {"items": []}

    package = freeze(app, JANUARY)
    frozen = package["document"]
    assert (package["start_date"], package["end_date"], package["currency"]) == (*JANUARY.values(), "SGD")
    assert figures(frozen["balance_sheet"]) == FIGURES
    # It is what the reports say at that moment, with the files of each line.
    live = report(app, "income-statement", **JANUARY)
    for side in ("income", "expenses"):
        assert [(of["name"], of["amount"]) for of in frozen["income_statement"][side]] == [
            (of["name"], of["amount"]) for of in live[side]
        ]
    assert [(of["name"], of["source_currency"], of["files"]) for of in frozen["balance_sheet"]["assets"]] == [
        ("2333", "USD", ["dollars.csv"]),
        ("5666", "SGD", ["home.csv"]),
    ]
    assert frozen["cash_flow"]["summary"] == report(app, "cash-flow", **JANUARY)["summary"]
    assert frozen["quality"]["score"] == report(app, "quality", as_of_date=JANUARY["end_date"])["score"] == 100
    first_export = export(app, package["id"], "csv").text

    # Another rate, and one of the two files is gone: the reports change.
    state_rate(app, "2")
    assert figures(report(app, "balance-sheet", as_of_date=JANUARY["end_date"]))["total_assets"] == 2460
    assert app.delete(f"/files/{dollars}").status_code == 204
    assert figures(report(app, "balance-sheet", as_of_date=JANUARY["end_date"]))["total_assets"] == 500

    # The package does not: not when it is read, and not in what is exported of it.
    assert app.get(f"/reports/packages/{package['id']}").json() == package
    assert export(app, package["id"], "json").json() == package
    assert export(app, package["id"], "csv").text == first_export
    rows = table(first_export)
    assert amounts(rows, "balance_sheet") == [
        ("2333", 1225, "dollars.csv"),
        ("5666", 500, "home.csv"),
        ("Opening balances", 510, "home.csv"),
        ("Opening balances", 1250, "dollars.csv"),
        ("Total assets", 1725, ""),
        ("Total liabilities", 0, ""),
        ("Total equity", 1760, ""),
        ("Net assets", 1725, ""),
        ("Net income", -35, ""),
        ("Holdings above what was paid for them", 0, ""),
        ("Unrealized exchange gain or loss", 0, ""),
        ("Translation adjustment", 0, ""),
        ("Difference", 0, ""),
    ]
    assert [
        (row["section"], row["line"], Decimal(row["amount"]), Decimal(row["native_amount"]), row["native_currency"])
        for row in rows
        if row["statement"] == "income_statement" and row["native_amount"]
    ] == [
        ("Income", "Income - Interest", Decimal("12.5"), 10, "USD"),
        ("Expenses", "Expense - Fees", 10, 10, "SGD"),
        ("Expenses", "Expense - Fees", Decimal("37.5"), 30, "USD"),
    ]
    assert amounts(rows, "cash_flow")[-1] == ("Cash at the end", 1725, "")

    # A package made now holds the books as they are now, and stands above the first.
    later = freeze(app, JANUARY)
    assert figures(later["document"]["balance_sheet"])["total_assets"] == 500
    listed = app.get("/reports/packages").json()["items"]
    assert [of["id"] for of in listed] == [later["id"], package["id"]]
    assert listed[1] == {name: package[name] for name in package if name != "document"}
    assert app.get("/reports/packages", params={"limit": 1, "offset": 1}).json()["items"] == listed[1:]

    backwards = app.post("/reports/packages", json={"start_date": "2026-02-01", "end_date": "2026-01-01"})
    assert (backwards.status_code, backwards.json()["error_id"]) == (422, "unprocessable_entity")
    assert app.get(f"/reports/packages/{uuid.uuid4()}").status_code == 404
