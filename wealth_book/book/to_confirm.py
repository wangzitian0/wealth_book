"""What a person looks at, most money first: the payers with what each one is, and the one list of what is open.

That list holds the files that could not be read and those with rows that could not be, what a file does not say of its
currency or its account, the money between printed balances that no row explains, the lists of holdings that do not add
up, the payers that nobody knows, the receipts of which nobody has said which account paid, and the accounts of which
nobody knows what kind they are. All of it is read from the records of the books: nothing is worked out here.
"""

import sys
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal
from typing import Literal
from uuid import UUID

from sqlalchemy import select

from wealth_book import extraction, ledger, pricing
from wealth_book.book import resolution, twins
from wealth_book.book.balances import ASKED, balances
from wealth_book.book.books import (
    ResolutionRow,
    _ledger_id,
    _payer_words,
    _read,
    _read_as_said,
    _row_words,
    booked_files,
    holders,
    unbooked,
    waiting,
)
from wealth_book.book.categories import Category
from wealth_book.book.postings import Side
from wealth_book.book.questions import Question, questions
from wealth_book.book.resolution import Event, Row, judge, payer_of, speaker, word_on
from wealth_book.money import to_money
from wealth_book.platform import users
from wealth_book.platform.database import session

_NOT_EXPLAINED = (Side.UNEXPLAINED, Side.ON_STATEMENT)


@dataclass(frozen=True)
class Movement:
    """One movement of money of a payer."""

    row_id: UUID  # the row that holds the word of a person on this movement, else one of its payer
    file_id: UUID
    day: date
    text: str
    amount: Decimal
    by_person: bool  # a person said what this movement is, apart from its payer
    picture: str  # what a picture in a file says of it, in words; empty without one
    file_ids: tuple[UUID, ...]  # of the files that list it


@dataclass(frozen=True)
class Point:
    """One thing to look at: the movements of one payer, or something else that is open."""

    # "holding": a security without a value, which `reporting.open_points` adds.
    # "currency" and "which_account": what a file does not say, a `Question`.
    # "note": a note or a receipt that no line stands for, on days whose money the statements already say.
    # "omitted": a balance that a later statement of its number leaves out. "filing": a balance that a statement calls
    # something new and that was filed by its figures.
    kind: Literal[
        "file",
        "currency",
        "which_account",
        "difference",
        "payer",
        "receipt",
        "account",
        "holding",
        "note",
        "omitted",
        "filing",
        # "same": a payment that another file of its account lists with another day or amount. Both count.
        "same",
    ]
    name: str  # of the file, of the account, of the security, or as the latest row of the payer or a receipt prints it
    file_id: UUID | None = None  # that could not be read, prints the balance or lists the security; the receipt
    account_id: UUID | None = None  # the account of which nobody knows what kind it is
    reason: str | None = None  # why a file or rows of it could not be read, or what of its holdings does not add up
    money_in: bool | None = None
    currency: str | None = None
    amount: Decimal | None = None
    base_amount: Decimal | None = None  # None where a rate is lacking
    day: date | None = None  # of the balance that the rows do not reach, or of the receipt
    gap_from: date | None = None  # the days that no file covers
    gap_to: date | None = None
    row_id: UUID | None = None  # a word on the payer of this row holds for the payer
    category: Category | None = None
    account: str | None = None  # the account that a person named for these movements
    by_person: bool = False  # a person said what the payer is
    transfer: bool = False  # the movements are sides of transfers between own accounts
    judged: bool = True  # False: nobody has said yet what the payer is, neither a person nor the model
    movements: tuple[Movement, ...] = ()  # of a payer, in the order of their days
    unread: int = 0  # the rows of a file that was read and that are in no report
    transaction_id: UUID | None = None  # that waits: of a note, or of a receipt
    receipt: bool = False  # what waits is a receipt, not something that a person typed
    balance_name: str | None = None  # of a "filing": the name that the statement writes
    # Of a payer: who it is, however its latest row prints it. `name` and `row_id` change with each newer row.
    payer: str | None = None


async def _payers(user_id: UUID, base: str, rates: dict) -> list[Point]:
    """One point for each payer, direction, currency and category of what is in the books."""
    read, holding = await _read_as_said(user_id)
    held = {of.transaction_id for of in await waiting(user_id)}
    async with session() as db:
        query = select(ResolutionRow.row_id, ResolutionRow.event_id, ResolutionRow.other_event_id)
        query = query.where(ResolutionRow.typed_id.is_(None))  # what a person typed is no question of its payer
        query = query.where(ResolutionRow.transaction_id.not_in(held))  # nor what waits to be counted
        found = {
            row_id: (event_id, other)
            for row_id, event_id, other in await db.execute(query.where(ResolutionRow.user_id == user_id))
        }
    words, said = _payer_words(holding), _row_words(holding, read)
    alike: defaultdict[tuple[UUID, bool], list] = defaultdict(list)
    for row in read.rows:
        if row.id in found:  # else its file is not in the books yet
            event_id, other = found[row.id]
            alike[(event_id, other is not None)].append(row)

    groups: defaultdict[tuple, list[tuple[Movement, Row]]] = defaultdict(list)
    for (event_id, transfer), rows in alike.items():
        event = Event(event_id, sorted(rows, key=lambda row: (row.text, str(row.file_id))))
        if event.void:  # struck out: it asks nothing of anyone
            continue
        judge([event], words, said)
        row = speaker(event.rows, words)
        own = next((of for of in event.rows if of.id in said), row)
        movement = Movement(
            own.id,
            own.file_id,
            row.on,
            own.text,
            row.amount,
            event.stated,
            row.picture,
            tuple(dict.fromkeys(of.file_id for of in event.rows)),
        )
        shares = [(part.category, part.account, part.amount) for part in event.split]
        if not shares:
            shares = [(event.category, event.account, row.amount)]
        elif (left := row.amount - sum(amount for _, _, amount in shares)) > 0:
            shares.append((Category.TO_CONFIRM, None, left))  # what the shares leave is booked as to confirm
        for category, account, amount in shares:
            of = (payer_of(row), row.money_in, row.currency, category, account, transfer)
            groups[of].append((replace(movement, amount=amount), row))

    points = []
    for (name, money_in, currency, category, account, transfer), of_payer in groups.items():
        of_payer.sort(key=lambda each: (each[0].day, each[1].text, str(each[1].id)))
        movements = tuple(movement for movement, _ in of_payer)
        values = [_worth(of.amount, currency, of.day, base, rates) for of in movements]
        latest = of_payer[-1][1]
        word = word_on(latest, words)
        points.append(
            Point(
                "payer",
                latest.party or latest.memo or latest.text,
                money_in=money_in,
                currency=currency,
                amount=sum((of.amount for of in movements), Decimal(0)),
                base_amount=None if None in values else sum(values, Decimal(0)),
                row_id=latest.id,
                category=category,
                account=account,
                by_person=bool(word and word.by_person),
                transfer=transfer,
                judged=word is not None,
                movements=movements,
                payer=name,
            )
        )
    return points


def _worth(amount: Decimal, currency: str, on: date, base: str, rates: dict) -> Decimal | None:
    if currency == base:
        return amount
    rate = pricing.rate_of(rates.get(currency), on)
    return None if rate is None else to_money(amount * rate)


def _most_money_first(points: list[Point]) -> list[Point]:
    # Money without a rate counts as it stands: only the order depends on it.
    return sorted(
        points,
        key=lambda of: (
            -(of.amount if of.base_amount is None else of.base_amount),
            of.name,
            str(of.day),
            str(of.row_id),
        ),
    )


async def _differences(user_id: UUID, base: str, rates: dict) -> list[Point]:
    """What the books hold between printed balances that no row explains, and what a list of holdings of a file in the
    books does not add up to."""
    accounts, entries = await ledger.journal(user_id, until=date.max)
    headers = await extraction.headers(user_id)
    files = {header.account_id: header.file_id for header in headers}
    held_by = await holders(user_id)
    found = []
    for header in headers:
        if holder := held_by.get(header.account_id):
            day = (header.listed and header.listed.on) or header.uploaded_at.date()
            for check in header.holding_checks:
                currency, amount = check.currency or header.taken_currency, abs(check.difference)
                found.append(
                    Point(
                        "difference",
                        holder.name,
                        file_id=header.file_id,
                        reason=check.says,
                        currency=currency,
                        amount=amount,
                        base_amount=_worth(amount, currency, day, base, rates),
                        day=day,
                    )
                )
    return [*found, *unexplained(user_id, accounts, entries, files)]


def unexplained(
    user_id: UUID,
    accounts: Mapping[UUID, ledger.Account],
    entries: Iterable[ledger.Entry],
    files: Mapping[UUID, UUID],  # the file of each account of a reading
) -> list[Point]:
    """One point for each entry that makes up what no row explains between two printed balances."""
    found = []
    for entry in entries:
        own, other = entry.lines[0], entry.lines[-1]
        if entry.typed or other.account_id not in {
            _ledger_id(user_id, f"{side.value}:{other.currency}") for side in _NOT_EXPLAINED
        }:
            continue
        found.append(
            Point(
                "difference",
                accounts[own.account_id].name,
                file_id=files.get(entry.source_id),
                money_in=own.direction is ledger.Direction.DEBIT,
                currency=own.currency,
                amount=own.amount,
                base_amount=ledger.base_amount(own, entry.base_currency),
                day=entry.day,
                gap_from=entry.gap_from,
                gap_to=entry.gap_to,
            )
        )
    return found


def unread(rows: Sequence[extraction.RowState], files: Iterable[tuple[UUID, str]]) -> list[Point]:
    """One point for each of these files, by id and name, that has rows which are in no report (`unbooked`)."""
    found = Counter(row.file_id for row in unbooked(rows))
    points = []
    for file_id, name in files:
        if count := found[file_id]:
            reason = (
                f"Rows without a date, an amount or a direction that can be read: {count}. "
                "What they moved is in no report."
            )
            points.append(Point("file", name, file_id=file_id, reason=reason, unread=count))
    return points


async def _receipts(user_id: UUID, base: str, rates: dict) -> list[Point]:
    """One point for each payment that is in `Receipts`: no statement lists it, so it waits and is counted nowhere until
    a person says which account paid, or that it was cash."""
    read, _ = await _read_as_said(user_id)
    of_receipts = {_ledger_id(user_id, f"receipts:{row.currency}") for row in read.rows}
    query = select(ResolutionRow.row_id, ResolutionRow.event_id, ResolutionRow.transaction_id).where(
        ResolutionRow.user_id == user_id,
        ResolutionRow.account_id.in_(of_receipts),
        ResolutionRow.typed_id.is_(None),  # what a person typed is said already
    )
    async with session() as db:
        events = {row_id: (event_id, transaction_id) for row_id, event_id, transaction_id in await db.execute(query)}
    found = {events[row.id]: row for row in read.rows if row.id in events and not row.void}
    return [
        Point(
            "receipt",
            row.text,
            file_id=row.file_id,
            money_in=row.money_in,
            currency=row.currency,
            amount=row.amount,
            base_amount=_worth(row.amount, row.currency, row.on, base, rates),
            day=row.on,
            transaction_id=transaction_id,
        )
        for (_, transaction_id), row in found.items()
    ]


async def _notes(user_id: UUID, base: str, rates: dict) -> list[Point]:
    """One point for each note or receipt that is not counted until a person answers. A receipt that waits for its
    account is a point of its own (`_receipts`)."""
    read = await _read(user_id)
    rows = {row.id: row for row in read.rows}
    return [
        Point(
            "note",
            of.memo,
            account_id=of.account_id,
            file_id=rows[of.row_id].file_id if of.row_id in rows else None,
            reason=of.why,
            money_in=of.money_in,
            currency=of.currency,
            amount=of.amount,
            base_amount=_worth(of.amount, of.currency, of.day, base, rates),
            day=of.day,
            row_id=of.row_id,
            transaction_id=of.transaction_id,
            receipt=of.receipt,
            movements=tuple(  # the line that it is asked about, then the others that it may be
                Movement(row.id, row.file_id, row.on, row.text, row.amount, False, "", (row.file_id,))
                for row in (rows.get(row_id) for row_id in (of.row_id, *map(UUID, of.may_be)))
                if row
            ),
        )
        for of in await waiting(user_id)
        if of.why != "account"
    ]


async def _twins(user_id: UUID, base: str, rates: dict) -> list[Point]:
    """One point for each payment that another file of its account lists with another day or amount, where the model is
    not sure and no person has said. Both count until then."""
    read, holding = await _read_as_said(user_id)
    of_receipt, periods = twins.of_read(read)
    query = select(ResolutionRow.row_id, ResolutionRow.account_id, ResolutionRow.event_id, ResolutionRow.transaction_id)
    async with session() as db:
        found = {row: rest for row, *rest in await db.execute(query.where(ResolutionRow.user_id == user_id))}
    grouped: defaultdict[tuple[UUID, UUID], list[Row]] = defaultdict(list)
    for row in read.rows:
        if row.id in found:
            account_id, event_id, transaction_id = found[row.id]
            grouped[(event_id, transaction_id)].append(replace(row, account_id=account_id))
    events, transaction = [], {}
    for (event_id, transaction_id), rows in grouped.items():
        rows.sort(
            key=lambda row: (row.reading_account_id not in periods, row.on, row.amount, row.text, str(row.file_id))
        )
        events.append(Event(event_id, rows))
        transaction[event_id] = transaction_id
    points = []
    for record, lines in resolution.twins(events, read.subjects, of_receipt, periods, twins.said_same(holding)):
        if not (lines := [of for of in lines if transaction[of.id] != transaction[record.id]]):
            continue
        row = record.first
        points.append(
            Point(
                "same",
                row.text,
                file_id=row.file_id,
                money_in=row.money_in,
                currency=row.currency,
                amount=row.amount,
                base_amount=_worth(row.amount, row.currency, row.on, base, rates),
                day=row.on,
                transaction_id=transaction[record.id],
                movements=tuple(
                    Movement(of.id, of.file_id, of.on, of.text, of.amount, False, "", (of.file_id,))
                    for of in (line.first for line in lines)
                ),
            )
        )
    return points


async def _rates(user_id: UUID) -> tuple[str, dict]:
    async with session() as db:
        base = (await users.settings_of(db, user_id)).base_currency
        return base, await pricing.stored_rates(db, user_id, base)


async def differences(user_id: UUID) -> list[Point]:
    """The points of kind `difference` of `to_confirm`, without working out the rest of the list."""
    return await _differences(user_id, *await _rates(user_id))


async def _unsorted(user_id: UUID) -> list[Point]:
    """What money moved on and that nobody has said the kind of: what an account that a person made can be. Its type
    says enough of every other account."""
    accounts, entries = await ledger.journal(user_id, until=date.today())
    moved = {line.account_id for entry in entries for line in entry.lines}
    held = (ledger.AccountType.ASSET, ledger.AccountType.LIABILITY)
    found = sorted(
        (of for of in accounts.values() if of.type in held and of.nature is None and of.id in moved),
        key=lambda of: (of.name.lower(), of.currency, str(of.id)),
    )
    return [Point("account", of.name, account_id=of.id, currency=of.currency) for of in found]


async def files_to_look_at(user_id: UUID) -> list[UUID]:
    """The files with money in the books that nobody knows the purpose of, the largest movement first."""
    base, rates = await _rates(user_id)
    waiting = [
        (_worth(of.amount, point.currency, of.day, base, rates) or of.amount, of)
        for point in await _payers(user_id, base, rates)
        if point.category is Category.TO_CONFIRM and not point.transfer
        for of in point.movements
    ]
    waiting.sort(key=lambda each: (-each[0], str(each[1].row_id)))
    return list(dict.fromkeys(file_id for _, of in waiting for file_id in of.file_ids))


async def payer_list(user_id: UUID) -> list[Point]:
    """Every payer of what is in the books, with what it is, most money first."""
    base, rates = await _rates(user_id)
    return _most_money_first(await _payers(user_id, base, rates))


async def _balances(user_id: UUID) -> list[Point]:
    """What a person is asked about the balances of their account numbers, once each."""
    names = {of.id: of.name for of in await ledger.accounts(user_id)}
    of_accounts = {key: of for key, of in (await balances(user_id)).items() if key in names}
    found = []
    for account_id, of in sorted(of_accounts.items(), key=lambda of: (names[of[0]], str(of[0]))):
        name, gone = names[account_id], of.left_out
        if gone and gone.state == "ask":
            found.append(
                Point(
                    "omitted",
                    name,
                    file_id=gone.file_id,
                    account_id=account_id,
                    currency=of.currency,
                    amount=gone.balance,
                    day=gone.statement_end,
                )
            )
        first: dict[str, object] = {}  # by name: the earliest statement that was filed under it by its figures
        for on in reversed(of.statements):
            if on.how in ASKED:
                first.setdefault(on.name, on)
        found += [
            Point(
                "filing",
                name,
                file_id=on.file_id,
                account_id=account_id,
                reason=on.how,
                currency=of.currency,
                day=on.end,
                balance_name=written,
            )
            for written, on in first.items()
        ]
    return found


async def to_confirm(user_id: UUID) -> list[Point]:
    """What is open: the files that could not be read and those with rows that could not be, what the others do not say,
    then by the money, most first, then the accounts of unknown kind."""
    base, rates = await _rates(user_id)
    files = await extraction.list_files(user_id, limit=sys.maxsize, offset=0)
    # Until every file is in the books, a payer that nobody has judged is still being sorted, and a statement to come
    # may list the payment of a receipt: neither is a question yet.
    booked = await booked_files(user_id)
    sorting = any(of.id not in booked for of in files)
    unknown = [
        of
        for of in await _payers(user_id, base, rates)
        if of.category is Category.TO_CONFIRM and not of.transfer and (of.judged or not sorting)
    ]
    failed = [
        Point("file", of.name, file_id=of.id, reason=of.reason) for of in files if of.stage is extraction.Stage.FAILED
    ]
    asked = await questions(user_id)
    taken = {header.file_id: header.taken_currency for header in await extraction.headers(user_id)}
    unsaid = [  # it decides how the money is counted, so it comes before the money
        Point(question.value, of.name, file_id=of.id, currency=taken[of.id])
        for question in Question  # the currencies first
        for of in files
        if question in asked.get(of.id, [])
    ]
    receipts = [] if sorting else await _receipts(user_id, base, rates)
    notes = [] if sorting else await _notes(user_id, base, rates)
    pairs = [] if sorting else await _twins(user_id, base, rates)  # a file to come may be what decides
    money = _most_money_first([*await _differences(user_id, base, rates), *unknown, *receipts, *notes, *pairs])
    rows = await extraction.rows(user_id, limit=None, offset=0)
    partly = unread(rows, [(of.id, of.name) for of in files])
    of_balances = [] if sorting else await _balances(user_id)  # a statement to come may list what one leaves out
    return [*failed, *partly, *unsaid, *of_balances, *money, *await _unsorted(user_id)]
