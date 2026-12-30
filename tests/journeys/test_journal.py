"""Entries that a person types: they are listed, voided, and count once where a file lists the same money. Every name
and number is invented."""

import io
from decimal import Decimal

import pytest
from household_books import booked, report
from PIL import Image
from test_csv import upload
from test_to_confirm import JANUARY, a_model_of_these_files, export, open_points, upload_all

# The bank shows the cash that was taken on the fourth a day later.
FEBRUARY = export(
    "Everyday account of", "111-222-333", "2026-02-01", "2026-02-28", "1870.00", "1845.00",
    "2026-02-05,ATM 0042,-25.00",
)  # fmt: skip


def journal(app, **params) -> list[dict]:
    found = app.get("/journal-entries", params={"limit": 5000} | params)
    assert found.status_code == 200, found.text
    return found.json()["items"]


def account(app, name: str) -> dict:
    (found,) = [of for of in app.get("/accounts").json()["items"] if of["name"] == name]
    return found


def bank_account(app) -> dict:
    (found,) = [of for of in app.get("/accounts").json()["items"] if of["file_ids"]]
    return found


def type_entry(app, day: str, memo: str, *lines: tuple[str, str, str]):
    """`lines`: each an account id, debit or credit, and an amount."""
    body = {"day": day, "memo": memo, "lines": [{"account_id": a, "direction": d, "amount": m} for a, d, m in lines]}
    return app.post("/journal-entries", json=body)


def money_in_bank(app, day: str) -> Decimal:
    sheet = report(app, "balance-sheet", as_of_date=day)
    assert sheet["is_balanced"]
    return Decimal(sheet["total_assets"])


def spent(app, start: str, end: str) -> Decimal:
    return Decimal(report(app, "income-statement", start_date=start, end_date=end)["total_expenses"])


def on_day(app, day: str) -> list[dict]:
    return [of for of in journal(app) if of["day"] == day]


@pytest.mark.uc("UC-26")
def test_a_person_types_an_entry_finds_it_in_the_journal_and_voids_it(start, sign_in, work, model, read_files):
    a_model_of_these_files(model)
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, {"january.csv": JANUARY})
    bank = bank_account(app)["id"]
    expense = account(app, "Expense - To Confirm")["id"]
    read = journal(app)
    assert read and not any(of["typed"] for of in read)

    # Refused: an entry whose debits and credits differ, and an account that is not there. Nothing changes.
    unbalanced = type_entry(app, "2026-02-03", "Lunch", (expense, "debit", "25.00"), (bank, "credit", "24.00"))
    assert unbalanced.status_code == 422, unbalanced.text
    nowhere = "00000000-0000-0000-0000-000000000001"
    assert type_entry(app, "2026-02-03", "Lunch", (nowhere, "debit", "1"), (bank, "credit", "1")).status_code == 404
    assert journal(app) == read

    typed = type_entry(app, "2026-02-03", "Cash to a friend", (expense, "debit", "25.00"), (bank, "credit", "25.00"))
    assert typed.status_code == 201, typed.text
    (entry,) = on_day(app, "2026-02-03")
    assert (entry["id"], entry["typed"], entry["memo"]) == (typed.json()["id"], True, "Cash to a friend")
    assert [(of["account_id"], of["direction"], Decimal(of["amount"])) for of in entry["lines"]] == [
        (expense, "debit", 25),
        (bank, "credit", 25),
    ]
    assert (money_in_bank(app, "2026-02-28"), spent(app, "2026-02-01", "2026-02-28")) == (1845, 25)

    # What files say is not voided.
    voided = app.post(f"/journal-entries/{read[0]['id']}/void", json={"reason": "not mine"})
    assert voided.status_code == 404, voided.text
    assert len(journal(app)) == len(read) + 1

    assert app.post(f"/journal-entries/{entry['id']}/void", json={"reason": "Typed twice"}).status_code == 204
    assert journal(app) == read
    assert [(of["id"], of["void_reason"], of["memo"]) for of in journal(app, status="void")] == [
        (entry["id"], "Typed twice", "Cash to a friend")
    ]
    assert (money_in_bank(app, "2026-02-28"), spent(app, "2026-02-01", "2026-02-28")) == (1870, 0)


@pytest.mark.uc("UC-26")
def test_a_typed_entry_stands_for_the_row_that_lists_the_same_money(start, sign_in, work, model, read_files):
    a_model_of_these_files(model)
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, {"january.csv": JANUARY})
    bank = bank_account(app)["id"]
    expense = account(app, "Expense - To Confirm")["id"]
    typed = type_entry(app, "2026-02-04", "Cash for the market", (expense, "debit", "25"), (bank, "credit", "25"))
    assert typed.status_code == 201, typed.text

    upload_all(app, read_files, {"february.csv": FEBRUARY})

    def of_february() -> list[tuple[str, bool]]:
        return [(of["day"], of["typed"]) for of in journal(app) if of["day"].startswith("2026-02")]

    # The money is counted once, on the day of the statement, as what the person typed says, and nothing is left to
    # confirm about that row.
    assert of_february() == [("2026-02-05", True)]
    assert (money_in_bank(app, "2026-02-28"), spent(app, "2026-02-01", "2026-02-28")) == (1845, 25)
    assert not [of for of in open_points(app) if of["name"] == "ATM 0042" or of["kind"] == "difference"]
    rows = {of["id"]: of for of in app.get("/source-rows", params={"limit": 100}).json()["items"]}
    stood = {
        rows[of["row_id"]]["text"]: of["typed_id"]
        for of in app.get("/resolutions", params={"limit": 100}).json()["items"]
        if of["typed_id"]
    }
    assert stood == {"ATM 0042": typed.json()["id"]}

    # Without the typed entry the row is booked again.
    assert app.post(f"/journal-entries/{typed.json()['id']}/void", json={"reason": "No"}).status_code == 204
    assert of_february() == [("2026-02-05", False)]
    assert (money_in_bank(app, "2026-02-28"), spent(app, "2026-02-01", "2026-02-28")) == (1845, 25)
    assert [of["name"] for of in open_points(app) if of["name"] == "ATM 0042"]


# The page prints a purchase of 100.00 between 1000.00 and 1400.00, and every reading of the model says 1100.00.
MISREAD = {
    "institution": "Invented Bank",
    "period_start": "2026-03-01",
    "period_end": "2026-03-31",
    "accounts": [
        {
            "account_number": "111-222-333",
            "currency": "SGD",
            "opening_balance": "1000.00",
            "closing_balance": "1400.00",
            "transactions": [
                {"date": "2026-03-05", "description": "PAY ACME", "amount": "500.00", "direction": "IN"},
                {"date": "2026-03-09", "description": "GROCER", "amount": "1100.00", "direction": "OUT"},
            ],
        }
    ],
}


@pytest.mark.uc("UC-26")
def test_a_typed_entry_stands_for_a_row_that_was_read_wrong(start, sign_in, work, model):
    a_model_of_these_files(model)
    model.sees = lambda pictures: MISREAD
    app = sign_in(start())
    work(**model.settings)
    page = io.BytesIO()
    Image.new("RGB", (600, 800), "white").save(page, "PNG")
    upload(app, "march.png", page.getvalue())
    booked(app)
    bank = bank_account(app)["id"]
    groceries = app.post("/accounts", json={"name": "Typed groceries", "type": "expense", "currency": "SGD"})
    groceries = groceries.json()["id"]

    def books() -> tuple:
        """Money held, spent, the differences that are open, and the rows that a typed entry stands for."""
        rows = {of["id"]: of for of in app.get("/source-rows").json()["items"]}
        assert sorted(Decimal(of["amount"]) for of in rows.values()) == [500, 1100]  # what was read stays
        stood = [
            (rows[of["row_id"]]["text"], of["typed_id"], of["reason"])
            for of in app.get("/resolutions").json()["items"]
            if of["typed_id"]
        ]
        differences = [Decimal(of["amount"]) for of in open_points(app) if of["kind"] == "difference"]
        return money_in_bank(app, "2026-03-31"), spent(app, "2026-03-01", "2026-03-31"), differences, stood

    def paid(amount: str) -> str:
        entry = type_entry(app, "2026-03-09", "Shop", (groceries, "debit", amount), (bank, "credit", amount))
        assert entry.status_code == 201, entry.text
        return entry.json()["id"]

    def void(entry: str) -> None:
        assert app.post(f"/journal-entries/{entry}/void", json={"reason": "Wrong"}).status_code == 204

    def spending() -> dict[str, Decimal]:
        statement = report(app, "income-statement", start_date="2026-03-01", end_date="2026-03-31")
        return {of["name"]: Decimal(of["amount"]) for of in statement["expenses"]}

    # The row is booked as read, and 1000.00 of what the balances show is in no row.
    as_read = (1400, 100, [1000], [])
    assert books() == as_read
    assert spending() == {"Expense - To Confirm": 1100, "Unexplained on statements": -1000}

    # Another amount is not what the file leaves open: the statement says all the money of March, so it waits.
    other = paid("60")
    assert books() == as_read
    assert spending() == {"Expense - To Confirm": 1100, "Unexplained on statements": -1000}
    (waits,) = [of for of in open_points(app) if of["kind"] == "note"]
    assert (waits["transaction_id"], waits["name"], waits["reason"]) == (other, "Shop", "covered")
    void(other)

    right = paid("100")
    held, total, differences, stood = books()
    assert (held, total, differences) == (1400, 100, [])
    assert spending() == {"Typed groceries": 100}
    [(text, entry, why)] = stood
    assert (text, entry) == ("GROCER", right) and why.startswith("read wrong")

    void(right)
    assert books() == as_read
    assert spending() == {"Expense - To Confirm": 1100, "Unexplained on statements": -1000}


@pytest.mark.uc("UC-26")
def test_a_typed_line_says_what_the_cash_against_it_was(start, sign_in):
    app = sign_in(start())

    def make(name: str, type_: str, **more) -> str:
        made = app.post("/accounts", json={"name": name, "type": type_, "currency": "SGD"} | more)
        assert made.status_code == 201, made.text
        return made.json()["id"]

    bank = make("Everyday", "asset", kind="bank")
    lent = make("Lent to a friend", "asset")
    owed = make("Owed for the sofa", "liability")
    fares = make("Fares", "expense")

    def paid(month: int, to: str, cash_flow_type: str | None) -> None:
        line = {"account_id": to, "direction": "debit", "amount": "10", "cash_flow_type": cash_flow_type}
        out = {"account_id": bank, "direction": "credit", "amount": "10"}
        body = {"day": f"2026-{month:02}-02", "memo": f"Paid {month}", "lines": [line, out]}
        made = app.post("/journal-entries", json=body)
        assert made.status_code == 201, made.text

    def activity(month: int) -> str:
        flow = report(app, "cash-flow", start_date=f"2026-{month:02}-01", end_date=f"2026-{month:02}-28")
        (found,) = [of for of in ("operating", "investing", "financing") if flow[of]]
        return found

    paid(1, lent, None)
    paid(2, lent, "INVESTMENT_TRADE")
    paid(3, owed, "LOAN_PRINCIPAL")
    paid(4, owed, "CARD_REPAYMENT")
    paid(5, owed, "SETTLEMENT")
    paid(6, fares, "INVESTMENT_TRADE")  # no investment is a fare: what cannot be of the account says nothing
    expected = ["operating", "investing", "financing", "financing", "operating", "operating"]
    assert [activity(month) for month in range(1, 7)] == expected
    said = {of["memo"]: of["lines"][0]["cash_flow_type"] for of in journal(app)}
    assert (said["Paid 1"], said["Paid 3"]) == (None, "LOAN_PRINCIPAL")

    # What is said on the line holds over what the account is.
    assert app.patch(f"/accounts/{lent}", json={"kind": "investment"}).status_code == 204
    assert [activity(month) for month in (1, 2)] == ["investing", "investing"]
    paid(7, lent, "SETTLEMENT")
    assert activity(7) == "operating"

    # A draft keeps it until it is posted.
    line = {"account_id": owed, "direction": "debit", "amount": "5", "cash_flow_type": "LOAN_PRINCIPAL"}
    out = {"account_id": bank, "direction": "credit", "amount": "5"}
    body = {"day": "2026-08-02", "memo": "Later", "lines": [line, out], "draft": True}
    waiting = app.post("/journal-entries", json=body).json()["id"]
    assert journal(app, status="draft")[0]["lines"][0]["cash_flow_type"] == "LOAN_PRINCIPAL"
    assert app.post(f"/journal-entries/{waiting}/post").status_code == 204
    assert activity(8) == "financing"
    wrong = {"day": "2026-08-03", "memo": "Wrong", "lines": [line | {"cash_flow_type": "GIFT"}, out]}
    assert app.post("/journal-entries", json=wrong).status_code == 422


@pytest.mark.uc("UC-26")
def test_a_draft_is_in_no_report_until_it_is_posted_and_can_be_deleted(start, sign_in, work, model, read_files):
    a_model_of_these_files(model)
    app = sign_in(start(REGISTRATION_OPEN="true"))
    work(**model.settings)
    upload_all(app, read_files, {"january.csv": JANUARY})
    bank = bank_account(app)["id"]
    expense = account(app, "Expense - To Confirm")["id"]
    read = journal(app)

    def draft(memo: str, debit: str = "25", credit: str = "25"):
        lines = [
            {"account_id": expense, "direction": "debit", "amount": debit},
            {"account_id": bank, "direction": "credit", "amount": credit},
        ]
        return app.post("/journal-entries", json={"day": "2026-02-03", "memo": memo, "lines": lines, "draft": True})

    assert draft("Uneven", credit="24").status_code == 422
    kept, dropped = draft("Cash to a friend"), draft("Never happened")
    assert (kept.status_code, dropped.status_code) == (201, 201), kept.text
    kept, dropped = kept.json()["id"], dropped.json()["id"]
    drafts = journal(app, status="draft")
    assert sorted((of["memo"], of["draft"]) for of in drafts) == [("Cash to a friend", True), ("Never happened", True)]
    assert journal(app) == read
    assert (money_in_bank(app, "2026-02-28"), spent(app, "2026-02-01", "2026-02-28")) == (1870, 0)

    other = sign_in(start(REGISTRATION_OPEN="true"), "other@example.com")
    assert journal(other, status="draft") == []
    assert other.post(f"/journal-entries/{kept}/post").status_code == 404
    assert other.delete(f"/journal-entries/{kept}").status_code == 404
    # A draft is not voided: it is deleted.
    assert app.post(f"/journal-entries/{kept}/void", json={"reason": "No"}).status_code == 404

    assert app.delete(f"/journal-entries/{dropped}").status_code == 204
    assert app.post(f"/journal-entries/{kept}/post").status_code == 204
    assert journal(app, status="draft") == []
    assert [(of["memo"], of["draft"]) for of in on_day(app, "2026-02-03")] == [("Cash to a friend", False)]
    assert (money_in_bank(app, "2026-02-28"), spent(app, "2026-02-01", "2026-02-28")) == (1845, 25)
    # Once posted it is neither posted again nor deleted: it is voided.
    assert app.post(f"/journal-entries/{kept}/post").status_code == 404
    assert app.delete(f"/journal-entries/{kept}").status_code == 404
    assert app.post(f"/journal-entries/{kept}/void", json={"reason": "No"}).status_code == 204

    # An account that only a draft is on is not deleted from under it.
    jar = app.post("/accounts", json={"name": "Jar", "type": "asset", "currency": "SGD"}).json()["id"]
    into_jar = [{"account_id": jar, "direction": "debit", "amount": "1"}]
    into_jar += [{"account_id": bank, "direction": "credit", "amount": "1"}]
    body = {"day": "2026-02-03", "memo": "Into the jar", "lines": into_jar, "draft": True}
    waiting = app.post("/journal-entries", json=body).json()["id"]
    assert app.delete(f"/accounts/{jar}").status_code == 409
    assert app.delete(f"/journal-entries/{waiting}").status_code == 204
    assert app.delete(f"/accounts/{jar}").status_code == 204
