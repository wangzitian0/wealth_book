"""Accounts that a person makes, names, sorts under one another and deletes. Every name and number is invented."""

from decimal import Decimal

import pytest
from household_books import report
from test_journal import account, bank_account, journal, type_entry
from test_to_confirm import JANUARY, MARCH, a_model_of_these_files, upload_all


def accounts(app) -> dict[str, dict]:
    return {of["name"]: of for of in app.get("/accounts").json()["items"]}


def make(app, name: str, type_: str, **more) -> str:
    made = app.post("/accounts", json={"name": name, "type": type_, "currency": "SGD"} | more)
    assert made.status_code == 201, made.text
    return made.json()["id"]


def change(app, account_id: str, **said):
    return app.patch(f"/accounts/{account_id}", json=said)


def part_of(app, **params) -> dict[str, str | None]:
    """The balance sheet: each account of it and the name of the account that it is part of."""
    sheet = report(app, "balance-sheet", **params)
    assert sheet["is_balanced"]
    lines = [line for part in ("assets", "liabilities", "equity") for line in sheet[part]]
    names = {line["account_id"]: line["name"] for line in lines}
    return {line["name"]: line["parent_id"] and names[line["parent_id"]] for line in lines}


@pytest.mark.uc("UC-03")
def test_a_person_makes_names_and_sorts_accounts(start, sign_in, work, model, read_files):
    a_model_of_these_files(model)
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, {"january.csv": JANUARY})
    bank = bank_account(app)["id"]

    group = make(app, "Savings", "asset")
    jar = make(app, "Rainy day jar", "asset", kind="bank", parent_id=group)
    found = accounts(app)
    assert [(of["name"], of["made"], of["type"], of["nature"]) for of in found.values() if of["made"]] == [
        ("Rainy day jar", True, "asset", "bank"),
        ("Savings", True, "asset", None),
    ]
    assert (found["Rainy day jar"]["parent_id"], found["2333"]["made"]) == (group, False)

    # A kind fits one type of account, and no account is part of itself.
    assert change(app, group, kind="card").status_code == 422
    assert (
        app.post("/accounts", json={"name": "X", "type": "asset", "currency": "SGD", "kind": "card"}).status_code == 422
    )
    assert change(app, group, parent_id=group).status_code == 422
    assert change(app, group, parent_id=jar).status_code == 422
    nowhere = "00000000-0000-0000-0000-000000000001"
    assert change(app, group, parent_id=nowhere).status_code == change(app, nowhere, name="X").status_code == 404

    # An account of a file is renamed and put under another; the report shows the two together.
    assert change(app, bank, name="Everyday", parent_id=group).status_code == 204
    assert (accounts(app)["Everyday"]["id"], accounts(app)["Everyday"]["file_ids"] != []) == (bank, True)
    assert part_of(app, as_of_date="2026-01-31")["Everyday"] == "Savings"
    # What was said holds when the books are worked out again.
    upload_all(app, read_files, {"march.csv": MARCH})
    assert (accounts(app)["Everyday"]["id"], accounts(app)["Everyday"]["parent_id"]) == (bank, group)
    assert change(app, bank, name=None).status_code == 204
    assert accounts(app)["2333"]["parent_id"] == group

    # An account with entries, or one that a file gave rise to, is not deleted. One with nothing on it is, and what
    # was part of it moves up.
    assert (
        type_entry(app, "2026-04-02", "Into the jar", (jar, "debit", "100"), (bank, "credit", "100")).status_code == 201
    )
    for kept in (jar, bank, account(app, "Income - Salary")["id"]):
        assert app.delete(f"/accounts/{kept}").status_code == 409, kept
    money = make(app, "Money", "asset")
    assert change(app, group, parent_id=money).status_code == 204
    assert app.delete(f"/accounts/{group}").status_code == 204
    found = accounts(app)
    moved_up = (found["2333"]["parent_id"], found["Rainy day jar"]["parent_id"])
    assert "Savings" not in found and moved_up == (money, money)
    (entry,) = [of for of in journal(app) if of["typed"]]
    assert app.post(f"/journal-entries/{entry['id']}/void", json={"reason": "No jar"}).status_code == 204
    assert app.delete(f"/accounts/{jar}").status_code == 204
    assert app.delete(f"/accounts/{jar}").status_code == 404
    assert "Rainy day jar" not in accounts(app)


@pytest.mark.uc("UC-03")
def test_what_a_person_says_an_account_is_moves_its_money_in_the_cash_flow(start, sign_in, work, model, read_files):
    a_model_of_these_files(model)
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, {"january.csv": JANUARY})
    broker = make(app, "Broker cash", "asset")
    bought = type_entry(
        app, "2026-02-02", "Sent to the broker", (broker, "debit", "100"), (bank_account(app)["id"], "credit", "100")
    )
    assert bought.status_code == 201, bought.text

    def moved() -> tuple[Decimal, Decimal]:
        summary = report(app, "cash-flow", start_date="2026-02-01", end_date="2026-02-28")["summary"]
        return Decimal(summary["operating_activities"]), Decimal(summary["investing_activities"])

    assert moved() == (-100, 0)
    assert change(app, broker, kind="investment").status_code == 204
    assert moved() == (0, -100)
    assert change(app, broker, kind=None).status_code == 204
    assert moved() == (-100, 0)
