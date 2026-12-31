"""The scenarios by which the design is accepted: a statement says how much money moved, and what a person notes or
photographs says what it was for. Every name, number and figure is invented.
"""

import io
from decimal import Decimal

import pytest
from household_books import booked, report
from PIL import Image
from test_holdings import EXPORT as HOLDINGS_LAYOUT
from test_journal import account, bank_account, journal, type_entry
from test_receipts import photo, receipt
from test_to_confirm import LAYOUT, export, open_points, upload_all

ACCOUNT = ("Everyday account of", "222-000-999")
DECEMBER = export(*ACCOUNT, "2025-12-01", "2025-12-31", "8000.00", "9000.00", "2025-12-15,PAY NOVA,1000.00")
JANUARY = export(
    *ACCOUNT, "2026-01-01", "2026-01-31", "9000.00", "3020.00",
    "2026-01-12,RIVERSIDE GYM,-4980.00",
    "2026-01-20,ATM 0311,-1000.00",
)  # fmt: skip
SAID = {"PAY NOVA": "SALARY", "RIVERSIDE GYM": "MEMBERSHIP", "ATM 0311": "CASH_WITHDRAWAL"}


def a_model(model) -> None:
    model.judges = lambda payers: [
        {"index": of["index"], "category": SAID.get(of["text"], "TO_CONFIRM"), "why": "printed"} for of in payers
    ]
    model.says(ACCOUNT[0], LAYOUT)


def spending(app, start: str = "2026-01-01", end: str = "2026-01-31") -> dict[str, Decimal]:
    """What the income statement says was spent, by account."""
    found = report(app, "income-statement", start_date=start, end_date=end)
    return {of["name"]: Decimal(of["amount"]) for of in found["expenses"] if Decimal(of["amount"])}


def expense(app, name: str) -> str:
    found = app.post("/accounts", json={"name": name, "type": "expense", "currency": "SGD"})
    assert found.status_code == 201, found.text
    return found.json()["id"]


def note(app, day: str, memo: str, amount: str, what_for: str, paid_from: str) -> str:
    typed = type_entry(app, day, memo, (what_for, "debit", amount), (paid_from, "credit", amount))
    assert typed.status_code == 201, typed.text
    return typed.json()["id"]


def transaction(app, transaction_id: str) -> dict:
    found = app.get(f"/transactions/{transaction_id}")
    assert found.status_code == 200, found.text
    return found.json()


def say(app, transaction_id: str, **change) -> None:
    said = app.post(f"/transactions/{transaction_id}/words", json=change)
    assert said.status_code == 204, said.text
    booked(app)


def waiting(app) -> list[dict]:
    return [of for of in open_points(app) if of["kind"] == "note"]


def shape(app, transaction_id: str) -> tuple:
    """What a note says now: its day, what moved, what the money was for, and the lines of files that it rests on."""
    found = transaction(app, transaction_id)
    names = {of["id"]: of["name"] for of in app.get("/accounts").json()["items"]}
    return (
        found["day"],
        found["memo"],
        sorted((names[of["account_id"]], of["direction"], Decimal(of["amount"])) for of in found["lines"]),
        [of["text"] for of in found["evidence"]],
        found["waiting"],
    )


@pytest.mark.uc("UC-26")
@pytest.mark.parametrize("statement_first", [True, False])
def test_the_amount_and_the_day_are_the_statement_s_and_the_note_says_what_for(
    statement_first, start, sign_in, work, model, read_files
):
    """S4: the statement then the note, or the reverse, comes to the same."""
    a_model(model)
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, {"december.csv": DECEMBER})
    bank, gym = bank_account(app)["id"], expense(app, "Gym")
    if statement_first:
        upload_all(app, read_files, {"january.csv": JANUARY})
    typed = note(app, "2026-01-10", "Gym for the year", "4980.00", gym, bank)
    if not statement_first:
        assert spending(app) == {"Gym": 4980}
        upload_all(app, read_files, {"january.csv": JANUARY})

    bank_name = bank_account(app)["name"]
    assert shape(app, typed) == (
        "2026-01-12",
        "Gym for the year",
        sorted([("Gym", "debit", 4980), (bank_name, "credit", 4980)]),
        ["RIVERSIDE GYM"],
        "",
    )
    assert spending(app) == {"Gym": 4980, "Expense - To Confirm": 1000}
    assert not waiting(app)


@pytest.mark.uc("UC-26")
def test_a_note_of_another_amount_waits_is_attached_split_off_and_outlives_its_statement(
    start, sign_in, work, model, read_files
):
    """S3 and S6: the statement is followed and never both; without it the note's amount is back, under the same id."""
    a_model(model)
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, {"december.csv": DECEMBER, "january.csv": JANUARY})
    bank, gym = bank_account(app)["id"], expense(app, "Gym")
    bank_name = bank_account(app)["name"]
    typed = note(app, "2026-01-10", "Gym for the year", "5000.00", gym, bank)

    # It waits: the statement says all the money of January, and nothing is counted twice.
    assert spending(app) == {"Expense - Memberships": 4980, "Expense - To Confirm": 1000}
    assert shape(app, typed) == ("2026-01-10", "Gym for the year", [], [], "covered")
    (point,) = waiting(app)
    assert (point["transaction_id"], point["name"], Decimal(point["amount"]), point["account_id"]) == (
        typed,
        "Gym for the year",
        5000,
        bank,
    )
    # A report package of those days says that it waits.
    frozen = app.post("/reports/packages", json={"start_date": "2026-01-01", "end_date": "2026-01-31"})
    assert frozen.status_code == 201, frozen.text
    said = [of["says"] for of in frozen.json()["document"]["open_points"] if of["kind"] == "note"]
    assert said == ["The note Gym for the year of SGD 5,000.00 waits for an answer: it is in no report."]

    # The person says that it is that line: the line's amount and day, the note's account and words.
    say(app, typed, aspect="pair", row_id=point["row_id"], same=True)
    attached = (
        "2026-01-12",
        "Gym for the year",
        sorted([("Gym", "debit", 4980), (bank_name, "credit", 4980)]),
        ["RIVERSIDE GYM"],
        "",
    )
    assert shape(app, typed) == attached
    assert spending(app) == {"Gym": 4980, "Expense - To Confirm": 1000}
    assert not waiting(app)

    # Split off, it waits again, and stays off.
    say(app, typed, aspect="alone")
    assert spending(app) == {"Expense - Memberships": 4980, "Expense - To Confirm": 1000}
    assert shape(app, typed)[-1] == "covered"
    say(app, typed, aspect="pair", row_id=point["row_id"], same=True)
    assert shape(app, typed) == attached

    # What a person says of it since holds for it, once: another category, and an amount that was read wrong.
    say(app, typed, aspect="category", category="HEALTHCARE")
    assert spending(app) == {"Expense - Healthcare": 4980, "Expense - To Confirm": 1000}
    say(app, typed, aspect="amount", amount="4970.00")
    assert spending(app)["Expense - Healthcare"] == 4970
    assert transaction(app, typed)["waiting"] == ""

    january = next(of for of in app.get("/files").json()["items"] if of["name"] == "january.csv")
    assert app.delete(f"/files/{january['id']}").status_code == 204
    booked(app)
    assert spending(app) == {"Gym": 5000}
    assert shape(app, typed) == (
        "2026-01-10",
        "Gym for the year",
        sorted([("Gym", "debit", 5000), (bank_name, "credit", 5000)]),
        [],
        "",
    )


@pytest.mark.uc("UC-26")
def test_cash_that_was_taken_out_is_not_spent_twice(start, sign_in, work, model, read_files):
    """S8: what a note says cash paid comes out of the withdrawal; only what is more than it is new money."""
    a_model(model)
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, {"january.csv": JANUARY})
    cash = app.post("/accounts", json={"name": "Cash in hand", "type": "asset", "currency": "SGD"}).json()["id"]
    meals = expense(app, "Meals")
    spent = {"Expense - Memberships": 4980, "Expense - To Confirm": 1000}
    assert spending(app) == spent

    lunch = note(app, "2026-01-22", "Lunch at the market", "200.00", meals, cash)
    assert spending(app) == spent | {"Expense - To Confirm": 800, "Meals": 200}
    day, memo, lines, evidence, state = shape(app, lunch)
    assert (day, memo, evidence, state) == ("2026-01-20", "Lunch at the market", ["ATM 0311"], "")

    note(app, "2026-01-25", "A bicycle", "900.00", meals, cash)
    assert spending(app) == {"Expense - Memberships": 4980, "Meals": 1100}

    # Taken off the withdrawal, the lunch is cash of its own.
    say(app, lunch, aspect="alone")
    assert spending(app) == {"Expense - Memberships": 4980, "Expense - To Confirm": 100, "Meals": 1100}
    assert account(app, "Cash in hand")
    assert [of["memo"] for of in journal(app) if of["day"] == "2026-01-22"] == ["Lunch at the market"]


# A second account, and an export that prints no balances.
RECEIVED = export(
    "Second account of", "222-000-888", "2026-01-01", "2026-01-31", "100.00", "109.00", "2026-01-24,FROM A FRIEND,9.00"
)
SECOND = export(
    "Second account of", "222-000-888", "2026-01-01", "2026-02-28", "100.00", "598.00", "2026-02-02,FROM 0999,498.00"
)
SENDING = export(*ACCOUNT, "2026-01-01", "2026-01-31", "9000.00", "8500.00", "2026-01-30,TO 0888,-500.00")
BARE_LAYOUT = {
    "header_line": 1,
    "date": 0,
    "description": [1],
    "amount": 2,
    "positive_is": "in",
    "currency": "SGD",
    "account_cell": [0, 1],
}
BARE = (
    b"Pocket account of,333-000-111\nDate,Details,Amount\n2026-01-12,CORNER STALL,-40.00\n2026-01-14,TOY BARN,-75.00\n"
)


def row_of(app, text: str) -> str:
    """The row that the transaction of this wording is of."""
    (listed,) = [of for of in app.get("/transactions").json()["items"] if of["memo"] == text]
    (row,) = [of["row_id"] for of in transaction(app, listed["id"])["evidence"]]
    return row


def total(app, start: str = "2026-01-01", end: str = "2026-01-31") -> Decimal:
    return sum(spending(app, start, end).values(), Decimal(0))


def account_of(app, number: str) -> str:
    """The id of the account of a file whose number ends like this."""
    (found,) = [
        of["id"] for of in app.get("/accounts").json()["items"] if of["file_ids"] and of["name"].endswith(number)
    ]
    return found


@pytest.mark.uc("UC-26")
def test_a_receipt_and_a_note_of_one_payment_are_counted_once_beside_the_statement(
    start, sign_in, work, model, read_files
):
    a_model(model)
    model.says("Second account of", LAYOUT)
    pictures = {
        300: receipt("RIVERSIDE GYM", "2026-01-11", "4900.00"),
        310: receipt("HILL BAKERY", "2026-01-24", "9.00"),
    }
    model.sees = lambda found: pictures[Image.open(io.BytesIO(found[0])).width]
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, {"january.csv": JANUARY})
    bank, gym = bank_account(app)["id"], expense(app, "Gym")
    upload_all(app, read_files, {"received.csv": RECEIVED})
    for width in pictures:
        sent = app.post("/files", files={"file": (f"photo-{width}.png", photo(width))}, data={"account_id": bank})
        assert sent.status_code == 201, sent.text
    read_files(app)
    booked(app)
    typed = note(app, "2026-01-10", "Gym for the year", "4900.00", gym, bank)

    # A receipt that waits is no side of a transfer: what arrived elsewhere stays in the books.
    assert Decimal(report(app, "income-statement", start_date="2026-01-01", end_date="2026-01-31")["total_income"]) == 9

    # The statement says the money of January: the note and its receipt wait as one, the other receipt by itself.
    assert total(app) == 5980
    assert sorted((of["name"], of["receipt"]) for of in waiting(app)) == [
        ("Gym for the year", False),
        ("HILL BAKERY", True),
    ]
    assert shape(app, typed)[3:] == (["RIVERSIDE GYM"], "covered")
    say(app, typed, aspect="pair", row_id=row_of(app, "RIVERSIDE GYM"), same=True)
    assert total(app) == 5980
    assert shape(app, typed)[0] == "2026-01-12"
    assert spending(app)["Gym"] == 4980

    # A receipt that is struck out is asked about no more.
    (point,) = waiting(app)
    say(app, point["transaction_id"], aspect="void")
    assert not waiting(app)
    assert total(app) == 5980


@pytest.mark.uc("UC-26")
def test_a_transfer_that_arrives_short_and_later_keeps_each_side_on_its_day(start, sign_in, work, model, read_files):
    a_model(model)
    model.says("Second account of", LAYOUT)
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, {"sending.csv": SENDING, "second.csv": SECOND})
    sent, got = account_of(app, "0999"), account_of(app, "0888")
    typed = type_entry(app, "2026-01-30", "To the second account", (got, "debit", "500.00"), (sent, "credit", "500.00"))
    assert typed.status_code == 201, typed.text
    (point,) = waiting(app)
    assert (point["transaction_id"], point["reason"]) == (typed.json()["id"], "covered")
    say(app, typed.json()["id"], aspect="pair", row_id=point["row_id"], same=True)

    def held_on(day: str) -> dict[str, Decimal]:
        sheet = report(app, "balance-sheet", as_of_date=day)
        assert sheet["is_balanced"]
        return {of["name"]: Decimal(of["amount"]) for of in sheet["assets"] if Decimal(of["amount"])}

    names = {of["id"]: of["name"] for of in app.get("/accounts").json()["items"]}
    assert held_on("2026-01-31")[names[sent]] == 8500
    assert held_on("2026-01-31")[names[got]] == 100  # it has not arrived yet
    assert held_on("2026-02-28")[names[got]] == 598
    assert spending(app, "2026-01-01", "2026-02-28") == {"Expense - To Confirm": 2}
    assert not waiting(app)


@pytest.mark.uc("UC-26")
def test_cash_of_two_withdrawals_and_cash_that_a_person_put_aside(start, sign_in, work, model, read_files):
    a_model(model)
    app = sign_in(start())
    work(**model.settings)
    two = export(
        *ACCOUNT, "2026-01-01", "2026-01-31", "9000.00", "8400.00",
        "2026-01-05,ATM 0311,-500.00",
        "2026-01-18,ATM 0311,-100.00",
    )  # fmt: skip
    upload_all(app, read_files, {"january.csv": two})
    bank, meals = bank_account(app)["id"], expense(app, "Meals")

    def made(name: str) -> str:
        found = app.post("/accounts", json={"name": name, "type": "asset", "currency": "SGD"})
        assert found.status_code == 201, found.text
        return found.json()["id"]

    cash = made("Cash in hand")
    note(app, "2026-01-20", "A dinner", "300.00", meals, cash)
    assert spending(app) == {"Expense - To Confirm": 300, "Meals": 300}

    # Put aside, the money of a withdrawal is not spent; what is paid from there is, and comes out of the other one.
    jar = made("Jar")
    aside = type_entry(app, "2026-01-05", "Into the jar", (jar, "debit", "500.00"), (bank, "credit", "500.00"))
    assert aside.status_code == 201, aside.text
    note(app, "2026-01-21", "Tea", "50.00", meals, jar)
    # What was taken out and not put aside is 100: the dinner, and 200 of it that no withdrawal covers. And the tea.
    assert total(app) == 350
    assert not waiting(app)


@pytest.mark.uc("UC-26")
def test_a_note_that_looks_like_a_line_of_a_file_without_balances_waits_until_it_is_answered(
    start, sign_in, work, model, read_files
):
    a_model(model)
    model.says("Pocket account of", BARE_LAYOUT)
    pictures = {320: receipt("TOY BARN", "2026-01-15", "74.00")}
    model.sees = lambda found: pictures[Image.open(io.BytesIO(found[0])).width]
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, {"pocket.csv": BARE})
    pocket, meals = bank_account(app)["id"], expense(app, "Meals")
    close = note(app, "2026-01-13", "Noodles", "41.00", meals, pocket)
    note(app, "2026-01-13", "A book", "12.00", meals, pocket)  # like no line: it counts
    assert total(app) == 127
    (point,) = waiting(app)
    assert (point["transaction_id"], point["reason"], point["receipt"]) == (close, "alike", False)

    # What the note paid from there cannot be deleted while the note waits.
    assert app.delete(f"/accounts/{meals}").status_code == 409
    say(app, close, aspect="pair", row_id=point["row_id"], same=False)
    assert total(app) == 168
    assert not waiting(app)

    sent = app.post("/files", files={"file": ("photo-320.png", photo(320))}, data={"account_id": pocket})
    assert sent.status_code == 201, sent.text
    read_files(app)
    booked(app)
    (point,) = waiting(app)
    assert (point["reason"], point["receipt"], total(app)) == ("alike", True, 168)
    say(app, point["transaction_id"], aspect="alone")
    assert total(app) == 242
    assert not waiting(app)


@pytest.mark.uc("UC-26")
def test_what_fills_a_gap_of_a_statement_counts_and_a_split_typed_after_an_answer_is_kept(
    start, sign_in, work, model, read_files
):
    """S5 beside it: a note of exactly what a statement leaves open is money of that account."""
    a_model(model)
    app = sign_in(start())
    work(**model.settings)
    short = export(*ACCOUNT, "2026-01-01", "2026-01-31", "9000.00", "3990.00", "2026-01-12,RIVERSIDE GYM,-4980.00")
    upload_all(app, read_files, {"january.csv": short})
    bank, gym, meals = bank_account(app)["id"], expense(app, "Gym"), expense(app, "Meals")
    note(app, "2026-01-19", "Paid at the desk", "30.00", meals, bank)
    assert spending(app) == {"Expense - Memberships": 4980, "Meals": 30}
    assert not waiting(app)

    # The line was said to be something else; a split that is typed after it says more, and holds.
    (line,) = [of for of in app.get("/transactions").json()["items"] if of["memo"] == "RIVERSIDE GYM"]
    say(app, line["id"], aspect="category", category="HEALTHCARE")
    body = [("debit", gym, "4000.00"), ("debit", meals, "980.00"), ("credit", bank, "4980.00")]
    typed = type_entry(app, "2026-01-12", "Gym and lunches", *[(of, way, amount) for way, of, amount in body])
    assert typed.status_code == 201, typed.text
    assert spending(app) == {"Gym": 4000, "Meals": 1010}


CARD = ("Card account of", "4000-0000-0000-4321")
# The card owed 60 before its first file. In November a meal and clothes are bought and a part of the clothes goes back;
# in December a ride is bought and the bank pays the card 400.
CARD_NOVEMBER = export(
    *CARD, "2025-11-01", "2025-11-30", "-60.00", "-510.00",
    "2025-11-03,NOODLE HOUSE,-300.00",
    "2025-11-05,THREADS SHOP,-200.00",
    "2025-11-10,THREADS SHOP RETURN,50.00",
)  # fmt: skip
CARD_DECEMBER = export(
    *CARD, "2025-12-01", "2025-12-31", "-510.00", "-150.00",
    "2025-12-08,METRO TOPUP,-40.00",
    "2025-12-20,PAYMENT RECEIVED,400.00",
)  # fmt: skip
PAYING = export(*ACCOUNT, "2025-12-01", "2025-12-31", "5000.00", "4600.00", "2025-12-20,CARD PAYMENT,-400.00")
CARD_SAID = {
    "NOODLE HOUSE": "DINING",
    "THREADS SHOP": "SHOPPING",
    "THREADS SHOP RETURN": "SHOPPING",
    "METRO TOPUP": "TRANSPORT",
    "PAYMENT RECEIVED": "CARD_REPAYMENT",
    "CARD PAYMENT": "CARD_REPAYMENT",
}


def moved(app, start: str, end: str) -> dict[str, Decimal]:
    """What the cash flow statement says, by label."""
    found = report(app, "cash-flow", start_date=start, end_date=end)
    assert found["cash_bridge"]["reconciles"]
    return {of["description"]: Decimal(of["amount"]) for of in found["lines"]}


def paid(found: list[dict]) -> list[tuple[str, Decimal]]:
    return sorted((of["memo"], Decimal(of["amount"])) for of in found)


@pytest.mark.uc("UC-29", "UC-45")
def test_a_card_is_spent_the_day_it_is_used_and_paid_for_under_what_was_bought(start, sign_in, work, model, read_files):
    """S10: November's meal is November's spending and December's money, under the label of the meal."""
    model.judges = lambda payers: [
        {"index": of["index"], "category": CARD_SAID[of["text"]], "why": "printed"} for of in payers
    ]
    model.says(CARD[0], LAYOUT | {"card": True})
    model.says(ACCOUNT[0], LAYOUT)
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, {"card-november.csv": CARD_NOVEMBER, "card-december.csv": CARD_DECEMBER})
    upload_all(app, read_files, {"bank.csv": PAYING})
    november, december = ("2025-11-01", "2025-11-30"), ("2025-12-01", "2025-12-31")

    # Spent when the card was used; no money moved then.
    spent = {"Expense - Dining": Decimal(300), "Expense - Shopping": Decimal(150)}
    assert spending(app, *november) == spent
    assert moved(app, *november) == {}
    assert spending(app, *december) == {"Expense - Transport": 40}

    # The 400 paid the oldest first, and what came back paid off its own purchase. What was owed before the first file
    # has no label.
    cash = {"No label": -60, "Living › Dining": -300, "Living › Shopping": -40}
    assert moved(app, *december) == cash
    # November spent without paying; December paid, the 60 that no purchase is behind among it.
    for (first, last), profit, debt in ((november, -450, 450), (december, -40, -360)):
        bridge = report(app, "cash-flow/bridge", start_date=first, end_date=last)
        assert Decimal(bridge["operating_profit"]) == profit
        assert [(of["key"], Decimal(of["amount"])) for of in bridge["steps"]] == [("card_debt", debt)]
        assert Decimal(bridge["net_cash_flow"]) == profit + debt
    (blind,) = report(app, "cash-flow/bridge", start_date=december[0], end_date=december[1])["buckets"]
    assert (blind["key"], Decimal(blind["money_out"]), Decimal(blind["net"])) == ("card_without_rows", 60, -60)
    by_label = report(app, "cash-flow", start_date=december[0], end_date=december[1])["by_label"]
    assert [(of["name"], Decimal(of["total"])) for of in by_label if of["parent_id"] is None] == [
        ("Living", -340),
        ("No label", -60),
    ]

    # A line of the statement opens to the payment, and says which purchases of its label it paid.
    (meal,) = [
        of
        for of in report(app, "cash-flow", start_date=december[0], end_date=december[1])["lines"]
        if of["description"] == "Living › Dining"
    ]
    params = {"start_date": december[0], "end_date": december[1], "line_id": meal["line_id"]}
    (behind,) = app.get("/reports/cash-flow/entries", params=params).json()["items"]
    assert paid(behind["paid_for"]) == [("NOODLE HOUSE", -300)]

    # A transaction says what it paid, and a purchase when it was paid.
    listed = app.get("/transactions", params={"start": november[0], "end": december[1]}).json()["items"]
    by_memo = {of["memo"]: of["id"] for of in listed}
    (payment,) = [of for of in listed if of["transfer"]]
    assert paid(transaction(app, payment["id"])["settles"]) == [("", 60), ("NOODLE HOUSE", 300), ("THREADS SHOP", 40)]
    assert paid(transaction(app, by_memo["NOODLE HOUSE"])["settled_by"]) == [(payment["memo"], 300)]
    assert transaction(app, by_memo["METRO TOPUP"])["settled_by"] == []

    # It is worked out when it is read: another label on November's meal moves December's money with it.
    labels = {of["name"]: of for of in app.get("/tags").json()["items"]}
    say(app, by_memo["NOODLE HOUSE"], aspect="tag", group_id=labels["Use"]["id"], tag_ids=[labels["Home"]["id"]])
    assert moved(app, *december) == {"No label": -60, "Living › Home": -300, "Living › Shopping": -40}


def unexplained(app, start: str = "2026-01-01", end: str = "2026-01-31") -> tuple:
    """What the three statements say of the period that no record says: the income statement's figure, the cash flow's,
    and by line of the balance sheet of its last day."""
    income = report(app, "income-statement", start_date=start, end_date=end)
    flow = report(app, "cash-flow", start_date=start, end_date=end)
    sheet = report(app, "balance-sheet", as_of_date=end)
    assert sheet["is_balanced"] and flow["cash_bridge"]["reconciles"], (sheet["equation_delta"], flow["cash_bridge"])
    under = {
        of["name"]: Decimal(of["unexplained"])
        for of in [*sheet["assets"], *sheet["liabilities"]]
        if Decimal(of["unexplained"])
    }
    return Decimal(income["unexplained"]), Decimal(flow["cash_bridge"]["unexplained"]), under


def note_total(app, account_id: str, month: str, change: str) -> None:
    noted = app.post("/noted-totals", json={"account_id": account_id, "first_month": month, "change": change})
    assert noted.status_code == 201, noted.text
    booked(app)


def totals(app) -> list[tuple]:
    found = app.get("/noted-totals").json()["items"]
    return [(of["used"], Decimal(of["change"]), Decimal(of["unexplained"])) for of in found]


@pytest.mark.uc("UC-26")
def test_two_notes_and_a_total_of_a_month_without_a_statement_count_once_when_it_arrives(
    start, sign_in, work, model, read_files
):
    """S2: until the statement, the notes are the spending and what the total has beyond them is unexplained."""
    a_model(model)
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, {"december.csv": DECEMBER})
    bank, gym, pocket = bank_account(app)["id"], expense(app, "Gym"), expense(app, "Pocket money")
    bank_name = bank_account(app)["name"]

    # Of the gym only the month is known.
    lines = [
        {"account_id": gym, "direction": "debit", "amount": "4980.00"},
        {"account_id": bank, "direction": "credit", "amount": "4980.00"},
    ]
    body = {"day": "2026-01-03", "month_only": True, "memo": "Gym for the year", "lines": lines}
    typed = app.post("/journal-entries", json=body)
    assert typed.status_code == 201, typed.text
    typed = typed.json()["id"]
    note(app, "2026-01-21", "Cash for the market", "1000.00", pocket, bank)
    labels = {of["name"]: of for of in app.get("/tags").json()["items"]}
    say(app, typed, aspect="tag", group_id=labels["Use"]["id"], tag_ids=[labels["Health"]["id"]])
    note_total(app, bank, "2026-01", "-6000.00")

    found = transaction(app, typed)
    assert (found["day"], found["month_only"]) == ("2026-01-31", True)
    assert spending(app) == {"Gym": 4980, "Pocket money": 1000}
    assert unexplained(app) == (-20, -20, {bank_name: -20})
    assert (
        Decimal(report(app, "income-statement", start_date="2026-01-01", end_date="2026-01-31")["net_income"]) == -6000
    )
    assert totals(app) == [(True, -6000, -20)]

    upload_all(app, read_files, {"january.csv": JANUARY})
    found = transaction(app, typed)
    assert (found["day"], found["month_only"], [of["text"] for of in found["evidence"]]) == (
        "2026-01-12",
        False,
        ["RIVERSIDE GYM"],
    )
    assert [of["tag_ids"][-1:] for of in found["tags"] if of["group_id"] == labels["Use"]["id"]] == [
        [labels["Health"]["id"]]
    ]
    assert spending(app) == {"Gym": 4980, "Pocket money": 1000}
    assert unexplained(app) == (0, 0, {})
    assert totals(app) == [(False, -6000, 0)]
    assert not waiting(app)


SAVINGS = export(*ACCOUNT, "2025-12-01", "2025-12-31", "41000.00", "40000.00", "2025-12-15,PAY NOVA,-1000.00")
# Of the two months after December: the fund that was bought, and nothing else.
SAVINGS_LATER = export(
    *ACCOUNT, "2026-01-01", "2026-02-28", "40000.00", "35000.00", "2026-01-15,BUY HARBOUR BROKERS FUND,-5000.00"
)


def fund(on: str, units: int, price: str, value: str) -> bytes:
    return (
        f"Holdings of,555-000-3333,As of,{on}\n"
        "Symbol,Name,Units,Price,Market Value,Currency\n"
        f"QZX,Quartz Index Fund,{units},{price},{value},SGD\n"
    ).encode()


@pytest.mark.uc("UC-26", "UC-32")
def test_a_fund_bought_and_a_loan_repaid_without_statements_show_the_change_of_price_alone_as_value(
    start, sign_in, work, model, read_files
):
    """S12: the loan's principal cancels against the savings; what the new units are worth beyond what was paid for
    them is unexplained until the statement, and then a change of value."""
    model.judges = lambda payers: [
        {"index": of["index"], "category": "INVESTMENT_TRADE" if "FUND" in of["text"] else "OTHER_EXPENSE", "why": "-"}
        for of in payers
    ]
    model.says(ACCOUNT[0], LAYOUT)
    model.says("Holdings of", HOLDINGS_LAYOUT)
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, {"savings.csv": SAVINGS})
    bank = bank_account(app)["id"]
    bank_name = bank_account(app)["name"]
    upload_all(app, read_files, {"fund-december.csv": fund("2025-12-31", 100, "10.00", "1000.00")})
    loan = app.post("/accounts", json={"name": "Home loan", "type": "liability", "currency": "SGD", "kind": "mortgage"})
    assert loan.status_code == 201, loan.text
    loan = loan.json()["id"]
    body = {"day": "2025-12-31", "balances": {loan: "200000.00"}}
    assert app.put("/accounts/opening-balances", json=body).status_code == 204

    def gain(day: str) -> Decimal:
        return Decimal(report(app, "balance-sheet", as_of_date=day)["investment_gain_loss"])

    at_first = gain("2025-12-31")
    note_total(app, bank, "2026-01", "-8000.00")
    note_total(app, loan, "2026-01", "-3000.00")
    upload_all(app, read_files, {"fund-february.csv": fund("2026-02-28", 600, "10.50", "6300.00")})

    # 8000 left the savings. 3000 of it is the loan's and 5250 is in the new units: 250 nobody can say.
    two_months = ("2026-01-01", "2026-02-28")
    said, moved_cash, under = unexplained(app, *two_months)
    assert (said, moved_cash) == (250, -8000), under
    assert under == {bank_name: -8000, "Home loan": -3000, "Harbour Brokers 3333 holdings": 5250}
    assert gain("2026-02-28") - at_first == 50  # the change of price of the 100 units that were held

    upload_all(app, read_files, {"savings-later.csv": SAVINGS_LATER})
    said, moved_cash, under = unexplained(app, *two_months)
    assert (said, moved_cash) == (3000, 0), under  # the loan has no statement: its total stands
    assert under == {"Home loan": -3000}
    assert gain("2026-02-28") - at_first == 300  # 600 units at 10.50, less 100 at 10.00 and the 5000 paid
    # Of the loan's total all is unexplained still; the savings' total is not used any more.
    assert sorted(totals(app)) == [(False, -8000, 0), (True, -3000, -3000)]


def of_january(app, memo: str) -> list[str]:
    """The transactions of January that the list names so."""
    found = app.get("/transactions", params={"start": "2026-01-01", "end": "2026-01-31"})
    assert found.status_code == 200, found.text
    return [of["id"] for of in found.json()["items"] if of["memo"] == memo]


@pytest.mark.uc("UC-12", "UC-26")
def test_a_receipt_of_a_line_that_a_statement_has_changes_no_figure(start, sign_in, work, model, read_files):
    """S1: spending is unchanged, and the line has one more piece of evidence."""
    a_model(model)
    model.sees = lambda pictures: receipt("RIVERSIDE GYM", "2026-01-11", "4980.00")
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, {"december.csv": DECEMBER, "january.csv": JANUARY})
    before = spending(app)
    (bought,) = of_january(app, "RIVERSIDE GYM")
    assert len(transaction(app, bought)["evidence"]) == 1

    sent = app.post("/files", files={"file": ("receipt.png", photo(300))})
    assert sent.status_code == 201, sent.text
    read_files(app)
    booked(app)

    assert spending(app) == before
    assert of_january(app, "RIVERSIDE GYM") == [bought]
    assert len(transaction(app, bought)["evidence"]) == 2


@pytest.mark.uc("UC-26")
def test_two_equal_purchases_on_a_day_that_two_statements_share_are_two(start, sign_in, work, model, read_files):
    """S7: not one, and not four."""
    a_model(model)
    app = sign_in(start())
    work(**model.settings)
    twice = ("2026-01-15,KIOSK 7,-10.00", "2026-01-15,KIOSK 7,-10.00")
    first = export(*ACCOUNT, "2026-01-01", "2026-01-15", "100.00", "80.00", *twice)
    second = export(*ACCOUNT, "2026-01-15", "2026-01-31", "100.00", "80.00", *twice)

    upload_all(app, read_files, {"first.csv": first, "second.csv": second})

    assert len(of_january(app, "KIOSK 7")) == 2
    assert sum(spending(app).values()) == 20
    assert Decimal(report(app, "balance-sheet", as_of_date="2026-01-31")["total_assets"]) == 80


@pytest.mark.uc("UC-26", "UC-52")
def test_the_first_change_is_taken_back_and_the_split_and_the_evidence_stay(start, sign_in, work, model, read_files):
    """S11: change the category, split, add evidence, then undo the first step."""
    a_model(model)
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, {"december.csv": DECEMBER, "january.csv": JANUARY})
    (bought,) = of_january(app, "RIVERSIDE GYM")
    say(app, bought, aspect="category", category="DINING")
    say(app, bought, aspect="split", shares=[{"category": "OFFICE", "amount": "980"}])
    say(app, bought, aspect="remark", kind="receipt", text="Two chairs", amount="4980")
    split, spent = transaction(app, bought)["lines"], spending(app)
    first = [of for of in transaction(app, bought)["changes"] if of["aspect"] == "category"][0]["id"]

    undone = app.post(f"/transactions/{bought}/undo", json={"act": first})

    assert undone.status_code == 204, undone.text
    booked(app)
    one = transaction(app, bought)
    assert spending(app) == spent
    assert [of["account_id"] for of in one["lines"]] == [of["account_id"] for of in split]
    assert [(of["kind"], of["text"]) for of in one["remarks"]] == [("receipt", "Two chairs")]
