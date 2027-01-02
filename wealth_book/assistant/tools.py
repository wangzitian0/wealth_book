"""What the chat can read of the books of the user who asks, and of nobody else: each tool takes who asks from the run,
not from the model. Nothing here writes a record. Text of a file goes to the model as `llm.clean_user_text` makes it.

A skill is a file of `skills/`: how to look at the books for one kind of question. Its first line says which. The model
reads it and judges by it: no code here decides what comes back or what is unusual."""

import json
import sys
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import replace
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum
from pathlib import Path
from typing import Literal, NamedTuple, TypedDict
from uuid import UUID

from wealth_book import book, extraction, ledger, llm, reporting
from wealth_book.assistant.names import Names
from wealth_book.money import DISPLAY_PLACES


class Asker(NamedTuple):
    user_id: UUID
    names: Names  # in the language of the reply: a tool gives these, never a code of the books


Context = llm.RunContext[Asker]
_ITEMS = 200  # the most that one answer of a tool lists; `offset` gives the rest
_FILES = sorted(Path(__file__).with_name("skills").glob("*.md"))
SKILLS = {file.stem: file.read_text(encoding="utf-8") for file in _FILES}
Skill = StrEnum("Skill", {name: name for name in SKILLS})


_UNKNOWN = "no statement or typed balance says what it holds: ask the user for one"


def _clean(value: str | None) -> str | None:
    return None if value is None else llm.clean_user_text(value, 200)


def _json(payload: dict) -> str:
    return json.dumps(payload, default=str, ensure_ascii=False)  # an amount stays the exact text of its `Decimal`


def _rounded(value: object, currency: str) -> object:
    """An amount as the pages show it: to the places of its currency, half away from zero. In a dict or a list, each
    `Decimal` of it. A total is rounded from the total of the report, never added up from rounded parts."""
    if isinstance(value, dict):
        return {key: _rounded(each, currency) for key, each in value.items()}
    if isinstance(value, list):
        return [_rounded(each, currency) for each in value]
    if not isinstance(value, Decimal):
        return value
    return value.quantize(Decimal(1).scaleb(-DISPLAY_PLACES.get(currency, 2)), ROUND_HALF_UP) + 0  # no "-0.00"


async def _places(user_id: UUID, names: Names) -> Callable[[Iterable[UUID]], str | None]:
    """Where the person can act on transactions, from what the pages read: the list of what is open (`open_points`), and
    else the marks of the audit (`book.needs_look`). `None`: nothing waits on any of them."""
    points = await reporting.open_points(user_id)
    booked_in = {of.row_id: of.transaction_id for of in await book.resolutions(user_id, limit=sys.maxsize, offset=0)}
    listed = {booked_in.get(of.row_id) for point in points for of in point.movements}
    listed |= {point.transaction_id for point in points}
    states = await book.states(user_id)
    marked = {
        entry.id: entry
        for number, entry in await ledger.held(user_id)
        if book.needs_look(states.get(entry.id), number, [line.category for line in entry.lines])
    }
    todo, audit = names.page("todo"), names.page("audit")

    def where(transaction_id: UUID) -> str | None:
        if transaction_id in listed:
            return f'on the page "{todo}"'
        if (entry := marked.get(transaction_id)) is None:
            return None
        said = f'not listed on "{todo}": it is marked on the page "{audit}", open the transaction there'
        unsaid = [line for line in entry.lines if line.category == book.Category.TO_CONFIRM]
        if not unsaid:
            return f"{said} to check it"
        out = any(line.direction is ledger.Direction.DEBIT for line in unsaid)
        return f"{said} to say what it was" + (", or which cash account the money went to" if out else "")

    def of_all(transaction_ids: Iterable[UUID]) -> str | None:
        return "; ".join(dict.fromkeys(filter(None, map(where, sorted(transaction_ids, key=str))))) or None

    return of_all


_NOTHING = "nothing waits on it"


def _page(items: Sequence, limit: int, offset: int) -> Sequence:
    start = max(offset, 0)
    return items[start : start + min(max(limit, 1), _ITEMS)]


def _lines(
    lines: list[dict],
    base: str,
    shown: Callable[[str], str],
    name: str = "name",
    where: Callable[[Iterable[UUID]], str | None] | None = None,
) -> list[dict]:
    """One line for each name, its amount already in the base currency, also where the money is of several: the model
    never adds across currencies."""
    found: dict[tuple, list[dict]] = {}
    for line in lines:
        label = _label(line, name)
        # Money in and money out under one label stay apart, and so does an account of which the balance is unknown.
        key = (label, line.get("direction"), line.get("liquidity"), bool(line.get("balance_unknown")))
        found.setdefault(key, []).append(line)
    return [_line(shown(_clean(key[0])), of, base, where) for key, of in found.items()]


def _label(line: dict, name: str = "name") -> str:
    """The name of a line of a report, without the currency that tells two of one name apart."""
    return line[name].removesuffix(f" ({line['source_currency']})")


def _counted(lines: list[dict], names: Names, paid_on: date | None = None) -> str:
    """Where the income statement counts a payment, in words: on which lines and with how much, by the names that
    `get_income_statement` gives them. `paid_on`: the day of the payment, said where it is counted on another."""
    said: defaultdict[tuple, Decimal] = defaultdict(Decimal)
    for line in lines:
        side = "spending" if line["type"] is ledger.AccountType.EXPENSE else "income"
        day = line["day"] if paid_on not in (None, line["day"]) else None
        said[side, names.account(_clean(_label(line))), line["source_currency"], day] += line["native_amount"]
    return (
        "; ".join(
            f"{side}, line {name}: {_rounded(amount, currency)} {currency}" + (f", counted on {day}" if day else "")
            for (side, name, currency, day), amount in said.items()
        )
        or "in neither spending nor income"
    )


def _line(name: str, of: list[dict], base: str, where: Callable[[Iterable[UUID]], str | None] | None) -> dict:
    shown = {
        "name": name,
        "amount": _rounded(sum((line["amount"] for line in of), Decimal(0)), base),
        "currency": base,
        "to_confirm": not all(line["confirmed"] for line in of),
    }
    if any(line["source_currency"] != base for line in of):
        shown["amount_is_made_of"] = [
            {
                "paid_in": line["source_currency"],
                "paid": _rounded(line["native_amount"], line["source_currency"]),
                f"as_{base}": _rounded(line["amount"], base),
            }
            for line in of
        ]
    if where and shown["to_confirm"]:
        shown["handle_on"] = where({entry.id for line in of for entry, _ in line["entries"]}) or _NOTHING
    # Of a thing whose value the user typed: whether it can be turned into money.
    if of[0].get("balance_unknown"):  # its amount says nothing of what the account holds
        shown["balance_unknown"] = _UNKNOWN
    return shown | ({"liquidity": of[0]["liquidity"]} if of[0].get("liquidity") else {})


def _warnings(report: dict) -> list[str]:
    return [warning["message"] for warning in report["fx_warnings"]]


async def get_balance_sheet(context: Context, as_of_date: date | None = None) -> str:
    """The balance sheet at the end of a day: what is owned and owed, with one line for each account and for each thing
    that the user typed a value for.

    Args:
        as_of_date: the day; left out, today.
    """
    day = as_of_date or date.today()
    sheet = reporting.balance_sheet(await reporting.books_for(context.deps.user_id, day), day)
    base, shown = sheet["currency"], context.deps.names.account
    totals = ("total_assets", "total_liabilities", "net_assets", "net_income", "unrealized_fx_gain_loss")
    return _json(
        {
            "as_of_date": day,
            "currency": sheet["currency"],
            **{name: _rounded(sheet[name], base) for name in (*totals, "investment_gain_loss")},
            "assets": _lines(sheet["assets"], base, shown),
            "liabilities": _lines(sheet["liabilities"], base, shown),
            "equity": _lines(sheet["equity"], base, shown),
            "warnings": _warnings(sheet),
        }
    )


async def get_income_statement(
    context: Context,
    start_date: date | None = None,
    end_date: date | None = None,
    asked: Literal["spending", "income", "profit", "overview"] = "overview",
) -> str:
    """Income and spending of a period, a line for each category, and the totals of each month. `net_income` is the
    operating profit; `net_profit` adds the change of value of stock and let property and the exchange gain.

    Args:
        start_date: the first day; left out, 1 January of the year of the last day.
        end_date: the last day; left out, today.
        asked: the figure that the user asked for, which the card under your answer shows: "spending" for all that was
            spent, "income" for all that was earned, "profit" for what is left of income after spending, and "overview"
            where the question is of none of these alone, as of one category.
    """
    start, end = reporting.period_of(start_date, end_date)
    found = reporting.income_statement(await reporting.books_for(context.deps.user_id, end), start, end)
    base, shown = found["currency"], context.deps.names.account
    where = await _places(context.deps.user_id, context.deps.names)
    totals = ("total_income", "total_expenses", "unexplained", "net_income", "fair_value_change", "exchange_gain")
    totals += ("net_profit", "other_comprehensive_income")
    payload = {
        "start_date": start,
        "end_date": end,
        "currency": found["currency"],
        **{name: _rounded(found[name], base) for name in totals},
        "statement_difference_in_no_profit": _rounded(found["statement_difference"], base),
        "income": _lines(found["income"], base, shown, where=where),
        "expenses": _lines(found["expenses"], base, shown, where=where),
        "months": _rounded(found["trends"], base),
        "warnings": _warnings(found),
        "asked": asked,
    }
    if not found["income"] and not found["expenses"] and not found["unexplained_of"]:
        payload = {"start_date": start, "end_date": end, "note": "The books hold no income or spending in these days."}
    return _json(payload)


async def get_cash_flow(context: Context, start_date: date | None = None, end_date: date | None = None) -> str:
    """Where the money of the bank accounts came from and went to in a period, by the label of what it was for. A card
    repayment shows as what it paid.

    Args:
        start_date: the first day; left out, 1 January of the year of the last day.
        end_date: the last day; left out, today.
    """
    start, end = reporting.period_of(start_date, end_date)
    flow = reporting.cash_flow(await reporting.books_for(context.deps.user_id, end, start), start, end)
    base, bridge = flow["currency"], flow["cash_bridge"]
    where = await _places(context.deps.user_id, context.deps.names)
    return _json(
        {
            "start_date": start,
            "end_date": end,
            "currency": flow["currency"],
            "summary": _rounded(flow["summary"], base),
            "lines": _lines(flow["lines"], base, context.deps.names.labels, "description", where),
            "effect_of_exchange_rates": _rounded(bridge["fx_effect"], base),
            "unexplained": _rounded(bridge["unexplained"], base),
            "statement_difference": _rounded(bridge["statement_difference"], base),
            "balances_of_accounts_new_in_the_period": _rounded(bridge["opening_stock_adjustment"], base),
            "warnings": _warnings(flow),
        }
    )


async def get_holdings(context: Context, as_of_date: date | None = None) -> str:
    """The securities held at the end of a day: units, price, value, cost, sector and country or region of each.

    Args:
        as_of_date: the day; left out, today.
    """
    day = as_of_date or date.today()
    found = reporting.holdings(await reporting.books_for(context.deps.user_id, day), day)
    fields = ("symbol", "units", "price", "price_date", "currency", "value", "amount", "cost", "statement_date")
    fields += ("sector", "geography")
    return _json(
        {
            "as_of_date": day,
            "currency": found["currency"],
            "total": _rounded(found["total"], found["currency"]),
            "holdings": [
                {
                    "account": context.deps.names.account(_clean(of["account"])),
                    "name": _clean(of["name"]),
                    **{key: of[key] for key in fields},
                    "value": _rounded(of["value"], of["currency"]),
                    "cost": _rounded(of["cost"], of["currency"]),
                    "amount": _rounded(of["amount"], found["currency"]),
                }
                for of in found["holdings"]
            ],
            "warnings": _warnings(found),
        }
    )


async def get_statements_overview(context: Context, limit: int = 50, offset: int = 0) -> str:
    """The uploaded files, the newest first: whether each is read and in the books, why one could not be read, and for
    each account of a file its institution, its printed balances and whether its rows reach them.

    Args:
        limit: how many files to list.
        offset: how many of the newest files to skip.
    """
    user_id = context.deps.user_id
    files = await extraction.list_files(user_id, limit=sys.maxsize, offset=0)
    booked = await book.booked_files(user_id)
    accounts = defaultdict(list)
    for header in await extraction.headers(user_id):
        accounts[header.file_id].append(
            {
                "institution": _clean(header.institution),
                "last_digits": header.account,
                "card": header.card,
                "printed_balances": [
                    {"kind": of.kind, "amount": _rounded(of.amount, of.currency), "currency": of.currency, "day": of.on}
                    for of in header.balances
                ],
                "rows_reach_the_balances": all(not of.difference for of in header.checks) if header.checks else None,
            }
        )
    return _json(
        {
            "files": len(files),
            "could_not_be_read": sum(of.stage is extraction.Stage.FAILED for of in files),
            "not_yet_in_the_books": sum(of.id not in booked for of in files),
            "items": [
                {
                    "name": _clean(of.name),
                    "stage": of.stage,
                    "in_the_books": of.id in booked,
                    "reason": of.reason,
                    "accounts": accounts[of.id],
                }
                for of in _page(files, limit, offset)
            ],
        }
    )


# What each kind of open point is, and why a note or a filed balance waits, in words and not in the codes of the books.
_POINTS = {
    "file": "a file, or rows of it, could not be read",
    "currency": "a file does not say its currency",
    "which_account": "a file does not say which account it is of",
    "difference": "money between printed balances that no row explains, or holdings that do not add up",
    "payer": "nobody knows what the money of this payer was for",
    "receipt": "a receipt of which nobody has said which account paid",
    "account": "an account of unknown kind",
    "holding": "a security without a price, which is in no total",
    "note": "a note or a receipt that is not counted until the user answers",
    "omitted": "a balance that a later statement leaves out",
    "filing": "a balance that was filed under a name by its figures, not confirmed",
    "same": "a payment that two files list with another day or amount",
}
_WAITS = {
    "covered": "the statement of the day has no line for it",
    "alike": "a line of the statement looks like it",
    "several": "it can be one of several lines",
    "elsewhere": "a line of another account looks like it",
    "account": "nobody has said which account paid",
    "continues": "its figures continue those of this account",
    "opens": "its figures open this account",
}


async def get_open_points(context: Context, limit: int = 50, offset: int = 0) -> str:
    """What is still open: files or rows of them that could not be read, then by the money, most first, money that no row explains,
    payers of whom no file says what the money was for and receipts of which nobody has said which account paid, then
    accounts of unknown kind and securities that have no price, which are in no total. `counted_under` of an item of
    payments says where the income statement counts them: the lines of `get_income_statement`, or neither.

    Args:
        limit: how many to list.
        offset: how many to skip.
    """
    user_id, names = context.deps
    points = await reporting.open_points(user_id)
    books = await reporting.load(user_id, date.max)
    on_lines = reporting.counted_lines(books, books.entries)
    booked_in = {of.row_id: of.transaction_id for of in await book.resolutions(user_id, limit=sys.maxsize, offset=0)}

    def where(point: book.Point) -> dict:
        """Of a point of payments: where they are counted."""
        of_these = {booked_in[of.row_id] for of in point.movements if of.row_id in booked_in}
        of_these |= {point.transaction_id} - {None}
        if not (point.movements or of_these):
            return {}
        return {"counted_under": _counted([line for key in of_these for line in on_lines.get(key, [])], names)}

    return _json(
        {
            "open_points": len(points),
            "of_each_kind": Counter(_POINTS[of.kind] for of in points),
            "items": [
                {
                    "kind": _POINTS[of.kind],
                    "name": context.deps.names.account(_clean(of.name)),
                    "money": None if of.money_in is None else ("in" if of.money_in else "out"),
                    "amount": _rounded(of.amount, of.currency),
                    "currency": of.currency,
                    "handle_on": f'the page "{names.page("todo")}"',
                    "payments": len(of.movements),
                    "reason": _WAITS.get(of.reason, of.reason),
                    "balance_of_day": of.day,
                    "no_file_from": of.gap_from,
                    "no_file_to": of.gap_to,
                }
                | where(of)
                for of in _page(points, limit, offset)
            ],
        }
    )


async def _typed_entries(user_id: UUID) -> list[ledger.Entry]:
    """The entries of the books that the user typed. A voided one is not among them."""
    return await ledger.entries(user_id, limit=sys.maxsize, offset=0, typed=True)


def _is_opening(entry: ledger.Entry, accounts: dict[UUID, ledger.Account]) -> bool:
    return any(accounts[line.account_id].nature is ledger.Nature.OPENING for line in entry.lines)


def _is_what_for(account: ledger.Account) -> bool:
    """Whether what is on the account is income or spending, as the income statement counts it. Any other account is
    one that money is kept in or owed on: an investment and a loan too."""
    return account.type in (ledger.AccountType.INCOME, ledger.AccountType.EXPENSE)


# What a row of a file calls the money that goes to such an account, or comes from it.
_PLACED = {
    ledger.Nature.INVESTMENT: book.Category.INVESTMENT_TRADE,
    ledger.Nature.FUND: book.Category.INVESTMENT_TRADE,
    ledger.Nature.LOAN: book.Category.LOAN_PRINCIPAL,
    ledger.Nature.MORTGAGE: book.Category.LOAN_PRINCIPAL,
}


async def _typed_movements(user_id: UUID) -> list[dict]:
    """What the user typed, as movements: a line for each income and spending of an entry, and, where money moved
    between own accounts, a line for what each of those gave or got. An investment bought or a loan repaid is one line,
    as the row of the account that paid reads: money out, as what it was. An opening balance moves nothing."""
    accounts = {account.id: account for account in await ledger.accounts(user_id)}
    entries = [of for of in await _typed_entries(user_id) if not _is_opening(of, accounts)]
    stands = await book.rows_of_transactions(user_id, [of.id for of in entries])
    texts = {row.id: row.text for row in await extraction.rows(user_id, limit=None, offset=0)}
    found = []
    for number, entry in enumerate(entries, start=1):
        lines = [(line, accounts[line.account_id]) for line in entry.lines]
        what_for = [(line, account) for line, account in lines if _is_what_for(account)]
        own = [(line, account) for line, account in lines if not _is_what_for(account)]
        placed = [(line, account) for line, account in own if account.nature in _PLACED]
        kept = [each for each in own if each not in placed]
        paid = bool(placed and kept)  # money left an account for an investment or a loan, or came to it from one
        # One own account gave and another got, also where the entry says what a part of it was for: a fee.
        moved = {line.direction for line, _ in (kept if paid else own)} == set(ledger.Direction)
        if paid:
            listed = placed + (kept if moved else [])
        else:
            listed = own if moved or not what_for else []
        for line, account in what_for + listed:
            is_own = not _is_what_for(account)
            # A line of an account that got or gave the money, and not of what the money was for.
            holds = is_own and not (paid and account.nature in _PLACED)
            to_it = line.direction is ledger.Direction.DEBIT
            found.append(
                {
                    "date": entry.day,
                    # Money that goes to what it was for is out; money that comes to an own account is in.
                    "direction": "out" if to_it != holds else "in",
                    "amount": line.amount,
                    "currency": line.currency,
                    "text": entry.memo,
                    "payer": entry.memo,
                    "category": line.category or account.category or _PLACED.get(account.nature),
                    "account": account.name,
                    "through": [account.name] if holds else [of.name for _, of in (kept if is_own else own)],
                    "between_own_accounts": is_own,
                    "typed_by_the_user": True,
                    "typed_entry": number,  # an entry of several movements has one
                    "transaction_id": str(entry.id),
                    "rows_it_stands_for": sorted({texts[row_id] for row_id in stands.get(entry.id, [])}),
                }
            )
    return found


async def _added_by_the_reports(user_id: UUID, books: reporting.Books) -> list[dict]:
    """The income and spending that the reports count and that no row and no typed entry says: what a sale gained or
    lost against the cost of what was sold, and the tax that was withheld from a dividend. Both come from what the user
    typed of the trade or the dividend. Each is on the side where the income statement counts it: a loss is less
    income, so it is money "in" below zero and no spending."""
    _, entries = await ledger.journal(user_id, until=date.max)
    booked = {(entry.id, line) for entry in entries for line in entry.lines}
    return [
        {
            "date": entry.day,
            "direction": "in" if books.accounts[line.account_id].type is ledger.AccountType.INCOME else "out",
            # What takes away from its side is below zero there.
            "amount": line.amount
            if (line.direction is ledger.Direction.CREDIT)
            == (books.accounts[line.account_id].type is ledger.AccountType.INCOME)
            else -line.amount,
            "currency": line.currency,
            "text": entry.memo,
            "payer": entry.memo,
            "category": line.category,
            "account": books.accounts[line.account_id].name,
            "through": [],
            "between_own_accounts": False,
            "worked_out_by_the_app": True,
            "counted": reporting.counted_lines(books, [replace(entry, lines=(line,))]).get(entry.id, []),
        }
        for entry in books.entries
        for line in entry.lines
        if _is_what_for(books.accounts[line.account_id]) and (entry.id, line) not in booked
    ]


async def _movements(user_id: UUID) -> list[dict]:
    """Each movement of money of the books once, however many files list it, with its payer and category. A row that
    a typed entry stands for is not listed beside that entry."""
    names = {of.id: of.name for of in await extraction.list_files(user_id, limit=sys.maxsize, offset=0)}
    accounts = {of.id: of for of in await ledger.accounts(user_id)}
    entries = await ledger.entries(user_id, limit=sys.maxsize, offset=0, typed=False)
    # The transactions that the books count as income or spending.
    counted = {of.id for of in entries if any(_is_what_for(accounts[line.account_id]) for line in of.lines)}
    resolved = await book.resolutions(user_id, limit=sys.maxsize, offset=0)
    event_of = {of.row_id: of.event_id for of in resolved}
    booked_in = {of.row_id: of.transaction_id for of in resolved}
    listed_in: defaultdict[UUID, set[str]] = defaultdict(set)  # the own accounts whose files list each event
    for of in resolved:
        listed_in[of.event_id].add(accounts[of.account_id].name)
    books = await reporting.load(user_id, date.max)
    on_lines = reporting.counted_lines(books, books.entries)
    booked = await _typed_movements(user_id) + [
        {
            "date": of.day,
            "direction": "in" if point.money_in else "out",
            "amount": of.amount,
            "currency": point.currency,
            "text": of.text,
            "payer": point.name,
            "category": point.category,
            "account_named_by_the_user": point.account,
            "through": sorted(listed_in[event_of[of.row_id]]),
            # An exchange between own accounts has its difference on an account of spending or income.
            "between_own_accounts": point.transfer or booked_in[of.row_id] not in counted,
            "file": names.get(of.file_id),
            "transaction_id": str(booked_in[of.row_id]),
            "row_id": str(of.row_id),
        }
        for point in await book.payer_list(user_id)
        for of in point.movements
    ]
    for of in booked:
        of["counted"] = on_lines.get(UUID(of["transaction_id"]), [])
    return booked + await _added_by_the_reports(user_id, books)


# The fields of a movement that hold text of a file or of the user.
_TEXTS = ("text", "payer", "account", "account_named_by_the_user", "file")
_LISTS = ("through", "rows_it_stands_for")


def _named(movement: dict, names: Names) -> list[str]:
    """What a search by words looks into: an account also by what the pages call it."""
    found = [movement.get(field) for field in _TEXTS if field != "file"]
    found += [value for field in _LISTS for value in movement.get(field, [])]
    return [each for value in found if value for each in (value, names.account(value))]


def _shown(movement: dict, names: Names, base: str, where: Callable[[Iterable[UUID]], str | None]) -> dict:
    cleaned = {field: _clean(movement[field]) for field in _TEXTS if field in movement}
    cleaned |= {field: [_clean(value) for value in movement[field]] for field in _LISTS if field in movement}
    for field in ("account", "account_named_by_the_user"):
        if field in cleaned:
            cleaned[field] = names.account(cleaned[field])
    if "through" in cleaned:
        cleaned["through"] = [names.account(of) for of in cleaned["through"]]
    shown = movement | cleaned | {"category": names.category(movement["category"])}
    shown["counted_under"] = _counted(shown.pop("counted"), names, movement["date"])
    shown["amount"] = _rounded(shown["amount"], movement["currency"])
    shown["in_base_currency"] = _rounded(shown["in_base_currency"], base)
    shown["handle_on"] = where([UUID(movement["transaction_id"])] if "transaction_id" in movement else []) or _NOTHING
    return shown


def _narrowed(
    movements: list[dict],
    names: Names,
    text: str | None,
    direction: str | None,
    start_date: date | None,
    end_date: date | None,
) -> list[dict]:
    wanted = (text or "").casefold()
    return [
        of
        for of in movements
        if wanted in " \n".join(_named(of, names)).casefold()
        and direction in (None, of["direction"])
        and (start_date is None or of["date"] >= start_date)
        and (end_date is None or of["date"] <= end_date)
    ]


async def _valued_movements(user_id: UUID) -> tuple[str, list[dict]]:
    """The base currency, and the movements, each with what it is worth in it: at the rate that its transaction is booked
    with, else at the rate of the books for its day. `None` where the books have neither."""
    books = await reporting.books_for(user_id, date.today())  # first: rates that it fetches book the movements anew
    booked = {(str(entry.id), line.currency): line.rate for entry in books.entries for line in entry.lines}
    return books.base, [
        of
        | {
            "in_base_currency": reporting.in_base(
                books, of["amount"], of["currency"], of["date"], booked.get((of.get("transaction_id"), of["currency"]))
            )
        }
        for of in await _movements(user_id)
    ]


def _worth(movements: list[dict]) -> Decimal | None:
    """What the movements add up to in the base currency. `None` where one of them has no rate: a part is no total."""
    values = [of["in_base_currency"] for of in movements]
    return None if None in values else sum(values, Decimal(0))


def _no_rate(movements: list[dict]) -> list[str]:
    return sorted({of["currency"] for of in movements if of["in_base_currency"] is None})


async def search_transactions(
    context: Context,
    text: str | None = None,
    direction: Literal["in", "out"] | None = None,
    category: book.Category | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    min_amount: Decimal | None = None,
    max_amount: Decimal | None = None,
    typed_only: bool = False,
    order: Literal["newest", "largest"] = "newest",
    limit: int = 50,
    offset: int = 0,
) -> str:
    """Search the movements of money: the rows of the statements, and what the user typed by hand. Each is found once,
    also when two files list it or a typed entry stands for a row. The answer counts and adds up everything that
    matches, and lists a part of it. `through` names the own accounts that the money went through. `matches` counts
    movements, and `typed_entries` what the user typed: one entry, like a transfer, can be several movements with the
    same `typed_entry`. `between_own_accounts` is money that only moved between what the user owns or owes, like a
    transfer, a loan repaid or an investment bought: it is neither income nor spending, and its totals are apart. Leave
    out what does not narrow the search. A row `worked_out_by_the_app` is what a sale gained or lost, or the tax
    withheld from a dividend: income or spending that the reports count, of which no money moved on its own. A sale
    that lost is income below zero, not spending. `amount` and `total` are in the currency of the movement,
    `in_base_currency` and `total_in_base_currency` the same in `base_currency` at the rates of the books: compare
    amounts of several currencies by these. A currency in `no_rate_for` has no rate: its value is null, its movements
    are listed after the others and are not ranked, and you say so. `category` is what the money was; whether and where
    the income statement counts it is what `counted_under` says, and nothing else: its lines are those of
    `get_income_statement`. It is of the whole transaction: movements of one `transaction_id` say the same, which counts
    once.

    Args:
        text: words of the row, the payer, the memo or an account, in any case.
        direction: money "in" or "out".
        category: what the money was.
        start_date: the first day.
        end_date: the last day.
        min_amount: the smallest amount, in the currency of the row.
        max_amount: the largest amount, in the currency of the row.
        typed_only: only what the user typed by hand. A typed opening balance moves no money and is not here:
            get_accounts has it.
        order: the newest first, or the largest by value in the base currency first.
        limit: how many rows to list.
        offset: how many rows to skip.
    """
    base, movements = await _valued_movements(context.deps.user_id)
    found = [
        of
        for of in _narrowed(movements, context.deps.names, text, direction, start_date, end_date)
        if category in (None, of["category"])
        and (not typed_only or "typed_by_the_user" in of)
        and (min_amount is None or of["amount"] >= min_amount)
        and (max_amount is None or of["amount"] <= max_amount)
    ]
    found.sort(key=lambda of: of["text"])
    if order == "largest":
        found.sort(
            key=lambda of: (of["in_base_currency"] is not None, of["in_base_currency"] or of["amount"]), reverse=True
        )
    else:
        found.sort(key=lambda of: of["date"], reverse=True)
    totals: defaultdict[tuple, list] = defaultdict(list)
    for of in found:
        totals[of["direction"], of["currency"], of["between_own_accounts"]].append(of)
    sides: defaultdict[tuple, list] = defaultdict(list)
    for of in found:
        sides[of["direction"], of["between_own_accounts"]].append(of)
    where = await _places(context.deps.user_id, context.deps.names)
    return _json(
        {
            "matches": len(found),
            "typed_entries": len({of["typed_entry"] for of in found if "typed_entry" in of}),
            "totals": [
                {
                    "direction": way,
                    "currency": currency,
                    "between_own_accounts": own,
                    "movements": len(of),
                    "total": _rounded(sum((each["amount"] for each in of), Decimal(0)), currency),
                    "total_in_base_currency": _rounded(_worth(of), base),
                }
                for (way, currency, own), of in sorted(totals.items())
            ],
            "totals_of_all_currencies": [
                {"direction": way, "between_own_accounts": own, "total_in_base_currency": _rounded(_worth(of), base)}
                for (way, own), of in sorted(sides.items())
            ],
            "base_currency": base,
            "no_rate_for": _no_rate(found),
            "rows": [_shown(of, context.deps.names, base, where) for of in _page(found, limit, offset)],
        }
    )


async def get_payer_history(
    context: Context,
    direction: Literal["in", "out"] | None = None,
    text: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    limit: int = 50,
    offset: int = 0,
) -> str:
    """Each payer with every one of its payments by day, the payer with the most money first, by value in
    `base_currency` at the rates of the books: for what shows only over time. `total` is in the currency of the
    payments, `total_in_base_currency` the same in `base_currency`. A currency in `no_rate_for` has no rate: its payers
    have no such value, are listed after the others and are not ranked, and you say so. `by_day` has for each payment
    its day, its amount and where the income statement counts it: the line, or that it is in neither spending nor
    income. Take that from there, not from `categories`. Where something waits on a payment, a fourth entry says where
    the user can handle it. `first_day` and `last_day` say how far the books reach. Leave out what does not narrow. An item
    `worked_out_by_the_app` is no payment and no bill: it is what a sale gained or lost, or the tax withheld from a
    dividend before it arrived.

    Args:
        direction: money "in" or "out".
        text: words of the payer, in any case.
        start_date: the first day.
        end_date: the last day.
        limit: how many payers to list.
        offset: how many payers to skip.
    """
    base, movements = await _valued_movements(context.deps.user_id)
    by_payer: defaultdict[tuple, list[dict]] = defaultdict(list)
    narrowed = _narrowed(movements, context.deps.names, text, direction, start_date, end_date)
    for of in sorted(narrowed, key=lambda of: of["date"]):
        # What only moved between own accounts is never added to what was paid or got.
        key = (book.payer(of["payer"]), of["direction"], of["currency"], of["between_own_accounts"])
        by_payer[*key, "worked_out_by_the_app" in of].append(of)

    def largest_first(item: tuple) -> tuple:
        key, of = item
        worth = _worth(of)
        return worth is None, -(sum(each["amount"] for each in of) if worth is None else worth), key

    payers = sorted(by_payer.items(), key=largest_first)
    where = await _places(context.deps.user_id, context.deps.names)

    def paid(of: dict, currency: str) -> list:
        counted = _counted(of["counted"], context.deps.names, of["date"])
        waits = where([UUID(of["transaction_id"])]) if "transaction_id" in of else None
        return [of["date"], _rounded(of["amount"], currency), counted, *([waits] if waits else [])]

    return _json(
        {
            "first_day": min((of["date"] for of in movements), default=None),
            "last_day": max((of["date"] for of in movements), default=None),
            "payers": len(payers),
            "base_currency": base,
            "no_rate_for": _no_rate(narrowed),
            "items": [
                {
                    "payer": _clean(of[-1]["payer"]),
                    "direction": way,
                    "currency": currency,
                    "categories": sorted(
                        {context.deps.names.category(each["category"]) for each in of if each["category"]}
                    ),
                    "between_own_accounts": own,
                    "worked_out_by_the_app": worked_out,
                    "payments": len(of),
                    "typed_by_the_user": sum("typed_by_the_user" in each for each in of),
                    "total": _rounded(sum((each["amount"] for each in of), Decimal(0)), currency),
                    "total_in_base_currency": _rounded(_worth(of), base),
                    "by_day": [paid(each, currency) for each in of],
                }
                for (_, way, currency, own, worked_out), of in _page(payers, limit, offset)
            ],
        }
    )


async def _opening_balances(user_id: UUID, accounts: dict[UUID, ledger.Account]) -> dict[UUID, dict]:
    """What the user typed that an account held, or owed, at the start of a day."""
    found = {}
    for entry in await _typed_entries(user_id):
        if _is_opening(entry, accounts):
            for line in entry.lines:
                account = accounts[line.account_id]
                if account.nature is not ledger.Nature.OPENING:
                    amount = ledger.sign(line, account.type) * line.amount
                    found[account.id] = {"day": entry.day, "amount": amount, "currency": line.currency}
    return found


async def get_accounts(context: Context, as_of_date: date | None = None, limit: int = 100, offset: int = 0) -> str:
    """Every account of the books, also one that the user made and nothing is on: the name that it has for the user,
    its type and kind, what it is part of, its balances at the end of a day, and the opening balance that the user
    typed for it.

    Args:
        as_of_date: the day of the balances; left out, today.
        limit: how many accounts to list.
        offset: how many to skip.
    """
    user_id = context.deps.user_id
    day = as_of_date or date.today()
    books = await reporting.load(user_id, day)  # as the reports: a sale takes its cost out, not what it brought
    accounts = books.accounts
    made = await book.made_accounts(user_id)
    openings = await _opening_balances(user_id, accounts)
    balances: defaultdict[UUID, list] = defaultdict(list)
    for (account_id, currency), of in sorted(reporting.sums(books, books.entries).items(), key=lambda item: item[0]):
        balances[account_id].append({"amount": _rounded(of.native, currency), "currency": currency})
    listed = sorted(accounts.values(), key=lambda of: (of.type, of.name, of.currency))
    return _json(
        {
            "as_of_date": day,
            "accounts": len(accounts),
            "items": [
                {
                    "name": context.deps.names.account(_clean(of.name)),
                    "type": context.deps.names.account_type(of.type),
                    "kind": context.deps.names.account_kind(of.nature),
                    "currency": of.currency,
                    "made_by_the_user": of.id in made,
                    "part_of": context.deps.names.account(_clean(accounts[of.parent_id].name))
                    if of.parent_id in accounts
                    else None,
                    "code": _clean(of.code),
                    "description": _clean(of.description),
                    "deactivated": not of.active,
                    "balances": balances[of.id],
                    "balance_unknown": _UNKNOWN if reporting.is_unknown(books, of.id, day) else None,
                    "opening_balance_typed": (typed := openings.get(of.id))
                    and typed | {"amount": _rounded(typed["amount"], typed["currency"])},
                    "to_confirm": not of.confirmed,
                }
                for of in _page(listed, limit, offset)
            ],
        }
    )


class ProposedShare(TypedDict):
    category: book.Category
    amount: str  # a decimal, as "12.50"


async def propose_change(
    context: Context,
    transaction_id: UUID,
    row_id: UUID | None = None,
    category: book.Category | None = None,
    remark: str | None = None,
    shares: list[ProposedShare] | None = None,
    other_id: UUID | None = None,
    void: bool = False,
    undo: bool = False,
) -> str | llm.ToolReturn:
    """Propose a change of one transaction. Nothing is changed: a card under your answer shows the change, and the user
    confirms it there or leaves it. Call it once for each change that the user asks for, after `search_transactions`
    has given the ids. Give one of `category`, `remark`, `shares`, `other_id`, `void` and `undo`.

    Args:
        transaction_id: of the movement, as `search_transactions` gives it.
        row_id: of the movement, as `search_transactions` gives it, where it gives one.
        category: what the money was in truth.
        remark: a few words to keep with the movement, as what a receipt said.
        shares: to split the money over several categories. What they leave of it stays to confirm.
        other_id: the transaction_id of another movement, to put it into this one: one transaction then.
        void: true to strike the movement out, as one that did not happen.
        undo: true to take back the latest change that the user made on the transaction.
    """
    asked = {"category": category, "remark": remark, "split": shares, "merge": other_id, "void": void, "undo": undo}
    given = [aspect for aspect, value in asked.items() if value]
    if len(given) != 1:
        return _refused("Give one of category, remark, shares, other_id, void and undo")
    (aspect,) = given
    movements = await _movements(context.deps.user_id)

    def of_transaction(key: UUID) -> dict | None:
        of_it = (of for of in movements if of.get("transaction_id") == str(key))
        return next(
            (of for of in of_it if row_id is None or key != transaction_id or of.get("row_id") == str(row_id)), None
        )

    def about(of: dict) -> str:
        return f"{of['date'].isoformat()} {_rounded(of['amount'], of['currency'])} {of['currency']} {of['text']}"

    if (found := of_transaction(transaction_id)) is None:
        return _refused("No movement has these ids: take them from search_transactions")
    change: dict = {"aspect": aspect}
    said, others = about(found), {}
    match aspect:
        case "category":
            change["category"] = category.value
        case "remark":
            change["text"] = remark
        case "split":
            change["shares"] = [{"category": of["category"].value, "amount": of["amount"]} for of in shares]
        case "merge":
            if other_id == transaction_id or (other := of_transaction(other_id)) is None:
                return _refused("No other movement has this other_id: take it from search_transactions")
            change["other_id"] = str(other_id)
            said = f"{said} + {about(other)}"
            others = {"other_counted_under": _counted(other["counted"], context.deps.names, other["date"])}
        case "undo":
            standing = [of for of in await book.acts(context.deps.user_id, transaction_id) if not of.undone]
            if not standing:
                return _refused("The user changed nothing on this transaction that could be taken back")
            change["act"], said = str(standing[-1].id), f"{said} ({standing[-1].aspect.value})"
    of_row = found.get("row_id") if aspect in ("category", "remark", "split", "void") else None
    proposed = {
        "transaction_id": str(transaction_id),
        **({"row_id": of_row} if of_row else {}),
        "about": said,
        **change,
    }
    told, named = dict(proposed), context.deps.names.category
    where = await _places(context.deps.user_id, context.deps.names)
    told |= {"counted_under_now": _counted(found["counted"], context.deps.names, found["date"])} | others
    told["handle_on"] = where([transaction_id]) or _NOTHING
    if aspect == "category":
        told["category"] = named(proposed["category"])
    if aspect == "split":
        told["shares"] = [of | {"category": named(of["category"])} for of in proposed["shares"]]
    rest = {"done": False, "next": "Tell the user that it is changed only when they confirm it on the card."}
    # The card takes the change in the codes of the books; the model reads it in the names.
    return llm.ToolReturn(_json({"proposed": told} | rest), metadata=_json({"proposed": proposed} | rest))


def _refused(why: str) -> str:
    return _json({"proposed": None, "error": why})


async def read_skill(name: Skill) -> str:
    """How to look at the books for one kind of question. Read it before you answer such a question.

    Args:
        name: the skill.
    """
    return SKILLS[name]


# `max_retries`: an argument that does not fit, as a day that does not exist, is told back to the model once.
# `sequential`: a proposal runs alone, so the cards are in the order of the calls, not of which finished first.
TOOLS = tuple(
    llm.Tool(tool, max_retries=1, sequential=tool is propose_change)
    for tool in (
        get_balance_sheet,
        get_income_statement,
        get_cash_flow,
        get_holdings,
        get_statements_overview,
        get_open_points,
        get_accounts,
        search_transactions,
        get_payer_history,
        propose_change,
        read_skill,
    )
)
