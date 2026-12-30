"""What the books say of each row of one file: what it was, the other side of a transfer, and whether a person said it.
All of it is read from the records of the books and the words that they were worked out from."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from uuid import UUID

from sqlalchemy import select

from wealth_book import ledger
from wealth_book.book.books import ResolutionRow, _judgements, _payer_words, _read, _row_words
from wealth_book.book.categories import Category
from wealth_book.book.resolution import Event, judge, speaks
from wealth_book.platform import users
from wealth_book.platform.database import session


@dataclass(frozen=True)
class OtherSide:
    """The other side of a transfer: where the same money is on another own account."""

    file_id: UUID
    account: str
    day: date


@dataclass(frozen=True)
class RowSaid:
    row_id: UUID
    category: Category
    account: str | None  # the account of the category that a person named
    by_person: bool  # a person said what it is, of this movement or of its payer
    single: bool  # what a person said, they said of this movement alone
    transfer: OtherSide | None
    typed: bool  # an entry that a person typed stands for it


async def file_rows(user_id: UUID, file_id: UUID) -> list[RowSaid]:
    """The rows of the file that the books have taken in, in the order of the file."""
    async with session() as db:
        base = (await users.settings_of(db, user_id)).base_currency
        found = {
            of.row_id: (of.event_id, of.other_event_id, of.account_id, of.typed_id)
            for of in await db.scalars(select(ResolutionRow).where(ResolutionRow.user_id == user_id))
        }
    read = await _read(user_id, base)
    judged = await _judgements(user_id)
    words, said = _payer_words(judged), _row_words(judged, read.rows)
    of_event = defaultdict(list)
    for row in read.rows:
        if row.id in found:
            of_event[found[row.id][0]].append(row)
    accounts = {of.id: of.name for of in await ledger.accounts(user_id)}

    items = []
    for row in sorted((row for row in read.rows if row.file_id == file_id), key=lambda row: row.position):
        if row.id not in found:  # the books have not taken it in yet
            continue
        event_id, other_id, _, typed_id = found[row.id]
        event = Event(event_id, sorted(of_event[event_id], key=lambda of: (of.text, str(of.file_id))))
        judge([event], words, said)
        word = None if event.stated else speaks(event.rows, words)
        transfer = None
        if other := next(iter(sorted(of_event.get(other_id, []), key=lambda of: str(of.file_id))), None):
            transfer = OtherSide(other.file_id, accounts.get(found[other.id][2], ""), other.on)
        items.append(
            RowSaid(
                row.id,
                event.category,
                event.account,
                by_person=event.stated or bool(word and word.by_person),
                single=event.stated,
                transfer=transfer,
                typed=typed_id is not None,
            )
        )
    return items
