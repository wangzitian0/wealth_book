"""A person adds what they own in one way, and says which money paid for it or that they had it already. Every name and
figure is invented; the expected totals are their arithmetic."""

from decimal import Decimal

import pytest
from household_books import report
from test_acceptance import spending
from test_to_confirm import a_model_of_these_files, export, upload_all

EVERYDAY = export(
    "Everyday account of", "111-222-333", "2026-01-01", "2026-01-31", "50000.00", "9940.00",
    "2026-01-09,QR 7F3K,-60.00",
    "2026-01-15,MOTOR DEALER,-40000.00",
)  # fmt: skip


def sheet_of(app) -> dict:
    sheet = report(app, "balance-sheet", as_of_date="2026-01-31")
    assert sheet["is_balanced"] and Decimal(sheet["equation_delta"]) == 0, sheet
    return sheet


def assets(app) -> dict[str, Decimal]:
    return {of["name"]: Decimal(of["amount"]) for of in sheet_of(app)["assets"]}


def earned(app) -> list:
    return report(app, "income-statement", start_date="2026-01-01", end_date="2026-01-31")["income"]


def add(app, **body) -> dict:
    added = app.post("/assets", json={"currency": "SGD", "quantity": "1", "day": "2026-01-15"} | body)
    assert added.status_code == 201, added.text
    return added.json()


@pytest.mark.uc("UC-36")
def test_a_car_paid_from_a_bank_and_a_flat_had_before_are_neither_spending_nor_income(
    start, sign_in, work, model, read_files
):
    a_model_of_these_files(model)
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, {"january.csv": EVERYDAY})
    (bank,) = [of for of in app.get("/accounts").json()["items"] if of["nature"] == "bank"]
    assert spending(app) == {"Expense - To Confirm": 40060} and earned(app) == []

    add(app, kind="car", name="Old sedan", price="40000", paid_from=bank["id"])

    assert spending(app) == {"Expense - To Confirm": 60} and earned(app) == []
    assert assets(app) == {bank["name"]: 9940, "Old sedan": 40000}

    add(app, kind="property", name="Harbour flat", price="500000", day="2020-03-01")

    assert spending(app) == {"Expense - To Confirm": 60} and earned(app) == []
    assert assets(app) == {bank["name"]: 9940, "Old sedan": 40000, "Harbour flat": 500000}
    natures = {of["name"]: of["nature"] for of in app.get("/accounts").json()["items"]}
    assert (natures["Old sedan"], natures["Harbour flat"]) == ("other_asset", "property")

    # More of the same thing goes onto its account.
    add(app, kind="gold", name="Gold bar", quantity="2", price="90")
    add(app, kind="gold", name="gold BAR", quantity="1", price="100")

    assert assets(app)["Gold bar"] == 280


@pytest.mark.uc("UC-35", "UC-36")
def test_a_stock_is_a_trade_paid_or_had_already(start, sign_in, work, model, read_files, rates):
    a_model_of_these_files(model)
    app = sign_in(start(**rates.settings))
    work(**model.settings, **rates.settings)
    upload_all(app, read_files, {"january.csv": EVERYDAY})
    (bank,) = [of for of in app.get("/accounts").json()["items"] if of["nature"] == "bank"]

    add(app, kind="stock", name="qzx", quantity="10", price="100", day="2026-01-20")
    add(app, kind="fund", name="zzf", quantity="4", price="10000", paid_from=bank["id"])

    trades = app.get("/trades").json()["items"]
    found = sorted((of["symbol"], of["cash_account_id"], of["to_reconcile"]) for of in trades)
    assert found == [("QZX", None, False), ("ZZF", bank["id"], False)]
    assert spending(app) == {"Expense - To Confirm": 60} and earned(app) == []
    sheet = sheet_of(app)
    assert Decimal(sheet["total_assets"]) == 9940 + 40000 + 1000
    assert Decimal(sheet["net_income"]) == -60


def test_an_asset_is_refused_without_its_price_or_with_money_that_cannot_pay(start, sign_in):
    app = sign_in(start())
    flat = {"kind": "property", "name": "Harbour flat", "currency": "SGD", "quantity": "1", "day": "2026-01-15"}
    dollars = app.post("/accounts", json={"name": "Dollars", "type": "asset", "currency": "USD"}).json()["id"]

    for body in (flat, flat | {"price": "5", "paid_from": dollars}):
        assert app.post("/assets", json=body).status_code == 422

    assert [of["name"] for of in app.get("/accounts").json()["items"]] == ["Dollars"]
