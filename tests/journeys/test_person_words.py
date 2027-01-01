"""A person puts a transaction right and takes it back again; each word holds when the files are read again.
The exports are invented; every figure is their arithmetic."""

from decimal import Decimal

import pytest
from household_books import booked, report
from test_to_confirm import JANUARY, a_model_of_these_files, export, upload_all
from test_transactions import ids_by_memo, transaction

# January once more, from a second export that words the last movement another way.
AGAIN = export(
    "Everyday account of", "111-222-333", "2026-01-01", "2026-01-31", "1000.00", "1870.00",
    "2026-01-12,XK 4471 PURCHASE,-90.00",
)  # fmt: skip
# A line that is printed twice, and that the closing balance counts once.
TWICE = export(
    "Everyday account of", "111-222-333", "2026-01-01", "2026-01-31", "1000.00", "1870.00",
    "2026-01-05,PAY ACME,1000.00",
    "2026-01-09,QR 7F3K,-40.00",
    "2026-01-12,XK 4471,-90.00",
    "2026-01-12,XK 4471,-90.00",
)  # fmt: skip


def listed(app, **params) -> dict:
    found = app.get("/transactions", params={"start": "2026-01-01", "end": "2026-01-31", **params})
    assert found.status_code == 200, found.text
    return found.json()


def row(app, memo: str) -> dict:
    (found,) = [of for of in listed(app)["items"] if of["memo"] == memo]
    return found


def say(app, transaction_id: str, aspect: str, **said) -> None:
    done = app.post(f"/transactions/{transaction_id}/words", json={"aspect": aspect, **said})
    assert done.status_code == 204, done.text


def undo(app, transaction_id: str) -> None:
    """Take back the latest thing that was done and still stands."""
    act = [of for of in transaction(app, transaction_id)["changes"] if not of["undone"]][-1]["id"]
    done = app.post(f"/transactions/{transaction_id}/undo", json={"act": act})
    assert done.status_code == 204, done.text


def read_again(app, read_files) -> None:
    """Every file is read once more, and has new rows."""
    for file in app.get("/files").json()["items"]:
        assert app.post(f"/files/{file['id']}/reading").status_code == 202
    read_files(app)
    booked(app)


def spent(app) -> Decimal:
    return Decimal(report(app, "income-statement", start_date="2026-01-01", end_date="2026-01-31")["total_expenses"])


def books(start, sign_in, work, model, read_files, files):
    a_model_of_these_files(model)
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, files)
    return app


@pytest.mark.uc("UC-52")
def test_the_list_says_what_wants_a_look_until_a_person_looks(start, sign_in, work, model, read_files):
    app = books(start, sign_in, work, model, read_files, {"january.csv": JANUARY})

    found = listed(app)

    # Nobody knows what the two purchases were for. The pay is the model's word, which asks for no decision.
    assert (found["total"], found["to_look"]) == (3, 2)
    assert [(of["memo"], of["how"], of["needs_look"], of["rows"]) for of in found["items"]] == [
        ("XK 4471", "", True, 1),
        ("QR 7F3K", "", True, 1),
        ("PAY ACME", "model", False, 1),
    ]
    assert listed(app, start="2026-02-01", end="2026-02-28")["total"] == 0
    assert [(of["transfer"], [Decimal(each["amount"]) for each in of["moved"]]) for of in found["items"]] == [
        (False, [-90]), (False, [-40]), (False, [1000])
    ]  # fmt: skip

    say(app, row(app, "PAY ACME")["id"], "reviewed")

    pay = row(app, "PAY ACME")
    assert (pay["reviewed"], pay["needs_look"], pay["changed"]) == (True, False, False)
    assert listed(app)["to_look"] == 2  # the look at the pay took nothing off the list
    assert transaction(app, pay["id"])["changes"] == []  # a look changes nothing


@pytest.mark.uc("UC-52")
def test_a_category_and_a_split_are_kept_and_taken_back(start, sign_in, work, model, read_files):
    app = books(start, sign_in, work, model, read_files, {"january.csv": JANUARY})
    purchase = row(app, "XK 4471")["id"]

    say(app, purchase, "category", category="DINING")

    one = transaction(app, purchase)
    assert [of["category"] for of in one["lines"]] == [None, "DINING"]
    assert (one["how"], one["changed"], one["needs_look"]) == ("person", True, False)

    say(app, purchase, "split", shares=[{"category": "DINING", "amount": "60"}, {"category": "OFFICE", "amount": "25"}])

    one = transaction(app, purchase)
    # What the shares leave of the money is to confirm, and the transaction wants a look again.
    assert [(of["category"], Decimal(of["amount"])) for of in one["lines"]] == [
        (None, 90), ("DINING", 60), ("OFFICE", 25), ("TO_CONFIRM", 5)
    ]  # fmt: skip
    assert one["needs_look"] is True
    assert spent(app) == 130

    (file,) = app.get("/files").json()["items"]
    assert app.delete(f"/files/{file['id']}").status_code == 204
    booked(app)
    upload_all(app, read_files, {"january.csv": JANUARY})
    purchase = row(app, "XK 4471")["id"]
    assert [of["category"] for of in transaction(app, purchase)["lines"]] == [None, "DINING", "OFFICE", "TO_CONFIRM"]

    undo(app, purchase)  # the split: the category holds again
    assert [of["category"] for of in transaction(app, purchase)["lines"]] == [None, "DINING"]
    undo(app, purchase)  # and then nothing was said
    assert [of["category"] for of in transaction(app, purchase)["lines"]] == [None, "TO_CONFIRM"]
    said = transaction(app, purchase)["changes"]
    assert [(of["aspect"], of["undone"]) for of in said] == [("category", True), ("split", True)]


@pytest.mark.uc("UC-52")
def test_a_row_that_is_not_real_is_struck_out_and_can_come_back(start, sign_in, work, model, read_files):
    app = books(start, sign_in, work, model, read_files, {"january.csv": TWICE})
    twice = [of["id"] for of in listed(app)["items"] if of["memo"] == "XK 4471"]
    assert len(twice) == 2 and "Unexplained on a statement" in ids_by_memo(app)

    say(app, twice[0], "void")

    one = transaction(app, twice[0])
    assert (one["lines"], [of["counted"] for of in one["evidence"]]) == ([], [False])
    # Without it the rows lead from one printed balance to the other.
    assert "Unexplained on a statement" not in ids_by_memo(app)
    assert spent(app) == 130
    assert listed(app)["total"] == 4  # it is still there to be looked at

    assert one["evidence"][0]["struck"] is True

    read_again(app, read_files)

    assert transaction(app, twice[0])["lines"] == [] and "Unexplained on a statement" not in ids_by_memo(app)

    say(app, twice[0], "void", restore=True)

    assert transaction(app, twice[0])["evidence"][0]["struck"] is False
    assert len(transaction(app, twice[0])["lines"]) == 2
    assert "Unexplained on a statement" in ids_by_memo(app)


@pytest.mark.uc("UC-52")
def test_an_amount_read_wrong_is_put_right_and_holds_when_the_file_is_read_again(
    start, sign_in, work, model, read_files
):
    app = books(start, sign_in, work, model, read_files, {"january.csv": JANUARY})
    purchase = row(app, "XK 4471")["id"]
    closing = Decimal(report(app, "balance-sheet", as_of_date="2026-01-31")["total_assets"])

    say(app, purchase, "amount", amount="95")

    one = transaction(app, purchase)
    assert [Decimal(of["amount"]) for of in one["lines"]] == [95, 95]
    (evidence,) = one["evidence"]
    assert (Decimal(evidence["amount"]), Decimal(evidence["read_amount"])) == (95, 90)
    # The statement prints what the account held: the difference shows as money that no row explains.
    assert Decimal(report(app, "balance-sheet", as_of_date="2026-01-31")["total_assets"]) == closing

    read_again(app, read_files)

    assert [Decimal(of["amount"]) for of in transaction(app, purchase)["lines"]] == [95, 95]
    undo(app, purchase)
    assert [Decimal(of["amount"]) for of in transaction(app, purchase)["lines"]] == [90, 90]
    assert transaction(app, purchase)["evidence"][0]["read_amount"] is None


@pytest.mark.uc("UC-52")
def test_rows_that_a_person_keeps_apart_are_two_movements(start, sign_in, work, model, read_files):
    app = books(start, sign_in, work, model, read_files, {"january.csv": JANUARY, "again.csv": AGAIN})
    one = ids_by_memo(app)["XK 4471"]
    assert len(transaction(app, one)["evidence"]) == 2

    second = [of for of in transaction(app, one)["evidence"] if of["text"] == "XK 4471 PURCHASE"][0]["row_id"]
    say(app, one, "alone", row_id=second)

    apart = [of for of in listed(app)["items"] if of["memo"].startswith("XK 4471")]
    assert len(apart) == 2 and {of["rows"] for of in apart} == {1}
    other = next(of["id"] for of in apart if of["id"] != one)
    assert transaction(app, other)["changes"][-1]["aspect"] == "alone"
    read_again(app, read_files)
    assert [of["rows"] for of in listed(app)["items"] if of["memo"].startswith("XK 4471")] == [1, 1]

    undo(app, other)  # they were one after all

    assert len(transaction(app, one)["evidence"]) == 2


@pytest.mark.uc("UC-52")
def test_what_cannot_be_said_is_refused_and_changes_nothing(start, sign_in, work, model, read_files):
    app = books(start, sign_in, work, model, read_files, {"january.csv": JANUARY})
    purchase = row(app, "XK 4471")["id"]
    before = transaction(app, purchase)

    nobody = "00000000-0000-0000-0000-000000000000"
    for said, status in (
        ({"aspect": "amount", "amount": "-1"}, 422),
        ({"aspect": "category", "category": "DINING", "row_id": nobody}, 404),
        ({"aspect": "split", "shares": []}, 422),
        ({"aspect": "split", "shares": [{"category": "TRANSFER", "amount": "5"}]}, 422),
        ({"aspect": "colour"}, 422),
    ):
        refused = app.post(f"/transactions/{purchase}/words", json=said)
        assert refused.status_code == status, (said, refused.text)
    assert app.post(f"/transactions/{purchase}/undo", json={"act": nobody}).status_code == 404
    assert app.post(f"/transactions/{nobody}/words", json={"aspect": "void"}).status_code == 404

    assert transaction(app, purchase) == before


@pytest.mark.uc("UC-52")
def test_two_movements_are_put_into_one_transaction_and_one_is_taken_out_again(start, sign_in, work, model, read_files):
    app = books(start, sign_in, work, model, read_files, {"january.csv": JANUARY})
    purchase, code, pay = (row(app, memo)["id"] for memo in ("XK 4471", "QR 7F3K", "PAY ACME"))
    closing = Decimal(report(app, "balance-sheet", as_of_date="2026-01-31")["total_assets"])
    say(app, purchase, "category", category="DINING")

    def amounts(transaction_id: str) -> list[tuple[int, str]]:
        lines = transaction(app, transaction_id)["lines"]
        return sorted((int(Decimal(of["amount"])), of["category"] or "") for of in lines)

    def row_of(transaction_id: str, text: str) -> str:
        (found,) = [of for of in transaction(app, transaction_id)["evidence"] if of["text"] == text]
        return found["row_id"]

    say(app, purchase, "merge", other_id=code)

    # One transaction, under the id of the one that the other was put into; each line keeps its own category.
    one = transaction(app, purchase)
    assert [(of["memo"], of["rows"]) for of in listed(app)["items"]] == [("XK 4471", 2), ("PAY ACME", 1)]
    assert amounts(purchase) == [(40, ""), (40, "TO_CONFIRM"), (90, ""), (90, "DINING")]
    assert sorted((of["text"], of["counted"]) for of in one["evidence"]) == [("QR 7F3K", True), ("XK 4471", True)]
    gone = app.get(f"/transactions/{code}").json()
    assert gone["lines"] == [] and gone["successor_id"] == purchase, gone
    assert spent(app) == 130  # the same money, in the same categories
    assert Decimal(report(app, "balance-sheet", as_of_date="2026-01-31")["total_assets"]) == closing
    assert (one["several"], transaction(app, pay)["several"]) == (True, False)  # a split says which row

    read_again(app, read_files)

    assert len(transaction(app, purchase)["lines"]) == 4

    say(app, purchase, "alone", row_id=row_of(purchase, "QR 7F3K"))

    assert [of["id"] for of in listed(app)["items"]] == [purchase, code, pay]
    assert amounts(code) == [(40, ""), (40, "TO_CONFIRM")]

    undo(app, purchase)  # taking it out again: they are one

    assert [of["rows"] for of in listed(app)["items"]] == [2, 1]
    undo(app, purchase)  # and the merge: they were never one
    assert [of["id"] for of in listed(app)["items"]] == [purchase, code, pay]

    # The one that others were put into can leave too: the others stay together.
    say(app, purchase, "merge", other_id=code)
    say(app, purchase, "merge", other_id=pay)
    say(app, purchase, "alone", row_id=row_of(purchase, "XK 4471"))
    found = {of["memo"]: of["rows"] for of in listed(app)["items"]}
    assert sorted(found.values()) == [1, 2] and found["XK 4471"] == 1
    assert spent(app) == 130

    refused = app.post(f"/transactions/{pay}/words", json={"aspect": "merge", "other_id": pay})
    assert refused.status_code == 422, refused.text


@pytest.mark.uc("UC-52")
def test_evidence_that_a_person_adds_counts_no_money_and_goes_with_its_movement(
    start, sign_in, work, model, read_files
):
    app = books(start, sign_in, work, model, read_files, {"january.csv": JANUARY})
    purchase, code = row(app, "XK 4471")["id"], row(app, "QR 7F3K")["id"]

    say(app, purchase, "remark", kind="receipt", text="  Two chairs  ", amount="90")

    def added(transaction_id: str) -> list[tuple]:
        return [(of["kind"], of["text"], of["amount"]) for of in transaction(app, transaction_id)["remarks"]]

    one = transaction(app, purchase)
    assert added(purchase) == [("receipt", "Two chairs", "90")]
    assert [of["category"] for of in one["lines"]] == [None, "TO_CONFIRM"] and spent(app) == 130
    assert [of["aspect"] for of in one["changes"]] == ["remark"]
    read_again(app, read_files)
    assert len(added(purchase)) == 1

    # It goes where its movement goes.
    say(app, code, "merge", other_id=purchase)
    assert len(added(code)) == 1
    say(app, code, "alone", row_id=transaction(app, code)["remarks"][0]["row_id"])
    assert added(code) == [] and len(added(purchase)) == 1

    undo(app, purchase)  # taking it out
    undo(app, code)  # the merge
    act = [of for of in transaction(app, purchase)["changes"] if of["aspect"] == "remark"][0]["id"]
    assert app.post(f"/transactions/{purchase}/undo", json={"act": act}).status_code == 204
    assert added(purchase) == []

    refused = app.post(f"/transactions/{purchase}/words", json={"aspect": "remark", "text": "   "})
    assert refused.status_code == 422, refused.text


@pytest.mark.uc("UC-52")
def test_an_undo_that_takes_later_changes_along_asks_first(start, sign_in, work, model, read_files):
    app = books(start, sign_in, work, model, read_files, {"january.csv": JANUARY, "again.csv": AGAIN})
    one = ids_by_memo(app)["XK 4471"]
    second = [of for of in transaction(app, one)["evidence"] if of["text"] == "XK 4471 PURCHASE"][0]["row_id"]
    say(app, one, "alone", row_id=second)
    other = next(of["id"] for of in listed(app)["items"] if of["memo"].startswith("XK 4471") and of["id"] != one)
    apart = [of for of in transaction(app, one)["changes"] if of["aspect"] == "alone"][-1]["id"]
    say(app, other, "category", category="DINING")

    asked = app.post(f"/transactions/{one}/undo", json={"act": apart})

    assert asked.status_code == 409 and "category" in asked.json()["detail"], asked.text
    assert len([of for of in listed(app)["items"] if of["memo"].startswith("XK 4471")]) == 2

    done = app.post(f"/transactions/{one}/undo", json={"act": apart, "with_later": True})

    assert done.status_code == 204, done.text
    assert len([of for of in listed(app)["items"] if of["memo"].startswith("XK 4471")]) == 1
