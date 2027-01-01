"""Each amount is counted once, and only when the design says it counts: what waits for an answer is in no report, a
transfer between own accounts is one transaction, and a noted total stays until the statements are complete. Every
name, number and figure is invented.
"""

from decimal import Decimal

import pytest
from household_books import booked, report
from test_acceptance import (
    ACCOUNT,
    BARE_LAYOUT,
    DECEMBER,
    JANUARY,
    SENDING,
    a_model,
    account_of,
    expense,
    note,
    note_total,
    of_january,
    paid,
    say,
    shape,
    spending,
    totals,
    transaction,
    unexplained,
    waiting,
)
from test_holdings import EXPORT as HOLDINGS_LAYOUT
from test_journal import bank_account
from test_receipts import a_model_of_the_photos, photo, receipt
from test_to_confirm import LAYOUT, export, open_points, upload_all


def made(app, name: str, type_: str = "asset", currency: str = "SGD") -> str:
    found = app.post("/accounts", json={"name": name, "type": type_, "currency": currency})
    assert found.status_code == 201, found.text
    return found.json()["id"]


def sheet_on(app, day: str) -> dict[str, Decimal]:
    """What the balance sheet of a day says of each account that something is on."""
    found = report(app, "balance-sheet", as_of_date=day)
    assert found["is_balanced"]
    lines = found["assets"] + found["liabilities"]
    return {of["name"]: Decimal(of["amount"]) for of in lines if Decimal(of["amount"])}


def photographed(app, read_files, width: int, account_id: str | None = None) -> str:
    """Upload a picture, of which the person may say which account paid; the id of the file."""
    data = {"account_id": account_id} if account_id else {}
    sent = app.post("/files", files={"file": (f"photo-{width}.png", photo(width))}, data=data)
    assert sent.status_code == 201, sent.text
    read_files(app)
    booked(app)
    return sent.json()["id"]


@pytest.mark.uc("UC-11", "UC-12")
def test_a_receipt_of_no_known_account_waits_for_one_and_is_counted_then(start, sign_in, work, model, read_files):
    a_model_of_the_photos(model, {300: receipt("HILL BAKERY", "2026-01-09", "6.50")})
    app = sign_in(start())
    work(**model.settings)
    file_id = photographed(app, read_files, 300)

    # Nobody has said which account paid: it waits in the list of what is open, and is in no report.
    assert spending(app) == {}
    assert sheet_on(app, "2026-01-31") == {}
    (point,) = [of for of in open_points(app) if of["kind"] == "receipt"]
    assert (point["name"], Decimal(point["amount"]), point["file_id"]) == ("HILL BAKERY", Decimal("6.50"), file_id)
    (listed,) = app.get("/transactions").json()["items"]
    assert point["transaction_id"] == listed["id"]
    assert (listed["waiting"], listed["lines"]) == ("account", [])
    assert not waiting(app)  # one question of it, not two
    assert not app.get("/payers").json()["items"]

    # Paid in cash: it is counted on the cash account.
    cash = made(app, "Cash in hand")
    said = app.patch(f"/files/{file_id}", json={"account_id": cash})
    assert said.status_code == 204, said.text
    booked(app)
    assert spending(app) == {"Expense - Dining": Decimal("6.50")}
    # Nothing says what the cash account held, so it is not below zero: what is in it is not known.
    (line,) = report(app, "balance-sheet", as_of_date="2026-01-31")["assets"]
    assert (line["name"], Decimal(line["amount"]), line["balance_unknown"]) == ("Cash in hand", 0, True)
    assert transaction(app, listed["id"])["waiting"] == ""
    assert not [of for of in open_points(app) if of["kind"] == "receipt"]


@pytest.mark.uc("UC-12", "UC-26")
def test_a_receipt_paid_in_cash_comes_out_of_the_withdrawal_as_a_note_does(start, sign_in, work, model, read_files):
    a_model(model)
    model.sees = lambda pictures: receipt("HILL BAKERY", "2026-01-22", "6.50")
    judged = model.judges
    model.judges = lambda payers: [
        of | ({"category": "DINING"} if asked["text"] == "HILL BAKERY" else {})
        for of, asked in zip(judged(payers), payers, strict=True)
    ]
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, {"january.csv": JANUARY})
    cash, meals = made(app, "Cash in hand"), expense(app, "Meals")

    photographed(app, read_files, 300, cash)

    spent = {"Expense - Memberships": 4980, "Expense - Dining": Decimal("6.50")}
    assert spending(app) == spent | {"Expense - To Confirm": Decimal("993.50")}
    assert "Cash in hand" not in sheet_on(app, "2026-01-31")  # no money left the cash that the withdrawal is
    (bought,) = of_january(app, "HILL BAKERY")
    assert sorted(of["text"] for of in transaction(app, bought)["evidence"]) == ["ATM 0311", "HILL BAKERY"]
    # A note of what cash paid comes out of the same withdrawal, though a receipt is on the cash account.
    note(app, "2026-01-23", "Lunch at the market", "200.00", meals, cash)
    assert spending(app) == spent | {"Expense - To Confirm": Decimal("793.50"), "Meals": 200}

    # Kept apart from the withdrawal, the receipt is money of its own.
    say(app, bought, aspect="alone")
    assert spending(app) == spent | {"Expense - To Confirm": 800, "Meals": 200}


@pytest.mark.uc("UC-26")
def test_a_noted_total_is_used_for_the_days_after_the_last_statement(start, sign_in, work, model, read_files):
    a_model(model)
    app = sign_in(start())
    work(**model.settings)
    half = export(*ACCOUNT, "2026-01-01", "2026-01-15", "9000.00", "4020.00", "2026-01-12,RIVERSIDE GYM,-4980.00")
    upload_all(app, read_files, {"half.csv": half})
    bank, name = bank_account(app)["id"], bank_account(app)["name"]

    note_total(app, bank, "2026-01", "-6000.00")

    # The statement says 4980 of the 6000; the rest moved after it.
    assert unexplained(app) == (-1020, -1020, {name: -1020})
    assert totals(app) == [(True, -6000, -1020)]
    assert sheet_on(app, "2026-01-15")[name] == 4020
    assert sheet_on(app, "2026-01-31")[name] == 3000

    # Once the statements hold every day of the month, the total is not used.
    rest = export(*ACCOUNT, "2026-01-16", "2026-01-31", "4020.00", "3000.00", "2026-01-20,ATM 0311,-1020.00")
    upload_all(app, read_files, {"rest.csv": rest})
    assert unexplained(app) == (0, 0, {})
    assert totals(app) == [(False, -6000, 0)]


@pytest.mark.uc("UC-26")
def test_a_noted_total_is_used_for_the_days_before_the_first_statement(start, sign_in, work, model, read_files):
    a_model(model)
    app = sign_in(start())
    work(**model.settings)
    later = export(*ACCOUNT, "2026-01-16", "2026-01-31", "5000.00", "4000.00", "2026-01-20,ATM 0311,-1000.00")
    upload_all(app, read_files, {"later.csv": later})
    bank, name = bank_account(app)["id"], bank_account(app)["name"]

    note_total(app, bank, "2026-01", "-6000.00")

    # 5000 left before the statement: the balances that it prints stay, and the account held that much more before.
    assert unexplained(app) == (-5000, -5000, {name: -5000})
    assert totals(app) == [(True, -6000, -5000)]
    assert sheet_on(app, "2026-01-01")[name] == 10000
    assert sheet_on(app, "2026-01-16")[name] == 5000
    assert sheet_on(app, "2026-01-31")[name] == 4000


# What arrives is 2 short of what left.
ARRIVING = export(
    "Second account of", "222-000-888", "2026-01-01", "2026-02-28", "100.00", "598.00", "2026-02-02,FROM 0999,498.00"
)


@pytest.mark.uc("UC-26")
def test_a_transfer_that_arrives_short_by_a_fee_is_one_transaction(start, sign_in, work, model, read_files):
    model.judges = lambda payers: [
        {"index": of["index"], "category": {"TO 0888": "TRANSFER"}.get(of["text"], "TO_CONFIRM"), "why": "printed"}
        for of in payers
    ]
    model.says(ACCOUNT[0], LAYOUT)
    model.says("Second account of", LAYOUT)
    app = sign_in(start())
    work(**model.settings)

    upload_all(app, read_files, {"sending.csv": SENDING, "arriving.csv": ARRIVING})

    (one,) = app.get("/transactions").json()["items"]
    assert one["transfer"]
    assert [of["text"] for of in transaction(app, one["id"])["evidence"]] == ["TO 0888", "FROM 0999"]
    two_months = ("2026-01-01", "2026-02-28")
    assert spending(app, *two_months) == {"Expense - Fees": 2}
    income = report(app, "income-statement", start_date=two_months[0], end_date=two_months[1])
    assert Decimal(income["total_income"]) == 0
    assert sheet_on(app, "2026-02-28") == {
        account_name(app, account_of(app, "0999")): 8500,
        account_name(app, account_of(app, "0888")): 598,
    }
    flow = report(app, "cash-flow", start_date=two_months[0], end_date=two_months[1])
    assert flow["cash_bridge"]["reconciles"], flow["cash_bridge"]


def account_name(app, account_id: str) -> str:
    return next(of["name"] for of in app.get("/accounts").json()["items"] if of["id"] == account_id)


# An export without balances: two lines of one amount, a day apart.
TWICE = (
    b"Pocket account of,333-000-111\nDate,Details,Amount\n"
    b"2026-01-12,CORNER STALL,-12.00\n2026-01-13,BOOK NOOK,-12.00\n2026-01-20,TOY BARN,-75.00\n"
)


def pocket_books(start, sign_in, work, model, read_files):
    a_model(model)
    model.says("Pocket account of", BARE_LAYOUT)
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, {"pocket.csv": TWICE})
    return app, bank_account(app)["id"], expense(app, "Meals")


@pytest.mark.uc("UC-26")
def test_a_note_that_may_be_one_of_several_lines_waits_until_it_is_said(start, sign_in, work, model, read_files):
    app, pocket, meals = pocket_books(start, sign_in, work, model, read_files)

    typed = note(app, "2026-01-12", "A book", "12.00", meals, pocket)

    assert spending(app) == {"Expense - To Confirm": 99}  # the note counts nothing yet
    (point,) = waiting(app)
    assert (point["transaction_id"], point["reason"], point["movements"][0]["text"]) == (
        typed,
        "several",
        "CORNER STALL",
    )
    assert shape(app, typed)[-1] == "several"

    # Not the first: the other is asked about, and is not taken without asking.
    say(app, typed, aspect="pair", row_id=point["row_id"], same=False)
    (point,) = waiting(app)
    assert (point["reason"], point["movements"][0]["text"]) == ("several", "BOOK NOOK")
    say(app, typed, aspect="pair", row_id=point["row_id"], same=True)
    assert spending(app) == {"Meals": 12, "Expense - To Confirm": 87}
    assert shape(app, typed)[3] == ["BOOK NOOK"]
    assert not waiting(app)


@pytest.mark.uc("UC-26")
def test_a_note_on_another_account_than_the_line_it_may_be_waits(start, sign_in, work, model, read_files):
    app, pocket, meals = pocket_books(start, sign_in, work, model, read_files)
    cash = made(app, "Cash in hand")

    typed = note(app, "2026-01-20", "A kite", "75.00", meals, cash)

    assert spending(app) == {"Expense - To Confirm": 99}
    (point,) = waiting(app)
    assert (point["transaction_id"], point["reason"], point["movements"][0]["text"]) == (typed, "elsewhere", "TOY BARN")

    # It is that line: counted once, on the account of the line.
    say(app, typed, aspect="pair", row_id=point["row_id"], same=True)
    assert spending(app) == {"Meals": 75, "Expense - To Confirm": 24}
    pocket_name = account_name(app, pocket)
    assert shape(app, typed)[2] == sorted([("Meals", "debit", 75), (pocket_name, "credit", 75)])
    assert not waiting(app)

    # Another payment: both count.
    say(app, typed, aspect="alone")
    assert spending(app) == {"Meals": 75, "Expense - To Confirm": 99}
    assert not waiting(app)


# Two exports of one account that date one payment a day apart, under one reference number. The number of the phone that
# is topped up stands on every payment to it, so it is no reference.
POSTED = (
    b"Pocket account of,333-000-111\nDate,Details,Amount\n"
    b"2026-01-02,TOPUP 900000000123,-5.00\n2026-01-10,TOY BARN,-75.00\n2026-01-13,HILL CAFE 880123456701,-18.00\n"
)
MADE = (
    b"Pocket account of,333-000-111\nDate,Details,Amount\n"
    b"2026-01-04,TOPUP 900000000123,-5.00\n2026-01-12,PAYNOW 880123456701 HILL CAFE,-18.00\n"
    b"2026-01-15,CORNER STALL,-4.00\n2026-01-20,TOPUP 900000000123,-5.00\n"
)


@pytest.mark.uc("UC-26")
def test_one_reference_number_joins_two_readings_of_a_movement(start, sign_in, work, model, read_files):
    a_model(model)
    model.says("Pocket account of", BARE_LAYOUT)
    app = sign_in(start())
    work(**model.settings)

    upload_all(app, read_files, {"posted.csv": POSTED, "made.csv": MADE})

    assert spending(app) == {"Expense - To Confirm": 112}
    of_cafe = [of for of in app.get("/transactions").json()["items"] if "HILL CAFE" in of["memo"]]
    (one,) = of_cafe
    assert len(transaction(app, one["id"])["evidence"]) == 2
    assert one["day"] == "2026-01-12"


# A premium that is paid at the end of one month and at the start of the next, each time under the number of the policy.
PREMIUMS = {
    "january.csv": export(
        *ACCOUNT, "2026-01-01", "2026-01-31", "900.00", "880.00", "2026-01-31,POLICY 77000001,-20.00"
    ),
    "february.csv": export(
        *ACCOUNT, "2026-02-01", "2026-02-28", "880.00", "860.00", "2026-02-01,POLICY 77000001,-20.00"
    ),
}


@pytest.mark.uc("UC-26")
def test_one_number_in_two_statements_of_days_apart_is_two_movements(start, sign_in, work, model, read_files):
    a_model(model)
    app = sign_in(start())
    work(**model.settings)

    upload_all(app, read_files, PREMIUMS)

    # Each statement lists all the money of its days: both are paid, and nothing is left that no row explains.
    two_months = ("2026-01-01", "2026-02-28")
    assert spending(app, *two_months) == {"Expense - To Confirm": 40}
    assert unexplained(app, *two_months)[0] == 0


def fund(on: str, *held: tuple[str, int, str]) -> bytes:
    lines = [f"{symbol},{symbol} Fund,{units},{price},{units * Decimal(price)},SGD" for symbol, units, price in held]
    head = [f"Holdings of,555-000-3333,As of,{on}", "Symbol,Name,Units,Price,Market Value,Currency"]
    return "\n".join([*head, *lines, ""]).encode()


@pytest.mark.uc("UC-26", "UC-32")
def test_a_purchase_of_one_security_hides_no_unexplained_units_of_another(start, sign_in, work, model, read_files):
    a_model(model)
    model.says("Holdings of", HOLDINGS_LAYOUT)
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, {"december.csv": DECEMBER})
    bank = bank_account(app)["id"]
    upload_all(app, read_files, {"funds.csv": fund("2025-12-31", ("QZX", 100, "10.00"), ("QZY", 10, "20.00"))})
    later = fund("2026-02-28", ("QZX", 600, "10.00"), ("QZY", 30, "20.00"))
    upload_all(app, read_files, {"funds-later.csv": later})
    two_months = ("2026-01-01", "2026-02-28")
    assert unexplained(app, *two_months)[0] == 5400  # nothing says where the units came from

    bought = {"symbol": "QZX", "side": "BUY", "day": "2026-01-15", "units": "500", "price": "10.00"}
    sent = app.post("/trades", json=bought | {"currency": "SGD", "cash_account_id": bank})
    assert sent.status_code == 201, sent.text
    booked(app)

    # The 500 of the one are paid for; the 20 of the other still are not.
    said, _, under = unexplained(app, *two_months)
    assert (said, under) == (400, {"Harbour Brokers 3333 holdings": 400})


CARD = ("Card account of", "4000-0000-0000-4321")
BOUGHT = export(
    *CARD, "2025-11-01", "2025-11-30", "0.00", "-350.00",
    "2025-11-03,BOOK BARN,-200.00",
    "2025-11-05,THREADS SHOP,-200.00",
    "2025-11-10,BOOK BARN REFUND,50.00",
)  # fmt: skip
REPAID = export(*CARD, "2025-12-01", "2025-12-31", "-350.00", "0.00", "2025-12-20,PAYMENT RECEIVED,350.00")


@pytest.mark.uc("UC-29", "UC-45")
def test_a_refund_pays_off_the_purchase_that_it_gives_back(start, sign_in, work, model, read_files):
    said = {"PAYMENT RECEIVED": "CARD_REPAYMENT"}
    model.judges = lambda payers: [
        {"index": of["index"], "category": said.get(of["text"], "SHOPPING"), "why": "printed"} for of in payers
    ]
    model.says(CARD[0], LAYOUT | {"card": True})
    app = sign_in(start())
    work(**model.settings)

    upload_all(app, read_files, {"november.csv": BOUGHT, "december.csv": REPAID})

    listed = app.get("/transactions", params={"start": "2025-11-01", "end": "2025-12-31"}).json()["items"]
    by_memo = {of["memo"]: of["id"] for of in listed}
    (payment,) = [of for of in listed if of["transfer"]]
    assert paid(transaction(app, payment["id"])["settles"]) == [("BOOK BARN", 150), ("THREADS SHOP", 200)]
    assert [(of["memo"], Decimal(of["amount"])) for of in transaction(app, by_memo["BOOK BARN"])["settled_by"]] == [
        ("BOOK BARN REFUND", 50),
        (payment["memo"], 150),
    ]
