"""What a person does with a file after it was read. Every name, amount and number is invented."""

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
