"""A transaction keeps its id while the books are worked out again, and says what it rests on and what changed it.
The exports are invented; every figure is their arithmetic."""

from decimal import Decimal

import pytest
from household_books import booked, report
from test_file_page import judged_as
from test_to_confirm import JANUARY, LAYOUT, a_model_of_these_files, export, upload_all

# The same account and days as JANUARY, from a second export that words the last movement another way.
AGAIN = export(
    "Everyday account of", "111-222-333", "2026-01-01", "2026-01-31", "1000.00", "1870.00",
    "2026-01-12,XK 4471 PURCHASE,-90.00",
)  # fmt: skip
EVERYDAY = export(
    "Everyday account of", "111-222-333", "2026-01-01", "2026-01-31", "1000.00", "500.00",
    "2026-01-10,TO ZEPHYR SAVINGS,-500.00",
)  # fmt: skip


def savings(arrives: str) -> bytes:
    return export(
        "Savings account of", "444-555-666", "2026-01-01", "2026-01-31", "200.00", "700.00",
        f"{arrives},FROM ZEPHYR EVERYDAY,500.00",
    )  # fmt: skip


def journal(app) -> list[dict]:
    found = app.get("/journal-entries", params={"limit": 5000})
    assert found.status_code == 200, found.text
    return found.json()["items"]


def ids_by_memo(app) -> dict[str, str]:
    return {entry["memo"]: entry["id"] for entry in journal(app)}


def transaction(app, transaction_id: str) -> dict:
    found = app.get(f"/transactions/{transaction_id}")
    assert found.status_code == 200, found.text
    return found.json()


def rests_on(app, transaction_id: str) -> list[tuple[str, str, bool]]:
    of = transaction(app, transaction_id)["evidence"]
    return sorted((each["day"], str(Decimal(each["amount"]).normalize()), each["counted"]) for each in of)


def delete(app, file: dict) -> None:
    assert app.delete(f"/files/{file['id']}").status_code == 204


@pytest.mark.uc("UC-51")
def test_a_transaction_stays_itself_when_files_come_and_go(start, sign_in, work, model, read_files):
    a_model_of_these_files(model)
    app = sign_in(start())
    work(**model.settings)
    january = upload_all(app, read_files, {"january.csv": JANUARY})["january.csv"]
    first = ids_by_memo(app)
    purchase = first["XK 4471"]
    assert rests_on(app, purchase) == [("2026-01-12", "9E+1", True)]
    (state,) = transaction(app, purchase)["history"]
    assert (state["number"], state["cause"], state["gone"]) == (1, "file read", False)
    before = report(app, "balance-sheet", as_of_date="2026-01-31")["total_assets"]

    # A second file lists the same movement in other words: one transaction still, now resting on both rows.
    again = upload_all(app, read_files, {"again.csv": AGAIN})["again.csv"]

    assert [entry["id"] for entry in journal(app) if entry["day"] == "2026-01-12"] == [purchase]
    assert rests_on(app, purchase) == [("2026-01-12", "9E+1", False), ("2026-01-12", "9E+1", True)]
    assert [of["number"] for of in transaction(app, purchase)["history"]] == [1, 2]
    assert report(app, "balance-sheet", as_of_date="2026-01-31")["total_assets"] == before
    # What the second file says nothing of has the one state that it had.
    assert len(transaction(app, first["PAY ACME"])["history"]) == 1

    # Without the files the books have no such transaction, and it is still there to be looked at.
    delete(app, again)
    delete(app, january)
    assert journal(app) == []
    gone = transaction(app, purchase)
    assert (gone["lines"], gone["history"][-1]["gone"], gone["history"][-1]["cause"]) == ([], True, "file deleted")

    # The same file once more: the transactions that it had are taken up again.
    upload_all(app, read_files, {"january.csv": JANUARY})

    assert ids_by_memo(app) == first
    assert transaction(app, purchase)["history"][-1]["gone"] is False


@pytest.mark.uc("UC-51")
def test_a_second_reading_that_gets_a_figure_right_changes_the_transaction_and_not_its_id(
    start, sign_in, work, model, read_files
):
    rows = ("2026-01-09,QR 7F3K,-45.00,-40.00", "2026-01-12,XK 4471,-90.00,-90.00")
    both = export("Everyday account of", "111-222-333", "2026-01-01", "2026-01-31", "1000.00", "870.00", *rows).replace(
        b"Date,Details,Amount", b"Date,Details,Amount,Posted"
    )
    a_model_of_these_files(model)
    app = sign_in(start())
    work(**model.settings)
    file = upload_all(app, read_files, {"january.csv": both})["january.csv"]
    first = ids_by_memo(app)
    assert rests_on(app, first["QR 7F3K"]) == [("2026-01-09", "45", True)]

    # The first reading took the wrong column. The second takes the right one.
    model.replies.clear()
    model.says("Everyday account of", LAYOUT | {"amount": 3})
    assert app.post(f"/files/{file['id']}/reading").status_code == 202
    read_files(app)
    booked(app)

    second = ids_by_memo(app)
    assert [second["QR 7F3K"], second["XK 4471"]] == [first["QR 7F3K"], first["XK 4471"]]
    assert "Unexplained on a statement" in first and "Unexplained on a statement" not in second
    assert rests_on(app, first["QR 7F3K"]) == [("2026-01-09", "4E+1", True)]
    assert len(transaction(app, first["QR 7F3K"])["history"]) == 2


@pytest.mark.uc("UC-51")
@pytest.mark.parametrize("arrives", ["2026-01-10", "2026-01-12"])
def test_a_transfer_between_own_accounts_is_one_transaction(start, sign_in, work, model, read_files, arrives):
    # A model that takes the two sides for spending and pay, so that nothing joins them until a person says.
    model.judges = judged_as({"TO ZEPHYR SAVINGS": "SHOPPING", "FROM ZEPHYR EVERYDAY": "SALARY"})
    model.says("Everyday account of", LAYOUT)
    model.says("Savings account of", LAYOUT)
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, {"everyday.csv": EVERYDAY, "savings.csv": savings(arrives)})
    apart = ids_by_memo(app)
    out, back = apart["TO ZEPHYR SAVINGS"], apart["FROM ZEPHYR EVERYDAY"]
    assert out != back

    items = app.get("/resolutions").json()["items"]
    said = [{"row_id": of["row_id"], "category": "TRANSFER"} for of in items]
    assert app.put("/judgements", json={"items": said}).status_code == 204

    # One transaction with two sides, each with its own day and words. The other one says where it went.
    parts = [entry for entry in journal(app) if entry["id"] in (out, back)]
    assert [(entry["id"], entry["day"], len(entry["lines"])) for entry in parts] == [
        (parts[0]["id"], "2026-01-10", 2),
        (parts[0]["id"], arrives, 2),
    ]
    one, other = parts[0]["id"], ({out, back} - {parts[0]["id"]}).pop()
    assert [entry["memo"] for entry in parts] == ["TO ZEPHYR SAVINGS", "FROM ZEPHYR EVERYDAY"]
    assert rests_on(app, one) == [("2026-01-10", "5E+2", True), (arrives, "5E+2", True)]
    taken = transaction(app, other)
    assert (taken["lines"], taken["successor_id"], taken["history"][-1]["cause"]) == ([], one, "answer")
    assert [of["day"] for of in transaction(app, one)["lines"]] == ["2026-01-10"] * 2 + [arrives] * 2
    # What moved, from which own account to which: the money on its way is neither.
    both = transaction(app, one)
    assert (both["transfer"], [Decimal(of["amount"]) for of in both["moved"]]) == (True, [500])
    assert len(both["paid_from"]) == len(both["paid_to"]) == 1 and both["paid_from"] != both["paid_to"]
    # Between the two days the money is on its way, and in the total all the same.
    for day in ("2026-01-09", "2026-01-11", "2026-01-31"):
        assert Decimal(report(app, "balance-sheet", as_of_date=day)["total_assets"]) == 1200

    # Taken back, they are two again, and each has the id that it had.
    back_again = [{"row_id": of["row_id"], "category": None} for of in items]
    assert app.put("/judgements", json={"items": back_again}).status_code == 204

    assert ids_by_memo(app) == apart


@pytest.mark.uc("UC-51")
def test_what_a_person_typed_for_a_row_is_known_by_its_own_id(start, sign_in, work, model, read_files):
    a_model_of_these_files(model)
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, {"january.csv": JANUARY})
    of_file = ids_by_memo(app)["XK 4471"]
    (everyday,) = [of for of in app.get("/accounts").json()["items"] if of["type"] == "asset"]
    stationery = {"name": "Stationery", "type": "expense", "currency": "SGD"}
    spent = app.post("/accounts", json=stationery).json()["id"]
    lines = [
        {"account_id": of, "direction": way, "amount": "90"}
        for of, way in ((spent, "debit"), (everyday["id"], "credit"))
    ]

    typed = app.post("/journal-entries", json={"day": "2026-01-12", "memo": "Paper", "lines": lines})

    # The typed one stands for the row, under the id of the record. The one of the file says where it went.
    assert typed.status_code == 201, typed.text
    typed = typed.json()["id"]
    assert ids_by_memo(app)["Paper"] == typed
    assert "XK 4471" not in ids_by_memo(app)
    assert transaction(app, of_file)["successor_id"] == typed

    assert app.post(f"/journal-entries/{typed}/void", json={"reason": "typed twice"}).status_code == 204
    assert ids_by_memo(app)["XK 4471"] == of_file
