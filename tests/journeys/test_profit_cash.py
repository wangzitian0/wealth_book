"""Profit and cash: what a statement does not add up to is in no profit, a sale's gain stands apart from dividends,
and one label is seen three ways. Every name and figure is invented."""

from decimal import Decimal

import pytest
from household_books import report
from test_journal import type_entry
from test_to_confirm import FILES, a_model_of_these_files, upload_all


@pytest.mark.uc("UC-30", "UC-42")
def test_what_a_statement_does_not_add_up_to_moves_net_worth_and_cash_and_no_profit(
    start, sign_in, work, model, read_files
):
    a_model_of_these_files(model)
    app = sign_in(start())
    work(**model.settings)
    upload_all(app, read_files, {name: FILES[name] for name in ("january.csv", "march.csv")})
    march = {"start_date": "2026-03-01", "end_date": "2026-03-31"}

    income = report(app, "income-statement", **march)
    # The 10 is no income and no unexplained; the 370 of February, which no file covers, stays in the profit.
    assert Decimal(income["statement_difference"]) == 10
    assert [(of["name"], Decimal(of["amount"])) for of in income["statement_difference_of"]] == [("2333", 10)]
    assert Decimal(income["unexplained"]) == -370 and Decimal(income["exchange_gain"]) == 0
    of_profit = Decimal(income["total_income"]) - Decimal(income["total_expenses"]) - 370
    assert Decimal(income["net_profit"]) == of_profit

    before = report(app, "balance-sheet", as_of_date="2026-02-28")
    after = report(app, "balance-sheet", as_of_date="2026-03-31")
    assert after["is_balanced"] and Decimal(after["statement_difference"]) == 10
    changed = Decimal(after["net_assets"]) - Decimal(before["net_assets"])
    assert changed == Decimal(income["net_profit"]) + Decimal(income["statement_difference"])

    overview = report(app, "overview", **march)
    parts = {key: Decimal(value) for key, value in overview["change_parts"].items()}
    assert (parts["statement_difference"], parts["fx"]) == (10, 0), parts
    assert Decimal(overview["change_in_net_assets"]) == sum(v for k, v in parts.items() if k != "unexplained"), parts

    quarter = {"start_date": "2026-01-01", "end_date": "2026-03-31"}
    flow = report(app, "cash-flow", **quarter)
    figures = flow["cash_bridge"]
    assert flow["cash_bridge"]["reconciles"]
    assert (Decimal(figures["unexplained"]), Decimal(figures["statement_difference"])) == (-370, 10)
    behind = report(app, "cash-flow/entries", **quarter, line_id="statement_difference")
    assert [Decimal(of["amount"]) for of in behind["items"]] == [10]

    # The bridge from profit to cash has the difference as a step of its own: the cash moved by it and no profit did.
    bridge = report(app, "cash-flow/bridge", **quarter)
    steps = {of["key"]: Decimal(of["amount"]) for of in bridge["steps"]}
    assert steps["statement_difference"] == 10
    assert Decimal(bridge["operating_profit"]) + sum(steps.values()) == Decimal(bridge["net_cash_flow"]), bridge


def make(app, name: str, type_: str, kind: str | None = None) -> str:
    body = {"name": name, "type": type_, "currency": "SGD"} | ({"kind": kind} if kind else {})
    made = app.post("/accounts", json=body)
    assert made.status_code == 201, made.text
    return made.json()["id"]


def typed(app, day: str, memo: str, debit: str, credit: str, amount: str) -> str:
    sent = type_entry(app, day, memo, (debit, "debit", amount), (credit, "credit", amount))
    assert sent.status_code == 201, sent.text
    return sent.json()["id"]


@pytest.mark.uc("UC-30", "UC-33")
def test_a_sales_gain_stands_apart_and_a_label_is_seen_three_ways(start, sign_in):
    app = sign_in(start())
    bank = make(app, "Everyday", "asset", "bank")
    card = make(app, "Blue card", "liability", "card")
    meals = make(app, "Meals out", "expense")
    pay = make(app, "Pay", "income")
    opening = app.put("/accounts/opening-balances", json={"day": "2025-12-31", "balances": {bank: "5000"}})
    assert opening.status_code == 204, opening.text
    typed(app, "2026-01-05", "Pay", bank, pay, "1000")
    lunch = typed(app, "2026-01-10", "Lunch", meals, card, "80")
    typed(app, "2026-02-03", "Card bill", card, bank, "80")
    supper = typed(app, "2026-02-15", "Supper", meals, card, "30")
    for side, day, units, price in (("BUY", "2026-01-15", "10", "100"), ("SELL", "2026-02-20", "4", "150")):
        said = {"symbol": "QZX", "side": side, "day": day, "units": units, "price": price, "currency": "SGD"}
        sent = app.post("/trades", json=said | {"cash_account_id": bank})
        assert sent.status_code == 201, sent.text
    group = app.get("/tags").json()["items"][0]["id"]
    food = app.post("/tags", json={"name": "Food trips", "parent_id": group}).json()["id"]
    out = app.post("/tags", json={"name": "Outings", "parent_id": food}).json()["id"]
    for entry, tag in ((lunch, out), (supper, food)):
        words = {"aspect": "tag", "group_id": group, "tag_ids": [tag]}
        assert app.post(f"/transactions/{entry}/words", json=words).status_code < 300
    days = {"start_date": "2026-01-01", "end_date": "2026-02-28"}

    income = report(app, "income-statement", **days)
    assert Decimal(income["realized_gain"]) == 200
    (gain,) = [of for of in income["income"] if of["node"] == "REALIZED_GAIN"]
    assert Decimal(gain["amount"]) == 200
    assert "REALIZED_GAIN" in {of["key"] for of in income["nodes"]}

    # From profit to cash: the gain is taken out, and the securities step is the money the trades moved.
    bridge = report(app, "cash-flow/bridge", **days)
    steps = {of["key"]: Decimal(of["amount"]) for of in bridge["steps"]}
    assert (steps["realized_gain"], steps["fund_trades"]) == (-200, -400), steps
    assert Decimal(bridge["operating_profit"]) + sum(steps.values()) == Decimal(bridge["net_cash_flow"]), bridge

    seen = report(app, "tag", **days, tag_id=food)
    assert seen["path"] == ["Food trips"]
    assert Decimal(seen["paid"]["net"]) == -80  # the lunch, paid with the bill of the card
    assert [(of["day"], of["paid_on"]) for of in seen["paid"]["items"]] == [("2026-01-10", "2026-02-03")]
    assert Decimal(seen["incurred"]["net"]) == -110
    assert [of["paid_on"] for of in seen["incurred"]["items"]] == [None, "2026-02-03"]
    assert Decimal(seen["owed"]["net"]) == -30
    assert [(of["name"], Decimal(of["net"])) for of in seen["children"]] == [("Outings", -80)]
    assert app.get("/reports/tag", params=days | {"tag_id": bank}).status_code == 404
    # What has no label of the group has a page of its own, and comes to what the statement says of it.
    rest = report(app, "tag", **days, tag_id=group, untagged=True)
    (unsaid,) = [of for of in report(app, "cash-flow", **days)["by_label"] if of["tag_id"] is None]
    assert Decimal(rest["paid"]["net"]) == Decimal(unsaid["total"])
    assert rest["children"] == [] and rest["paid"]["items"]
    assert app.get("/reports/tag", params=days | {"tag_id": food, "untagged": True}).status_code == 404
