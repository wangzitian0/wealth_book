"""A report package: the reports of a period frozen, read again and exported after the books have changed. The
exports are invented; every figure is their arithmetic."""

import csv
import hashlib
import io
import json
import uuid
import zipfile
from decimal import Decimal

import pytest
from household_books import booked, report
from test_csv import upload
from test_holdings import EXPORT, MARCH_FIRST
from test_journal import type_entry
from test_reports import DOLLARS, HOME, LAYOUT, a_model_of_both_accounts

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


def export(app, package_id: str, kind: str, end: str = JANUARY["end_date"]):
    found = app.get(f"/reports/packages/{package_id}/export", params={"format": kind})
    assert found.status_code == 200, found.text
    assert found.headers["content-disposition"] == f'attachment; filename="report-package-{end}-{package_id}.{kind}"'
    return found


def table(text: str) -> list[dict]:
    return list(csv.DictReader(io.StringIO(text)))


def amounts(rows: list[dict], statement: str) -> list[tuple[str, Decimal, str]]:
    """The lines of one report of an export: what each amounts to, and the files that it names."""
    of_it = [row for row in rows if row["statement"] == statement and row["section"] != "Note"]
    return [(row["line"], Decimal(row["amount"]), row["files"]) for row in of_it]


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
        ("Opening balances (SGD)", 510, "home.csv"),
        ("Opening balances (USD)", 1250, "dollars.csv"),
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
        ("Expenses", "Expense - Fees (SGD)", 10, 10, "SGD"),
        ("Expenses", "Expense - Fees (USD)", Decimal("37.5"), 30, "USD"),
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


@pytest.mark.uc("UC-47")
def test_the_package_of_a_year_is_an_archive_with_a_manifest_that_holds_each_file(
    start, sign_in, work, model, read_files
):
    model.says("Holdings of", EXPORT)
    app, dollars = a_month_of_books(start, sign_in, work, model, read_files)
    upload(app, "broker.csv", MARCH_FIRST)
    read_files(app)
    booked(app)
    year = {"start_date": "2026-01-01", "end_date": "2026-12-31"}
    package = freeze(app, year)

    found = export(app, package["id"], "zip", year["end_date"])
    assert found.headers["content-type"] == "application/zip"
    archive = zipfile.ZipFile(io.BytesIO(found.content))
    reports = ["balance_sheet.csv", "income_statement.csv", "cash_flow.csv", "holdings.csv"]
    reports += ["investment_performance.csv", "annualized_income.csv", "traceability.csv"]
    assert sorted(archive.namelist()) == sorted([*reports, "manifest.json"]) and archive.testzip() is None

    manifest = json.loads(archive.read("manifest.json"))
    assert {name: value for name, value in manifest.items() if name not in ("files", "created_at")} == {
        "package_id": package["id"],
        "start_date": "2026-01-01",
        "end_date": "2026-12-31",
        "as_of_date": "2026-12-31",
        "tax_year": 2026,
        "reporting_currency": "SGD",
        "reporting_standard": None,
        "data_quality": {"score": 100, "grade": "A"},
        "readiness": "ready",
        "blockers": [],
    }
    assert [of["filename"] for of in manifest["files"]] == reports
    for of in manifest["files"]:
        data = archive.read(of["filename"])
        assert (of["sha256"], of["size_bytes"]) == (hashlib.sha256(data).hexdigest(), len(data)), of["filename"]

    # The files of the archive are the parts of the one table.
    whole = table(export(app, package["id"], "csv", year["end_date"]).text)
    for name in reports:
        assert table(archive.read(name).decode()) == [row for row in whole if row["statement"] == name[:-4]]
    # 980 dollars at 1.25, 500 at home and 6000 that the broker holds.
    assert ("Total assets", 7725, "") in amounts(whole, "balance_sheet")
    held = table(archive.read("holdings.csv").decode())
    assert [
        (row["line"], Decimal(row["units"]), row["amount"] and Decimal(row["amount"]), row["to_confirm"], row["files"])
        for row in held[:-1]
    ] == [
        ("QZW", 7, "", "yes", "broker.csv"),  # no price and no value
        ("QZX", 10, 5000, "", "broker.csv"),
        ("QZY", 40, 1000, "", "broker.csv"),
    ]
    assert (held[-1]["line"], Decimal(held[-1]["amount"])) == ("Total value", 6000)

    # The archive of a package stays the same bytes while the books change.
    state_rate(app, "2")
    assert app.delete(f"/files/{dollars}").status_code == 204
    assert export(app, package["id"], "zip", year["end_date"]).content == found.content


@pytest.mark.uc("UC-46")
def test_a_package_follows_the_standard_that_it_is_frozen_under(start, sign_in, work, model, read_files):
    app, _ = a_month_of_books(start, sign_in, work, model, read_files)

    def frozen(**asked: str) -> tuple:
        document = freeze(app, JANUARY | asked)["document"]
        flow = document["cash_flow"]["summary"]
        activities = (flow["operating_activities"], flow["investing_activities"])
        return (document["reporting_standard"], *map(Decimal, activities))

    # One dollar at 1.25: the interest earned is 12.50, investing under the HK-like standard only.
    assert frozen() == (None, -35, 0)
    assert frozen(reporting_standard="personal_hkfrs_like") == (
        "personal_hkfrs_like",
        Decimal("-47.5"),
        Decimal("12.5"),
    )
    # A pick is of that package alone: the setting is as it was, and a package follows the setting without one.
    assert app.get("/settings").json()["reporting_standard"] is None
    assert app.patch("/settings", json={"reporting_standard": "personal_hkfrs_like"}).status_code == 200
    assert frozen() == ("personal_hkfrs_like", Decimal("-47.5"), Decimal("12.5"))
    assert frozen(reporting_standard="personal_us_gaap_like") == ("personal_us_gaap_like", -35, 0)
    assert app.post("/reports/packages", json=JANUARY | {"reporting_standard": "other"}).status_code == 422


# Pay of thirteen months and a day, a dividend and interest; the first pay is a day older than the year that counts.
SALARIED = (
    b"Everyday account of,555-000-888\n"
    b"From,2025-03-01,To,2026-03-31,Opening,0.00,Closing,6075.00\n"
    b"Date,Details,Amount\n"
    b"2025-03-31,SALARY ACME,1000.00\n"
    b"2025-04-01,SALARY ACME,2000.00\n"
    b"2026-03-10,DIVIDEND QZX FUND,70.00\n"
    b"2026-03-20,INTEREST PAID,5.00\n"
    b"2026-03-31,SALARY ACME,3000.00\n"
)


@pytest.mark.uc("UC-46")
def test_a_package_says_the_income_of_a_year_and_the_stock_that_cannot_be_sold_yet(
    start, sign_in, work, model, read_files
):
    said = {"SALARY": "SALARY", "DIVIDEND": "INVESTMENT_INCOME", "INTEREST": "INTEREST"}
    model.judges = lambda payers: [
        {"index": of["index"], "category": said[of["text"].split()[0]], "why": "as printed"} for of in payers
    ]
    model.says("Everyday account of", LAYOUT | {"currency": "SGD"})
    app = sign_in(start())
    work(**model.settings)
    upload(app, "salaried.csv", SALARIED)
    read_files(app)
    booked(app)
    withheld = {"day": "2026-03-10", "currency": "SGD", "net": "70", "tax": "30"}
    assert app.put("/dividends", json=withheld).status_code == 204
    bonus = app.post("/accounts", json={"name": "Year-end bonus", "type": "income", "currency": "SGD"}).json()["id"]
    # Cash, which no statement says anything of: money that a bank statement does not list is not in the bank.
    drawer = app.post("/accounts", json={"name": "Cash in the drawer", "type": "asset", "currency": "SGD"}).json()["id"]
    typed = type_entry(app, "2026-02-01", "Bonus in cash", (drawer, "debit", "400"), (bonus, "credit", "400"))
    assert typed.status_code == 201, typed.text
    state_rate(app, "1.25")
    stock = {"kind": "rsu", "name": "Pelican grant", "day": "2026-01-15", "currency": "USD", "value": "500"}
    assert app.put("/valuations", json=stock | {"note": "Vests each April to 2028"}).status_code == 204
    flat = {"kind": "property_value", "name": "Harbour flat", "day": "2026-01-15", "currency": "SGD", "value": "900"}
    assert app.put("/valuations", json=flat).status_code == 204

    quarter = {"start_date": "2026-01-01", "end_date": "2026-03-31"}
    package = freeze(app, quarter)
    found = package["document"]["annualized_income"]
    assert (found["start_date"], found["end_date"], found["currency"]) == ("2025-04-01", "2026-03-31", "SGD")
    assert [Decimal(found[name]) for name in ("salary", "bonus", "dividend", "total")] == [5000, 400, 100, 5505]
    assert [(of["name"], of["label"], Decimal(of["value"]), Decimal(of["amount"])) for of in found["restricted"]] == [
        ("Pelican grant", "Restricted stock units", 500, 625)
    ]
    assert found["restricted"][0]["note"] == "Vests each April to 2028"
    assert Decimal(found["restricted_total"]) == 625 and found["fx_warnings"] == []

    rows = table(export(app, package["id"], "csv", quarter["end_date"]).text)
    assert amounts(rows, "annualized_income")[:6] == [
        ("Salary", 5000, ""),
        ("Bonus", 400, ""),
        ("Dividends and coupons", 100, ""),
        ("All income", 5505, ""),
        ("Pelican grant", 625, ""),
        ("Total restricted", 625, ""),
    ]
