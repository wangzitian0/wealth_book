"""The books of the invented household over the API, held against its ledger.

Every expected figure is the arithmetic of the ledger (`common.testing.household_ledger`). The stand-in model says of
each payer what the ledger says of its rows.
"""

import time
import uuid
from collections import Counter
from datetime import date, timedelta
from decimal import Decimal

from test_csv import upload

from common.testing.household_ledger import (
    CSV,
    EXPENSE_CATEGORIES,
    INCOME_CATEGORIES,
    INCOME_STATEMENT,
    MOVE_CATEGORIES,
    cash,
    expected_reports,
    in_transit,
    is_card_bill,
    load_ledger,
    render_statement,
    report_figures,
    totals,
    truth_lines,
)

LEDGER = load_ledger()
CSV_STATEMENTS = [statement for statement in LEDGER.statements if statement.format == CSV]
CSV_FILES = {statement.filename: render_statement(LEDGER, statement) for statement in CSV_STATEMENTS}
# The layout of those exports: the balances stand in columns of the rows.
CSV_LAYOUT = {
    "header_line": 2,
    "date": 0,
    "date_format": "%Y-%m-%d",
    "description": [1],
    "debit": 2,
    "credit": 3,
    "balance": 4,
    "currency_column": 5,
    "currency": "SGD",
    "balances": [
        {"kind": "opening", "cell": [3, 9], "date_cell": [3, 7]},
        {"kind": "closing", "cell": [3, 10], "date_cell": [3, 8]},
    ],
}
# A later export of the savings account: April is in no file, and its one row does not reach its closing balance.
LATE = (
    b"Late export of,012-559082-3\n"
    b"From,2026-05-01,To,2026-05-31,Opening,9000.00,Closing,9010.00\n"
    b"Date,Details,Amount\n"
    b"2026-05-05,INTEREST CREDIT,4.00\n"
)
# The same days saved before the bank had counted everything: another closing balance.
LATE_SAVED_EARLIER = LATE.replace(b"Closing,9010.00", b"Closing,9004.00")
LATE_LAYOUT = {
    "header_line": 2,
    "date": 0,
    "description": [1],
    "amount": 2,
    "positive_is": "in",
    "currency": "SGD",
    "account_cell": [0, 1],
    "balances": [
        {"kind": "opening", "cell": [1, 5], "date_cell": [1, 1]},
        {"kind": "closing", "cell": [1, 7], "date_cell": [1, 3]},
    ],
}
# The statement of the card whose bill the household paid without ever uploading it.
MERIDIAN = (
    b"Meridian Card export,Opening,0.00,Closing,0.00\n"
    b"From,2026-02-01,To,2026-02-28\n"
    b"Date,Details,Amount\n"
    b"2026-02-03,GREENLEAF MARKET ORCHARD,-200.00\n"
    b"2026-02-09,STRIDEWELL SHOES,-150.00\n"
    b"2026-02-17,PAYMENT RECEIVED - THANK YOU,350.00\n"
)
MERIDIAN_LAYOUT = {
    "header_line": 2,
    "date": 0,
    "description": [1],
    "amount": 2,
    "positive_is": "in",
    "currency": "SGD",
    "institution": "Meridian",
    "card": True,
    "balances": [
        {"kind": "opening", "cell": [0, 2], "date_cell": [1, 1]},
        {"kind": "closing", "cell": [0, 4], "date_cell": [1, 3]},
    ],
}
ACCOUNT_OF_FILE = {statement.filename: statement.account for statement in LEDGER.statements} | dict.fromkeys(
    ("late.csv", "late-saved-earlier.csv"), "dbs_savings"
)


def judges(payers: list[dict]) -> list[dict]:
    """What a model says that reads each row correctly."""
    said = {
        text: "TO_CONFIRM" if row.unanswered else row.category
        for statement in LEDGER.statements
        for row, text in LEDGER.listed(statement)
    }
    return [{"index": payer["index"], "category": said[payer["text"]], "why": "as printed"} for payer in payers]


def a_model_of_the_books(model) -> None:
    model.judges = judges
    model.says("Statement Closing Balance", CSV_LAYOUT)
    model.says("Late export of", LATE_LAYOUT)
    model.says("Meridian Card export", MERIDIAN_LAYOUT)


def booked(app, timeout: float = 120) -> None:
    """Wait until every file is read and in the books."""
    deadline = time.monotonic() + timeout
    while True:
        items = app.get("/files", params={"limit": 500}).json()["items"]
        if all(item["stage"] == "read" and item["booked"] for item in items):
            return
        assert time.monotonic() < deadline, f"not booked in {timeout} s: {items}"
        time.sleep(0.2)


def put_rates(app) -> None:
    for currency, rate in LEDGER.rates.items():
        body = {"currency": currency, "day": LEDGER.start.isoformat(), "rate": str(rate)}
        assert app.put("/exchange-rates", json=body).status_code == 204


def entries_of(app) -> list[dict]:
    return app.get("/journal-entries", params={"limit": 5000}).json()["items"]


def accounts_of(app, **params) -> dict[str, dict]:
    return {account["id"]: account for account in app.get("/accounts", params=params).json()["items"]}


def own_accounts(app, **params) -> dict[str, dict]:
    """The accounts that files are of, by their key in the ledger. Each file of one account is of one of them."""
    names = {item["id"]: item["name"] for item in app.get("/files", params={"limit": 500}).json()["items"]}
    found = {}
    for account in accounts_of(app, **params).values():
        if account["file_ids"]:
            keys = {ACCOUNT_OF_FILE[names[file_id]] for file_id in account["file_ids"]}
            assert len(keys) == 1, f"one account took the files of {keys}"
            key = keys.pop()
            assert key not in found, f"{key} has two accounts"
            found[key] = account
    return found


def assert_balanced(entries: list[dict], unit: str) -> None:
    """Debits equal credits: of `base_amount`, or of `amount` in each currency."""
    for entry in entries:
        sums: Counter = Counter()
        for line in entry["lines"]:
            key = "base" if unit == "base_amount" else line["currency"]
            sums[key] += (1 if line["direction"] == "debit" else -1) * Decimal(line[unit])
        assert entry["lines"] and not any(sums.values()), entry


def flows_of(app) -> dict[tuple[str, str], Decimal]:
    """Income and spending of each category, in the base currency."""
    accounts = accounts_of(app)
    found: Counter = Counter()
    for entry in entries_of(app):
        for line in entry["lines"]:
            kind = accounts[line["account_id"]]["type"]
            if kind in ("income", "expense"):
                grows = (line["direction"] == "credit") == (kind == "income")
                found[kind, line["category"]] += (1 if grows else -1) * Decimal(line["base_amount"])
    return dict(found)


def expected_flows() -> dict[tuple[str, str], Decimal]:
    found: Counter = Counter()
    for row in LEDGER.rows:
        if is_card_bill(LEDGER, row):
            found["expense", None] -= LEDGER.base_amount(row)  # no category: what was bought is not known
        elif row.category in INCOME_CATEGORIES | EXPENSE_CATEGORIES:
            kind = "income" if row.category in INCOME_CATEGORIES else "expense"
            found[kind, "TO_CONFIRM" if row.unanswered else row.category] += abs(LEDGER.base_amount(row))
    return dict(found)


def assert_month_ends(app) -> None:
    for day in LEDGER.checkpoints():
        own = own_accounts(app, as_of=day.isoformat())
        found = {
            key: [(b["currency"], Decimal(b["amount"])) for b in account["balances"]] for key, account in own.items()
        }
        assert found == {
            # No row is booked on the broker's account: what it holds is in the reports, not in the books.
            key: []
            if account.brokerage
            else [(account.currency, (-1 if account.card else 1) * LEDGER.balance(key, day))]
            for key, account in LEDGER.accounts.items()
        }, day
        # Between two accounts with statements the money is on its way; else it is outside these books.
        away: Counter = Counter()
        for account in accounts_of(app, as_of=day.isoformat()).values():
            away[account["nature"]] += sum(Decimal(b["base_amount"]) for b in account["balances"] if account["nature"])
        between = in_transit(LEDGER, day, between_uploaded=True)
        assert away["in_transit"] == between, day
        assert away["outside"] == in_transit(LEDGER, day) - between, day


def assert_the_books(app) -> None:
    entries = entries_of(app)
    assert_balanced(entries, "base_amount")
    assert_month_ends(app)

    own = own_accounts(app)
    assert {key: (account["type"], account["nature"]) for key, account in own.items()} == {
        key: ("liability", "card") if account.card else ("asset", "investment" if account.brokerage else "bank")
        for key, account in LEDGER.accounts.items()
    }

    # Income and spending are the ledger's: no transfer and no card payment is in them.
    flows = flows_of(app)
    assert flows == expected_flows()
    truth = totals(LEDGER, truth_lines(LEDGER))
    assert sum(v for (kind, _), v in flows.items() if kind == "income") == truth[INCOME_STATEMENT, "total income"]
    assert sum(v for (kind, _), v in flows.items() if kind == "expense") == truth[INCOME_STATEMENT, "total expenses"]

    # One event for each movement that happened, however many files list it, and both sides of each move are joined.
    resolutions = app.get("/resolutions", params={"limit": 5000}).json()["items"]
    listed = sum(len(LEDGER.listed(statement)) for statement in LEDGER.statements)
    assert len(resolutions) == listed
    assert len({of["event_id"] for of in resolutions}) == len(LEDGER.rows)
    joined = {of["event_id"] for of in resolutions if of["other_event_id"]}
    two_sided = [r for r in LEDGER.rows if r.category in MOVE_CATEGORIES and r.event not in LEDGER.external]
    assert len(joined) == len(two_sided)
    with_money = [key for key in own if not LEDGER.accounts[key].brokerage]
    assert len(entries) == len(LEDGER.rows) + len(with_money)  # and one opening balance for each of these

    # What no file says is marked: the payments that nobody can name, and the export that names no bank.
    accounts = accounts_of(app)
    assert {a["name"] for a in accounts.values() if not a["confirmed"]} == {"Expense - To Confirm", "Unnamed account"}
    assert own["sc_paynow"]["name"] == "Unnamed account"
    waiting = sorted(
        (entry["day"], Decimal(line["base_amount"]))
        for entry in entries
        for line in entry["lines"]
        if line["category"] == "TO_CONFIRM"
    )
    assert waiting == sorted((r.day.isoformat(), -LEDGER.base_amount(r)) for r in LEDGER.rows if r.unanswered)


def report(app, name: str, **params) -> dict:
    found = app.get(f"/reports/{name}", params=params)
    assert found.status_code == 200, found.text
    return found.json()


def cumulated_income(day: date) -> Decimal:
    """Income less spending of every row up to a day. A card bill is spending."""
    return sum(
        (
            LEDGER.base_amount(row)
            for row in LEDGER.rows
            if row.day <= day and (row.category in INCOME_CATEGORIES | EXPENSE_CATEGORIES or is_card_bill(LEDGER, row))
        ),
        Decimal("0"),
    )


def assert_the_reports(app) -> None:
    """The three reports over the books are the ledger's, at every month end and over the whole period."""
    accounts = {account["id"]: LEDGER.accounts[key].name for key, account in own_accounts(app).items()}
    period = {"start_date": LEDGER.start.isoformat(), "end_date": LEDGER.end.isoformat()}
    sheets = {day: report(app, "balance-sheet", as_of_date=day.isoformat()) for day in LEDGER.checkpoints()}
    income, flow = report(app, "income-statement", **period), report(app, "cash-flow", **period)

    found = report_figures(sheets, income, flow, accounts)
    truth = expected_reports(LEDGER)
    zero = Decimal("0")
    apart = {
        key: (found.get(key), truth.get(key))
        for key in found.keys() | truth.keys()
        if found.get(key, zero) != truth.get(key, zero)
    }
    assert not apart, apart  # (the report, the ledger)

    for day, sheet in sheets.items():
        assert sheet["is_balanced"] and Decimal(sheet["equation_delta"]) == 0, day
        owed, held = Decimal(sheet["total_liabilities"]), Decimal(sheet["total_assets"])
        equity, earned = Decimal(sheet["total_equity"]), Decimal(sheet["net_income"])
        securities = sum((LEDGER.to_base(of.market_value, "USD") for of in LEDGER.holdings(day)), Decimal("0"))
        assert Decimal(sheet["investment_gain_loss"]) == securities, day  # no row of these books paid for them
        assert held == owed + equity + earned + securities, day  # one rate on every day: nothing to translate
        assert earned == cumulated_income(day), day
        assert sheet["fx_warnings"] == []
        assert {line["name"] for line in sheet["assets"] if not line["confirmed"]} == {"Unnamed account"}

    assert_the_holdings(app)

    # What no file says shows as such.
    assert {line["name"] for line in income["expenses"] if not line["confirmed"]} == {"Expense - To Confirm"}
    assert [line["subcategory"] for line in flow["operating"] if not line["confirmed"]] == ["Expense - To Confirm"]

    # The cash flow starts and ends on the ledger's cash and says all that lies between, month by month too.
    bridge = flow["cash_bridge"]
    assert bridge["reconciles"] and Decimal(bridge["discrepancy"]) == 0
    assert (flow["proof_state"], Decimal(bridge["opening_stock_adjustment"])) == ("proven", 0)
    # A repayment of the card of these books is financing; a bill of a card without a statement here is spending.
    to_card = sum(row.amount for row in LEDGER.rows if (row.account, row.category) == ("uob_card", "CARD_REPAYMENT"))
    assert Decimal(flow["summary"]["financing_activities"]) == -to_card
    trends = {trend["period_end"]: trend for trend in income["trends"]}
    start = LEDGER.start
    for day in LEDGER.checkpoints():
        month = report(app, "cash-flow", start_date=start.isoformat(), end_date=day.isoformat())
        assert month["cash_bridge"]["reconciles"], day
        ends = month["summary"]["beginning_cash"], month["summary"]["ending_cash"]
        assert tuple(map(Decimal, ends)) == (cash(LEDGER, start - timedelta(days=1)), cash(LEDGER, day)), day
        of_month = cumulated_income(day) - cumulated_income(start - timedelta(days=1))
        assert Decimal(trends[day.isoformat()]["net_income"]) == of_month, day
        start = day + timedelta(days=1)
    assert sum(Decimal(trend["total_income"]) for trend in trends.values()) == Decimal(income["total_income"])


def assert_the_holdings(app) -> None:
    """The holdings report of every month end is what the broker's latest statement lists."""
    broker = LEDGER.accounts["moomoo"]
    for day in LEDGER.checkpoints():
        found = report(app, "holdings", as_of_date=day.isoformat())
        fields = ("account", "symbol", "units", "value", "amount", "cost", "statement_date", "confirmed")
        lines = [tuple(of[field] for field in fields) for of in found["holdings"]]
        assert lines == [
            (
                "Moomoo 9021",
                of.symbol,
                f"{of.quantity:.8f}",
                f"{of.market_value:.4f}",
                f"{LEDGER.to_base(of.market_value, broker.currency):.4f}",
                f"{of.cost_basis:.4f}",
                day.isoformat(),
                True,
            )
            for of in sorted(LEDGER.holdings(day), key=lambda of: of.symbol)
        ], day
        total = LEDGER.to_base(LEDGER.balance("moomoo", day), broker.currency)
        assert (Decimal(found["total"]), found["fx_warnings"]) == (total, []), day


def books_without_ids(app) -> tuple[list, list]:
    """The books as one can compare those of two users."""
    accounts = accounts_of(app)

    def name(account_id: str) -> tuple:
        account = accounts[account_id]
        return account["name"], account["currency"], account["type"], account["confirmed"]

    held = sorted(
        (name(key), [tuple(balance.values()) for balance in account["balances"]]) for key, account in accounts.items()
    )
    booked_lines = sorted(
        (
            entry["day"],
            entry["memo"],
            sorted(
                (name(line["account_id"]), line["direction"], line["amount"], line["currency"], str(line["category"]))
                for line in entry["lines"]
            ),
        )
        for entry in entries_of(app)
    )
    return held, booked_lines


def row_of(app, day: str, text: str) -> str:
    rows = app.get("/source-rows", params={"limit": 5000}).json()["items"]
    return next(row["id"] for row in rows if (row["date"], row["text"]) == (day, text))


def assert_a_word_is_kept_and_taken_back(app) -> None:
    """A person says what a transfer was: it is no transfer then. Taken back, it is one again."""
    sent = row_of(app, "2026-01-26", "FAST TRANSFER TO M K TEO OCBC")

    def joined() -> bool:
        items = app.get("/resolutions", params={"limit": 5000}).json()["items"]
        return next(of for of in items if of["row_id"] == sent)["other_event_id"] is not None

    word = {"row_id": sent, "category": "OTHER_EXPENSE"}
    assert app.put("/judgements", json={"items": [word]}).status_code == 204
    assert not joined()
    before = expected_flows()
    other = ("expense", "OTHER_EXPENSE")
    assert flows_of(app) == before | {other: before.get(other, 0) + Decimal("1000")}
    assert app.put("/judgements", json={"items": [word | {"category": None}]}).status_code == 204
    assert joined()
    assert flows_of(app) == before

    # A word on the payer of one row holds for the payer.
    hawker = row_of(app, "2026-01-09", "PAYNOW TO NUR FARAH")
    word = {"row_id": hawker, "category": "DINING", "for_payer": True}
    assert app.put("/judgements", json={"items": [word]}).status_code == 204
    flows = flows_of(app)
    assert flows["expense", "DINING"] == before["expense", "DINING"] + Decimal("18")
    assert flows["expense", "TO_CONFIRM"] == before["expense", "TO_CONFIRM"] - Decimal("18")


def assert_what_no_file_explains_is_to_confirm(app, read_files) -> None:
    upload(app, "late.csv", LATE)
    upload(app, "late-saved-earlier.csv", LATE_SAVED_EARLIER)
    read_files(app)
    booked(app)
    accounts, entries = accounts_of(app), entries_of(app)
    savings = own_accounts(app, as_of="2026-05-31")["dbs_savings"]
    assert [Decimal(balance["amount"]) for balance in savings["balances"]] == [Decimal("9010")]
    found = [
        (entry["day"], entry["gap_from"], entry["gap_to"], accounts[line["account_id"]]["name"], line["amount"])
        for entry in entries
        for line in entry["lines"]
        if accounts[line["account_id"]]["name"].startswith("Unexplained")
    ]
    assert found == [
        ("2026-05-01", "2026-03-31", "2026-05-01", "Unexplained, no file covers these days", "512.4000"),
        ("2026-05-31", None, None, "Unexplained on statements", "6.0000"),
    ]
    assert not any(a["confirmed"] for a in accounts.values() if a["name"].startswith("Unexplained"))
    assert_balanced(entries, "base_amount")
    assert_month_ends_of_banks_are_unchanged(app)

    # The reports say the same: the days without a file are named, and the difference stands to confirm.
    sheet = report(app, "balance-sheet", as_of_date="2026-05-31")
    assert sheet["is_balanced"]
    assert [line["confirmed"] for line in sheet["equity"] if line["name"].startswith("Unexplained")] == [False]
    flow = report(app, "cash-flow", start_date=LEDGER.start.isoformat(), end_date="2026-05-31")
    bridge = flow["cash_bridge"]
    assert bridge["reconciles"] and bridge["opening_gap_months"] == ["2026-04"], bridge
    assert Decimal(bridge["opening_stock_adjustment"]) == Decimal("-512.40"), bridge  # cash that left, unsaid


def card_bills(app) -> list[Decimal]:
    found = accounts_of(app).values()
    return [Decimal(b["base_amount"]) for a in found if a["name"] == "Expense - Card Bills" for b in a["balances"]]


def assert_a_card_statement_replaces_its_bill(app, read_files) -> None:
    """The statement of the card whose bill was spending arrives: its purchases are the spending instead."""
    before = flows_of(app)
    assert card_bills(app) == [Decimal("350")]
    upload(app, "meridian.csv", MERIDIAN)
    read_files(app)
    booked(app)
    assert card_bills(app) == []
    assert flows_of(app) == before | {
        ("expense", None): before["expense", None] - Decimal("350"),
        ("expense", "GROCERIES"): before["expense", "GROCERIES"] + Decimal("200"),
        ("expense", "SHOPPING"): before["expense", "SHOPPING"] + Decimal("150"),
    }
    accounts = accounts_of(app, as_of="2026-02-28").values()
    card = next(account for account in accounts if account["name"] == "Meridian")
    assert (card["type"], [Decimal(b["amount"]) for b in card["balances"]]) == ("liability", [0])


def assert_month_ends_of_banks_are_unchanged(app) -> None:
    for day in LEDGER.checkpoints():
        savings = own_accounts(app, as_of=day.isoformat())["dbs_savings"]
        assert [Decimal(b["amount"]) for b in savings["balances"]] == [LEDGER.balance("dbs_savings", day)], day


def assert_nobody_else_can_say_a_word(other, owner) -> None:
    row_id = owner.get("/source-rows").json()["items"][0]["id"]
    for theirs in (row_id, str(uuid.uuid4())):
        refused = other.put("/judgements", json={"items": [{"row_id": theirs, "category": "DINING"}]})
        assert (refused.status_code, refused.json()["error_id"]) == (404, "not_found")
