"""What a person does with a file after it was read. Every name, amount and number is invented."""

import io
import os
import signal
import threading
import time
from decimal import Decimal

import pypdfium2
import pytest
from household_books import booked, report
from reportlab.lib.pdfencrypt import StandardEncryption
from reportlab.pdfgen.canvas import Canvas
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
    assert app.put("/judgements", json={"items": [{"row_id": hawker, "category": "TRAVEL"}]}).status_code == 204
    said = expenses(app)
    assert said == {"Expense - Travel": 50}

    other = sign_in(start(REGISTRATION_OPEN="true"), "other@example.com")
    assert other.delete(f"/files/{first}").status_code == 404
    assert app.delete(f"/files/{first}").status_code == 204
    nothing_of_it_is_left(app, first)
    assert app.delete(f"/files/{first}").status_code == 404
    assert app.put("/judgements", json={"items": [{"row_id": hawker, "category": "DINING"}]}).status_code == 404

    # As if it had never been deleted, and what the person said holds.
    second = upload(app, "savings.csv", SAVINGS)
    assert second == first  # the deleted file is back: no second record, and none left under the deleted ones
    booked(app)
    assert [item["id"] for item in app.get("/files").json()["items"]] == [second]
    assert app.get("/files", params={"deleted": True}).json() == {"items": []}
    assert app.post(f"/files/{second}/restore").status_code == 204
    assert money(app) == (500, 50, 1450)
    assert expenses(app) == said


def test_a_deleted_file_that_was_never_read_is_read_when_it_is_uploaded_again(start, sign_in, work, reader, read_files):
    work(**reader.settings)
    app = sign_in(start())
    broken = b"%PDF-1.4 and nothing more"
    first = upload(app, "broken.pdf", broken)
    read_files(app)
    assert app.delete(f"/files/{first}").status_code == 204
    assert upload(app, "broken.pdf", broken) == first
    assert read_files(app)["broken.pdf"]["stage"] == "failed"
    assert app.get("/files", params={"deleted": True}).json() == {"items": []}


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


def locked_statement(password: str) -> bytes:
    """A PDF that opens only with the password. What it prints, the stand-in model answers."""
    out = io.BytesIO()
    canvas = Canvas(out, encrypt=StandardEncryption(password, "the owner's own", strength=128))
    canvas.drawString(72, 720, "Statement of account 111-222-333")
    canvas.showPage()
    canvas.save()
    return out.getvalue()


PRINTED = {
    "institution": "Sample Bank",
    "period_start": "2026-03-01",
    "period_end": "2026-03-31",
    "accounts": [
        {
            "account_number": "111-222-333",
            "currency": "SGD",
            "opening_balance": "1000.00",
            "closing_balance": "1450.00",
            "transactions": [
                {"date": "2026-03-05", "description": "PAY ACME", "amount": "500.00", "direction": "IN"},
                {"date": "2026-03-08", "description": "HAWKER STALL", "amount": "50.00", "direction": "OUT"},
            ],
        }
    ],
}


# An export that names no account and no currency and prints no balance.
APRIL = b"Date,Details,Amount\n2026-04-05,APRIL BOOKSHOP,30.00\n"
APRIL_LAYOUT = {"header_line": 0, "date": 0, "description": [1], "amount": 2, "positive_is": "in"}
SPENT = "A positive amount in this file is money that was spent."


def read_with(app, file_id: str, **said) -> None:
    assert app.post(f"/files/{file_id}/reading", json=said).status_code == 202


def accounts(app) -> dict[str, tuple[str, set[str]]]:
    """The accounts that files are of, by name: the currency and the files of each."""
    names = {item["id"]: item["name"] for item in app.get("/files").json()["items"]}
    return {
        account["name"]: (account["currency"], {names[file_id] for file_id in account["file_ids"]})
        for account in app.get("/accounts").json()["items"]
        if account["file_ids"]
    }


def account_of(app, name: str) -> str:
    """The id of the account that the file is of."""
    file_id = next(item["id"] for item in app.get("/files").json()["items"] if item["name"] == name)
    return next(item["id"] for item in app.get("/accounts").json()["items"] if file_id in item["file_ids"])


@pytest.mark.uc("UC-10")
def test_a_file_that_was_read_wrongly_is_read_again_with_words_that_help(start, sign_in, work, reader):
    reader.says("APRIL BOOKSHOP", APRIL_LAYOUT)
    reader.judges = lambda payers: [{"index": each["index"], "category": "SHOPPING", "why": "-"} for each in payers]
    work(**reader.settings)
    app = sign_in(start())
    file_id = upload(app, "april.csv", APRIL)
    booked(app)
    [row] = app.get("/source-rows").json()["items"]
    assert row["direction"] == "in"  # the model took it for money that came in

    # The stand-in model reads the column as money out when the prompt holds what the person says.
    reader.replies.insert(0, (SPENT, {**APRIL_LAYOUT, "positive_is": "out"}))
    read_with(app, file_id, note=SPENT)
    booked(app)
    [row] = app.get("/source-rows").json()["items"]
    assert row["direction"] == "out"

    # What was said holds for the next reading too, until the person takes it back.
    read_with(app, file_id)
    booked(app)
    assert app.get("/source-rows").json()["items"][0]["direction"] == "out"
    read_with(app, file_id, note=None)
    booked(app)
    assert app.get("/source-rows").json()["items"][0]["direction"] == "in"
    assert SPENT not in reader.prompts[-1]


@pytest.mark.uc("UC-10", "UC-16")
def test_a_person_says_which_account_a_file_is_of(start, sign_in, work, reader):
    reader.says("APRIL BOOKSHOP", APRIL_LAYOUT)
    reader.says("MAY BOOKSHOP", APRIL_LAYOUT)
    reader.judges = lambda payers: [{"index": each["index"], "category": "SHOPPING", "why": "-"} for each in payers]
    work(**reader.settings)
    app = sign_in(start(REGISTRATION_OPEN="true"))
    upload(app, "savings.csv", SAVINGS)
    upload(app, "joint.csv", JOINT)
    file_id = upload(app, "april.csv", APRIL)
    booked(app)
    found = accounts(app)
    assert len(found) == 3  # nothing in the April export says which of the two it is of
    joint = account_of(app, "joint.csv")

    other = sign_in(start(REGISTRATION_OPEN="true"), "other@example.com")
    assert other.post(f"/files/{file_id}/reading", json={"account_id": joint}).status_code == 404
    unknown = app.post(f"/files/{file_id}/reading", json={"account_id": file_id})
    assert (unknown.status_code, unknown.json()["detail"]) == (404, "Account not found")

    read_with(app, file_id, account_id=joint)
    booked(app)
    assert [files for _, files in accounts(app).values() if "april.csv" in files] == [{"joint.csv", "april.csv"}]
    assert len(accounts(app)) == 2

    # Said with the upload.
    savings = account_of(app, "savings.csv")
    may = {"file": ("may.csv", APRIL.replace(b"2026-04-05,APRIL", b"2026-05-05,MAY"))}
    assert app.post("/files", files=may, data={"account_id": savings}).status_code == 201
    booked(app)
    assert sorted(sorted(files) for _, files in accounts(app).values()) == [
        ["april.csv", "joint.csv"],
        ["may.csv", "savings.csv"],
    ]

    # Taken back.
    read_with(app, file_id, account_id=None)
    booked(app)
    assert {"april.csv"} in [files for _, files in accounts(app).values()]


@pytest.mark.uc("UC-10")
def test_a_person_says_the_currency_of_a_file_that_names_none(start, sign_in, work, reader):
    reader.says("APRIL BOOKSHOP", APRIL_LAYOUT)
    work(**reader.settings)
    app = sign_in(start())
    wrong = app.post("/files", files={"file": ("april.csv", APRIL)}, data={"currency": "XYZ"})
    assert (wrong.status_code, wrong.json()["detail"]) == (422, "That is not a currency code.")
    assert app.get("/files").json() == {"items": []}

    assert app.post("/files", files={"file": ("april.csv", APRIL)}, data={"currency": "usd"}).status_code == 201
    booked(app)
    [item] = app.get("/files").json()["items"]
    assert app.get("/source-rows").json()["items"][0]["currency"] == "USD"
    assert [currency for currency, _ in accounts(app).values()] == ["USD"]

    read_with(app, item["id"], currency="EUR")
    booked(app)
    assert app.get("/source-rows").json()["items"][0]["currency"] == "EUR"
    assert [currency for currency, _ in accounts(app).values()] == ["EUR"]


@pytest.mark.uc("UC-16")
def test_a_locked_pdf_is_read_with_its_password(start, sign_in, work, reader, read_files, tmp_path):
    reader.sees = lambda pictures: PRINTED
    work(**reader.settings)
    app = sign_in(start(REGISTRATION_OPEN="true"))
    password = "s3same open"
    content = locked_statement(password)
    file_id = upload(app, "locked.pdf", content)
    item = read_files(app)["locked.pdf"]
    assert (item["stage"], item["reason"], item["locked"]) == ("failed", "This PDF is locked with a password.", True)

    other = sign_in(start(REGISTRATION_OPEN="true"), "other@example.com")
    assert other.post(f"/files/{file_id}/password", json={"password": password}).status_code == 404
    wrong = app.post(f"/files/{file_id}/password", json={"password": "not it"})
    assert (wrong.status_code, wrong.json()["detail"]) == (422, "That password does not open this file.")
    now = app.get(f"/files/{file_id}").json()
    assert (now["stage"], now["reason"], now["locked"]) == (item["stage"], item["reason"], True)

    assert app.post(f"/files/{file_id}/password", json={"password": password}).status_code == 202
    booked(app)
    assert money(app) == (500, 50, 1450)
    assert app.get(f"/files/{file_id}").json()["locked"] is False
    opened = app.get(f"/files/{file_id}/content").content
    assert opened != content and len(pypdfium2.PdfDocument(opened)) == 1  # it opens without a password now
    assert app.post("/files", files={"file": ("locked.pdf", content)}).status_code == 409
    again = app.post(f"/files/{file_id}/password", json={"password": password})
    assert (again.status_code, again.json()["detail"]) == (422, "This file is not waiting for a password.")
    assert all(password not in log.read_text(errors="replace") for log in tmp_path.glob("*.log"))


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


# The export of the last weeks of March of the same account: it lists the payment of March 8 again, and its balances
# are the ones that the month prints. The joint one prints 10.00 more than its rows reach.
SAVINGS_LATE = (
    b"Savings account of,111-222-333\n"
    b"From,2026-03-08,To,2026-03-31,Opening,1500.00,Closing,1450.00\n"
    b"Date,Details,Amount\n"
    b"2026-03-08,HAWKER STALL,-50.00\n"
)
JOINT_OFF = JOINT.replace(b"Closing,220.00", b"Closing,230.00")


@pytest.mark.uc("UC-11")
def test_one_file_says_what_was_read_from_it_and_its_entries_lead_back(start, sign_in, work, reader, read_files):
    reader.says("APRIL BOOKSHOP", APRIL_LAYOUT)
    reader.judges = lambda payers: [{"index": each["index"], "category": "SHOPPING", "why": "-"} for each in payers]
    work(**reader.settings)
    app = sign_in(start(REGISTRATION_OPEN="true"))
    savings = upload(app, "savings.csv", SAVINGS)
    late = upload(app, "late.csv", SAVINGS_LATE)
    joint = upload(app, "joint.csv", JOINT_OFF)
    april = upload(app, "april.csv", APRIL)
    booked(app)

    def said(path: str, file_id: str) -> list[dict]:
        found = app.get(path, params={"file_id": file_id})
        assert found.status_code == 200, found.text
        return found.json()["items"]

    [header] = said("/file-headers", savings)
    assert (header["account"], header["start"], header["end"]) == ("2333", "2026-03-01", "2026-03-31")
    assert header["book_account"] == "2333"
    assert [(of["kind"], of["amount"]) for of in header["balances"]] == [
        ("closing", "1450.0000"),
        ("opening", "1000.0000"),
    ]
    assert [of["difference"] for of in header["checks"]] == ["0.0000"]
    assert [row["text"] for row in said("/source-rows", savings)] == ["PAY ACME", "HAWKER STALL"]
    assert [of["difference"] for of in said("/file-headers", joint)[0]["checks"]] == ["10.0000"]
    # Without a printed balance the period is that of the rows, and nothing is checked.
    [header] = said("/file-headers", april)
    assert (header["start"], header["end"], header["balances"], header["checks"]) == (
        "2026-04-05",
        "2026-04-05",
        [],
        [],
    )

    # Each entry that came from files names them: one that two files list names both.
    def files_of() -> dict[tuple[str, str], set[str]]:
        entries = app.get("/journal-entries").json()["items"]
        return {(of["day"], of["memo"]): {file["name"] for file in of["files"]} for of in entries}

    found = files_of()
    assert found["2026-03-08", "HAWKER STALL"] == {"savings.csv", "late.csv"}
    assert found["2026-03-05", "PAY ACME"] == {"savings.csv"}
    assert found["2026-03-31", "Unexplained on a statement"] == {"joint.csv"}
    ids = {file["id"] for of in app.get("/journal-entries").json()["items"] for file in of["files"]}
    assert ids == {savings, late, joint, april}

    # A typed entry that no row stands for names no file.
    account = next(of["id"] for of in app.get("/accounts").json()["items"] if of["name"] == "2333")
    other = next(of["id"] for of in app.get("/accounts").json()["items"] if of["type"] == "expense")
    lines = [
        {"account_id": other, "direction": "debit", "amount": "7"},
        {"account_id": account, "direction": "credit", "amount": "7"},
    ]
    typed = {"day": "2026-05-20", "memo": "Cash to a friend", "lines": lines}  # no file covers May
    assert app.post("/journal-entries", json=typed).status_code == 201
    assert files_of()["2026-05-20", "Cash to a friend"] == set()

    # A file that could not be read says why, holds nothing, and is given back as it was sent.
    content = b"%PDF-1.4 and nothing more"
    broken = upload(app, "broken.pdf", content)
    assert read_files(app)["broken.pdf"]["reason"]
    assert said("/file-headers", broken) == said("/source-rows", broken) == []
    assert app.get(f"/files/{broken}/content").content == content

    stranger = sign_in(start(REGISTRATION_OPEN="true"), "other@example.com")
    for path in ("/file-headers", "/source-rows"):
        assert stranger.get(path, params={"file_id": savings}).json() == {"items": []}
    assert stranger.get(f"/files/{broken}/content").status_code == 404
