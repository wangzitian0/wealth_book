"""Every action of a person works on every transaction, whether a file or the person's own note says it, and each can
be done from a screen. The exports, names and figures are invented."""

import re
from decimal import Decimal

import pytest
from chat_client import answered, ask
from household_books import booked, report
from infra2_sdk.storage import S3, Postgres, S3NotFoundError
from test_acceptance import expense, note, spending, waiting
from test_csv import upload
from test_person_words import read_again, say, undo
from test_to_confirm import a_model_of_these_files, export, upload_all

PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010802000000907753de0000000c4944415408d763f8cfc000000301010018dd8db0"
    "0000000049454e44ae426082"
)
HOUSEHOLD = export(
    "Everyday account of", "111-222-333", "2026-01-01", "2026-01-31", "1000.00", "740.00",
    "2026-01-09,QR 7F3K,-40.00",
    "2026-01-12,XK 4471,-90.00",
    "2026-01-20,ATM 0001,-100.00",
    "2026-01-21,ZB 1180,-30.00",
)  # fmt: skip
DECEMBER = export(
    "Everyday account of", "111-222-333", "2025-12-01", "2025-12-31", "1010.00", "1000.00",
    "2025-12-05,QQ 2201,-10.00",
)  # fmt: skip


def made(app, name: str) -> str:
    """An account of money that the person makes."""
    found = app.post("/accounts", json={"name": name, "type": "asset", "currency": "SGD"})
    assert found.status_code == 201, found.text
    return found.json()["id"]


def transaction(app, transaction_id: str) -> dict:
    found = app.get(f"/transactions/{transaction_id}")
    assert found.status_code == 200, found.text
    return found.json()


def lines(app, transaction_id: str) -> list[tuple[str, str, Decimal]]:
    names = {of["id"]: of["name"] for of in app.get("/accounts").json()["items"]}
    found = transaction(app, transaction_id)["lines"]
    return sorted((names[of["account_id"]], of["direction"], Decimal(of["amount"])) for of in found)


def listed(app) -> list[dict]:
    return app.get("/transactions", params={"start": "2026-01-01", "end": "2026-01-31"}).json()["items"]


def household(start, sign_in, work, model, read_files, **settings: str):
    """The export of one month, of which one line is a withdrawal."""
    a_model_of_these_files(model)
    model.judges = lambda payers: [
        {"index": of["index"], "category": "CASH_WITHDRAWAL" if of["text"].startswith("ATM") else "TO_CONFIRM"}
        | {"why": "printed"}
        for of in payers
    ]
    app = sign_in(start(**settings))
    work(**model.settings)
    upload_all(app, read_files, {"january.csv": HOUSEHOLD})
    return app


def of_memo(app, memo: str) -> str:
    (found,) = [of["id"] for of in listed(app) if of["memo"] == memo]
    return found


@pytest.mark.uc("UC-52")
def test_a_transaction_of_notes_is_changed_split_merged_and_given_evidence(start, sign_in):
    app = sign_in(start())
    wallet, gym, food = made(app, "Wallet"), expense(app, "Gym"), expense(app, "Food")
    first = note(app, "2026-01-10", "Climbing pass", "50.00", gym, wallet)
    second = note(app, "2026-01-11", "Noodles", "30.00", food, wallet)

    say(app, first, aspect="category", category="DINING")

    assert lines(app, first) == [("Expense - Dining", "debit", 50), ("Wallet", "credit", 50)]
    assert spending(app) == {"Expense - Dining": 50, "Food": 30}
    assert transaction(app, first)["changed"]

    say(app, second, aspect="split", shares=[{"category": "DINING", "amount": "10"}])

    parts = [("Expense - Dining", "debit", 10), ("Expense - To Confirm", "debit", 20), ("Wallet", "credit", 30)]
    assert lines(app, second) == parts

    say(app, first, aspect="remark", kind="receipt", text="Two passes", amount="50")

    assert [(of["kind"], of["text"]) for of in transaction(app, first)["remarks"]] == [("receipt", "Two passes")]
    before = spending(app)

    say(app, first, aspect="merge", other_id=second)

    assert [of["id"] for of in listed(app)] == [first]
    assert len(lines(app, first)) == 5 and spending(app) == before
    gone = transaction(app, second)
    assert (gone["lines"], gone["successor_id"]) == ([], first)

    undo(app, first)  # the merge

    assert {of["id"] for of in listed(app)} == {first, second}
    assert lines(app, second) == parts

    say(app, first, aspect="merge", other_id=second)
    say(app, first, aspect="alone")  # taking it out again

    assert {of["id"] for of in listed(app)} == {first, second}

    say(app, first, aspect="void")

    assert [of["id"] for of in listed(app)] == [second] and spending(app) == {
        "Expense - Dining": 10,
        "Expense - To Confirm": 20,
    }

    say(app, first, aspect="void", restore=True)

    assert lines(app, first) == [("Expense - Dining", "debit", 50), ("Wallet", "credit", 50)]


@pytest.mark.uc("UC-26")
def test_what_a_person_said_of_a_note_holds_when_its_line_comes_and_goes(start, sign_in, work, model, read_files):
    a_model_of_these_files(model)
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, {"december.csv": DECEMBER})
    bank = next(of["id"] for of in app.get("/accounts").json()["items"] if of["name"].endswith("2333"))
    typed = note(app, "2026-01-09", "Stationery", "40.00", expense(app, "Gym"), bank)

    say(app, typed, aspect="category", category="DINING")
    upload_all(app, read_files, {"january.csv": HOUSEHOLD})

    assert len(transaction(app, typed)["evidence"]) == 1
    assert ("Expense - Dining", "debit", 40) in lines(app, typed)

    say(app, typed, aspect="category", category="HEALTHCARE")
    (file,) = [of["id"] for of in app.get("/files").json()["items"] if of["name"] == "january.csv"]
    assert app.delete(f"/files/{file}").status_code == 204

    assert transaction(app, typed)["evidence"] == []
    assert ("Expense - Healthcare", "debit", 40) in lines(app, typed)


@pytest.mark.uc("UC-26")
def test_a_note_that_waits_is_offered_lines_and_is_put_right_until_it_is_one(start, sign_in, work, model, read_files):
    app = household(start, sign_in, work, model, read_files)
    bank = next(of["id"] for of in app.get("/accounts").json()["items"] if of["name"].endswith("2333"))
    # Each row of the file leads to its transaction.
    rows = app.get("/book-rows").json()["items"]
    assert {of["transaction_id"] for of in rows} == {of["id"] for of in listed(app)}

    typed = note(app, "2026-01-09", "Stationery", "45.50", expense(app, "Gym"), bank)

    # The line that it is asked about comes first, then the others that it may be, the nearest in amount first.
    (point,) = waiting(app)
    assert [of["text"] for of in point["movements"]] == ["QR 7F3K", "ZB 1180", "XK 4471", "ATM 0001"]
    assert transaction(app, typed)["waiting"] == "covered"

    say(app, typed, aspect="amount", amount="40.00")  # what was typed was wrong

    assert not waiting(app)
    assert lines(app, typed)[0][2] == 40 and [of["text"] for of in transaction(app, typed)["evidence"]] == ["QR 7F3K"]

    undo(app, typed)

    assert transaction(app, typed)["waiting"] == "covered"

    # Any of the lines that are offered can be picked, and its amount is what counts.
    (point,) = waiting(app)
    say(app, typed, aspect="pair", row_id=point["movements"][1]["row_id"], same=True)
    assert lines(app, typed)[0][2] == 30
    assert not waiting(app)


@pytest.mark.uc("UC-52")
def test_the_day_of_a_note_is_put_right(start, sign_in):
    app = sign_in(start())
    typed = note(app, "2026-01-10", "Noodles", "30", expense(app, "Food"), made(app, "Wallet"))

    say(app, typed, aspect="day", day="2026-01-12")
    say(app, typed, aspect="amount", amount="30.60")

    found = transaction(app, typed)
    assert (found["day"], [Decimal(of["amount"]) for of in found["lines"]]) == ("2026-01-12", [Decimal("30.60")] * 2)


@pytest.mark.uc("UC-52")
def test_a_photo_is_added_to_a_transaction_and_moves_no_money(start, sign_in):
    app = sign_in(start(REGISTRATION_OPEN="true"))
    typed = note(app, "2026-01-10", "Climbing pass", "50.00", expense(app, "Gym"), made(app, "Wallet"))
    before = lines(app, typed)

    path = f"/transactions/{typed}/photos"
    added = app.post(path, files={"file": ("till.png", PNG, "image/png")}, data={"text": "Slip"})

    assert added.status_code == 204, added.text
    (photo,) = transaction(app, typed)["remarks"]
    assert (photo["kind"], photo["text"]) == ("photo", "Slip")
    picture = app.get(f"{path}/{photo['photo_id']}")
    assert (picture.status_code, picture.headers["content-type"]) == (200, "image/png")
    assert picture.content.startswith(PNG[:8])
    assert lines(app, typed) == before

    refused = app.post(path, files={"file": ("till.png", b"not a picture", "image/png")})
    assert refused.status_code == 422, refused.text

    undo(app, typed)

    assert transaction(app, typed)["remarks"] == []
    assert app.get(f"{path}/{photo['photo_id']}").status_code == 404


@pytest.mark.uc("UC-51", "UC-52")
def test_what_was_struck_out_or_deleted_is_restored(start, sign_in, work, model, read_files):
    app = household(start, sign_in, work, model, read_files)
    wallet, gym = made(app, "Wallet"), expense(app, "Gym")
    typed = note(app, "2026-01-10", "Climbing pass", "50.00", gym, wallet)
    purchase = of_memo(app, "XK 4471")
    say(app, purchase, aspect="category", category="DINING")

    assert app.post(f"/journal-entries/{typed}/void", json={"reason": "Typed twice"}).status_code == 204
    assert typed not in {of["id"] for of in listed(app)}
    assert app.post(f"/journal-entries/{typed}/restore").status_code == 204

    assert lines(app, typed) == [("Gym", "debit", 50), ("Wallet", "credit", 50)]
    assert app.get("/journal-entries", params={"status": "void"}).json()["items"] == []

    (file,) = app.get("/files").json()["items"]
    assert app.delete(f"/files/{file['id']}").status_code == 204
    assert transaction(app, purchase)["lines"] == []
    assert [of["name"] for of in app.get("/files", params={"deleted": True}).json()["items"]] == ["january.csv"]

    assert app.post(f"/files/{file['id']}/restore").status_code == 204
    booked(app)

    assert app.get("/files", params={"deleted": True}).json()["items"] == []
    assert [of["id"] for of in app.get("/files").json()["items"]] == [file["id"]]
    assert ("Expense - Dining", "debit", 90) in lines(app, purchase)


# Two readings of one export: the second takes the day, the amount or the words of a line from other columns.
FIRST = {
    "header_line": 2,
    "date": 0,
    "description": [1],
    "amount": 2,
    "positive_is": "in",
    "currency": "SGD",
    "account_cell": [0, 1],
}
SECOND = FIRST | {"date": 3, "amount": 4, "description": [5]}
TWO_WAYS = (
    b"Everyday account of,111-222-333\n"
    b"From,2026-01-01,To,2026-01-31\n"
    b"Date,Details,Amount,Booked,Charged,Merchant\n"
    b"2026-01-09,QR 7F3K,-40.00,2026-01-09,-41.00,QR 7F3K\n"
    b"2026-01-12,XK 4471,-90.00,2026-01-13,-90.00,XK 4471\n"
    b"2026-01-15,ZB 1180,-30.00,2026-01-15,-30.00,ZB TRADING\n"
)


@pytest.mark.uc("UC-52")
def test_a_file_read_again_another_way_keeps_what_the_person_said(start, sign_in, work, model, read_files):
    model.judges = lambda payers: [{"index": of["index"], "category": "TO_CONFIRM", "why": "x"} for of in payers]
    model.says("Everyday account of", FIRST)
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, {"two.csv": TWO_WAYS})
    another_amount, another_day, other_words = (of_memo(app, memo) for memo in ("QR 7F3K", "XK 4471", "ZB 1180"))
    say(app, another_amount, aspect="category", category="DINING")
    say(app, another_day, aspect="split", shares=[{"category": "DINING", "amount": "30"}])
    say(app, other_words, aspect="category", category="MEMBERSHIP")
    say(app, other_words, aspect="remark", text="Yearly")

    model.replies.clear()
    model.says("Everyday account of", SECOND)
    read_again(app, read_files)

    assert [(of["memo"], of["day"]) for of in listed(app)] == [
        ("ZB TRADING", "2026-01-15"),
        ("XK 4471", "2026-01-13"),
        ("QR 7F3K", "2026-01-09"),
    ]
    assert {name for name, _, _ in lines(app, another_amount)} == {"Expense - Dining", "2333"}
    assert ("Expense - Dining", "debit", 41) in lines(app, another_amount)
    assert ("Expense - Dining", "debit", 30) in lines(app, another_day)
    assert ("Expense - To Confirm", "debit", 60) in lines(app, another_day)
    assert ("Expense - Memberships", "debit", 30) in lines(app, other_words)
    assert [of["text"] for of in transaction(app, other_words)["remarks"]] == ["Yearly"]

    undo(app, another_amount)

    assert ("Expense - To Confirm", "debit", 41) in lines(app, another_amount)


@pytest.mark.uc("UC-52")
def test_a_remark_or_a_label_asks_for_another_look(start, sign_in, work, model, read_files):
    app = household(start, sign_in, work, model, read_files)
    purchase = of_memo(app, "XK 4471")

    def standing() -> tuple[bool, bool]:
        found = transaction(app, purchase)
        return found["reviewed"], found["needs_look"]

    say(app, purchase, aspect="reviewed")
    assert standing() == (True, False)

    say(app, purchase, aspect="remark", text="A present")
    assert standing() == (False, True)
    say(app, purchase, aspect="reviewed")
    assert standing() == (True, False)

    group = next(of for of in app.get("/tags").json()["items"] if of["name"] == "Projects")
    label = app.post("/tags", json={"name": "Garden", "parent_id": group["id"]}).json()["id"]
    say(app, purchase, aspect="tag", group_id=group["id"], tag_ids=[label])
    assert standing() == (False, True)


@pytest.mark.uc("UC-26")
def test_a_note_needs_no_category(start, sign_in):
    app = sign_in(start())
    wallet = made(app, "Wallet")
    paid = [{"account_id": wallet, "direction": "credit", "amount": "25"}, {"direction": "debit", "amount": "25"}]
    got = [{"account_id": wallet, "direction": "debit", "amount": "80"}, {"direction": "credit", "amount": "80"}]

    first, second = (
        app.post("/journal-entries", json={"day": "2026-01-05", "memo": memo, "lines": of})
        for memo, of in (("Fruit", paid), ("Sold a chair", got))
    )

    assert (first.status_code, second.status_code) == (201, 201), first.text
    assert lines(app, first.json()["id"]) == [("Expense - To Confirm", "debit", 25), ("Wallet", "credit", 25)]
    assert lines(app, second.json()["id"]) == [("Income - To Confirm", "credit", 80), ("Wallet", "debit", 80)]
    nothing = [{"direction": "credit", "amount": "1"}, {"direction": "debit", "amount": "1"}]
    refused = app.post("/journal-entries", json={"day": "2026-01-05", "memo": "Nothing", "lines": nothing})
    assert refused.status_code == 422, refused.text


@pytest.mark.uc("UC-26", "UC-52")
def test_a_withdrawal_goes_to_a_cash_account_and_what_it_paid_is_spent_from_there(
    start, sign_in, work, model, read_files
):
    app = household(start, sign_in, work, model, read_files)
    withdrawal = of_memo(app, "ATM 0001")
    cash, meals = made(app, "Cash in hand"), expense(app, "Meals")
    assert spending(app)["Expense - To Confirm"] == 260

    say(app, withdrawal, aspect="cash", account_id=cash)

    assert lines(app, withdrawal) == [("2333", "credit", 100), ("Cash in hand", "debit", 100)]
    assert transaction(app, withdrawal)["transfer"]
    assert spending(app)["Expense - To Confirm"] == 160

    note(app, "2026-01-22", "Noodles", "20.00", meals, cash)

    assert spending(app) == {"Expense - To Confirm": 160, "Meals": 20}
    sheet = report(app, "balance-sheet", as_of_date="2026-01-31")
    assert {of["name"]: Decimal(of["amount"]) for of in sheet["assets"]}["Cash in hand"] == 80

    undo(app, withdrawal)

    assert spending(app) == {"Expense - To Confirm": 240, "Meals": 20}


@pytest.mark.uc("UC-51")
def test_a_purged_file_is_gone_with_its_original(start, sign_in, work, model, read_files, database):
    app = household(start, sign_in, work, model, read_files)
    (file,) = app.get("/files").json()["items"]
    key, store = f"files/{file['id']}", S3.from_env(database)  # the original of a file that was never unlocked
    assert store.get_bytes(key) == HOUSEHOLD
    assert app.delete(f"/files/{file['id']}").status_code == 204

    purged = app.delete(f"/files/{file['id']}", params={"purge": True})

    assert purged.status_code == 204, purged.text
    assert app.get("/files", params={"deleted": True}).json()["items"] == []
    assert app.post(f"/files/{file['id']}/restore").status_code == 404
    with pytest.raises(S3NotFoundError):
        store.get_bytes(key)
    assert app.get("/source-rows").json()["items"] == []
    upload(app, "january.csv", HOUSEHOLD)  # the same bytes are welcome again


def stored(database) -> str:
    """Every row of every table, as text."""
    with Postgres(url=database["DATABASE_URL"], statement_timeout=60.0).connect(autocommit=True) as connection:
        tables = connection.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public'").fetchall()
        found = [connection.execute(f'SELECT t::text FROM "{name}" t').fetchall() for (name,) in tables]
    return "\n".join(line for rows in found for (line,) in rows)


@pytest.mark.uc("UC-51")
def test_a_purge_leaves_nothing_of_the_file_and_keeps_what_another_file_says(
    start, sign_in, work, model, read_files, database
):
    app = household(start, sign_in, work, model, read_files, **model.settings)
    upload_all(app, read_files, {"december.csv": DECEMBER})
    files = {of["name"]: of["id"] for of in app.get("/files").json()["items"]}
    qr, xk = of_memo(app, "QR 7F3K"), of_memo(app, "XK 4471")
    december = {"start": "2025-12-01", "end": "2025-12-31"}
    (kept,) = [of["id"] for of in app.get("/transactions", params=december).json()["items"] if of["memo"] == "QQ 2201"]
    say(app, qr, aspect="remark", kind="remark", text="Lent to a neighbour")
    pictured = app.post(f"/transactions/{qr}/photos", files={"file": ("slip.png", PNG)}, data={"text": "The slip"})
    assert pictured.status_code == 204, pictured.text
    say(app, xk, aspect="split", shares=[{"category": "DINING", "amount": "10"}])
    say(app, kept, aspect="remark", kind="remark", text="The old locker")
    made_package = {}
    for name, period in (("january", {"start_date": "2026-01-01", "end_date": "2026-01-31"}),
                         ("december", {"start_date": "2025-12-01", "end_date": "2025-12-31"})):  # fmt: skip
        found = app.post("/reports/packages", json=period)
        assert found.status_code == 201, found.text
        made_package[name] = found.json()["id"]
    model.turns = ["The largest was ATM 0001, then XK 4471.", "You asked about nothing in particular."]
    about_it, apart = answered(ask(app, "What did I pay?")), answered(ask(app, "Hello."))
    of_january = ("QR 7F3K", "XK 4471", "ATM 0001", "ZB 1180", "Lent to a neighbour", "The slip", "january.csv")
    before = stored(database)
    assert all(text in before for text in of_january)
    store = S3.from_env(database)
    (photo,) = [key for key in re.findall(r'photos/[^"\\]+', before)][:1]
    assert store.get_bytes(photo) == PNG

    purged = app.delete(f"/files/{files['january.csv']}", params={"purge": True})

    assert purged.status_code == 204, purged.text
    assert [app.get(f"/transactions/{of}").status_code for of in (qr, xk)] == [404, 404]
    after = stored(database)
    assert [text for text in of_january if text.casefold() in after.casefold()] == []
    with pytest.raises(S3NotFoundError):
        store.get_bytes(photo)
    assert [of["text"] for of in transaction(app, kept)["remarks"]] == ["The old locker"]
    assert transaction(app, kept)["memo"] == "QQ 2201"
    assert app.get(f"/reports/packages/{made_package['january']}").status_code == 404
    assert app.get(f"/reports/packages/{made_package['december']}").status_code == 200
    assert app.get(f"/chat/sessions/{about_it}").status_code == 404
    assert app.get(f"/chat/sessions/{apart}").status_code == 200


@pytest.mark.uc("UC-50", "UC-52")
def test_the_chat_proposes_split_merge_void_and_undo_and_writes_none(start, sign_in, work, model, read_files):
    app = household(start, sign_in, work, model, read_files, **model.settings)
    typed = note(app, "2026-01-10", "Climbing pass", "50.00", expense(app, "Gym"), made(app, "Wallet"))
    other = note(app, "2026-01-11", "Noodles", "30.00", expense(app, "Food"), made(app, "Purse"))
    say(app, typed, aspect="category", category="DINING")
    before = [lines(app, typed), lines(app, other)]
    model.turns = [
        [("propose_change", {"transaction_id": typed, "shares": [{"category": "DINING", "amount": "5"}]})],
        [("propose_change", {"transaction_id": typed, "other_id": other})],
        [("propose_change", {"transaction_id": other, "void": True})],
        [("propose_change", {"transaction_id": typed, "undo": True})],
        "Confirm them on the cards below.",
    ]

    session = answered(ask(app, "Put these right."))

    proposals = app.get(f"/chat/sessions/{session}").json()["items"][-1]["proposals"]
    assert [(of["aspect"], of["transaction_id"]) for of in proposals] == [
        ("split", typed),
        ("merge", typed),
        ("void", other),
        ("undo", typed),
    ]
    split, merge, void, undone = proposals
    assert (split["shares"], merge["other_id"]) == ([{"category": "DINING", "amount": "5"}], other)
    assert undone["act"] == transaction(app, typed)["changes"][-1]["id"]
    assert [lines(app, typed), lines(app, other)] == before
