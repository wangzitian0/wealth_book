"""Opening balances that a person types: for an account that no file opens, and before the first one that a file
prints. Every name and number is invented."""

from decimal import Decimal

import pytest
from household_books import report
from test_accounts import accounts, make
from test_journal import journal
from test_to_confirm import JANUARY, LAYOUT, a_model_of_these_files, open_points, upload_all

# An export that prints no balance at all.
PREPAID = b"Prepaid card,999-000-111\nDate,Details,Amount\n2026-01-02,TOP UP,100.00\n2026-01-10,COFFEE HOUSE,-4.00\n"
PREPAID_LAYOUT = {name: value for name, value in LAYOUT.items() if name != "balances"} | {"header_line": 1}


def openings(app, day: str, balances: dict[str, str], **more):
    return app.put("/accounts/opening-balances", json={"day": day, "balances": balances} | more)


def opening(app, account_id: str, day: str, amount: str):
    return openings(app, day, {account_id: amount})


def sheet(app, day: str) -> dict[str, Decimal]:
    found = report(app, "balance-sheet", as_of_date=day)
    assert found["is_balanced"]
    return {of["name"]: Decimal(of["amount"]) for part in ("assets", "liabilities") for of in found[part]}


@pytest.mark.uc("UC-04")
def test_a_person_types_what_an_account_held_before_its_files(start, sign_in, work, model, read_files):
    a_model_of_these_files(model)
    model.says("Prepaid card", PREPAID_LAYOUT)
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, {"january.csv": JANUARY, "prepaid.csv": PREPAID})
    prepaid = next(of for of in accounts(app).values() if of["name"] != "2333" and of["file_ids"])
    bank = accounts(app)["2333"]["id"]
    assert sheet(app, "2026-01-31")[prepaid["name"]] == 96

    # An account that no file opens: what it held counts with what its rows moved, also where a row of those days
    # moved as much, as the top up does. Typing again replaces it.
    assert opening(app, prepaid["id"], "2026-01-01", "90").status_code == 204
    typed = opening(app, prepaid["id"], "2026-01-01", "100")
    assert typed.status_code == 204, typed.text
    assert sheet(app, "2026-01-31")[prepaid["name"]] == 196
    assert [of["memo"] for of in journal(app) if of["typed"]] == ["Opening balance"]
    assert [of["void_reason"] for of in journal(app, status="void")] == ["A later opening balance replaced it"]

    # One that a person made, with no file at all: what they have, and what they owe.
    safe, loan = make(app, "Home safe", "asset", kind="bank"), make(app, "Family loan", "liability", kind="loan")
    moved = report(app, "cash-flow", start_date="2026-01-01", end_date="2026-01-31")["lines"]
    together = openings(app, "2026-01-01", {safe: "500", loan: "200"}, memo="Brought forward")
    assert together.status_code == 204, together.text
    found = sheet(app, "2026-01-31")
    assert (found["Home safe"], found["Family loan"]) == (500, 200)
    assert sorted(of["memo"] for of in journal(app) if of["typed"]) == ["Brought forward"] * 2 + ["Opening balance"]
    # All are kept, or none: one account that is not there, or no amount at all.
    nowhere = "00000000-0000-0000-0000-000000000001"
    assert openings(app, "2026-01-01", {safe: "900", nowhere: "1"}).status_code == 404
    assert openings(app, "2026-01-01", {}).status_code == 422
    assert sheet(app, "2026-01-31")["Home safe"] == 500
    # What an account held is no money that moved.
    flows = report(app, "cash-flow", start_date="2026-01-01", end_date="2026-01-31")
    assert (flows["lines"], flows["cash_bridge"]["reconciles"]) == (moved, True)
    assert Decimal(flows["summary"]["ending_cash"]) == 1870 + 196 + 500

    # Before the first balance that a file prints, or on the day of it: the printed one stands, and nothing is left
    # to confirm.
    for day in ("2025-12-15", "2026-01-01"):
        assert opening(app, bank, day, "400").status_code == 204
        assert (sheet(app, day)["2333"], sheet(app, "2026-01-31")["2333"]) == (
            400 if day < "2026-01-01" else 1000,
            1870,
        )
        assert not [of for of in open_points(app) if of["kind"] == "difference"]

    for amount in ("0", "-5", "1.00001"):
        assert opening(app, bank, "2026-01-01", amount).status_code == 422, amount
    assert opening(app, nowhere, "2026-01-01", "1").status_code == 404


def test_a_package_does_not_say_that_a_typed_opening_balance_is_from_a_file(start, sign_in, work, model, read_files):
    a_model_of_these_files(model)
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, {"january.csv": JANUARY})
    box = app.post("/accounts", json={"name": "Tin box", "type": "asset", "currency": "SGD", "kind": "bank"}).json()
    typed = opening(app, box["id"], "2026-01-01", "100")
    assert typed.status_code == 204, typed.text

    period = {"start_date": "2026-01-01", "end_date": "2026-01-31"}
    found = app.get("/reports/packages/preview", params=period).json()

    lines = {of["line"]: of["basis"] for of in found["traceability"]["lines"] if of["statement"] == "balance_sheet"}
    assert (lines["Tin box"], lines["Opening balances"]) == ("typed", "mixed")
