"""The one list of what a person can still look at, most money first: the files that could not be read, the money
between printed balances that no row explains, and the payers that nobody knows.

It reads the records of the books and works nothing out.
"""

import sys
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Literal
from uuid import UUID

from sqlalchemy import select

from wealth_book import extraction, ledger, pricing
from wealth_book.book.books import (
    ResolutionRow,
    _judgements,
    _ledger_id,
    _payer_words,
    _read,
    _row_words,
    booked_files,
)
from wealth_book.book.categories import Category
from wealth_book.book.postings import Side
from wealth_book.book.resolution import Event, judge, payer, speaker
from wealth_book.money import to_money
from wealth_book.platform import users
from wealth_book.platform.database import session

_NOT_EXPLAINED = (Side.UNEXPLAINED, Side.ON_STATEMENT)


@dataclass(frozen=True)
class Movement:
    """One movement of money that a point is about: a row of it, and its amount."""

    row_id: UUID
    file_id: UUID
    day: date
    text: str
    amount: Decimal


@dataclass(frozen=True)
class Point:
    """One thing that is open."""

    kind: Literal["file", "difference", "payer"]
    name: str  # of the file, of the own account, or as the latest row of the payer prints it
    file_id: UUID | None = None  # the file that could not be read, or that prints the balance
    reason: str | None = None  # why a file could not be read
    money_in: bool | None = None
    currency: str | None = None
    amount: Decimal | None = None
    base_amount: Decimal | None = None  # None where a rate is lacking
    day: date | None = None  # of the balance that the rows do not reach
    gap_from: date | None = None  # the days that no file covers
    gap_to: date | None = None
    movements: tuple[Movement, ...] = ()  # of a payer, in the order of their days


async def _events(user_id: UUID, base: str) -> tuple[list[tuple[Event, bool]], dict]:
    """The events of the books with what each one is, whether it is a side of a transfer, and the words on payers."""
    read = await _read(user_id, base)
    async with session() as db:
        query = select(ResolutionRow.row_id, ResolutionRow.event_id, ResolutionRow.other_event_id)
        found = {
            row_id: (event_id, other)
            for row_id, event_id, other in await db.execute(query.where(ResolutionRow.user_id == user_id))
        }
    alike: defaultdict[tuple[UUID, bool], list] = defaultdict(list)
    for row in read.rows:
        if row.id in found:  # else its file is not in the books yet
            event_id, other = found[row.id]
            alike[(event_id, other is not None)].append(row)
    events = [
        (Event(event_id, sorted(rows, key=lambda row: (row.text, str(row.file_id)))), paired)
        for (event_id, paired), rows in alike.items()
    ]
    judged = await _judgements(user_id)
    words = _payer_words(judged)
    judge((event for event, _ in events), words, _row_words(judged, read.rows))
    return events, words


async def _payers(user_id: UUID, base: str, rates: dict) -> list[Point]:
    # Until every file is in the books, a payer that nobody has judged is still being sorted: it is no question yet.
    booked = await booked_files(user_id)
    sorting = any(of.id not in booked for of in await extraction.list_files(user_id, limit=sys.maxsize, offset=0))
    events, words = await _events(user_id, base)
    groups: defaultdict[tuple[str, bool, str], list[Movement]] = defaultdict(list)
    for event, paired in events:
        if paired or event.category is not Category.TO_CONFIRM:
            continue
        row = speaker(event.rows, words)
        of = (payer(row.text), row.money_in)
        if sorting and not event.stated and of not in words:
            continue
        groups[(*of, row.currency)].append(Movement(row.id, row.file_id, row.on, row.text, row.amount))
    points = []
    for (_, money_in, currency), movements in groups.items():
        movements.sort(key=lambda of: (of.day, of.text, str(of.row_id)))
        values = [_worth(of.amount, currency, of.day, base, rates) for of in movements]
        points.append(
            Point(
                "payer",
                movements[-1].text,
                money_in=money_in,
                currency=currency,
                amount=sum((of.amount for of in movements), Decimal(0)),
                base_amount=None if None in values else sum(values, Decimal(0)),
                movements=tuple(movements),
            )
        )
    return points


def _worth(amount: Decimal, currency: str, on: date, base: str, rates: dict) -> Decimal | None:
    if currency == base:
        return amount
    rate = pricing.rate_of(rates.get(currency), on)
    return None if rate is None else to_money(amount * rate)


async def _differences(user_id: UUID) -> list[Point]:
    """What the books hold between printed balances that no row explains."""
    accounts, entries = await ledger.journal(user_id, until=date.max)
    files = {header.account_id: header.file_id for header in await extraction.headers(user_id)}
    found = []
    for entry in entries:
        own, other = entry.lines[0], entry.lines[-1]
        if other.account_id not in {_ledger_id(user_id, f"{side.value}:{other.currency}") for side in _NOT_EXPLAINED}:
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


async def to_confirm(user_id: UUID) -> list[Point]:
    """What is open: the files that could not be read, then by the money, most first."""
    async with session() as db:
        base = (await users.settings_of(db, user_id)).base_currency
        rates = await pricing.stored_rates(db, user_id, base)
    failed = [
        Point("file", of.name, file_id=of.id, reason=of.reason)
        for of in await extraction.list_files(user_id, limit=sys.maxsize, offset=0)
        if of.stage is extraction.Stage.FAILED
    ]
    money = [*await _differences(user_id), *await _payers(user_id, base, rates)]
    # Money without a rate counts as it stands: only the order depends on it.
    money.sort(key=lambda of: (-(of.amount if of.base_amount is None else of.base_amount), of.name, str(of.day)))
    return [*failed, *money]
