"""What the books say of each row of the files: what it was and on which account, the other side of a transfer, whether
it counts and whether a person said what it is. All of it is read from the records of the books and the words that they
were worked out from."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select

from wealth_book import ledger
from wealth_book.book.books import READ_WRONG, OmittedRow, ResolutionRow, _payer_words, _read_as_said, _row_words
from wealth_book.book.categories import Category
from wealth_book.book.omitted import closed_id
from wealth_book.book.resolution import Event, Row, judge, payer_of, speaks
from wealth_book.book.to_confirm import _rates, _worth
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
    transaction_id: UUID  # the transaction that it is booked in, or struck out of
    file_id: UUID
    own_account: str  # the account of the person that the row is of
    counterparty: str  # who is on the other side, as far as the row or a picture of it says
    # "counted"; "duplicate": another file lists the same money, which counts once; "evidence": a receipt of a line of a
    # statement; "struck": a person struck it out; "read_wrong": the person typed what it moved in truth.
    state: str
    day: date
    money_in: bool
    amount: Decimal
    currency: str
    base_amount: Decimal | None  # at the rate of its day; None: no rate of it is stored
    text: str


def _state(row: Row, event: Event, receipts: set[UUID], wrong: bool) -> str:
    """Whether the row moves money in the books, and why not. `event.rows` is in the order of the uploads."""
    if row.void:
        return "struck"
    counted = [of for of in event.rows if not of.void]
    statements = [of for of in counted if of.reading_account_id not in receipts]
    if row.reading_account_id in receipts and statements:
        return "evidence"
    if row.id != (statements or counted)[0].id:
        return "duplicate"
    return "read_wrong" if wrong else "counted"


async def file_rows(user_id: UUID, file_id: UUID | None = None) -> list[RowSaid]:
    """The rows that the books have taken in, in the order of the uploads and of each file: those of one file, or of
    all of them."""
    async with session() as db:
        kept = list(await db.scalars(select(ResolutionRow).where(ResolutionRow.user_id == user_id)))
        found = {of.row_id: (of.event_id, of.other_event_id, of.account_id, of.typed_id, of.reason) for of in kept}
        booked_in = {of.row_id: of.transaction_id for of in kept}
        # A balance that was closed left by no row of a file: the other side is the balance itself.
        closed = {
            closed_id(of.account_id, of.listed_until): of
            for of in await db.scalars(select(OmittedRow).where(OmittedRow.user_id == user_id))
        }
    read, holding = await _read_as_said(user_id)
    base, rates = await _rates(user_id)
    words, said = _payer_words(holding), _row_words(holding, read)
    of_event = defaultdict(list)
    for row in read.rows:
        if row.id in found:
            of_event[found[row.id][0]].append(row)
    accounts = {of.id: of.name for of in await ledger.accounts(user_id)}
    receipts = {of.reading_account_id for of in read.listings if of.receipt}

    asked = [row for row in read.rows if file_id is None or row.file_id == file_id]
    if file_id is not None:
        asked.sort(key=lambda row: row.position)
    items = []
    for row in asked:
        if row.id not in found:  # the books have not taken it in yet
            continue
        event_id, other_id, account_id, typed_id, reason = found[row.id]
        state = _state(row, Event(event_id, of_event[event_id]), receipts, reason.startswith(READ_WRONG))
        event = Event(event_id, sorted(of_event[event_id], key=lambda of: (of.text, str(of.file_id))))
        judge([event], words, said)
        word = None if event.stated else speaks(event.rows, words)
        transfer = None
        if other := next(iter(sorted(of_event.get(other_id, []), key=lambda of: str(of.file_id))), None):
            transfer = OtherSide(other.file_id, accounts.get(found[other.id][2], ""), other.on)
        elif of := closed.get(other_id):
            transfer = OtherSide(of.file_id, accounts.get(of.account_id, ""), row.on)
        items.append(
            RowSaid(
                row.id,
                event.category,
                event.account,
                by_person=event.stated or bool(word and word.by_person),
                single=event.stated,
                transfer=transfer,
                typed=typed_id is not None,
                transaction_id=booked_in[row.id],
                file_id=row.file_id,
                own_account=accounts.get(account_id, ""),
                counterparty=payer_of(row),
                state=state,
                day=row.on,
                money_in=row.money_in,
                amount=row.amount,
                currency=row.currency,
                base_amount=_worth(row.amount, row.currency, row.on, base, rates),
                text=row.text,
            )
        )
    return items
