"""Money that comes back from an own account of which nothing states a balance, as a securities account without a
statement. Every name, number and amount is invented."""

from decimal import Decimal

import pytest
from household_books import report
from test_accounts import accounts
from test_file_page import judged_as
from test_opening_balance import opening
from test_reports import flows
from test_to_confirm import LAYOUT, export, upload_all

OUTSIDE = "Own accounts outside these books"
NOT_STATED = "Balances not stated"

# 300 goes to the account and 1500 comes back: the books add it up to 1200 below zero.
BANK = export(
    "Everyday account of", "111-222-333", "2026-01-01", "2026-01-31", "1000.00", "2200.00",
    "2026-01-05,TO MY BROKER,-300.00",
    "2026-01-20,FROM MY BROKER,1500.00",
)  # fmt: skip
# One that says its balance, from zero to below it: it is overdrawn, and counted so.
SHORT = export(
    "Short account of", "444-555-666", "2026-01-01", "2026-01-31", "0.00", "-50.00",
    "2026-01-15,ZB TRADING,-50.00",
)  # fmt: skip


def sheet(app, day: str) -> tuple[dict, dict[str, dict]]:
    found = report(app, "balance-sheet", as_of_date=day)
    assert found["is_balanced"]
    assert Decimal(found["net_assets"]) == Decimal(found["total_assets"]) - Decimal(found["total_liabilities"])
    return found, {of["name"]: of for part in ("assets", "liabilities", "equity") for of in found[part]}


def parts_add_up(app) -> dict[str, Decimal]:
    found = report(app, "overview", start_date="2026-01-01", end_date="2026-01-31")
    parts = {name: Decimal(value) for name, value in found["change_parts"].items()}
    assert sum(value for name, value in parts.items() if name != "unexplained") == Decimal(
        found["change_in_net_assets"]
    )
    return parts


@pytest.mark.uc("UC-04")
def test_an_account_that_nothing_states_a_balance_of_is_not_counted_below_zero(start, sign_in, work, model, read_files):
    model.judges = lambda payers: [
        {"index": of["index"], "category": "TRANSFER" if "BROKER" in of["text"] else "TO_CONFIRM", "why": "printed"}
        for of in payers
    ]
    model.says("Short account of", LAYOUT)
    model.says("Everyday account of", LAYOUT)
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, {"bank.csv": BANK, "short.csv": SHORT})

    # While the books add up to money in it, that is what it holds.
    assert Decimal(sheet(app, "2026-01-10")[1][OUTSIDE]["amount"]) == 300

    found, lines = sheet(app, "2026-01-31")
    assert (Decimal(lines[OUTSIDE]["amount"]), lines[OUTSIDE]["balance_unknown"]) == (0, True)
    assert Decimal(lines[NOT_STATED]["amount"]) == 1200
    # The file of the other one says its balance.
    assert (Decimal(lines["5666"]["amount"]), lines["5666"]["balance_unknown"]) == (-50, False)
    assert Decimal(found["net_assets"]) == 2200 - 50
    assert parts_add_up(app)["unstated"] == 1200
    allocation = report(app, "allocation", as_of_date="2026-01-31")
    assert Decimal(allocation["net_worth"]) == 2150
    assert sum(Decimal(of["value"]) for of in allocation["rows"]) == 2150

    # What is behind the line comes to nothing, and what was made up for it leads to no transaction.
    outside = accounts(app)[OUTSIDE]
    assert outside["balance_unknown"] and Decimal(outside["balances"][0]["amount"]) == 0
    behind = app.get(
        "/reports/account", params={"account_id": outside["id"], "start_date": "2026-01-01", "end_date": "2026-01-31"}
    ).json()
    assert Decimal(behind["total"]) == sum(Decimal(of["amount"]) for of in behind["steps"]) == 0
    assert [of["transaction_id"] for of in behind["steps"] if of["kind"] == "unstated"] == [None]

    # A typed balance is what it held at the start of that day: what moved before it no longer adds to it.
    typed = opening(app, outside["id"], "2026-01-31", "500")
    assert typed.status_code == 204, typed.text
    found, lines = sheet(app, "2026-01-31")
    assert (Decimal(lines[OUTSIDE]["amount"]), lines[OUTSIDE]["balance_unknown"]) == (500, False)
    assert Decimal(found["net_assets"]) == 2650
    assert Decimal(sheet(app, "2026-01-10")[1][OUTSIDE]["amount"]) == 300  # the days before are as they were
    parts_add_up(app)


@pytest.mark.uc("UC-04")
def test_more_that_leaves_after_a_typed_balance_does_not_take_it_below_zero(start, sign_in, work, model, read_files):
    model.judges = judged_as({"TO MY BROKER": "TRANSFER", "FROM MY BROKER": "TRANSFER"})
    model.says("Everyday account of", LAYOUT)
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, {"bank.csv": BANK})
    outside = accounts(app)[OUTSIDE]

    # 500 was there on the 10th, and 1500 came back on the 20th: more than the books know of was there.
    assert opening(app, outside["id"], "2026-01-10", "500").status_code == 204
    assert Decimal(sheet(app, "2026-01-19")[1][OUTSIDE]["amount"]) == 500
    found, lines = sheet(app, "2026-01-31")
    assert (Decimal(lines[OUTSIDE]["amount"]), lines[OUTSIDE]["balance_unknown"]) == (0, True)
    assert Decimal(found["net_assets"]) == 2200
    assert parts_add_up(app)["unstated"] == 1000 - 300  # the 300 that went there before the 10th adds no longer
    assert accounts(app)[OUTSIDE]["balance_unknown"]
    behind = app.get(
        "/reports/account", params={"account_id": outside["id"], "start_date": "2026-01-01", "end_date": "2026-01-31"}
    ).json()
    assert Decimal(behind["total"]) == sum(Decimal(of["amount"]) for of in behind["steps"]) == 0

    # Typed again from a later day, it is known.
    assert opening(app, outside["id"], "2026-01-31", "40").status_code == 204
    _, lines = sheet(app, "2026-01-31")
    assert (Decimal(lines[OUTSIDE]["amount"]), lines[OUTSIDE]["balance_unknown"]) == (40, False)


# Two repayments of a loan that was borrowed before the books began.
REPAID = export(
    "Everyday account of", "111-222-333", "2026-01-01", "2026-01-31", "10000.00", "8000.00",
    "2026-01-05,PRINCIPAL REPAID,-1000.00",
    "2026-01-20,PRINCIPAL REPAID,-1000.00",
)  # fmt: skip


@pytest.mark.uc("UC-04")
def test_a_loan_that_nothing_states_does_not_go_below_zero(start, sign_in, work, model, read_files):
    model.judges = judged_as({"PRINCIPAL REPAID": "LOAN_PRINCIPAL"})
    model.says("Everyday account of", LAYOUT)
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, {"bank.csv": REPAID})

    found, lines = sheet(app, "2026-01-31")
    loan = lines["Loans Payable"]
    assert (Decimal(loan["amount"]), loan["balance_unknown"]) == (0, True)
    assert (Decimal(found["total_liabilities"]), Decimal(found["net_assets"])) == (0, 8000)
    assert parts_add_up(app)["unstated"] == -2000
    loan = accounts(app)["Loans Payable"]
    assert loan["balance_unknown"] and Decimal(loan["balances"][0]["amount"]) == 0
    behind = app.get(
        "/reports/account", params={"account_id": loan["id"], "start_date": "2026-01-01", "end_date": "2026-01-31"}
    ).json()
    assert Decimal(behind["total"]) == sum(Decimal(of["amount"]) for of in behind["steps"]) == 0

    # What is typed as owed on a day counts, less what is repaid after it.
    assert opening(app, loan["id"], "2026-01-10", "5000").status_code == 204
    found, lines = sheet(app, "2026-01-31")
    assert (Decimal(lines["Loans Payable"]["amount"]), lines["Loans Payable"]["balance_unknown"]) == (4000, False)
    assert Decimal(found["net_assets"]) == 4000
    parts_add_up(app)


# A card whose export prints no balance, paid before the file shows what for.
PAID_AHEAD = b"Card account of,999-000-111\nDate,Details,Amount\n2026-01-05,PAYMENT RECEIVED,100.00\n2026-01-20,SHOE HOUSE,-30.00\n"
CARD = {name: value for name, value in LAYOUT.items() if name != "balances"} | {"header_line": 1, "card": True}
PAYING = export(
    "Everyday account of", "111-222-333", "2026-01-01", "2026-01-31", "1000.00", "900.00",
    "2026-01-05,CARD PAYMENT,-100.00",
)  # fmt: skip


@pytest.mark.uc("UC-04")
def test_a_card_that_nothing_states_is_not_owed_below_zero(start, sign_in, work, model, read_files):
    said = {"PAYMENT RECEIVED": "CARD_REPAYMENT", "CARD PAYMENT": "CARD_REPAYMENT", "SHOE HOUSE": "SHOPPING"}
    model.judges = judged_as(said)
    model.says("Card account of", CARD)
    model.says("Everyday account of", LAYOUT)
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, {"card.csv": PAID_AHEAD, "bank.csv": PAYING})

    found, lines = sheet(app, "2026-01-31")
    card = lines["0111"]
    assert (Decimal(card["amount"]), card["balance_unknown"]) == (0, True)
    assert Decimal(found["net_assets"]) == 900
    parts_add_up(app)
    # What stands in for the balance is no purchase: the payment still paid for what was bought after it.
    flow = report(app, "cash-flow", start_date="2026-01-01", end_date="2026-01-31")
    assert flow["cash_bridge"]["reconciles"]
    assert flows(flow) == [("Living › Shopping", -30), ("No label", -70)]
