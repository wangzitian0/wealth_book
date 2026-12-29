"""A person types what things are worth, and the balance sheet has each from its day until a newer one. Every name and
figure is invented; the expected totals are their arithmetic."""

from decimal import Decimal

import pytest
from household_books import booked, report
from test_csv import upload
from test_reports import HOME, LAYOUT, judges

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
def test_a_typed_value_is_in_the_balance_sheet_from_its_day_until_a_newer_one(start, sign_in):
    app = sign_in(start())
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
        ("Old sedan (other asset)", "USD", 13500, "liquid"),
    ]
    assert lines(february, "liabilities") == [("Harbour flat loan (mortgage balance)", "SGD", 300000, "liability")]
    assert figures(february, "total_assets", "total_liabilities", "net_assets", "valuation_adjustment") == [
        513500,
        300000,
        213500,
        213500,
    ]
    assert figures(february, "net_income", "total_equity") == [0, 0]  # nothing of it is earned or booked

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
