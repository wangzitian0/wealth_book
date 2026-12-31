"""What a person says on one transaction, and takes back: its category or a split of it, a row struck out, kept apart
or read wrong, and that it was looked at. Each is a word on the rows of the transaction, so it holds when their files
are read or uploaded again."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import select

from wealth_book import ledger
from wealth_book.book import words
from wealth_book.book.books import Answer, ResolutionRow, _read, pair_subject, rebuild, say, waiting
from wealth_book.book.categories import CATEGORIES, Category
from wealth_book.book.resolution import Row
from wealth_book.book.words import OF_ROW, Aspect, New
from wealth_book.platform.database import session
from wealth_book.platform.errors import Conflict, Invalid, NotFound


@dataclass(frozen=True)
class State:
    """How what a transaction is was decided, and what a person did with it."""

    how: str  # "typed", "person", "payer", "transfer", "model" or "" for nobody
    seen: int | None  # the number of the state that the person has looked at
    changed: bool  # a person has said something of its rows that holds
    waiting: str = ""  # why it is not counted until a person answers, as `resolution.Held` says
    noted: tuple[str, Decimal] | None = None  # of one that waits: the currency and what it says moved, out below 0


@dataclass(frozen=True)
class Act:
    """One thing that a person did on a transaction."""

    id: UUID
    at: datetime
    aspect: Aspect
    value: Any  # None: it took a word back
    undone: bool


def _of_transaction(transaction_id: UUID) -> str:
    return f"transaction {transaction_id}"


async def states(user_id: UUID) -> dict[UUID, State]:
    """By transaction. One that is missing is nobody's: a printed balance makes it, or a person typed it."""
    holding = await words.holding(user_id)
    read = await _read(user_id)
    query = select(ResolutionRow).where(ResolutionRow.user_id == user_id)
    async with session() as db:
        found = list(await db.scalars(query))
    transaction_of = {of.row_id: of.transaction_id for of in found}
    said: dict[UUID, set[str]] = {}
    for of in found:
        how = "typed" if of.typed_id else "transfer" if of.other_event_id else of.said_by
        if of.other_event_id and of.said_by == "person":
            how = "person"
        said.setdefault(of.transaction_id, set()).add(how)
    of_rows = {of.subject for of in holding if of.by_person and of.aspect in OF_ROW}
    changed = {
        transaction_of[row_id]
        for row_id, subject in read.subjects.items()
        if subject in of_rows and row_id in transaction_of
    } | {of.transaction_id for of in holding if of.by_person and of.aspect is Aspect.TAG and of.transaction_id}
    seen = {UUID(of.subject.removeprefix("transaction ")): of.value for of in holding if of.aspect is Aspect.REVIEWED}
    order = ("typed", "person", "payer", "transfer", "model", "")
    held = {of.transaction_id: of for of in await waiting(user_id)}
    why = {key: of.why for key, of in held.items()}
    noted = {key: (of.currency, of.amount if of.money_in else -of.amount) for key, of in held.items()}
    return {
        key: State(
            next(how for how in order if how in said.get(key, {""})),
            seen.get(key),
            key in changed,
            why.get(key, ""),
            noted.get(key),
        )
        for key in {*said, *seen, *held}
    }


async def struck(user_id: UUID) -> set[UUID]:
    """The rows that a person struck out."""
    subjects = {of.subject for of in await words.holding(user_id) if of.aspect is Aspect.VOID}
    read = await _read(user_id)
    return {row_id for row_id, subject in read.subjects.items() if subject in subjects}


@dataclass(frozen=True)
class Remark:
    """What a person added to say why a line is so: what a receipt said, or a few words. It counts no money."""

    row_id: UUID  # a row of the movement that it is of
    kind: str  # "receipt" or "remark"
    text: str
    amount: Decimal | None
    at: datetime


async def remarks(user_id: UUID, row_ids: Sequence[UUID]) -> list[Remark]:
    """What was added to the movements of these rows and still stands, the first first."""
    read = await _read(user_id)
    of_subject = {read.subjects[row_id]: row_id for row_id in row_ids if row_id in read.subjects}
    return [
        Remark(
            of_subject[of.value["of"]],
            of.value["kind"],
            of.value["text"],
            Decimal(of.value["amount"]) if of.value["amount"] else None,
            of.at,
        )
        for of in sorted(await words.holding(user_id), key=lambda of: of.number)
        if of.aspect is Aspect.REMARK and of.value["of"] in of_subject
    ]


async def put_together(user_id: UUID, row_ids: Sequence[UUID]) -> bool:
    """Whether these rows are of several movements that a person put into one transaction."""
    read = await _read(user_id)
    joins = await _joins(user_id)
    return any(read.subjects.get(row_id) in joins for row_id in row_ids)


async def add_remark(
    user_id: UUID,
    transaction_id: UUID,
    kind: str,
    text: str,
    *,
    amount: Decimal | None = None,
    row_id: UUID | None = None,
) -> None:
    """Keep what a person adds to a movement. Nothing is booked anew."""
    rows, subjects = await _rows(user_id, transaction_id, row_id)
    row = next((of for of in rows if of.id == row_id), rows[0])
    value = {"of": subjects[row.id], "kind": kind, "text": text, "amount": str(amount) if amount else None}
    async with session() as db:
        said = [New(f"remark {uuid4()}", Aspect.REMARK, value)]
        await words.add(db, user_id, said, by_person=True, transaction_id=transaction_id)


async def acts(user_id: UUID, transaction_id: UUID, row_ids: Sequence[UUID]) -> list[Act]:
    """What a person did on the transaction and on the movements of its rows, the first first."""
    read = await _read(user_id)
    subjects = [read.subjects[row_id] for row_id in row_ids if row_id in read.subjects]
    said = await words.history(user_id, subjects, transaction_id)
    stands = {of.number for stack in words.standing(said).values() for of in stack}
    found: dict[UUID, list[words.Said]] = {}
    for of in said:
        if of.by_person and of.undoes is None and of.aspect is not Aspect.REVIEWED:
            found.setdefault(of.act, []).append(of)
    return [
        # A category takes back the split of its movement with it: the act is what was said, not what it cleared.
        Act(key, of[0].at, shown.aspect, shown.value, undone=not any(each.number in stands for each in of))
        for key, of in found.items()
        for shown in [next((each for each in of if each.value is not None), of[0])]
    ]


async def _rows(user_id: UUID, transaction_id: UUID, row_id: UUID | None) -> tuple[list[Row], dict[UUID, str]]:
    """The rows that a word on the transaction is about, and what each is kept under: all of its rows, or one."""
    found = await ledger.transaction(user_id, transaction_id)
    read = await _read(user_id)
    listed = {of.row_id for of in found.evidence if of.row_id}
    rows = [row for row in read.rows if row.id in listed]
    if not rows:
        raise Invalid("This transaction rests on no row of a file")
    if row_id is not None and row_id not in listed:
        raise NotFound("This transaction has no such row")
    return rows, read.subjects


def _side(rows: list[Row], row_id: UUID | None) -> list[Row]:
    """The rows of one side of the money: those that go the way of the named one."""
    ways = {row.money_in for row in rows if row_id is None or row.id == row_id}
    if len(ways) != 1:
        raise Invalid("A transfer has two sides: say which row")
    return [row for row in rows if row.money_in in ways]


async def _joins(user_id: UUID) -> dict[str, str]:
    """By what each movement is kept under that a person put into another transaction: what the other is kept under."""
    return {of.subject: of.value for of in await words.holding(user_id) if of.aspect is Aspect.MERGE}


async def _events(user_id: UUID, rows: Sequence[Row]) -> dict[UUID, UUID]:
    """The movement that each row is a line of: two files that list one movement have a row of it each."""
    query = select(ResolutionRow.row_id, ResolutionRow.event_id).where(
        ResolutionRow.user_id == user_id, ResolutionRow.row_id.in_([row.id for row in rows])
    )
    async with session() as db:
        return dict((await db.execute(query)).tuples().all())


async def _meant(user_id: UUID, rows: list[Row], subjects: dict[UUID, str], row_id: UUID | None) -> list[Row]:
    """The rows that a change of money is of. Where others were put into the transaction, those of one movement."""
    joins = await _joins(user_id)
    if not any(subjects[row.id] in joins for row in rows):
        return _side(rows, row_id)
    if row_id is None:
        raise Invalid("This is several movements put together: say which row")
    events = await _events(user_id, rows)
    return [row for row in rows if events[row.id] == events[row_id]]


async def _add(user_id: UUID, transaction_id: UUID, said: Sequence[New]) -> None:
    holding = await words.holding(user_id)
    async with session() as db:
        await words.add(db, user_id, words.changes(holding, said), by_person=True, transaction_id=transaction_id)
    await rebuild(user_id, "answer")


async def categorize(
    user_id: UUID,
    transaction_id: UUID,
    category: Category,
    *,
    account: str | None = None,
    for_payer: bool = False,
    row_id: UUID | None = None,
) -> None:
    rows, subjects = await _rows(user_id, transaction_id, row_id)
    if row_id is not None:
        rows = await _meant(user_id, rows, subjects, row_id)
    answers = [Answer(row.id, category, for_payer, account) for row in rows]
    await say(user_id, answers, transaction_id=transaction_id)


@dataclass(frozen=True)
class Share:
    category: Category
    amount: str  # a decimal, as it is kept
    account: str | None = None


async def split(user_id: UUID, transaction_id: UUID, shares: Sequence[Share], *, row_id: UUID | None = None) -> None:
    """Say what the money went to, over several categories. What the shares leave of it is to confirm."""
    if any(CATEGORIES[of.category].type is None for of in shares):
        raise Invalid("A share is of an income, a spending, a loan or an investment")
    rows, subjects = await _rows(user_id, transaction_id, row_id)
    value = [{"category": of.category.value, "amount": of.amount, "account": of.account} for of in shares]
    meant = await _meant(user_id, rows, subjects, row_id)
    await _add(user_id, transaction_id, [New(subjects[row.id], Aspect.SPLIT, value) for row in meant])


async def strike(user_id: UUID, transaction_id: UUID, *, row_id: UUID | None = None, restore: bool = False) -> None:
    """The row is not real: it moves nothing and is in no report. `restore` says that it is real after all."""
    rows, subjects = await _rows(user_id, transaction_id, row_id)
    chosen = [row for row in rows if row_id in (None, row.id)]
    said = None if restore else True
    await _add(user_id, transaction_id, [New(subjects[row.id], Aspect.VOID, said) for row in chosen])


async def keep_apart(user_id: UUID, transaction_id: UUID, *, row_id: UUID | None = None) -> None:
    """The row is a movement of its own, whatever else says the same and whatever it looks like the other side of. Of
    a note, it takes off the line, or the withdrawal that its cash is said to be of; of a transaction with a receipt,
    it takes the receipt off; of one that others were put into, it takes that movement out again."""
    found = await ledger.transaction(user_id, transaction_id)
    if found.typed:
        read = await _read(user_id)
        listed = {of.row_id for of in found.evidence if of.row_id}
        cash = {(of.file_id, of.position, of.currency) for of in found.evidence if of.kind == "cash"}
        mine = [row for row in read.rows if row.id in listed or (row.file_id, row.position, row.currency) in cash]
        if not (chosen := [row for row in mine if row_id in (None, row.id)]):
            raise Invalid("This transaction rests on no row of a file")
        said = [New(pair_subject(transaction_id, read.subjects[row.id]), Aspect.PAIR, False) for row in chosen]
    else:
        rows, subjects = await _rows(user_id, transaction_id, row_id)
        joins = await _joins(user_id)
        if any(subjects[row.id] in joins for row in rows):
            await _add(user_id, transaction_id, await _move_out(user_id, rows, subjects, joins, row_id))
            return
        chosen = [row for row in rows if row_id in (None, row.id)]
        of_receipt = {of.reading_account_id for of in (await _read(user_id)).listings if of.receipt}
        receipts = [row for row in chosen if row.reading_account_id in of_receipt]
        said = [New(subjects[row.id], Aspect.ALONE, True) for row in receipts or chosen]
    await _add(user_id, transaction_id, said)


async def _move_out(
    user_id: UUID, rows: list[Row], subjects: dict[UUID, str], joins: dict[str, str], row_id: UUID | None
) -> list[New]:
    """What is said to take one movement, or all that were put in, out of a transaction again."""
    if row_id is None:
        return [New(subjects[row.id], Aspect.MERGE, None) for row in rows if subjects[row.id] in joins]
    events = await _events(user_id, rows)
    chosen = [row for row in rows if events[row.id] == events[row_id]]
    if any(subjects[row.id] in joins for row in chosen):
        return [New(subjects[row.id], Aspect.MERGE, None) for row in chosen]
    # The movement that the others were put into leaves: the next one holds the rest.
    rest = [row for row in rows if events[row.id] != events[row_id]]
    held_by = events[rest[0].id]
    root = subjects[rest[0].id]
    return [New(subjects[row.id], Aspect.MERGE, None if events[row.id] == held_by else root) for row in rest]


async def merge(user_id: UUID, transaction_id: UUID, other_id: UUID) -> None:
    """Put another transaction into this one: one transaction then, with the money of both and the id of this one."""
    if other_id == transaction_id:
        raise Invalid("A transaction is not put into itself")
    if any([(await ledger.transaction(user_id, of)).typed for of in (transaction_id, other_id)]):
        raise Invalid("A note is evidence of a line: say which line it is")
    into, into_subjects = await _rows(user_id, transaction_id, None)
    rows, subjects = await _rows(user_id, other_id, None)
    joins = await _joins(user_id)
    root = next(
        (into_subjects[row.id] for row in into if into_subjects[row.id] not in joins), into_subjects[into[0].id]
    )
    await _add(user_id, transaction_id, [New(subjects[row.id], Aspect.MERGE, root) for row in rows])


async def pair(user_id: UUID, transaction_id: UUID, row_id: UUID, same: bool) -> None:
    """Say whether the note is the line, however far apart the two are."""
    if not (await ledger.transaction(user_id, transaction_id)).typed:
        raise Invalid("Only a note can be said to be a line of a statement")
    subjects = (await _read(user_id)).subjects
    if row_id not in subjects:
        raise NotFound("Row not found")
    await _add(user_id, transaction_id, [New(pair_subject(transaction_id, subjects[row_id]), Aspect.PAIR, same)])


async def correct(
    user_id: UUID,
    transaction_id: UUID,
    *,
    amount: str | None = None,
    day: date | None = None,
    row_id: UUID | None = None,
) -> None:
    """The amount or the day was read wrong. It is put right on every row of that side, so they stay one movement."""
    rows, subjects = await _rows(user_id, transaction_id, row_id)
    side = await _meant(user_id, rows, subjects, row_id)
    said = []
    if amount is not None:
        said += [New(subjects[row.id], Aspect.AMOUNT, amount) for row in side]
    if day is not None:
        said += [New(subjects[row.id], Aspect.DAY, day.isoformat()) for row in side]
    if (await ledger.transaction(user_id, transaction_id)).typed:  # a note stays of the line that is put right
        said += [New(pair_subject(transaction_id, subjects[row.id]), Aspect.PAIR, True) for row in side]
    await _add(user_id, transaction_id, said)


async def looked_at(user_id: UUID, transaction_id: UUID) -> None:
    """The person has seen the transaction as it is now and leaves it so."""
    found = await ledger.transaction(user_id, transaction_id)
    new = [New(_of_transaction(transaction_id), Aspect.REVIEWED, found.history[-1].number)]
    holding = await words.holding(user_id)
    async with session() as db:
        await words.add(db, user_id, words.changes(holding, new), by_person=True, transaction_id=transaction_id)


async def _done_on_what_goes(user_id: UUID, transaction_id: UUID, of_act: Sequence[words.Said]) -> list[str]:
    """Of taking back a step that took a movement out of a transaction: what a person did since on the transaction that
    it made, which is gone once the movements are one again."""
    apart = {
        of.subject
        for of in of_act
        if (of.aspect is Aspect.ALONE and of.value) or (of.aspect is Aspect.MERGE and of.value is None)
    }
    if not apart:
        return []
    read = await _read(user_id)
    rows = [row_id for row_id, subject in read.subjects.items() if subject in apart]
    query = select(ResolutionRow.transaction_id).where(ResolutionRow.user_id == user_id, ResolutionRow.row_id.in_(rows))
    async with session() as db:
        goes = set(await db.scalars(query)) - {transaction_id}
    since = max(of.number for of in of_act)
    return [
        of.aspect.value
        for of in sorted(await words.holding(user_id), key=lambda of: of.number)
        if of.number > since and of.by_person and of.transaction_id in goes and of.aspect is not Aspect.REVIEWED
    ]


async def undo(user_id: UUID, transaction_id: UUID, act: UUID, *, with_later: bool = False) -> None:
    """Take one act back: what held before it holds again. A later act on the same is not touched. Where later ones
    would lose what they were done on, it asks first: `with_later` is the answer."""
    found = await ledger.transaction(user_id, transaction_id)
    mine = await acts(user_id, transaction_id, [of.row_id for of in found.evidence if of.row_id])
    if act not in {of.id for of in mine}:
        raise NotFound("There is no such change of this transaction")
    of_act = await words.of_act(user_id, act)
    if not with_later and (lost := await _done_on_what_goes(user_id, transaction_id, of_act)):
        raise Conflict(f"Changes were made since on the transaction that this takes away: {', '.join(lost)}")
    said = await words.history(user_id, [of.subject for of in of_act], transaction_id)
    stacks = words.standing(said)
    new = []
    for of in of_act:
        stack = stacks.get((of.subject, of.aspect), [])
        if of.number not in {each.number for each in stack}:
            continue  # taken back already
        left = [each for each in stack if each.number != of.number]
        new.append(New(of.subject, of.aspect, left[-1].value if left else None, undoes=of.number))
    if new:
        async with session() as db:
            await words.add(db, user_id, new, by_person=True, transaction_id=transaction_id)
        await rebuild(user_id, "undo")
