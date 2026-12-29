"""Entries that a person types: they are listed, voided, and count once where a file lists the same money. Every name
and number is invented."""

from decimal import Decimal

import pytest
from household_books import report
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
    app = sign_in(start(REGISTRATION_OPEN="true"))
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

    # Another user sees nothing of it, types on none of these accounts and voids nothing of it.
    other = sign_in(start(REGISTRATION_OPEN="true"), "other@example.com")
    assert journal(other) == journal(other, status="void") == []
    assert type_entry(other, "2026-02-03", "Theirs", (expense, "debit", "1"), (bank, "credit", "1")).status_code == 404
    theirs, nobodys = (other.post(f"/journal-entries/{of}/void", json={"reason": "x"}) for of in (entry["id"], nowhere))
    assert (theirs.status_code, theirs.json()["detail"]) == (404, nobodys.json()["detail"])
    assert on_day(app, "2026-02-03") == [entry]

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

    # The money is counted once, by what the person typed, and nothing is left to confirm about that row.
    assert of_february() == [("2026-02-04", True)]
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
