"""What the Record one, Files, Rows, Assets and Export pages and the price switch rest on. Every name, number and
amount is invented."""

import io
import json
import time
import zipfile
from decimal import Decimal

from household_books import booked, report
from test_csv import upload
from test_holdings import EXPORT
from test_prices import BROKER, BURR, held, net_worth
from test_to_confirm import DOLLARS, JANUARY, a_model_of_these_files, upload_all


def money_account(app) -> str:
    (found,) = (of for of in app.get("/accounts").json()["items"] if of["file_ids"] and of["currency"] == "SGD")
    return found["id"]


def note(account: str, day: str, amount: str, **more) -> dict:
    """Money that left the account, with what it was for still to say: what the Record one page sends."""
    lines = [
        {"account_id": account, "direction": "credit", "amount": amount},
        {"account_id": None, "direction": "debit", "amount": amount},
    ]
    return {"day": day, "lines": lines, **more}


def foreseen(app, body: dict) -> dict:
    found = app.post("/journal-entries/preview", json=body)
    assert found.status_code == 200, found.text
    return found.json()


def rows_said(app) -> list[tuple]:
    """Each row of every file: its file, who is on the other side, its account and whether it counts."""
    names = {of["id"]: of["name"] for of in app.get("/files").json()["items"]}
    found = app.get("/book-rows")
    assert found.status_code == 200, found.text
    return sorted(
        (names[of["file_id"]], of["counterparty"], of["own_account"], of["state"]) for of in found.json()["items"]
    )


def transactions(app) -> list[dict]:
    return app.get("/transactions", params={"limit": 500}).json()["items"]


def test_a_note_is_foreseen_as_the_books_then_take_it(start, sign_in, work, model, read_files):
    a_model_of_these_files(model)
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, {"january.csv": JANUARY})
    account = money_account(app)
    before = transactions(app)

    # A line of the statement, a day later than it: the note only says what that money was for.
    same = note(account, "2026-01-10", "40")
    found = foreseen(app, same)
    assert (found["outcome"], found["why"]) == ("line", "")
    line = found["line"]
    assert (line["file_name"], line["day"], line["text"], line["money_in"]) == (
        "january.csv",
        "2026-01-09",
        "QR 7F3K",
        False,
    )
    assert (Decimal(line["amount"]), line["currency"]) == (40, "SGD")
    # Of a month alone, any line of the month with that amount.
    assert foreseen(app, note(account, "2026-01-01", "90", month_only=True))["line"]["text"] == "XK 4471"
    # The statement lists all the money of January, and none is this: it would wait.
    assert foreseen(app, note(account, "2026-01-20", "12")) == {"outcome": "waits", "why": "covered", "line": None}
    # No file says February: it would count as typed.
    assert foreseen(app, note(account, "2026-02-10", "12")) == {"outcome": "counted", "why": "", "line": None}

    # Looking wrote nothing.
    assert app.get("/journal-entries", params={"typed": True}).json()["items"] == []
    assert transactions(app) == before

    # Saved, it is what was foreseen: the same movement, not one more, and the line is taken.
    assert app.post("/journal-entries", json=same | {"memo": "Corner stall"}).status_code == 201
    assert len(transactions(app)) == len(before)
    assert foreseen(app, same) == {"outcome": "waits", "why": "covered", "line": None}

    lopsided = note(account, "2026-01-10", "40")
    lopsided["lines"][1]["amount"] = "41"
    assert app.post("/journal-entries/preview", json=lopsided).status_code == 422


def test_each_row_of_every_file_says_whether_it_counts(start, sign_in, work, model, read_files):
    a_model_of_these_files(model)
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, {"january.csv": JANUARY})
    # The same month once more, in a file of other bytes.
    upload_all(app, read_files, {"again.csv": JANUARY + b"\n"})

    listed = app.get("/files").json()["items"]
    assert [(of["name"], of["rows"]) for of in listed] == [("again.csv", 3), ("january.csv", 3)]
    assert listed[0]["uploaded_at"] > listed[1]["uploaded_at"]
    payers = ("PAY ACME", "QR 7F3K", "XK")  # the payer is the text without the numbers that change
    assert rows_said(app) == sorted(
        [("january.csv", of, "2333", "counted") for of in payers]
        + [("again.csv", of, "2333", "duplicate") for of in payers]
    )

    (paid,) = (of for of in transactions(app) if of["memo"] == "QR 7F3K")
    assert app.post(f"/transactions/{paid['id']}/words", json={"aspect": "void"}).status_code == 204
    struck = [of for of in rows_said(app) if of[1] == "QR 7F3K"]
    assert struck == [("again.csv", "QR 7F3K", "2333", "struck"), ("january.csv", "QR 7F3K", "2333", "struck")]


def test_no_price_and_no_rate_is_asked_of_the_market_once_that_is_turned_off(
    start, sign_in, work, model, read_files, rates
):
    a_model_of_these_files(model)
    app = sign_in(start(**rates.settings))
    work(**model.settings, **rates.settings)
    assert app.get("/settings").json()["fetch_prices"] is True
    assert app.patch("/settings", json={"fetch_prices": False}).json()["fetch_prices"] is False
    rates.closes["USDSGD"] = "2"

    upload_all(app, read_files, {"dollars.csv": DOLLARS})
    assert report(app, "balance-sheet", as_of_date="2026-01-31")["fx_warnings"]  # the dollars are in no total
    assert rates.asked == []

    # Turned on again, what was left out is asked at once.
    assert app.patch("/settings", json={"fetch_prices": True}).status_code == 200
    assert "USDSGD" in rates.asked
    assert report(app, "balance-sheet", as_of_date="2026-01-31")["fx_warnings"] == []


def test_the_daily_question_leaves_out_who_turned_it_off(start, sign_in, work, model, read_files, rates):
    model.says("Holdings of", EXPORT)
    first = sign_in(start(**rates.settings))
    second = sign_in(start(REGISTRATION_OPEN="true", **rates.settings), "other@example.com")
    worker = work(**model.settings)
    upload(first, "burr.csv", BURR)
    upload(second, "broker.csv", BROKER)
    for app in (first, second):
        read_files(app)
        booked(app)
    work.stop(worker)
    assert first.patch("/settings", json={"fetch_prices": False}).status_code == 200

    rates.closes |= {"QZB": "12", "QZM": "120"}
    rates.currencies |= {"QZB": "SGD", "QZM": "SGD"}
    work(**model.settings, **rates.settings)
    deadline = time.monotonic() + 90
    while net_worth(second) != 1400:
        assert time.monotonic() < deadline, f"no price in 90 s; asked: {rates.asked}"
        time.sleep(0.5)
    assert "QZB" not in rates.asked
    assert held(first) == {"QZB": (10, 10)}

    # The prices of one security, the newest first: what was stated and what the market said, of this user only.
    stated = {"symbol": "qzm", "day": "2026-02-02", "currency": "SGD", "price": "110"}
    assert second.put("/prices", json=stated).status_code == 204
    found = second.get("/prices", params={"symbol": "qzm"}).json()["items"]
    assert [(of["day"], Decimal(of["price"]), of["stated"]) for of in found][-1] == ("2026-02-02", 110, True)
    assert [Decimal(of["price"]) for of in found if not of["stated"]] == [120]
    assert first.get("/prices", params={"symbol": "QZM"}).json() == {"items": []}


def unpacked(app) -> dict[str, bytes]:
    found = app.get("/export")
    assert found.status_code == 200, found.text
    assert found.headers["content-type"] == "application/zip"
    assert found.headers["content-disposition"].startswith('attachment; filename="wealth_book-')
    with zipfile.ZipFile(io.BytesIO(found.content)) as made:
        assert made.testzip() is None
        return {name: made.read(name) for name in made.namelist()}


def test_the_export_holds_all_of_the_user_and_nothing_of_another(start, sign_in, work, model, read_files):
    a_model_of_these_files(model)
    app = sign_in(start(REGISTRATION_OPEN="true"))
    work(**model.settings)
    files = upload_all(app, read_files, {"january.csv": JANUARY})
    saved = app.post("/journal-entries", json=note(money_account(app), "2026-02-10", "12") | {"memo": "Ferry token"})
    assert saved.status_code == 201, saved.text
    picture = b"\x89PNG\r\n\x1a\n invented"
    photos = f"/transactions/{saved.json()['id']}/photos"
    assert app.post(photos, files={"file": ("stub.png", picture, "image/png")}).status_code == 204

    found = unpacked(app)
    assert found[f"files/{files['january.csv']['id']}/january.csv"] == JANUARY
    assert [of for name, of in found.items() if name.startswith("photos/")] == [picture]
    rows = json.loads(found["data/source_rows.json"])
    assert sorted((of["text"], of["amount"]) for of in rows) == [
        ("PAY ACME", "1000.0000"),
        ("QR 7F3K", "40.0000"),
        ("XK 4471", "90.0000"),
    ]
    assert [of["memo"] for of in json.loads(found["data/typed_entries.json"])] == ["Ferry token"]
    assert len(json.loads(found["data/typed_lines.json"])) == 2
    assert json.loads(found["settings.json"])["email"] == "owner@example.com"
    # What signs a person in is in no part of it.
    assert not {"data/users.json", "data/api_keys.json", "data/oauth_accounts.json"} & set(found)
    assert b"password" not in b"".join(found.values())

    other = sign_in(start(REGISTRATION_OPEN="true"), "other@example.com")
    theirs = unpacked(other)
    assert json.loads(theirs["settings.json"])["email"] == "other@example.com"
    assert {name for name in theirs if not name.startswith("data/")} == {"settings.json"}
    assert {name: json.loads(of) for name, of in theirs.items() if name.startswith("data/")} == {
        name: [] for name in found if name.startswith("data/")
    }
