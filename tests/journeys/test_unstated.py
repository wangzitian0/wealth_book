"""Money that comes back from an own account of which nothing states a balance, as a securities account without a
statement. Every name, number and amount is invented."""

from decimal import Decimal

import pytest
from household_books import report
from test_accounts import accounts
from test_opening_balance import opening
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
