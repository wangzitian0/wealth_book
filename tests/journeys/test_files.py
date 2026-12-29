"""What a person does with a file after it was read. Every name, amount and number is invented."""

import os
import signal
import threading
import time
from decimal import Decimal

import pytest
from household_books import booked, report
from test_csv import upload

MARCH = {"start_date": "2026-03-01", "end_date": "2026-03-31"}
SAVINGS = (
    b"Savings account of,111-222-333\n"
    b"From,2026-03-01,To,2026-03-31,Opening,1000.00,Closing,1450.00\n"
    b"Date,Details,Amount\n"
    b"2026-03-05,PAY ACME,500.00\n"
    b"2026-03-08,HAWKER STALL,-50.00\n"
)
JOINT = (
    b"Joint account of,444-555-666\n"
    b"From,2026-03-01,To,2026-03-31,Opening,300.00,Closing,220.00\n"
    b"Date,Details,Amount\n"
    b"2026-03-12,CITY POWER,-80.00\n"
)
LAYOUT = {
    "header_line": 2,
    "date": 0,
    "description": [1],
    "amount": 2,
    "positive_is": "in",
    "currency": "SGD",
    "account_cell": [0, 1],
    "balances": [
        {"kind": "opening", "cell": [1, 5], "date_cell": [1, 1]},
        {"kind": "closing", "cell": [1, 7], "date_cell": [1, 3]},
    ],
}
SAID = {"PAY ACME": "SALARY", "HAWKER STALL": "DINING", "CITY POWER": "UTILITIES"}


def judges(payers: list[dict]) -> list[dict]:
    return [{"index": payer["index"], "category": SAID[payer["text"]], "why": "as printed"} for payer in payers]


@pytest.fixture
def reader(model):
    model.judges = judges
    for name in ("Savings account of", "Joint account of"):
        model.says(name, LAYOUT)
    return model


def money(app) -> tuple[Decimal, Decimal, Decimal]:
    """March: income, expenses, and what the accounts hold at its end."""
    income = report(app, "income-statement", **MARCH)
    sheet = report(app, "balance-sheet", as_of_date=MARCH["end_date"])
    return tuple(map(Decimal, (income["total_income"], income["total_expenses"], sheet["total_assets"])))


def expenses(app) -> dict[str, Decimal]:
    return {line["name"]: Decimal(line["amount"]) for line in report(app, "income-statement", **MARCH)["expenses"]}


def nothing_of_it_is_left(app, file_id: str) -> None:
    for path in ("", "/content"):
        assert app.get(f"/files/{file_id}{path}").status_code == 404, path
    for path in ("/files", "/source-rows", "/file-headers", "/accounts", "/journal-entries", "/resolutions"):
        assert app.get(path).json() == {"items": []}, path
    assert money(app) == (0, 0, 0)


@pytest.mark.uc("UC-09")
def test_a_deleted_file_leaves_the_books_and_the_same_bytes_come_back(start, sign_in, work, reader):
    work(**reader.settings)
    app = sign_in(start(REGISTRATION_OPEN="true"))
    first = upload(app, "savings.csv", SAVINGS)
    booked(app)
    assert money(app) == (500, 50, 1450)

    # The same bytes while the file is there: refused, under any name.
    again = app.post("/files", files={"file": ("another name.csv", SAVINGS)})
    assert (again.status_code, again.json()["error_id"]) == (409, "conflict")

    # A person says what one row was.
    rows = app.get("/source-rows").json()["items"]
    hawker = next(row["id"] for row in rows if row["text"] == "HAWKER STALL")
    assert app.put("/judgements", json={"row_id": hawker, "category": "TRAVEL"}).status_code == 204
    said = expenses(app)
    assert said == {"Expense - Travel": 50}

    other = sign_in(start(REGISTRATION_OPEN="true"), "other@example.com")
    assert other.delete(f"/files/{first}").status_code == 404
    assert app.delete(f"/files/{first}").status_code == 204
    nothing_of_it_is_left(app, first)
    assert app.delete(f"/files/{first}").status_code == 404
    assert app.put("/judgements", json={"row_id": hawker, "category": "DINING"}).status_code == 404

    # As if it had never been deleted, and what the person said holds.
    second = upload(app, "savings.csv", SAVINGS)
    assert second != first
    booked(app)
    assert [item["id"] for item in app.get("/files").json()["items"]] == [second]
    assert money(app) == (500, 50, 1450)
    assert expenses(app) == said


def read_again(app, file_id: str) -> dict:
    """Ask for a new reading and wait until the file is read, or could not be."""
    assert app.post(f"/files/{file_id}/reading").status_code == 202
    deadline = time.monotonic() + 90
    while True:
        item = app.get(f"/files/{file_id}").json()
        if item["stage"] == "failed" or (item["stage"] == "read" and item["booked"]):
            return item
        assert time.monotonic() < deadline, item
        time.sleep(0.2)


@pytest.mark.uc("UC-16")
def test_a_file_that_failed_or_was_read_wrongly_is_read_again(start, sign_in, work, model, read_files):
    model.judges = judges
    worker = work()  # no model is set up: the file cannot be read
    app = sign_in(start(REGISTRATION_OPEN="true"))
    file_id = upload(app, "savings.csv", SAVINGS)
    needs_a_model = "This file needs an AI model to be read, and none is set up."
    assert read_files(app)["savings.csv"]["reason"] == needs_a_model

    # The same bytes again are still a conflict: the file is there, and is read again instead.
    assert app.post("/files", files={"file": ("savings.csv", SAVINGS)}).status_code == 409
    other = sign_in(start(REGISTRATION_OPEN="true"), "other@example.com")
    assert other.post(f"/files/{file_id}/reading").status_code == 404
    # Without the job queue nothing changes.
    cut_off = start(PREFECT_API_URL="http://127.0.0.1:1/api")
    cut_off.headers["Authorization"] = app.headers["Authorization"]
    before = app.get(f"/files/{file_id}").json()
    assert cut_off.post(f"/files/{file_id}/reading").status_code == 503
    assert app.get(f"/files/{file_id}").json()["reason"] == before["reason"]
    assert app.get(f"/files/{file_id}").json()["stage"] == "failed"

    # A model that says the wrong way round what a positive amount is: the file is read, and read wrongly.
    work.stop(worker)
    model.says("Savings account of", LAYOUT | {"positive_is": "out", "balances": []})
    work(**model.settings)
    item = read_again(app, file_id)
    assert (item["stage"], item["reason"]) == ("read", None)
    assert money(app)[:2] == (50, 500)  # money in and out the wrong way round

    model.replies.clear()
    model.says("Savings account of", LAYOUT)
    assert read_again(app, file_id)["reason"] is None
    assert money(app) == (500, 50, 1450)
    assert len(app.get("/source-rows").json()["items"]) == 2  # the new reading takes the place of the old one

    # A second reading that fails leaves what was read in the books, and says so.
    model.replies.clear()
    item = read_again(app, file_id)
    assert (item["stage"], item["reason"]) == (
        "read",
        "Reading this file again failed, and what was read before stays in the books. "
        "The AI model gave an answer that cannot be used.",
    )
    assert money(app) == (500, 50, 1450)
    assert [of["name"] for of in app.get("/files").json()["items"]] == ["savings.csv"]


def test_a_file_that_waits_to_be_read_is_not_queued_twice(start, sign_in):
    app = sign_in(start())  # no worker runs
    file_id = upload(app, "savings.csv", SAVINGS)
    refused = app.post(f"/files/{file_id}/reading")
    assert (refused.status_code, refused.json()["error_id"]) == (409, "conflict")
    assert app.delete(f"/files/{file_id}").status_code == 204
    assert app.post(f"/files/{file_id}/reading").status_code == 404


def kill(worker) -> None:
    """End a worker and its jobs at once, as a machine does that runs out of memory or loses power."""
    os.killpg(worker.pid, signal.SIGKILL)
    worker.wait(timeout=30)


def until(condition) -> None:
    deadline = time.monotonic() + 60
    while not condition():
        assert time.monotonic() < deadline
        time.sleep(0.1)


def test_a_file_that_a_killed_worker_was_reading_is_read_by_the_next_one(start, sign_in, work, reader):
    reader.holds = 1  # the first answer never comes
    app = sign_in(start())
    first = work(**reader.settings)
    upload(app, "savings.csv", SAVINGS)
    until(lambda: reader.prompts)
    kill(first)
    assert app.get("/files").json()["items"][0]["stage"] == "reading"

    work(**reader.settings)
    booked(app)  # nobody did anything
    assert money(app) == (500, 50, 1450)


def test_a_file_that_a_killed_worker_had_read_and_not_booked_is_booked_by_the_next_one(start, sign_in, work, reader):
    released, asked = threading.Event(), []

    def judges_late(payers):
        asked.append(payers)
        released.wait(60)
        return judges(payers)

    reader.judges = judges_late
    app = sign_in(start())
    first = work(**reader.settings)
    upload(app, "savings.csv", SAVINGS)
    until(lambda: asked)  # the file is read, and the books ask who the payers are
    kill(first)
    item = app.get("/files").json()["items"][0]
    assert (item["stage"], item["booked"]) == ("read", False)

    released.set()
    work(**reader.settings)
    booked(app)
    assert money(app) == (500, 50, 1450)
    assert len(reader.prompts) == 1  # it is not read again


def test_deleting_one_of_two_files_keeps_the_other(start, sign_in, work, reader):
    work(**reader.settings)
    app = sign_in(start())
    savings = upload(app, "savings.csv", SAVINGS)
    upload(app, "joint.csv", JOINT)
    booked(app)
    assert money(app) == (500, 130, 1670)

    assert app.delete(f"/files/{savings}").status_code == 204
    assert money(app) == (0, 80, 220)
    assert [item["name"] for item in app.get("/files").json()["items"]] == ["joint.csv"]


def test_a_file_deleted_while_it_is_read_adds_nothing(start, sign_in, work, reader):
    reader.holds = 1  # the answer about the first file does not come until it is released
    work(**reader.settings)
    app = sign_in(start())
    savings = upload(app, "savings.csv", SAVINGS)
    deadline = time.monotonic() + 60
    while not reader.prompts:
        assert time.monotonic() < deadline
        time.sleep(0.1)
    upload(app, "joint.csv", JOINT)
    assert app.delete(f"/files/{savings}").status_code == 204

    booked(app)  # the file that stays is read while the deleted one still is
    reader.released.set()
    # When the last read ends, the payers of the file that stays are asked about.
    deadline = time.monotonic() + 90
    while expenses(app) != {"Expense - Utilities": 80}:
        assert time.monotonic() < deadline, expenses(app)
        time.sleep(0.2)
    assert money(app) == (0, 80, 220)
    assert [item["name"] for item in app.get("/files").json()["items"]] == ["joint.csv"]
    assert {row["text"] for row in app.get("/source-rows").json()["items"]} == {"CITY POWER"}
