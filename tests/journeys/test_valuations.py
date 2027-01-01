"""A person types what things are worth, and the balance sheet has each from its day until a newer one. Every name and
figure is invented; the expected totals are their arithmetic."""

import csv
import io
from decimal import Decimal

import pytest
from household_books import booked, report
from test_csv import upload
from test_file_page import judged_as
from test_reports import HOME, LAYOUT, OWED_ON_A_CARD, judges
from test_to_confirm import LAYOUT as STATEMENT_LAYOUT
from test_to_confirm import export, upload_all

FLAT = {"kind": "property_value", "name": "Harbour flat", "currency": "SGD", "basis": "market_appraisal"}
LOAN = {"kind": "mortgage_balance", "name": "Harbour flat loan", "currency": "SGD", "basis": "bank_statement"}


def typed(app, **body) -> None:
    said = app.put("/valuations", json=body)
    assert said.status_code == 204, said.text


def sheet_of(app, day: str) -> dict:
    sheet = report(app, "balance-sheet", as_of_date=day)
    assert sheet["is_balanced"] and Decimal(sheet["equation_delta"]) == 0, sheet
    return sheet


def figures(found: dict, *names: str) -> list[Decimal]:
    return [Decimal(found[name]) for name in names]


def lines(sheet: dict, side: str) -> list[tuple]:
    return sorted((of["name"], of["source_currency"], Decimal(of["amount"]), of["liquidity"]) for of in sheet[side])


@pytest.mark.uc("UC-36")
def test_a_typed_value_is_in_the_balance_sheet_from_its_day_until_a_newer_one(start, sign_in, rates):
    app = sign_in(start(**rates.settings))
    assert app.put("/exchange-rates", json={"currency": "USD", "day": "2026-01-15", "rate": "1.35"}).status_code == 204
    typed(app, **FLAT, day="2026-01-15", value="500000")
    typed(app, **LOAN, day="2026-01-15", value="300000")
    typed(app, kind="other_asset", name="Old sedan", day="2026-02-02", currency="USD", value="10000")

    before = sheet_of(app, "2026-01-14")
    assert before["assets"] == before["liabilities"] == []
    assert figures(before, "total_assets", "valuation_adjustment") == [0, 0]
    february = sheet_of(app, "2026-02-28")
    assert lines(february, "assets") == [
        ("Harbour flat (property)", "SGD", 500000, "illiquid"),
        ("Old sedan (other asset)", "USD", 13500, "illiquid"),
    ]
    assert lines(february, "liabilities") == [("Harbour flat loan (mortgage balance)", "SGD", 300000, "liability")]
    assert figures(february, "total_assets", "total_liabilities", "net_assets", "valuation_adjustment") == [
        513500,
        300000,
        213500,
        213500,
    ]
    assert figures(february, "net_income", "total_equity") == [0, 0]  # nothing of it is earned or booked

    # In capitals or not, a name is one thing: typed again it is corrected, and it is in the sheet once.
    typed(app, **{**FLAT, "name": "harbour FLAT"}, day="2026-01-15", value="500000")
    assert figures(sheet_of(app, "2026-02-28"), "total_assets") == [513500]
    typed(app, **FLAT, day="2026-01-15", value="500000")

    # A newer value holds from its day. The older one still holds before it.
    typed(app, **FLAT, day="2026-03-01", value="520000")
    assert figures(sheet_of(app, "2026-02-28"), "total_assets") == [513500]
    march = sheet_of(app, "2026-03-31")
    assert figures(march, "total_assets", "net_assets") == [533500, 233500]
    overview = report(app, "overview", start_date="2026-03-01", end_date="2026-03-31")
    assert overview["change_since"] == "2026-02-28"
    assert Decimal(overview["change_in_net_assets"]) == 20000
    assert report(app, "coverage", as_of_date="2026-03-31") == {"first_day": "2026-01-15"}

    flat = next(of for of in march["assets"] if of["name"] == "Harbour flat (property)")
    query = {"account_id": flat["account_id"], "currency": "SGD", "as_of_date": "2026-03-31"}
    behind = app.get("/reports/balance-sheet/entries", params=query).json()
    assert Decimal(behind["total"]) == 520000
    assert [(of["day"], of["memo"], Decimal(of["amount"])) for of in behind["items"]] == [
        ("2026-03-01", "Harbour flat, typed, market appraisal", 520000)
    ]

    # The same thing typed again for the same day corrects it, and taking that back leaves the value before it.
    typed(app, **FLAT, day="2026-03-01", value="525000")
    listed = app.get("/valuations").json()["items"]
    assert [(of["name"], of["day"], Decimal(of["value"])) for of in listed] == [
        ("Harbour flat", "2026-03-01", 525000),
        ("Old sedan", "2026-02-02", 10000),
        ("Harbour flat", "2026-01-15", 500000),
        ("Harbour flat loan", "2026-01-15", 300000),
    ]
    assert figures(sheet_of(app, "2026-03-31"), "total_assets") == [538500]
    assert app.delete(f"/valuations/{listed[0]['id']}").status_code == 204
    assert figures(sheet_of(app, "2026-03-31"), "total_assets") == [513500]

    # Zero says that the thing is gone from that day.
    typed(app, kind="other_asset", name="Old sedan", day="2026-04-01", currency="USD", value="0")
    april = sheet_of(app, "2026-04-30")
    assert [of[0] for of in lines(april, "assets")] == ["Harbour flat (property)"]
    assert figures(april, "total_assets") == [500000]

    # The rate of a currency that only a typed value has is fetched, as that of a row is.
    rates.closes["EURSGD"] = "1.5"
    typed(app, kind="other_asset", name="Lake cabin", day="2026-06-01", currency="EUR", value="2000")
    june = sheet_of(app, "2026-06-30")
    assert figures(june, "total_assets") == [503000] and june["fx_warnings"] == []

    # A frozen package has what was typed, and says in its export what that comes to.
    def frozen(**asked: bool) -> tuple[dict, str]:
        body = {"start_date": "2026-01-01", "end_date": "2026-06-30", **asked}
        package = app.post("/reports/packages", json=body).json()
        export = app.get(f"/reports/packages/{package['id']}/export", params={"format": "csv"}).text
        rows = {of["line"]: of["amount"] for of in csv.DictReader(io.StringIO(export))}
        return rows, package["document"]["notes"]["items"][5]["disclosure"]

    rows, _ = frozen(include_restricted=True)
    assert Decimal(rows["Harbour flat (property)"]) == 500000
    assert Decimal(rows["Typed values, less what is typed as owed"]) == 203000
    # Unless it is asked for them, the property, which cannot be had, and the loan on it are left out and named.
    rows, said = frozen()
    assert "Harbour flat (property)" not in rows
    assert Decimal(rows["Other things"]) == 3000  # the cabin: a thing, so it cannot be had either
    assert (Decimal(rows["Real estate"]), Decimal(rows["Real estate: owed on it"])) == (200000, 300000)
    assert (
        "Harbour flat (property) SGD 500,000.00, Lake cabin (other asset) SGD 3,000.00; "
        "owed on them: Harbour flat loan (mortgage balance) SGD 300,000.00."
        in said
    )

    for wrong in ({"value": "-1"}, {"currency": "SGX"}, {"kind": "spaceship"}, {"name": "  "}):
        said = app.put("/valuations", json={**FLAT, "day": "2026-05-01", "value": "1", **wrong})
        assert said.status_code == 422, wrong


@pytest.mark.uc("UC-36")
def test_a_typed_value_stands_beside_what_the_files_say(start, sign_in, work, model, read_files):
    model.judges = judges
    model.says("Home account of", LAYOUT | {"currency": "SGD"})
    app = sign_in(start())
    typed(app, **FLAT, day="2026-01-01", value="500000")
    work(**model.settings)
    upload(app, "home.csv", HOME)
    read_files(app)
    booked(app)

    sheet = sheet_of(app, "2026-01-31")
    assert figures(sheet, "total_assets", "total_equity", "net_income", "valuation_adjustment") == [
        500500,
        510,
        -10,
        500000,
    ]


@pytest.mark.uc("UC-37")
def test_restricted_stock_and_options_are_told_apart_from_what_can_be_had(start, sign_in):
    app = sign_in(start())
    grant = {"currency": "SGD", "basis": "employer_grant_document"}
    typed(app, kind="rsu", name="Orchard grant", day="2026-02-01", value="42000", **grant)
    typed(app, kind="stock_options", name="Orchard options", day="2026-02-01", value="8000", **grant)
    typed(app, kind="esop", name="Orchard share plan", day="2026-02-01", value="5000", **grant)
    typed(app, kind="tax_refund", name="Assessment year", day="2026-02-01", currency="SGD", value="3000")

    sheet = sheet_of(app, "2026-02-28")
    assert lines(sheet, "assets") == [
        ("Assessment year (tax refund)", "SGD", 3000, "liquid"),
        ("Orchard grant (restricted stock units)", "SGD", 42000, "restricted"),
        ("Orchard options (stock options)", "SGD", 8000, "restricted"),
        ("Orchard share plan (esop)", "SGD", 5000, "restricted"),
    ]
    assert figures(sheet, "total_assets", "restricted_assets", "net_assets", "net_assets_without_restricted") == [
        58000,
        55000,
        58000,
        3000,
    ]
    # A vesting that lowers what is restricted is the next value of the same grant.
    typed(app, kind="rsu", name="Orchard grant", day="2026-03-15", value="31500", **grant)
    assert figures(sheet_of(app, "2026-03-31"), "restricted_assets") == [44500]
    assert figures(sheet_of(app, "2026-02-28"), "restricted_assets") == [55000]

    # Without the restricted is without the illiquid too, and without what is owed on either: a property and its loan.
    typed(app, kind="property_value", name="Harbour flat", day="2026-03-20", currency="SGD", value="400000")
    typed(app, kind="mortgage_balance", name="Home loan", day="2026-03-20", currency="SGD", value="250000")
    typed(app, kind="other_liability", name="Sofa instalments", day="2026-03-20", currency="SGD", value="1000")
    sheet = sheet_of(app, "2026-03-31")
    assert figures(sheet, "total_assets", "restricted_assets", "net_assets", "net_assets_without_restricted") == [
        447500,
        444500,
        196500,
        2000,
    ]


@pytest.mark.uc("UC-37")
def test_a_debt_stays_in_the_net_worth_without_the_restricted_unless_it_names_what_is_restricted(
    start, sign_in, work, model, read_files
):
    layout = {"header_line": 1, "date": 0, "date_format": "%d %b %Y", "description": [1], "debit": 2, "credit": 3,
              "balance": 4, "currency": "SGD", "account_cell": [0, 1]}  # fmt: skip
    model.says("CINEMA", {**layout, "institution": "Sample Card", "card": True})
    model.judges = lambda payers: [{"index": of["index"], "category": "TO_CONFIRM", "why": "new"} for of in payers]
    app = sign_in(start())
    work(**model.settings)
    upload(app, "card.csv", OWED_ON_A_CARD)
    read_files(app)
    booked(app)
    pension = {"kind": "retirement_account", "name": "Sample SRS", "currency": "SGD", "value": "9000"}
    typed(app, **pension, day="2026-11-01")
    # Each shares a word with the pension, and neither is owed on it: the card of the same name, and a loan of it.
    typed(app, kind="other_liability", name="Sample renovation loan", day="2026-11-01", currency="SGD", value="1000")
    sheet = sheet_of(app, "2026-11-30")
    assert figures(sheet, "net_assets", "net_assets_without_restricted") == [7600, -1400]
    # One that names the whole of it is owed on it.
    typed(app, kind="other_liability", name="Sample SRS loan", day="2026-11-01", currency="SGD", value="2000")
    sheet = sheet_of(app, "2026-11-30")
    assert figures(sheet, "net_assets", "net_assets_without_restricted") == [5600, -1400]


@pytest.mark.uc("UC-36")
def test_a_typed_value_keeps_the_evidence_that_it_is_from(start, sign_in, rates):
    app = sign_in(start(**rates.settings))
    evidence = {"source": "Harbour Bank letter (page 2)", "evidence_sha256": "AB12" * 16}
    for wrong in ({"evidence_sha256": "ab12"}, {"evidence_sha256": "xy" * 32}, {"source": "x" * 121}):
        said = app.put("/valuations", json={**FLAT, "day": "2026-01-15", "value": "500000", **wrong})
        assert said.status_code == 422, wrong
    typed(app, **FLAT, **evidence, day="2026-01-15", value="500000")

    (kept,) = app.get("/valuations").json()["items"]
    assert (kept["source"], kept["evidence_sha256"]) == ("Harbour Bank letter (page 2)", "ab12" * 16)
    (line,) = sheet_of(app, "2026-01-31")["assets"]
    query = {"as_of_date": "2026-01-31", "account_id": line["account_id"], "currency": "SGD"}
    behind = app.get("/reports/balance-sheet/entries", params=query).json()
    assert [of["memo"] for of in behind["items"]] == [
        "Harbour flat, typed, market appraisal, from Harbour Bank letter (page 2), document " + "ab12" * 16
    ]


@pytest.mark.uc("UC-28")
def test_net_worth_changes_by_what_was_earned_what_moved_in_price_and_what_is_recorded_late(
    start, sign_in, work, model, read_files
):
    model.judges = judged_as({"PAY NOVA": "SALARY"})
    model.says("Everyday account of", STATEMENT_LAYOUT)
    app = sign_in(start())
    work(**model.settings)
    quarter = ("2026-01-01", "2026-03-31", "1000.00", "1500.00", "2026-01-15,PAY NOVA,500.00")
    upload_all(app, read_files, {"everyday.csv": export("Everyday account of", "222-000-999", *quarter)})
    # A flat that was theirs before, recorded in February, and worth more in March.
    typed(app, **FLAT, day="2026-02-10", value="500000")
    typed(app, **FLAT, day="2026-03-10", value="520000")

    def parts(first: str, last: str, **view) -> list[Decimal]:
        found = report(app, "overview", start_date=first, end_date=last, **view)
        of = {name: Decimal(value) for name, value in found["change_parts"].items()}
        assert sum(of.values()) - of["unexplained"] == Decimal(found["change_in_net_assets"]), found["change_parts"]
        return [of["profit"], of["valuation"], of["added"]]

    assert parts("2026-01-01", "2026-01-31") == [500, 0, 0]
    assert parts("2026-02-01", "2026-02-28") == [0, 0, 500000]
    assert parts("2026-03-01", "2026-03-31") == [0, 20000, 0]
    # Without what cannot be had, the flat is on no line, and makes no part of a change.
    assert parts("2026-02-01", "2026-02-28", include_restricted="false") == [0, 0, 0]
    assert parts("2026-03-01", "2026-03-31", include_restricted="false") == [0, 0, 0]


# Two repayments of a loan that was borrowed before the books began.
REPAID = (
    b"Everyday account of,555-000-126\n"
    b"From,2026-01-01,To,2026-02-28,Opening,10000.00,Closing,8000.00\n"
    b"Date,Details,Amount\n"
    b"2026-01-15,PRINCIPAL REPAID,-1000.00\n"
    b"2026-02-15,PRINCIPAL REPAID,-1000.00\n"
)


@pytest.mark.uc("UC-36")
def test_a_repayment_of_a_loan_whose_balance_is_typed_lowers_it_once(start, sign_in, work, model, read_files):
    model.judges = judged_as({"PRINCIPAL REPAID": "LOAN_PRINCIPAL"})
    model.says("Everyday account of", STATEMENT_LAYOUT | {"currency": "SGD"})
    app = sign_in(start())
    work(**model.settings)
    upload(app, "repaid.csv", REPAID)
    read_files(app)
    booked(app)
    typed(app, **LOAN, day="2026-01-01", value="200000")
    typed(app, **LOAN, day="2026-01-31", value="199000")

    # January's repayment is in the balance typed after it; February's lowers that balance until a newer one is typed.
    for day in ("2026-01-01", "2026-01-31", "2026-02-28"):
        assert figures(sheet_of(app, day), "net_assets") == [-190000], day
    assert lines(sheet_of(app, "2026-01-31"), "liabilities") == [
        ("Harbour flat loan (mortgage balance)", "SGD", 199000, "liability")
    ]
    assert [Decimal(of["amount"]) for of in sheet_of(app, "2026-02-28")["liabilities"]] == [199000, -1000]

    january = {"start_date": "2026-01-02", "end_date": "2026-01-31"}
    home = report(app, "overview", **january)
    assert Decimal(home["change_in_net_assets"]) == 0
    assert {name: Decimal(of) for name, of in home["change_parts"].items() if Decimal(of)} == {}
    statement = report(app, "income-statement", **january)
    assert figures(statement, "net_profit", "exchange_gain", "other_comprehensive_income") == [0, 0, 0]
