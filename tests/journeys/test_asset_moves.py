"""What a person does with a thing after it was added: a kind of their own, more of it bought, some of it sold, a
deposit taken out, money lent that came back, and which line of a statement paid. Every name and figure is invented;
the expected totals are their arithmetic."""

from decimal import Decimal

import pytest
from household_books import report
from test_acceptance import spending
from test_assets import add, assets, earned, sheet_of
from test_to_confirm import a_model_of_these_files, export, upload_all

EVERYDAY = export(
    "Everyday account of", "111-222-333", "2026-01-01", "2026-01-31", "5000.00", "4940.00",
    "2026-01-15,STAMP FAIR,-200.00",
    "2026-01-20,GOLD COUNTER,300.00",
    "2026-01-24,QR 9Z,-160.00",
)  # fmt: skip
MONTH = {"start_date": "2026-01-01", "end_date": "2026-01-31"}


def move(app, account_id: str, **body) -> dict:
    moved = app.post(f"/assets/{account_id}/records", json=body)
    assert moved.status_code == 201, moved.text
    return moved.json()


def item(app, kind: str, name: str) -> dict:
    found = app.get("/assets/item", params={"kind": kind, "name": name})
    assert found.status_code == 200, found.text
    return found.json()


def books_of(start, sign_in, work, model, read_files):
    a_model_of_these_files(model)
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, {"january.csv": EVERYDAY})
    (bank,) = [of for of in app.get("/accounts").json()["items"] if of["nature"] == "bank"]
    return app, bank["id"], bank["name"]


@pytest.mark.uc("UC-36")
def test_a_kind_of_ones_own_is_bought_sold_at_a_gain_and_kept_while_in_use(start, sign_in, work, model, read_files):
    app, bank, bank_name = books_of(start, sign_in, work, model, read_files)
    body = {"name": "Stamps", "unit": "sheet", "price_source": "typed"}
    made = app.post("/asset-kinds", json=body)
    assert made.status_code == 201, made.text
    kind = made.json()["id"]
    assert app.post("/asset-kinds", json=body | {"name": "stamps"}).status_code == 409
    assert app.get("/asset-kinds").json()["items"] == [body | {"id": kind}]

    had = add(app, kind="other", custom_kind_id=kind, name="Album", quantity="4", price="50", paid_from=bank)

    (row,) = app.get("/assets").json()["items"]
    assert (row["kind"], row["custom_kind_id"], row["kind_name"], row["unit"]) == ("other", kind, "Stamps", "sheet")
    assert (Decimal(row["units"]), Decimal(row["amount"])) == (4, 200)
    assert app.delete(f"/asset-kinds/{kind}").status_code == 409
    album = had["account_id"]

    # One sheet of four, at 300 where the sheet cost 50: 250 is gained, and the line of the statement is its money.
    sold = move(app, album, side="SELL", day="2026-01-20", quantity="1", price="300", cash_account_id=bank)

    assert sold["waits"] is False
    sheet = sheet_of(app)
    assert assets(app) == {bank_name: 4940, "Album": 150}
    found = item(app, "other", "Album")
    assert Decimal(found["units"]) == 3
    assert [
        (of["side"], Decimal(of["units"]), Decimal(of["native_amount"]), of["origin"]) for of in found["records"]
    ] == [
        ("SELL", 1, 300, "matched"),
        ("BUY", 4, 200, "matched"),
    ]
    assert [(Decimal(of["units"]), Decimal(of["native_amount"])) for of in found["series"][-2:]] == [(3, 150)] * 2
    income = report(app, "income-statement", **MONTH)
    assert [Decimal(of["amount"]) for of in income["income"]] == [250]
    flow = report(app, "cash-flow", **MONTH)
    assert flow["cash_bridge"]["reconciles"], flow["cash_bridge"]
    assert Decimal(sheet["net_assets"]) == 5090
    home = app.get("/reports/position", params={"as_of_date": "2026-01-31", "compare_to": "2026-01-01"}).json()
    groups = {of["key"]: Decimal(of["amount"]) for of in home["groups"]}
    assert (groups["cash"], groups["other"], sum(groups.values())) == (4940, 150, 5090)

    over = app.post(
        f"/assets/{album}/records", json={"side": "SELL", "day": "2026-01-25", "quantity": "4", "price": "1"}
    )
    assert over.status_code == 422, over.text
    assert (
        app.post(f"/assets/{album}/records", json={"side": "BUY", "day": "2026-01-25", "quantity": "1"}).status_code
        == 422
    )

    # Voided as any typed entry is, the sale is gone and the units are back.
    voided = app.post(f"/journal-entries/{sold['transaction_id']}/void", json={"reason": "typed twice"})
    assert voided.status_code == 204, voided.text
    assert Decimal(item(app, "other", "Album")["units"]) == 4
    assert [of["name"] for of in earned(app)] == ["Income - To Confirm"]  # the line is nobody's again


@pytest.mark.uc("UC-36")
def test_a_deposit_is_taken_out_and_lent_money_comes_back_without_income(start, sign_in, work, model, read_files):
    app, bank, bank_name = books_of(start, sign_in, work, model, read_files)
    deposit = add(app, kind="wealth_product", name="Term deposit", quantity="1000", day="2025-06-01")["account_id"]
    lent = add(app, kind="money_lent", name="A friend", quantity="160", day="2026-01-24", paid_from=bank)["account_id"]

    over = {"side": "SELL", "day": "2026-01-26", "quantity": "1001"}
    assert app.post(f"/assets/{deposit}/records", json=over).status_code == 422
    priced = over | {"quantity": "10", "price": "2"}
    assert app.post(f"/assets/{deposit}/records", json=priced).status_code == 422

    # No account is said to have received it: it stands as to be reconciled, and is in net worth all the same.
    before = earned(app)
    move(app, deposit, side="SELL", day="2026-01-26", quantity="400")

    assert earned(app) == before
    assert assets(app) == {bank_name: 4940, "Term deposit": 600, "A friend": 160}
    sheet = sheet_of(app)
    assert sheet["trades_to_reconcile"] == 1 and Decimal(sheet["net_assets"]) == 5700
    (out, _) = item(app, "wealth_product", "Term deposit")["records"]
    assert (out["side"], out["origin"], out["units"]) == ("SELL", "to_match", None)

    # Paid back to the bank on a day that no statement is of yet: it counts at once.
    assert move(app, lent, side="SELL", day="2026-02-03", quantity="60", cash_account_id=bank)["waits"] is False
    assert Decimal(item(app, "money_lent", "A friend")["native_amount"]) == 100


@pytest.mark.uc("UC-36")
def test_a_person_says_which_line_paid_or_that_none_of_them_did(start, sign_in, work, model, read_files):
    app, bank, bank_name = books_of(start, sign_in, work, model, read_files)
    body = {"currency": "SGD", "kind": "car", "name": "Scooter", "quantity": "1", "price": "200", "day": "2026-01-15"}
    preview = app.post("/assets/preview", json=body | {"paid_from": bank}).json()
    assert preview["outcome"] == "match"
    line = preview["line"]["transaction_id"]

    # Not this payment: the statement lists no other, so it waits and the line stays spending.
    other = app.post("/assets", json=body | {"paid_from": bank, "separate_payment": True})
    assert other.status_code == 201, other.text
    assert other.json()["waits"] is True
    assert spending(app) == {"Expense - To Confirm": 360} and "Scooter" not in assets(app)

    # The line named: that of another day and amount than the person typed.
    named = add(
        app, kind="car", name="Bicycle", price="210", day="2026-01-18", paid_from=bank, link_transaction_id=line
    )

    assert named["waits"] is False
    assert spending(app) == {"Expense - To Confirm": 160}
    assert assets(app)["Bicycle"] == 200

    taken = body | {"name": "Cart", "paid_from": bank, "link_transaction_id": line}
    assert app.post("/assets", json=taken).status_code in (404, 409)
    both = taken | {"separate_payment": True}
    assert app.post("/assets", json=both).status_code == 422
    assert app.post("/assets", json=body | {"separate_payment": True}).status_code == 422


@pytest.mark.uc("UC-36")
def test_a_line_that_is_filed_as_something_else_is_not_taken_unless_it_is_named(
    start, sign_in, work, model, read_files
):
    app, bank, bank_name = books_of(start, sign_in, work, model, read_files)
    body = {"currency": "SGD", "kind": "other", "name": "Desk", "quantity": "1", "price": "160", "day": "2026-01-24"}
    line = app.post("/assets/preview", json=body | {"paid_from": bank}).json()["line"]["transaction_id"]
    words = {"aspect": "category", "category": "DINING"}
    said = app.post(f"/transactions/{line}/words", json=words)
    assert said.status_code in (200, 204), said.text
    assert app.post("/assets/preview", json=body | {"paid_from": bank}).json()["outcome"] == "settled"

    assert add(app, kind="other", name="Desk", price="160", day="2026-01-24", paid_from=bank)["waits"] is True
    assert "Desk" not in assets(app)

    add(app, kind="other", name="Lamp", price="160", day="2026-01-24", paid_from=bank, link_transaction_id=line)

    assert assets(app)["Lamp"] == 160
