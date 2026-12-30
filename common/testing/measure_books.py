"""The invented household through the real reader and the real booking, held against its ledger: the books, and the
three reports over them.

A stand-in model cannot show how the real one answers, so run this after every prompt change:

    LLM_PROVIDER=... LLM_BASE_URL=... LLM_API_KEY=... LLM_SMALL_MODEL=... LLM_MULTIMODAL_MODEL=... \\
        uv run --locked python -m common.testing.measure_books

It needs no database and no stack. The files are read one at a time, in the order of the ledger, and the payers are
asked once, as the last file of an upload does.
"""

import asyncio
import os
from collections import Counter, defaultdict
from datetime import datetime, time
from decimal import Decimal
from uuid import UUID, uuid5

from common.testing.household_ledger import (
    CSV,
    EXPENSE_CATEGORIES,
    INCOME_CATEGORIES,
    INCOME_STATEMENT,
    MOVE_CATEGORIES,
    Ledger,
    expected_reports,
    is_card_bill,
    load_ledger,
    render_statement,
    report_figures,
    totals,
    truth_lines,
)
from common.testing.household_pdf import document, render
from wealth_book import book, extraction, ledger, portfolio, reporting
from wealth_book.book import books, payers
from wealth_book.book.resolution import Word, payer
from wealth_book.llm import ModelCallFailed
from wealth_book.platform.errors import AppError

_USER = UUID(int=1)
_CENT = Decimal("0.01")
_STORED = Decimal("0.0001")  # the scale at which the database holds an amount
# The app wants its whole environment. Only the model is used here, and none of these is ever connected to.
_UNUSED = ("DATABASE_URL", "REDIS_URL", "S3_ENDPOINT", "S3_BUCKET", "S3_ACCESS_KEY", "S3_SECRET_KEY", "PREFECT_API_URL")


def _money(value: Decimal) -> str:
    return f"{value.quantize(_CENT):,}"


def _truth_category(row) -> str:
    return "TO_CONFIRM" if row.unanswered else row.category


async def _read(truth: Ledger) -> tuple[list, list, dict]:
    """Each statement through the reader, in the shape in which the books take what the database holds."""
    headers, rows, file_of = [], [], {}
    for statement in truth.statements:
        content = render_statement(truth, statement) if statement.format == CSV else render(document(truth, statement))
        file_id = uuid5(_USER, statement.filename)
        file_of[file_id] = statement
        media = "text/csv" if statement.format == CSV else "application/pdf"
        try:
            accounts, _, _ = await extraction.accounts_in(content, media)
        except (ModelCallFailed, AppError) as error:
            print(f"NOT READ {statement.filename}: {error}")
            continue
        print(f"read {statement.filename}: {sum(len(account.rows) for account in accounts)} rows", flush=True)
        for place, account in enumerate(accounts):
            key = uuid5(file_id, str(place))
            found = [
                extraction.RowState(
                    uuid5(key, str(row.position)),
                    file_id,
                    key,
                    row.position,
                    row.date,
                    row.direction,
                    None if row.amount is None else row.amount.quantize(_STORED),
                    row.currency,
                    row.text,
                    row.balance_after,
                    row.cells,
                )
                for row in account.rows
            ]
            balances = [
                extraction.BalanceState(of.kind, of.amount.quantize(_STORED), of.currency, of.on)
                for of in account.balances
            ]
            headers.append(
                extraction.FileHeader(
                    file_id,
                    key,
                    account.number,
                    account.institution,
                    account.card,
                    balances,
                    [],
                    account.listed,
                    datetime.combine(statement.end, time()),
                    taken_currency=truth.base_currency,
                )
            )
            rows += found
    return headers, rows, file_of


def _match(truth: Ledger, rows: list, file_of: dict) -> tuple[dict, int, int]:
    """The row of the ledger that each row read is, by file, day and signed amount; of equals, by the text."""
    left = {statement.id: list(truth.listed(statement)) for statement in file_of.values()}
    found, extra = {}, 0
    for row in rows:
        signed = None if row.amount is None else (row.amount if row.direction == "in" else -row.amount)
        same = [each for each in left[file_of[row.file_id].id] if (each[0].day, each[0].amount) == (row.date, signed)]
        if not same:
            extra += 1
            continue
        best = next((each for each in same if payer(each[1]) == payer(row.text)), same[0])
        left[file_of[row.file_id].id].remove(best)
        found[row.id] = best[0]
    return found, sum(len(each) for each in left.values()), extra


def _holdings_of(headers: list, built) -> portfolio.Holdings:
    file_accounts = [books.FileAccountRow(**of) for of in books.file_accounts_of(_USER, built)]
    return portfolio.Holdings(portfolio.lists_of(headers, books.holders_of(file_accounts, built.accounts)))


def _holdings_apart(truth: Ledger, held: portfolio.Holdings) -> list[str]:
    """The holdings at each month end that are not the ledger's."""
    apart = []
    for day in truth.checkpoints():
        found = {of.symbol or of.name: (of.units, of.value) for of in portfolio.positions(held, day)}
        expected = {of.symbol: (of.quantity, of.market_value) for of in truth.holdings(day)}
        apart += [
            f"{day} {symbol}: {found.get(symbol)}, truth {expected.get(symbol)}"
            for symbol in sorted(found.keys() | expected.keys())
            if found.get(symbol) != expected.get(symbol)
        ]
    return apart


def _reports(truth: Ledger, built, rates: dict, held: portfolio.Holdings, file_of: dict) -> tuple[list[str], int]:
    """The figures of the three reports that are not the ledger's, and how many figures there are."""
    accounts = {account.id: account for account in built.accounts}
    entries = sorted(built.entries, key=lambda entry: (entry.day, entry.id))
    of_books = reporting.Books(truth.base_currency, accounts, entries, rates, book.default_tagging(_USER), held)
    names = {
        of: truth.accounts[file_of[listing.file_id].account].name
        for of, own in built.own.items()
        for listing in own.listings
    }
    found = report_figures(
        {day: reporting.balance_sheet(of_books, day) for day in truth.checkpoints()},
        reporting.income_statement(of_books, truth.start, truth.end),
        reporting.cash_flow(of_books, truth.start, truth.end),
        names,
    )
    expected = expected_reports(truth)
    zero = Decimal(0)
    keys = sorted(key for key in found.keys() | expected.keys() if found.get(key) or expected.get(key))
    apart = [
        f"{report}, {line}: {_money(found.get((report, line), zero))}, truth {_money(expected.get((report, line), zero))}"
        for report, line in keys
        if found.get((report, line), zero) != expected.get((report, line), zero)
    ]
    return apart, len(keys)


async def main() -> None:
    for name in _UNUSED:
        os.environ.setdefault(name, "unused")
    os.environ.setdefault("ENVIRONMENT", "local_dev")
    os.environ.setdefault("SECRET_KEY", "unused-" * 8)
    truth = load_ledger()
    base = truth.base_currency
    headers, rows, file_of = await _read(truth)
    read = books.read_of(headers, rows)
    judged = await payers.ask(books.movements_of(read), {})
    words = {of: Word(category) for of, (category, _) in judged.items()}
    rates = {currency: {truth.start: rate} for currency, rate in truth.rates.items()}
    built = books.books_of(_USER, base, read, words, {}, rates)

    truth_of, missed, extra = _match(truth, rows, file_of)
    accounts = {account.id: account for account in built.accounts}
    lines_of = {entry.id: entry.lines for entry in built.entries}
    value = {line: ledger.base_amount(line, base) or Decimal(0) for entry in built.entries for line in entry.lines}

    def flow(line) -> str | None:
        """`income` or `expense`, for a line that counts as one; an exchange difference is neither side's doing."""
        account = accounts[line.account_id]
        if account.type in ("income", "expense") and not account.name.endswith("Exchange Differences"):
            return str(account.type)
        return None

    total, money, real = Counter(), Decimal(0), Decimal(0)
    for entry in built.entries:
        for line in entry.lines:
            kind = accounts[line.account_id].type
            if kind in ("income", "expense"):
                total[kind] += value[line] if (line.direction == "credit") == (kind == "income") else -value[line]
            if flow(line):
                money += value[line]
                real += value[line] if line.category not in (None, "TO_CONFIRM") else 0

    moved, lost = [], []
    for event in built.events:
        of = next((truth_of[row.id] for row in event.rows if row.id in truth_of), None)
        if of is None:
            continue
        booked = any(flow(line) for line in lines_of[event.id])
        what = f"{of.day} {_money(of.amount)} {event.first.text}"
        if of.category in MOVE_CATEGORIES and not is_card_bill(truth, of):
            if booked:
                moved.append(what)
        elif not booked:
            lost.append(what)

    balances = []
    for key, account in truth.accounts.items():
        if account.brokerage:
            continue
        ids = {
            of
            for of, own in built.own.items()
            if any(file_of[listing.file_id].account == key for listing in own.listings)
        }
        for day in truth.checkpoints():
            got = sum(
                (line.amount if line.direction == "debit" else -line.amount)
                for entry in built.entries
                if entry.day <= day
                for line in entry.lines
                if line.account_id in ids
            )
            if len(ids) != 1 or got != truth.balance(key, day):
                shape = "" if len(ids) == 1 else f" ({len(ids)} accounts)"
                balances.append(f"{key} {day}: {_money(got)}, truth {_money(truth.balance(key, day))}{shape}")

    of_payer: defaultdict[tuple[str, bool], set[str]] = defaultdict(set)
    asked = set()
    for row in read.rows:
        asked.add((payer(row.text), row.money_in))
        if row.id in truth_of:
            of_payer[payer(row.text), row.money_in].add(_truth_category(truth_of[row.id]))
    wrong = []
    for name, money_in in sorted(asked):
        right = of_payer.get((name, money_in))
        said = judged.get((name, money_in))
        if right and (said is None or said[0].value not in right):
            answer = f"{said[0].value} ({said[1]})" if said else "no answer"
            wrong.append(f"{'in' if money_in else 'out'} {name}: said {answer}, is {' or '.join(sorted(right))}")

    def show(title: str, found: list[str]) -> None:
        print(f"{title}: {len(found)}")
        for each in found:
            print(f"  {each}")

    best_money, best_real = Decimal(0), Decimal(0)
    for row in truth.rows:
        if row.category in INCOME_CATEGORIES | EXPENSE_CATEGORIES or is_card_bill(truth, row):
            amount = abs(truth.base_amount(row))
            best_money += amount
            best_real += 0 if row.unanswered or is_card_bill(truth, row) else amount
    figures = totals(truth, truth_lines(truth))
    print(f"\nrows: {len(rows)} read, {missed} of the ledger missed, {extra} that the ledger does not have")
    print(f"money with a real category: {real / (money or 1):.1%} (the ledger: {best_real / best_money:.1%})")
    for kind, line in (("income", "total income"), ("expense", "total expenses")):
        print(f"{kind}: {_money(total[kind])}, truth {_money(figures[INCOME_STATEMENT, line])}")
    show("own transfers or card payments booked as income or spending", moved)
    show("income or spending booked as neither", lost)
    show("month-end balances that differ", balances)
    show(f"payers wrong, of {len(asked)}", wrong)
    held = _holdings_of(headers, built)
    show("month-end holdings that differ", _holdings_apart(truth, held))
    apart, figures_in_all = _reports(truth, built, rates, held, file_of)
    show(f"figures of the three reports that differ, of {figures_in_all}", apart)


if __name__ == "__main__":
    asyncio.run(main())
