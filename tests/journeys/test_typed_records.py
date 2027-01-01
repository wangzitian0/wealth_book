"""What a person typed, a note, a receipt or an added thing, beside the statements and the closes: which amount, rate
and account count. The statements and the closes are invented; every figure is their arithmetic."""

from decimal import Decimal

import pytest
from household_books import report
from test_file_page import judged_as
from test_foreign_money import close
from test_to_confirm import LAYOUT, export, upload_all

SAID = {"HOME LOAN PRINCIPAL": "LOAN_PRINCIPAL", "CORNER KIOSK": "DINING"}
JANUARY = {"start_date": "2026-01-01", "end_date": "2026-01-31"}
BANK = export(
    "Everyday account of", "555-000-111", "2026-01-01", "2026-01-31", "10000.00", "7000.00",
    "2026-01-20,HOME LOAN PRINCIPAL,-3000.00",
)  # fmt: skip
OTHER = export("Spare account of", "555-000-222", "2026-01-01", "2026-01-31", "500.00", "440.00",
               "2026-01-09,CORNER KIOSK,-60.00")  # fmt: skip


@pytest.fixture
def books(start, sign_in, work, model, read_files, rates):
    def build(files: dict[str, bytes], **said):
        for name in ("Everyday account of", "Spare account of"):
            model.says(name, LAYOUT | {"currency": "SGD"})
        model.judges = judged_as(said)
        app = sign_in(start(**rates.settings))
        work(**model.settings, **rates.settings)
        if files:
            upload_all(app, read_files, files)
        return app

    return build


def made(app, name: str, type_: str = "asset", currency: str = "SGD", **more) -> str:
    sent = app.post("/accounts", json={"name": name, "type": type_, "currency": currency, **more})
    assert sent.status_code == 201, sent.text
    return sent.json()["id"]


def account(app, ending: str) -> str:
    return next(of["id"] for of in app.get("/accounts").json()["items"] if of["name"].endswith(ending))


def lines(out_of: str, into: str, amount: str) -> list[dict]:
    return [
        {"account_id": into, "direction": "debit", "amount": amount},
        {"account_id": out_of, "direction": "credit", "amount": amount},
    ]


def note(app, day: str, memo: str, amount: str, out_of: str, into: str) -> str:
    sent = app.post("/journal-entries", json={"day": day, "memo": memo, "lines": lines(out_of, into, amount)})
    assert sent.status_code == 201, sent.text
    return sent.json()["id"]


def say(app, transaction_id: str, **said) -> None:
    sent = app.post(f"/transactions/{transaction_id}/words", json=said)
    assert sent.status_code == 204, sent.text


def holds(app, day: str = "2026-01-31") -> dict[str, Decimal]:
    sheet = report(app, "balance-sheet", as_of_date=day)
    assert sheet["is_balanced"], sheet
    return {of["name"]: Decimal(of["amount"]) for of in (*sheet["assets"], *sheet["liabilities"])}


def spent(app) -> Decimal:
    return Decimal(report(app, "income-statement", **JANUARY)["total_expenses"])


def waiting(app) -> list[dict]:
    return [of for of in app.get("/to-confirm").json()["items"] if of["kind"] == "note"]


@pytest.mark.uc("UC-30")
def test_a_typed_foreign_amount_follows_the_close_of_its_day_unless_its_rate_was_typed(books):
    app = books({})
    wallet, food = made(app, "Wallet", currency="USD"), made(app, "Food", "expense", "USD")
    close(app, "USD", "2026-01-09", "1.3")  # there when the notes are typed
    note(app, "2026-01-10", "Noodles", "100.00", wallet, food)
    pinned = [line | {"rate": "2"} for line in lines(wallet, food, "10.00")]
    sent = app.post("/journal-entries", json={"day": "2026-01-10", "memo": "Tea", "lines": pinned})
    assert sent.status_code == 201, sent.text
    assert spent(app) == 130 + 20

    close(app, "USD", "2026-01-09", "1.5")  # a corrected close moves what has no rate of its own
    assert spent(app) == 150 + 20


@pytest.mark.uc("UC-12", "UC-52")
def test_a_typed_receipt_says_the_amount_of_a_note_and_never_of_a_statement_line(books):
    app = books({"bank.csv": BANK}, **SAID)
    wallet, food = made(app, "Wallet"), made(app, "Food", "expense")
    typed = note(app, "2026-01-10", "Noodles", "30.00", wallet, food)

    say(app, typed, aspect="remark", kind="receipt", text="Two bowls", amount="36")

    assert spent(app) == 36
    act = app.get(f"/transactions/{typed}").json()["changes"][-1]
    assert act["aspect"] == "remark"
    assert app.post(f"/transactions/{typed}/undo", json={"act": act["id"]}).status_code == 204
    assert spent(app) == 30
    say(app, typed, aspect="amount", amount="32")  # a correction is stronger than a receipt
    say(app, typed, aspect="remark", kind="receipt", text="Two bowls", amount="36")
    assert spent(app) == 32

    listed = app.get("/transactions", params=JANUARY).json()["items"]
    (line,) = [of["id"] for of in listed if "PRINCIPAL" in of["memo"]]
    say(app, line, aspect="remark", kind="receipt", text="Slip", amount="2999")
    assert holds(app)["0111"] == 7000


@pytest.mark.uc("UC-26")
def test_a_waiting_note_is_moved_to_the_account_whose_statement_lists_it(books):
    app = books({"bank.csv": BANK, "other.csv": OTHER}, **SAID)
    food = made(app, "Food", "expense")
    typed = note(app, "2026-01-12", "Kiosk", "60.00", account(app, "0111"), food)
    (asked,) = waiting(app)
    assert (asked["reason"], asked["transaction_id"]) == ("elsewhere", typed)

    say(app, typed, aspect="account", account_id=account(app, "0222"))

    assert waiting(app) == [] and holds(app)["0222"] == 440 and spent(app) == 60
    one = app.get(f"/transactions/{typed}").json()
    assert [of["aspect"] for of in one["changes"]] == ["account"] and len(one["evidence"]) == 1
    assert app.post(f"/transactions/{typed}/undo", json={"act": one["changes"][0]["id"]}).status_code == 204
    assert [of["transaction_id"] for of in waiting(app)] == [typed]


@pytest.mark.uc("UC-26")
def test_an_added_thing_that_waits_is_moved_to_the_account_that_paid_it(books):
    app = books({"bank.csv": BANK, "other.csv": OTHER}, **SAID)
    body = {"kind": "car", "name": "Scooter", "currency": "SGD", "day": "2026-01-09", "quantity": "1"}
    sent = app.post("/assets", json=body | {"price": "60", "paid_from": account(app, "0111")})
    assert sent.status_code == 201, sent.text
    (asked,) = waiting(app)

    say(app, asked["transaction_id"], aspect="account", account_id=account(app, "0222"))

    assert waiting(app) == []
    assert (holds(app)["0222"], holds(app)["Scooter"]) == (440, 60)


@pytest.mark.uc("UC-12")
def test_the_preview_says_that_a_note_is_exactly_what_a_gap_lacks(books):
    app = books({"short.csv": export("Everyday account of", "555-000-111", "2026-01-01", "2026-01-31",
                                     "100.00", "70.00", "2026-01-05,CORNER KIOSK,-10.00")})  # fmt: skip
    bank, food = account(app, "0111"), made(app, "Food", "expense")

    def foreseen(amount: str) -> tuple[str, str]:
        tried = {"day": "2026-01-10", "lines": lines(bank, food, amount)}
        sent = app.post("/journal-entries/preview", json=tried)
        assert sent.status_code == 200, sent.text
        return sent.json()["outcome"], sent.json()["why"]

    assert foreseen("20.00") == ("counted", "fills")
    assert foreseen("5.00") == ("waits", "covered")


@pytest.mark.uc("UC-26")
def test_the_principal_of_a_loan_reaches_the_loan_account_that_a_person_made_once(books):
    app = books({"bank.csv": BANK}, **SAID)
    loan = made(app, "Home loan", "liability")
    opening = {"day": "2026-01-01", "balances": {loan: "200000"}}
    assert app.put("/accounts/opening-balances", json=opening).status_code == 204
    total = {"account_id": loan, "first_month": "2026-01", "last_month": "2026-01", "change": "-3000"}
    assert app.post("/noted-totals", json=total).status_code == 201
    named = app.get("/categories").json()["items"]
    assert next(of for of in named if of["code"] == "LOAN_PRINCIPAL")["accounts"] == ["Home loan"]
    listed = app.get("/transactions", params=JANUARY).json()["items"]
    (line,) = [of["id"] for of in listed if "PRINCIPAL" in of["memo"]]

    say(app, line, aspect="category", category="LOAN_PRINCIPAL", account="Home loan")

    found = holds(app)
    assert found["Home loan"] == 197000 and "Loans Payable" not in found, found
    assert [of["unexplained"] for of in app.get("/noted-totals").json()["items"]] == ["0"]
    # A rename keeps what was said.
    assert app.patch(f"/accounts/{loan}", json={"name": "Flat loan"}).status_code == 204
    assert holds(app)["Flat loan"] == 197000


@pytest.mark.uc("UC-40")
def test_a_bucket_lacks_a_statement_only_where_one_is_expected_and_missing(books):
    app = books({})
    cash, food = made(app, "Wallet", nature="CASH"), made(app, "Meals", "expense")
    note(app, "2026-02-03", "Lunch", "12.00", cash, food)
    days = {"start_date": "2026-01-01", "end_date": "2026-04-30"}

    def months() -> list[tuple]:
        points = report(app, "series", by="month", **days)["points"]
        return [(of["begun"], of["no_statement"], of["typed_value"]) for of in points]

    # Typed records alone: no statement was ever expected, so none is missing.
    assert months() == [(False, False, False), (True, False, False), (True, False, False), (True, False, False)]


@pytest.mark.uc("UC-40")
def test_beside_files_a_typed_record_fills_the_month_that_has_no_statement(books):
    app = books({"bank.csv": BANK}, **SAID)
    bank, food = account(app, "0111"), made(app, "Meals", "expense")
    note(app, "2026-03-05", "Lunch", "12.00", bank, food)
    body = {"kind": "property", "name": "Quay unit", "currency": "SGD", "quantity": "1", "price": "500"}
    added = app.post("/assets", json=body | {"day": "2026-04-10"})
    assert added.status_code == 201, added.text
    said = {"kind": "property_value", "name": "Quay unit", "currency": "SGD", "day": "2026-05-20", "value": "600"}
    sent = app.put("/valuations", json=said)
    assert sent.status_code == 204, sent.text
    points = report(app, "series", by="month", start_date="2025-12-01", end_date="2026-05-31")["points"]
    # Nothing is expected before the first file. February has no file and nothing typed, March has a note and April an
    # added thing. May has a typed value alone, which makes a balance of it solid and says nothing of what moved.
    assert [(of["begun"], of["no_statement"], of["typed_value"]) for of in points] == [
        (False, False, False),
        (True, False, False),
        (True, True, False),
        (True, False, False),
        (True, False, False),
        (True, True, True),
    ]
    assert [Decimal(of["expenses"]) for of in points] == [0, 0, 0, 12, 0, 0]  # the repayment of a loan is no spending
