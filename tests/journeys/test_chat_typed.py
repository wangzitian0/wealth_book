"""The chat shows what a person typed beside what the files say: entries, opening balances, accounts made by hand and
changed names. What is asserted is what the app gave the stand-in model."""

import json
from decimal import Decimal

import pytest
from chat_client import answered, ask, tool_results
from household_books import booked, report
from test_csv import upload
from test_to_confirm import LAYOUT, export

# January of one account lists: 1000 in from PAY ACME, 40 to QR 7F3K, 90 to XK 4471 and 60 that buys fund units.
JANUARY = export(
    "Everyday account of", "111-222-333", "2026-01-01", "2026-01-31", "1000.00", "1810.00",
    "2026-01-05,PAY ACME,1000.00",
    "2026-01-09,QR 7F3K,-40.00",
    "2026-01-12,XK 4471,-90.00",
    "2026-01-25,QZ FUNDS,-60.00",
)  # fmt: skip
SAID = {"PAY ACME": "SALARY", "XK 4471": "DINING", "QZ FUNDS": "INVESTMENT_TRADE"}
PERIOD = {"start_date": "2026-01-01", "end_date": "2026-01-31"}


def judges(payers: list[dict]) -> list[dict]:
    return [{"index": of["index"], "category": SAID.get(of["text"], "TO_CONFIRM"), "why": "printed"} for of in payers]


def debit(account: str, amount: str) -> dict:
    return {"account_id": account, "direction": "debit", "amount": amount}


def credit(account: str, amount: str) -> dict:
    return {"account_id": account, "direction": "credit", "amount": amount}


def type_entry(app, day: str, memo: str, *lines: dict) -> str:
    typed = app.post("/journal-entries", json={"day": day, "memo": memo, "lines": list(lines)})
    assert typed.status_code == 201, typed.text
    return typed.json()["id"]


def moved(rows: list[dict]) -> list[tuple]:
    return sorted((of["date"], of["text"], of["direction"], Decimal(of["amount"]), of["category"]) for of in rows)


@pytest.mark.uc("UC-50")
def test_the_chat_shows_what_a_person_typed_beside_what_the_files_say(start, sign_in, work, model, read_files):
    model.judges = judges
    model.says("Everyday account of", LAYOUT)
    owner = sign_in(start(REGISTRATION_OPEN="true", **model.settings))
    work(**model.settings)
    upload(owner, "january.csv", JANUARY)
    read_files(owner)
    booked(owner)

    of_the_books = {of["name"]: of for of in owner.get("/accounts").json()["items"]}
    bank = next(of["id"] for of in of_the_books.values() if of["file_ids"])
    dining, salary = of_the_books["Expense - Dining"]["id"], of_the_books["Income - Salary"]["id"]
    made = {}
    for name, type_, kind in (
        ("Cash wallet", "asset", None),
        ("Coin jar", "asset", None),
        ("Market stalls", "expense", None),
        ("Share plan", "asset", "investment"),
        ("Fund payouts", "income", None),
        ("Study loan", "liability", "loan"),
    ):
        new = owner.post("/accounts", json={"name": name, "type": type_, "kind": kind, "currency": "SGD"})
        made[name] = new.json()["id"]
    wallet, jar, stalls, shares, payouts, loan = made.values()
    assert owner.patch(f"/accounts/{bank}", json={"name": "Household bank"}).status_code == 204
    opening = {"day": "2026-01-01", "balances": {wallet: "200"}}
    assert owner.put("/accounts/opening-balances", json=opening).status_code == 204
    type_entry(
        owner, "2026-01-09", "Dinner with the team", debit(dining, "40"), credit(bank, "40")
    )  # the 40 of the file
    type_entry(owner, "2026-01-15", "Noodles at the stall", debit(stalls, "7.50"), credit(wallet, "7.50"))
    # A transfer between own accounts that costs a fee.
    type_entry(owner, "2026-01-16", "Coins put aside", debit(jar, "20"), debit(stalls, "0.50"), credit(wallet, "20.50"))
    type_entry(owner, "2026-01-20", "Bonus in cash", debit(wallet, "80"), debit(stalls, "20"), credit(salary, "100"))
    # A dividend stays in the investment account, and units are bought with cash.
    type_entry(owner, "2026-01-22", "Dividend reinvested", debit(shares, "12"), credit(payouts, "12"))
    type_entry(owner, "2026-01-23", "Units bought", debit(shares, "50"), credit(wallet, "50"))
    # An instalment of a loan: a part repays it, and the rest is spending.
    type_entry(owner, "2026-01-24", "Loan instalment", debit(loan, "30"), debit(stalls, "2"), credit(wallet, "32"))
    mistake = type_entry(owner, "2026-01-21", "Typed by mistake", debit(dining, "99"), credit(wallet, "99"))
    assert owner.post(f"/journal-entries/{mistake}/void", json={"reason": "never paid"}).status_code == 204

    model.turns = [
        [("search_transactions", {}), ("get_accounts", {"as_of_date": "2026-01-31"}), ("get_payer_history", {})],
        "You paid 130 for dining.",
    ]
    session = answered(ask(owner, "What did I spend, also what I typed in?"))

    got = tool_results(model.chats[-1])
    rows = got["search_transactions"]["rows"]
    # A typed entry is a movement for each thing that its money was for; the file's 40 is in it, and not beside it.
    assert moved(rows) == [
        ("2026-01-05", "PAY ACME", "in", 1000, "Salary"),
        ("2026-01-09", "Dinner with the team", "out", 40, "Dining"),
        ("2026-01-12", "XK 4471", "out", 90, "Dining"),
        ("2026-01-15", "Noodles at the stall", "out", Decimal("7.50"), None),
        ("2026-01-16", "Coins put aside", "in", 20, None),
        ("2026-01-16", "Coins put aside", "out", Decimal("0.50"), None),
        ("2026-01-16", "Coins put aside", "out", Decimal("20.50"), None),
        ("2026-01-20", "Bonus in cash", "in", 100, "Salary"),
        ("2026-01-20", "Bonus in cash", "out", 20, None),
        ("2026-01-22", "Dividend reinvested", "in", 12, None),
        ("2026-01-23", "Units bought", "out", 50, "Investment trade"),
        ("2026-01-24", "Loan instalment", "out", 2, None),
        ("2026-01-24", "Loan instalment", "out", 30, "Loan principal"),
        ("2026-01-25", "QZ FUNDS", "out", 60, "Investment trade"),
    ]
    # A row of a file and a typed entry name the account that they went through, as the person renamed it.
    assert {of["text"]: of["through"] for of in rows if of["text"] in ("PAY ACME", "XK 4471")} == {
        "PAY ACME": ["Household bank"],
        "XK 4471": ["Household bank"],
    }
    # Seven entries were typed that are in the books, also where one of them is several movements.
    assert got["search_transactions"]["typed_entries"] == 7
    assert len({of["typed_entry"] for of in rows if of["text"] == "Coins put aside"}) == 1
    assert len({of["typed_entry"] for of in rows if "typed_entry" in of}) == 7
    dinner = next(of for of in rows if of["text"] == "Dinner with the team")
    assert dinner["typed_by_the_user"] is True
    assert (dinner["through"], dinner["rows_it_stands_for"]) == (["Household bank"], ["QR 7F3K"])
    totals = {
        (of["direction"], of["between_own_accounts"]): Decimal(of["total"])
        for of in got["search_transactions"]["totals"]
    }
    assert totals == {("in", False): 1112, ("out", False): 160, ("in", True): 20, ("out", True): Decimal("160.50")}
    income = report(owner, "income-statement", **PERIOD)  # the reports count the same as income and as spending
    assert {line["name"]: Decimal(line["amount"]) for line in income["income"] + income["expenses"]} == {
        "Income - Salary": 1100,
        "Fund payouts": 12,
        "Expense - Dining": 130,
        "Market stalls": 30,
    }
    assert sum(Decimal(line["amount"]) for line in income["income"]) == totals["in", False]
    assert sum(Decimal(line["amount"]) for line in income["expenses"]) == totals["out", False]

    accounts = {of["name"]: of for of in got["get_accounts"]["items"]}
    assert set(made) < set(accounts) and "Household bank" in accounts
    for name, balance in (("Cash wallet", "170"), ("Coin jar", "20"), ("Household bank", "1810"), ("Share plan", "62")):
        assert [Decimal(of["amount"]) for of in accounts[name]["balances"]] == [Decimal(balance)], name
    assert accounts["Cash wallet"]["made_by_the_user"] and not accounts["Household bank"]["made_by_the_user"]
    typed_opening = accounts["Cash wallet"]["opening_balance_typed"]
    assert (typed_opening["day"], Decimal(typed_opening["amount"])) == ("2026-01-01", 200)
    assert accounts["Coin jar"]["opening_balance_typed"] is None

    history = {
        (of["payer"], of["direction"]): of for of in got["get_payer_history"]["items"] if not of["between_own_accounts"]
    }
    assert history["Noodles at the stall", "out"]["typed_by_the_user"] == 1
    assert history["XK 4471", "out"]["typed_by_the_user"] == 0
    put_aside = [of for of in got["get_payer_history"]["items"] if of["payer"] == "Coins put aside"]
    assert sorted((of["direction"], of["between_own_accounts"], Decimal(of["total"])) for of in put_aside) == [
        ("in", True, 20),
        ("out", False, Decimal("0.50")),  # the fee is spending, and is not added to what only moved
        ("out", True, Decimal("20.50")),
    ]
    assert "Typed by mistake" not in json.dumps(model.chats)  # a voided entry is in no book

    # Words find an entry by its memo, by an account that it went through, and by the row that it stands for.
    model.turns = [
        [("search_transactions", {"category": "INVESTMENT_TRADE", "direction": "out"})],
        "Two purchases.",
        [("search_transactions", {"category": "LOAN_PRINCIPAL", "direction": "out"})],
        "One repayment.",
        [("search_transactions", {"text": "household bank"})],
        "Three payments.",
        [("search_transactions", {"text": "qr 7f3k"})],
        "Once.",
        [("search_transactions", {"text": "cash wallet", "typed_only": True})],
        "Three entries.",
    ]
    # A purchase or a repayment is found in the same way, whether a row of a file says it or a typed entry.
    answered(ask(owner, "What did I invest?", session))
    invested = tool_results(model.chats[-1])["search_transactions"]["rows"]
    assert sorted((of["text"], of["through"]) for of in invested) == [
        ("QZ FUNDS", ["Household bank"]),
        ("Units bought", ["Cash wallet"]),
    ]
    answered(ask(owner, "What did I repay?", session))
    repaid = tool_results(model.chats[-1])["search_transactions"]["rows"]
    assert [(of["text"], Decimal(of["amount"]), of["account"]) for of in repaid] == [
        ("Loan instalment", 30, "Study loan")
    ]
    answered(ask(owner, "What went through my household bank?", session))
    of_bank = tool_results(model.chats[-1])["search_transactions"]["rows"]
    assert sorted(of["text"] for of in of_bank) == ["Dinner with the team", "PAY ACME", "QZ FUNDS", "XK 4471"]
    answered(ask(owner, "What was QR 7F3K?", session))
    assert [of["text"] for of in tool_results(model.chats[-1])["search_transactions"]["rows"]] == [
        "Dinner with the team"
    ]
    answered(ask(owner, "What went through my cash wallet?", session))
    found = tool_results(model.chats[-1])["search_transactions"]["rows"]
    assert sorted({of["text"] for of in found}) == [
        "Bonus in cash",
        "Coins put aside",
        "Loan instalment",
        "Noodles at the stall",
        "Units bought",
    ]

    other = sign_in(start(REGISTRATION_OPEN="true", **model.settings), "other@example.com")
    model.chats.clear()
    model.turns = [[("search_transactions", {"typed_only": True}), ("get_accounts", {})], "Nothing."]
    answered(ask(other, "What did I type in?"))
    theirs = tool_results(model.chats[-1])
    assert (theirs["search_transactions"]["matches"], theirs["get_accounts"]["items"]) == (0, [])
    assert "Cash wallet" not in json.dumps(model.chats) and "Dinner" not in json.dumps(model.chats)
