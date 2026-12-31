"""Who is on the other side of a transaction, and the currency of a file that prints none. Every name and figure is
invented."""

import pytest
from test_acceptance import transaction
from test_every_action import made
from test_to_confirm import LAYOUT, a_model_of_these_files, export, upload_all

EVERYDAY = export(
    "Everyday account of", "111-222-333", "2026-01-01", "2026-01-31", "1000.00", "900.00",
    "2026-01-09,QR 7F3K,-60.00",
    "2026-01-12,XK 4471,-40.00",
)  # fmt: skip
UNSAID = {key: value for key, value in LAYOUT.items() if key != "currency"}


def named(app) -> dict[str, str | None]:
    found = app.get("/transactions", params={"start": "2026-01-01", "end": "2026-02-28"}).json()["items"]
    return {of["memo"]: of["counterparty"] for of in found}


def typed(app, day: str, memo: str, amount: str, out_of: str, into: str | None, counterparty: str | None) -> str:
    lines = [
        {"account_id": out_of, "direction": "credit", "amount": amount},
        {"account_id": into, "direction": "debit", "amount": amount},
    ]
    body = {"day": day, "memo": memo, "lines": lines, "counterparty": counterparty}
    said = app.post("/journal-entries", json=body)
    assert said.status_code == 201, said.text
    return said.json()["id"]


@pytest.mark.uc("UC-52")
def test_a_transaction_says_its_counterparty_as_typed_or_as_its_row_names_it(start, sign_in, work, model, read_files):
    a_model_of_these_files(model)
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, {"january.csv": EVERYDAY})
    (bank,) = [of["id"] for of in app.get("/accounts").json()["items"] if of["nature"] == "bank"]
    assert named(app) == {"QR 7F3K": "QR 7F3K", "XK 4471": "XK"}  # as the payer is told: no long number

    # A note of a listed movement says who it was: the money is counted once, under that name.
    typed(app, "2026-01-09", "Lunch", "60.00", bank, None, "Corner stall")
    # One that no file lists, one that says nobody, and a move between own accounts.
    paid = typed(app, "2026-02-03", "Cash to a friend", "25.00", bank, None, "Robin Sample")
    typed(app, "2026-02-04", "Bus", "2.00", bank, None, None)
    typed(app, "2026-02-05", "Put aside", "10.00", bank, made(app, "Jar"), None)

    found = named(app)
    assert found == {
        "Lunch": "Corner stall",  # the line, which the note says what for
        "XK 4471": "XK",
        "Cash to a friend": "Robin Sample",
        "Bus": None,
        "Put aside": None,
    }
    one = transaction(app, paid)
    assert one["counterparty"] == "Robin Sample"
    assert [of["aspect"] for of in one["changes"]] == []  # it is part of what was typed, and no step taken on it


@pytest.mark.uc("UC-11")
def test_a_file_that_prints_no_currency_is_read_in_the_default_one(start, sign_in, work, model, read_files):
    model.says("Plain account of", UNSAID)
    model.judges = lambda payers: [{"index": of["index"], "category": "TO_CONFIRM", "why": "printed"} for of in payers]
    app = sign_in(start())
    work(**model.settings)
    assert app.get("/settings").json()["default_currency"] is None

    def currencies(name: str, number: str, row: str) -> set[str]:
        content = export("Plain account of", number, "2026-01-01", "2026-01-31", "100.00", "90.00", row)
        files = upload_all(app, read_files, {name: content})
        found = app.get("/source-rows", params={"file_id": files[name]["id"]}).json()["items"]
        lines = app.get("/transactions", params={"start": "2026-01-01", "end": "2026-01-31"}).json()["items"]
        memos = {of["text"] for of in found}
        return {moved["currency"] for of in lines if of["memo"] in memos for moved in of["moved"]}

    assert app.patch("/settings", json={"default_currency": "usd"}).json()["default_currency"] == "USD"
    assert currencies("first.csv", "111-000-111", "2026-01-05,AB STORE,-10.00") == {"USD"}
    assert app.get("/settings").json()["base_currency"] == "SGD"

    # Taken back, the base currency stands in again. What was uploaded before keeps what it was read in.
    assert app.patch("/settings", json={"default_currency": None}).json()["default_currency"] is None
    assert currencies("second.csv", "222-000-222", "2026-01-06,CD STORE,-10.00") == {"SGD"}
    moved = app.get("/transactions", params={"start": "2026-01-01", "end": "2026-01-31"}).json()["items"]
    assert {of["memo"]: of["moved"][0]["currency"] for of in moved} == {"AB STORE": "USD", "CD STORE": "SGD"}
    assert app.patch("/settings", json={"default_currency": "nothing"}).status_code == 422
