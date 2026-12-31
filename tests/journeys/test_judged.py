"""The model judges what the rules leave uncertain, and a trade noted by hand waits for its payment. Every name, number
and figure is invented."""

import time
from collections.abc import Callable
from decimal import Decimal

import pytest
from conftest import Breaks
from household_books import booked, report
from test_acceptance import (
    ACCOUNT,
    DECEMBER,
    JANUARY,
    a_model,
    expense,
    note,
    say,
    shape,
    spending,
    transaction,
    waiting,
)
from test_journal import bank_account
from test_receipts import photo, receipt
from test_to_confirm import export, upload_all

ALONE = {"Expense - Memberships": 4980, "Expense - To Confirm": 1000}  # the statement by itself
ATTACHED = {"Gym": 4980, "Expense - To Confirm": 1000}  # with the gym's line said by the note


def until(condition: Callable[[], object]) -> None:
    """Wait for the job that asks the model: it runs after the request or the file that brought it on."""
    deadline = time.monotonic() + 90
    while not condition():
        assert time.monotonic() < deadline
        time.sleep(0.2)


def sure_of(record: str, line: str, *, sure: bool = True) -> Callable[[list[dict]], list[dict]]:
    """A model that says of the record with these words that it is the line with those, and nothing of the others."""

    def matches(records: list[dict]) -> list[dict]:
        return [
            {
                "index": of["index"],
                "line": next((each["line"] for each in of["lines"] if each["text"] == line), None),
                "sure": sure,
                "why": "the same seller",
            }
            for of in records
            if of["record"]["text"] == record
        ]

    return matches


@pytest.fixture
def gym(start, sign_in, work, model, read_files):
    """The statements of December and January, and a note of the gym with another amount than the bank's."""
    a_model(model)
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, {"december.csv": DECEMBER, "january.csv": JANUARY})
    booked(app)
    paid_from, what_for = bank_account(app)["id"], expense(app, "Gym")

    def noted(memo: str = "Gym for the year", amount: str = "5000.00") -> str:
        return note(app, "2026-01-10", memo, amount, what_for, paid_from)

    return app, noted


@pytest.mark.uc("UC-26")
def test_a_note_that_the_model_is_sure_of_is_attached_marked_and_can_be_taken_apart(gym, model):
    app, noted = gym
    model.matches = sure_of("Gym for the year", "RIVERSIDE GYM")

    typed = noted()
    until(lambda: not waiting(app))

    bank = bank_account(app)["name"]
    lines = sorted([("Gym", "debit", 4980), (bank, "credit", 4980)])
    assert shape(app, typed) == ("2026-01-12", "Gym for the year", lines, ["RIVERSIDE GYM"], "")
    assert spending(app) == ATTACHED
    found = transaction(app, typed)
    assert (found["judged"], found["needs_look"]) == ("the same seller", True)
    (question,) = model.match_questions
    assert "Gym for the year" in question and "RIVERSIDE GYM" in question

    # Taken apart, it waits again: the model is not asked about these lines of it a second time.
    say(app, typed, aspect="alone")
    assert spending(app) == ALONE
    assert shape(app, typed)[-1] == "covered" and transaction(app, typed)["judged"] == ""
    noted("Towel", "12.00")
    until(lambda: len(model.match_questions) == 2)
    assert "Gym for the year" not in model.match_questions[1]
    assert spending(app) == ALONE


@pytest.mark.uc("UC-26")
def test_a_note_that_the_model_is_not_sure_of_waits_and_a_person_s_answer_beats_it(gym, model):
    app, noted = gym
    model.matches = sure_of("Gym for the year", "RIVERSIDE GYM", sure=False)

    typed = noted()
    until(lambda: model.match_questions)
    noted("Towel", "12.00")
    until(lambda: len(model.match_questions) == 2)

    assert "Gym for the year" not in model.match_questions[1]
    assert spending(app) == ALONE and shape(app, typed)[-1] == "covered"
    (point,) = [of for of in waiting(app) if of["transaction_id"] == typed]
    say(app, typed, aspect="pair", row_id=point["row_id"], same=True)
    assert spending(app) == ATTACHED
    assert transaction(app, typed)["judged"] == ""  # the person's word, not the model's


@pytest.mark.uc("UC-26")
def test_a_model_that_fails_pairs_nothing_and_is_asked_again(gym, model):
    app, noted = gym
    broken: list[list[dict]] = []
    model.matches = lambda records: broken.append(records) or Breaks("[")

    typed = noted()
    until(lambda: broken)

    assert spending(app) == ALONE and shape(app, typed)[-1] == "covered"
    model.matches = sure_of("Gym for the year", "RIVERSIDE GYM")
    noted("Towel", "12.00")
    until(lambda: spending(app) == ATTACHED)


@pytest.mark.uc("UC-12", "UC-26")
def test_a_receipt_of_another_amount_is_attached_by_the_model(start, sign_in, work, model, read_files):
    a_model(model)
    model.sees = lambda pictures: receipt("RIVERSIDE FITNESS", "2026-01-11", "4990.00")
    model.matches = sure_of("RIVERSIDE FITNESS", "RIVERSIDE GYM")
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, {"december.csv": DECEMBER, "january.csv": JANUARY})
    booked(app)

    upload_all(app, read_files, {"receipt.png": photo(300)})

    def of_receipts() -> list[dict]:
        return [of for of in app.get("/to-confirm").json()["items"] if of["kind"] == "receipt"]

    until(lambda: model.match_questions and not of_receipts())
    booked(app)
    (gym,) = [of for of in app.get("/transactions").json()["items"] if of["judged"]]
    assert (gym["rows"], Decimal(gym["moved"][0]["amount"]), gym["day"]) == (2, -4980, "2026-01-12")
    assert spending(app) == ALONE  # counted once, with the statement's amount


def buying(app, **change) -> str:
    said = {"symbol": "QZT", "side": "BUY", "day": "2026-01-14", "units": "4", "currency": "SGD"} | change
    sent = app.post("/trades", json=said)
    assert sent.status_code == 201, sent.text
    return sent.json()["id"]


def standing(app) -> tuple:
    """Net assets at the end of January, how many trades are to reconcile, and what the change of January is made of."""
    found = report(app, "overview", start_date="2026-01-01", end_date="2026-01-31")
    sheet = found["balance_sheet"]
    assert sheet["is_balanced"] and Decimal(sheet["equation_delta"]) == 0, sheet
    parts = {name: Decimal(value) for name, value in found["change_parts"].items()}
    change = Decimal(found["change_in_net_assets"])
    assert change == sum(value for name, value in parts.items() if name != "unexplained")
    cash = sum(Decimal(of["amount"]) for of in sheet["assets"] if of["name"] == bank_account(app)["name"])
    nonzero = {name: value for name, value in parts.items() if value}
    return Decimal(sheet["net_assets"]), cash, sheet["trades_to_reconcile"], nonzero


PAID = export(*ACCOUNT, "2026-01-01", "2026-01-31", "9000.00", "8798.50", "2026-01-15,BROKER QZT,-201.50")


@pytest.mark.uc("UC-33")
@pytest.mark.parametrize("answered_by", ["model", "person"])
def test_a_trade_without_a_price_counts_at_that_of_the_day_until_its_payment_matches(
    answered_by, start, sign_in, work, model, read_files, rates
):
    a_model(model)
    model.judges = lambda payers: [
        {"index": of["index"], "category": "INVESTMENT_TRADE" if "QZT" in of["text"] else "SALARY", "why": "printed"}
        for of in payers
    ]
    if answered_by == "model":
        model.matches = sure_of("bought 4 QZT (the amount is what that was worth the day before)", "BROKER QZT")
    # The close of the day before counts, not that of the day.
    rates.closes["QZT"], rates.currencies["QZT"] = {"2026-01-13": "50", "2026-01-14": "77"}, "SGD"
    app = sign_in(start(**rates.settings))
    work(**model.settings, **rates.settings)
    upload_all(app, read_files, {"december.csv": DECEMBER})
    booked(app)

    buying(app)
    (of,) = app.get("/trades").json()["items"]
    assert (Decimal(of["price"]), of["price_stated"], of["to_reconcile"], of["payment"]) == (50, False, True, None)
    # Worth what the day's price makes it, and no money moved: the change of net worth says so apart.
    assert standing(app) == (9200, 9000, 1, {"reconcile": 200})

    upload_all(app, read_files, {"january.csv": PAID})
    booked(app)
    if answered_by == "person":
        # A payment of another amount may be it: until that is answered, the trade counts nothing beside it.
        (of,) = app.get("/trades").json()["items"]
        assert (of["to_reconcile"], Decimal(of["payment"]["amount"])) == (True, Decimal("201.50"))
        assert standing(app) == (9000, Decimal("8798.50"), 1, {})
        said = {"entry_id": of["payment"]["entry_id"], "same": True}
        assert app.post(f"/trades/{of['id']}/payment", json=said).status_code == 204
    until(lambda: not app.get("/trades").json()["items"][0]["to_reconcile"])

    (of,) = app.get("/trades").json()["items"]
    assert Decimal(of["amount"]) == Decimal("201.50") == Decimal(of["payment"]["amount"])
    assert of["judged"] == ("the same seller" if answered_by == "model" else "")
    assert standing(app) == (9000, Decimal("8798.50"), 0, {})

    # Said not to be its payment, the trade stands on its own again, and the money bought something else.
    said = {"entry_id": of["payment"]["entry_id"], "same": False}
    assert app.post(f"/trades/{of['id']}/payment", json=said).status_code == 204
    assert standing(app) == (9200, Decimal("8798.50"), 1, {"reconcile": 200})


@pytest.mark.uc("UC-33")
def test_a_trade_of_which_no_price_is_known_asks_for_one(start, sign_in, rates):
    app = sign_in(start(**rates.settings))

    sent = app.post(
        "/trades", json={"symbol": "QZU", "side": "BUY", "day": "2026-01-14", "units": "1", "currency": "SGD"}
    )

    assert (sent.status_code, sent.json()["error_id"]) == (422, "unprocessable_entity"), sent.text
    assert app.get("/trades").json()["items"] == []
