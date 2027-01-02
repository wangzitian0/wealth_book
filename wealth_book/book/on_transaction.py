"""What a person says on one transaction, and takes back: its category or a split of it, a row struck out, kept apart
or read wrong, and that it was looked at. Each is a word on the rows of the transaction, so it holds when their files
are read or uploaded again."""

from collections import Counter
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import select

from wealth_book import extraction, ledger, pricing
from wealth_book.book import by_hand, typed, words
from wealth_book.book.books import (
    Answer,
    ResolutionRow,
    _payer_words,
    _read,
    _read_as_said,
    files_of_accounts,
    judged_reason,
    note_subject,
    pair_subject,
    rebuild,
    say,
    waiting,
)
from wealth_book.book.categories import CATEGORIES, Category
from wealth_book.book.resolution import Row, payer_of, speaker, speaks, twin_subject
from wealth_book.book.words import OF_ROW, Aspect, New
from wealth_book.platform import files
from wealth_book.platform.database import session
from wealth_book.platform.errors import Conflict, Invalid, NotFound, TooLarge


@dataclass(frozen=True)
class State:
    """How what a transaction is was decided, and what a person did with it."""

    how: str  # "typed", "person", "payer", "transfer", "model" or "" for nobody
    seen: int | None  # the number of the state that the person has looked at
    changed: bool  # a person has said something of its rows that holds
    waiting: str = ""  # why it is not counted until a person answers, as `resolution.Held` says
    noted: tuple[str, Decimal] | None = None  # of one that waits: the currency and what it says moved, out below 0
    judged: str = ""  # why the model attached a line to the record of it; "" where it did not
    listed_twice: bool = False  # one movement of money is in two records, and counts once


@dataclass(frozen=True)
class Act:
    """One thing that a person did on a transaction."""

    id: UUID
    at: datetime
    aspect: Aspect
    value: Any  # None: it took a word back
    undone: bool
    before: Any = None  # what held of the same thing until then; None: nobody had said it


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
    on_transactions = [of for of in holding if of.by_person and of.transaction_id]
    changed = {
        transaction_of[row_id]
        for row_id, subject in read.subjects.items()
        if subject in of_rows and row_id in transaction_of
    } | {of.transaction_id for of in on_transactions if of.aspect is Aspect.TAG or of.subject.startswith("note ")}
    reviewed = {UUID(of.subject.removeprefix("transaction ")): of for of in holding if of.aspect is Aspect.REVIEWED}
    # A remark or a label changes no line: what was looked at before it was added is an earlier state.
    added = await words.last_said(user_id, (Aspect.REMARK, Aspect.TAG))
    seen = {key: 0 if added.get(key, 0) > of.number else of.value for key, of in reviewed.items()}
    order = ("typed", "person", "payer", "transfer", "model", "")
    held = {of.transaction_id: of for of in await waiting(user_id)}
    why = {key: of.why for key, of in held.items()}
    voided = {of.subject for of in holding if of.aspect is Aspect.VOID}
    # Two lines of statements for one movement, or a line and the entry that a person typed for it. A receipt of a
    # line is its evidence, not a second record of the money.
    receipts = {of.reading_account_id for of in read.listings if of.receipt}
    read_under = {row.id: row.reading_account_id for row in read.rows}
    lines = [
        of
        for of in found
        if read.subjects.get(of.row_id) not in voided and read_under.get(of.row_id) not in (None, *receipts)
    ]
    listed = Counter((of.transaction_id, of.event_id) for of in lines)
    twice = {key for (key, _), rows in listed.items() if rows > 1} | {of.transaction_id for of in lines if of.typed_id}
    noted = {key: (of.currency, of.amount if of.money_in else -of.amount) for key, of in held.items()}
    judged = {of.transaction_id: said_why for of in found if (said_why := judged_reason(of.reason)) is not None}
    return {
        key: State(
            next(how for how in order if how in said.get(key, {""})),
            seen.get(key),
            key in changed,
            why.get(key, ""),
            noted.get(key),
            judged.get(key, ""),
            key in twice,
        )
        for key in {*said, *seen, *held, *changed}
    }


def needs_look(state: State | None, number: int, categories: Iterable[str | None]) -> bool:
    """Whether a transaction wants a decision of the person: it waits, or, not looked at in this state, it is to
    confirm, the model matched a record of it, or it changed since it was looked at. `categories`: of its lines."""
    if state and state.waiting:
        return True
    if state and state.seen == number:
        return False
    return Category.TO_CONFIRM in categories or bool(state and (state.judged or state.seen is not None))


async def counterparties(user_id: UUID, found: Sequence[ledger.Entry]) -> dict[UUID, str]:
    """Who is on the other side of each of these transactions, by its id: whom the person who typed a note of it
    named, else whom the rows name, as their payer is told. One that nothing names is missing."""
    holding = await words.holding(user_id)
    typed_names = {
        UUID(of.subject.removeprefix("note ")): of.value for of in holding if of.aspect is Aspect.COUNTERPARTY
    }
    of_payers = _payer_words(holding)
    rows = {row.id: row for row in (await _read(user_id)).rows}
    query = select(ResolutionRow).where(ResolutionRow.user_id == user_id)
    async with session() as db:
        resolved = list(await db.scalars(query))
    of_rows: dict[UUID, list[Row]] = {}
    notes: dict[UUID, list[UUID]] = {}
    for of in resolved:
        if row := rows.get(of.row_id):
            of_rows.setdefault(of.transaction_id, []).append(row)
        if of.typed_id:
            notes.setdefault(of.transaction_id, []).append(of.typed_id)
    named = {}
    for entry in found:
        ids = (entry.id, entry.source_id, *notes.get(entry.id, ()), *(line.source_id for line in entry.lines))
        name = next((typed_names[key] for key in ids if key in typed_names), None)
        if name is None and entry.id in of_rows:
            name = payer_of(speaker(of_rows[entry.id], of_payers))
        if name and name != "?":  # a row without a word of who it was
            named[entry.id] = name
    return named


async def model_reason(user_id: UUID, row_ids: Collection[UUID]) -> str:
    """The few words in which the model said what the payer of these rows is; "" where its word does not hold."""
    read, holding = await _read_as_said(user_id)
    rows = [row for row in read.rows if row.id in row_ids]
    word = speaks(rows, _payer_words(holding)) if rows else None
    return word.reason if word and not word.by_person else ""


async def struck(user_id: UUID) -> set[UUID]:
    """The rows that a person struck out."""
    subjects = {of.subject for of in await words.holding(user_id) if of.aspect is Aspect.VOID}
    read = await _read(user_id)
    return {row_id for row_id, subject in read.subjects.items() if subject in subjects}


@dataclass(frozen=True)
class Remark:
    """What a person added to say why a line is so: what a receipt said, a few words or a photo. It counts no money,
    but for a receipt where no statement line and no correction says the amount (`_by_receipt`)."""

    row_id: UUID | None  # a row of the movement that it is of; None: it is of a note
    kind: str  # "receipt", "remark" or "photo"
    text: str
    amount: Decimal | None
    at: datetime
    photo_id: UUID | None = None  # of a photo: by which its picture is asked for


async def _subjects_of(user_id: UUID, transaction_id: UUID) -> dict[str, UUID | None]:
    """What the parts of a transaction are kept under, each with the row that says it: none for a note."""
    found = await ledger.transaction(user_id, transaction_id)
    read = await _read(user_id)
    listed = [of.row_id for of in found.evidence if of.row_id in read.subjects]
    of_rows: dict[str, UUID | None] = {read.subjects[row_id]: row_id for row_id in listed}
    return of_rows | {note_subject(of): None for of in await _notes(user_id, found)}


async def _notes(user_id: UUID, found: ledger.Transaction) -> list[UUID]:
    """The notes of which the transaction holds a line, its own first."""
    ids = [found.id, *(part.source_id for part in found.parts)]
    query = select(typed.TypedEntry.id).where(typed.TypedEntry.user_id == user_id, typed.TypedEntry.id.in_(ids))
    async with session() as db:
        kept = set(await db.scalars(query))
    return [of for of in dict.fromkeys(ids) if of in kept]


async def remarks(user_id: UUID, transaction_id: UUID) -> list[Remark]:
    """What was added to the parts of the transaction and still stands, the first first."""
    of_subject = await _subjects_of(user_id, transaction_id)
    return [
        Remark(
            of_subject[of.value["of"]],
            of.value["kind"],
            of.value["text"],
            Decimal(of.value["amount"]) if of.value["amount"] else None,
            of.at,
            UUID(of.subject.removeprefix("remark ")) if of.value["kind"] == "photo" else None,
        )
        for of in sorted(await words.holding(user_id), key=lambda of: of.number)
        if of.aspect is Aspect.REMARK and of.value["of"] in of_subject
    ]


async def put_together(user_id: UUID, transaction_id: UUID) -> bool:
    """Whether the transaction is several movements or notes that a person put into one."""
    of_subject = await _subjects_of(user_id, transaction_id)
    joins = await _joins(user_id)
    return any(key in joins for key in of_subject)


async def add_remark(
    user_id: UUID,
    transaction_id: UUID,
    kind: str,
    text: str,
    *,
    amount: Decimal | None = None,
    row_id: UUID | None = None,
    photo: tuple[str, str] | None = None,  # where the picture is stored, and its type
) -> None:
    """Keep what a person adds to a movement. Nothing is booked anew."""
    of_subject = await _subjects_of(user_id, transaction_id)
    if row_id is not None and row_id not in of_subject.values():
        raise NotFound("This transaction has no such row")
    subject = next((key for key, of in of_subject.items() if row_id in (None, of)), None)
    if subject is None:
        raise Invalid("This transaction rests on no row of a file and no note")
    value = {"of": subject, "kind": kind, "text": text, "amount": str(amount) if amount else None}
    if photo:
        value |= {"key": photo[0], "content_type": photo[1]}
    money = []
    if kind == "receipt" and amount:
        money = await _by_receipt(user_id, transaction_id, row_id, amount)
    async with session() as db:  # one act: taking the receipt back takes back what it changed
        said = [New(f"remark {uuid4()}", Aspect.REMARK, value), *money]
        await words.add(db, user_id, said, by_person=True, transaction_id=transaction_id)
    if money:
        await rebuild(user_id, "answer")


async def _by_receipt(user_id: UUID, transaction_id: UUID, row_id: UUID | None, amount: Decimal) -> list[New]:
    """What a typed receipt says of the money. A correction and a line of a statement are stronger: then it is kept as
    evidence alone. Else a note, or the picture of a receipt, moved what this receipt says."""
    found = await ledger.transaction(user_id, transaction_id)
    read = await _read(user_id)
    listed = {of.row_id for of in found.evidence if of.row_id}
    rows = [row for row in read.rows if row.id in listed]
    of_receipt = {of.reading_account_id for of in read.listings if of.receipt}
    if any(row.reading_account_id not in of_receipt for row in rows):
        return []
    if rows:  # of one payment, not of several that were put together
        chosen = [row for row in rows if row_id in (None, row.id)]
        if len({(row.money_in, row.amount, row.currency) for row in chosen}) != 1:
            return []
        before = {read.subjects[row.id]: row.amount for row in chosen}
    else:
        ids = await _notes(user_id, found)
        async with session() as db:
            entries = [of for of in await typed.hands(db, user_id) if of.id in ids]
        if len(entries) != 1 or len({(line.currency, line.amount) for line in entries[0].lines}) != 1:
            return []
        before = {note_subject(entries[0].id): entries[0].lines[0].amount}
    for of in await words.holding(user_id):
        if of.aspect is Aspect.AMOUNT and of.subject in before:
            if not any(each.aspect is Aspect.REMARK for each in await words.of_act(user_id, of.act)):
                return []  # the person corrected it
            before[of.subject] = Decimal(of.value)
    return [New(subject, Aspect.AMOUNT, str(amount)) for subject, was in before.items() if was != amount]


_PICTURES = {b"\x89PNG\r\n\x1a\n": "image/png", b"\xff\xd8\xff": "image/jpeg"}  # by how their bytes begin


async def add_photo(
    user_id: UUID, transaction_id: UUID, content: bytes, text: str, *, row_id: UUID | None = None
) -> None:
    """Keep a picture with a movement, as of a receipt or of the thing bought. It counts no money."""
    if len(content) > extraction.MAX_FILE_BYTES:
        raise TooLarge("A photo is at most 10 MB")
    content_type = next((of for start, of in _PICTURES.items() if content.startswith(start)), None)
    if content_type is None:
        raise Invalid("A photo is a PNG or JPEG picture")
    await ledger.transaction(user_id, transaction_id)  # of another user: not found, and nothing is stored
    key = f"photos/{uuid4()}"
    await files.put(key, content, content_type)
    await add_remark(user_id, transaction_id, "photo", text, row_id=row_id, photo=(key, content_type))


async def photo(user_id: UUID, transaction_id: UUID, photo_id: UUID) -> tuple[bytes, str]:
    """The picture of a photo of this transaction, and its type."""
    of_subject = await _subjects_of(user_id, transaction_id)
    for of in await words.holding(user_id):
        if of.subject == f"remark {photo_id}" and of.value["of"] in of_subject and of.value["kind"] == "photo":
            return await files.get(of.value["key"]), of.value["content_type"]
    raise NotFound("There is no such photo")


async def stored_photos(user_id: UUID) -> list[tuple[str, str]]:
    """Each picture that a user added, also one that was taken back: a name that tells it, and its key in the store."""
    kept = {of["key"]: of["content_type"] for of in await words.every_remark(user_id) if of["kind"] == "photo"}
    return [(f"{key}.{content_type.removeprefix('image/')}", key) for key, content_type in kept.items()]


def _held_before(said: list[words.Said], of: words.Said) -> Any:
    stack = words.standing([each for each in said if each.number < of.number]).get((of.subject, of.aspect))
    return stack[-1].value if stack else None


async def acts(user_id: UUID, transaction_id: UUID) -> list[Act]:
    """What a person did on the transaction and on the movements and notes of it, the first first."""
    said = await words.history(user_id, list(await _subjects_of(user_id, transaction_id)), transaction_id)
    stands = {of.number for stack in words.standing(said).values() for of in stack}
    found: dict[UUID, list[words.Said]] = {}
    for of in said:
        # Who is on the other side is part of what was typed, and no step taken on it.
        if of.by_person and of.undoes is None and of.aspect not in (Aspect.REVIEWED, Aspect.COUNTERPARTY):
            found.setdefault(of.act, []).append(of)
    return [
        # A category takes back the split of its movement with it: the act is what was said, not what it cleared.
        Act(
            key,
            of[0].at,
            shown.aspect,
            shown.value,
            undone=not any(each.number in stands for each in of),
            before=_held_before(said, shown),
        )
        for key, of in found.items()
        for shown in [next((each for each in of if each.value is not None), of[0])]
    ]


async def _rows(
    user_id: UUID, transaction_id: UUID, row_id: UUID | None, *, or_none: bool = False
) -> tuple[list[Row], dict[UUID, str]]:
    """The rows that a word on the transaction is about, and what each is kept under: all of its rows, or one.
    `or_none`: a transaction of notes alone has none, and that is no fault."""
    found = await ledger.transaction(user_id, transaction_id)
    read = await _read(user_id)
    listed = {of.row_id for of in found.evidence if of.row_id}
    rows = [row for row in read.rows if row.id in listed]
    if not rows and not (or_none and row_id is None):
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


async def _noted_of(user_id: UUID, transaction_id: UUID, row_id: UUID | None) -> list[typed.Hand]:
    """The notes of the transaction that a word on the whole of it is about too, and that say what money was for."""
    if row_id is not None:
        return []
    found = await ledger.transaction(user_id, transaction_id)
    ids = set(await _notes(user_id, found))
    if ids and any(of.row_id for of in found.evidence):
        # What is said of a note that is a line of a statement goes with the line: without the statement the note says
        # its own again. A note that was put together with others, or had a word of its own, takes the new word too.
        said_of = (Aspect.CATEGORY, Aspect.SPLIT)
        own = {of.subject for of in await words.holding(user_id) if of.aspect in said_of}
        own |= {key for join in (await _joins(user_id)).items() for key in join}
        ids = {of for of in ids if note_subject(of) in own}
    if not ids:
        return []
    async with session() as db:
        entries, known = await typed.hands(db, user_id), await typed.known(db, user_id)
    what_for = {
        of.account_id
        for of in known
        if of.type in (ledger.AccountType.INCOME, ledger.AccountType.EXPENSE) or of.category is not None
    }
    return [of for of in entries if of.id in ids and any(line.account_id in what_for for line in of.lines)]


async def categorize(
    user_id: UUID,
    transaction_id: UUID,
    category: Category,
    *,
    account: str | None = None,
    for_payer: bool = False,
    row_id: UUID | None = None,
) -> None:
    notes = await _noted_of(user_id, transaction_id, row_id)
    rows, subjects = await _rows(user_id, transaction_id, row_id, or_none=bool(notes))
    if row_id is not None:
        rows = await _meant(user_id, rows, subjects, row_id)
    if account and CATEGORIES[category].type is None:
        raise Invalid("Only an income, a spending, a loan or an investment can have an account of its own")
    value = {"category": category.value, "account": account}
    on_notes = [
        New(note_subject(of.id), aspect, said)
        for of in notes
        for aspect, said in ((Aspect.CATEGORY, value), (Aspect.SPLIT, None))
    ]
    answers = [Answer(row.id, category, for_payer, account) for row in rows]
    # Said here of the payer, it is the latest word on this transaction too: what was said of it alone is taken back.
    alone = [
        New(subjects[row.id], aspect, None) for row in rows if for_payer for aspect in (Aspect.CATEGORY, Aspect.SPLIT)
    ]
    await say(user_id, answers, transaction_id=transaction_id, also=[*on_notes, *alone])


@dataclass(frozen=True)
class Share:
    category: Category
    amount: str  # a decimal, as it is kept
    account: str | None = None


async def split(user_id: UUID, transaction_id: UUID, shares: Sequence[Share], *, row_id: UUID | None = None) -> None:
    """Say what the money went to, over several categories. What the shares leave of it is to confirm."""
    if any(CATEGORIES[of.category].type is None for of in shares):
        raise Invalid("A share is of an income, a spending, a loan or an investment")
    notes = await _noted_of(user_id, transaction_id, row_id)
    rows, subjects = await _rows(user_id, transaction_id, row_id, or_none=bool(notes))
    if len(notes) > 1 and not rows:  # the shares of each note would add to those of the others
        raise Invalid("This is several movements put together: take them apart to split one")
    value = [{"category": of.category.value, "amount": of.amount, "account": of.account} for of in shares]
    meant = await _meant(user_id, rows, subjects, row_id) if rows else []
    subjects_meant = [*(subjects[row.id] for row in meant), *(note_subject(of.id) for of in notes[:1])]
    said = [New(of, aspect, to) for of in subjects_meant for aspect, to in ((Aspect.SPLIT, value), (Aspect.CASH, None))]
    await _add(user_id, transaction_id, said)


async def to_cash(user_id: UUID, transaction_id: UUID, account_id: UUID, *, row_id: UUID | None = None) -> None:
    """The money of a line went to a cash account of the person, as that of a withdrawal does."""
    rows, subjects = await _rows(user_id, transaction_id, row_id)
    meant = await _meant(user_id, rows, subjects, row_id)
    accounts = {of.id: of for of in await ledger.accounts(user_id)}
    if not (account := accounts.get(account_id)) or account_id not in await by_hand.made_accounts(user_id):
        raise NotFound("There is no such account of yours")
    if any(row.money_in or row.currency != account.currency for row in meant) or account.type != "asset":
        raise Invalid("Money that was paid out goes to an account of money in its currency")
    said = [New(subjects[row.id], aspect, to) for row in meant for aspect, to in _cash_words(str(account_id))]
    await _add(user_id, transaction_id, said)


def _cash_words(account_id: str) -> tuple[tuple[Aspect, str | None], ...]:
    return ((Aspect.CASH, account_id), (Aspect.SPLIT, None))


async def strike(user_id: UUID, transaction_id: UUID, *, row_id: UUID | None = None, restore: bool = False) -> None:
    """The row is not real: it moves nothing and is in no report. `restore` says that it is real after all. Of a
    transaction of notes alone, it is the notes that are struck out."""
    found = await ledger.transaction(user_id, transaction_id)
    if row_id is None and not any(of.row_id for of in found.evidence) and found.typed:
        # One that was struck out has no line left to name it: the transaction is the note.
        for note_id in await _notes(user_id, found) or [transaction_id]:
            if restore:
                await by_hand.restore_entry(user_id, note_id)
            else:
                await by_hand.void_entry(user_id, note_id, "Struck out on its transaction")
        return
    rows, subjects = await _rows(user_id, transaction_id, row_id)
    chosen = [row for row in rows if row_id in (None, row.id)]
    said = None if restore else True
    await _add(user_id, transaction_id, [New(subjects[row.id], Aspect.VOID, said) for row in chosen])


async def keep_apart(user_id: UUID, transaction_id: UUID, *, row_id: UUID | None = None) -> None:
    """The row is a movement of its own, whatever else says the same and whatever it looks like the other side of. Of
    a note, it takes off the line, or the withdrawal that its cash is said to be of; of a transaction with a receipt,
    it takes the receipt off; of one that others were put into, it takes that movement out again."""
    found = await ledger.transaction(user_id, transaction_id)
    if apart := await _taken_off(user_id, transaction_id, row_id):
        await _add(user_id, transaction_id, apart)
        return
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


async def _taken_off(user_id: UUID, transaction_id: UUID, row_id: UUID | None) -> list[New]:
    """Of a transaction that holds notes: what is said to take off it what was put into it."""
    of_subject = await _subjects_of(user_id, transaction_id)
    if None not in of_subject.values():  # rows alone
        return []
    joins = await _joins(user_id)
    chosen = {key for key, of in of_subject.items() if row_id in (None, of)}
    joined = [key for key, into in joins.items() if key in chosen or (row_id is None and into in of_subject)]
    return [New(key, Aspect.MERGE, None) for key in joined]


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
    into = await _subjects_of(user_id, transaction_id)
    moved = await _subjects_of(user_id, other_id)
    if {transaction_id, other_id} & {of.transaction_id for of in await waiting(user_id)}:
        raise Invalid("A note is evidence of a line: say which line it is")
    if not into or not moved:
        raise Invalid("This transaction rests on no row of a file and no note")
    joins = await _joins(user_id)
    root = note_subject(transaction_id) if note_subject(transaction_id) in into else None
    root = root or next((key for key in into if key not in joins), next(iter(into)))
    await _add(user_id, transaction_id, [New(key, Aspect.MERGE, root) for key in moved])


async def pair(user_id: UUID, transaction_id: UUID, row_id: UUID, same: bool) -> None:
    """Say whether the note is the line, however far apart the two are. Of a payment that files list: whether a line
    of another file is the same payment."""
    found = await ledger.transaction(user_id, transaction_id)
    subjects = (await _read(user_id)).subjects
    if row_id not in subjects:
        raise NotFound("Row not found")
    if found.typed:
        said = [New(pair_subject(transaction_id, subjects[row_id]), Aspect.PAIR, same)]
    else:
        mine = [subjects[of.row_id] for of in found.evidence if of.row_id in subjects and of.row_id != row_id]
        if not mine:
            raise Invalid("This transaction rests on no other row of a file")
        said = [New(twin_subject(each, subjects[row_id]), Aspect.PAIR, same) for each in mine]
    await _add(user_id, transaction_id, said)


async def correct(
    user_id: UUID,
    transaction_id: UUID,
    *,
    amount: str | None = None,
    day: date | None = None,
    row_id: UUID | None = None,
) -> None:
    """The amount or the day was read or typed wrong. Of rows of files, it is put right on every row of that side, so
    they stay one movement; of a note that no line stands for, on the note."""
    found = await ledger.transaction(user_id, transaction_id)
    if row_id is None and found.typed and not any(of.row_id for of in found.evidence):
        await _add(user_id, transaction_id, await _correct_note(user_id, found, amount, day))
        return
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


async def _correct_note(user_id: UUID, found: ledger.Transaction, amount: str | None, day: date | None) -> list[New]:
    ids = await _notes(user_id, found)
    async with session() as db:
        entries = [of for of in await typed.hands(db, user_id) if of.id in ids]
    if len(entries) != 1:
        raise Invalid("This is not one note: take it apart, or restore it, to correct it")
    (entry,) = entries
    if amount is not None and len({(line.currency, line.amount) for line in entry.lines}) != 1:
        raise Invalid("This note has several amounts: void it and type it again")
    said = [(Aspect.AMOUNT, amount), (Aspect.DAY, day.isoformat() if day else None)]
    return [New(note_subject(entry.id), aspect, to) for aspect, to in said if to is not None]


async def move_account(user_id: UUID, transaction_id: UUID, account_id: UUID) -> None:
    """Of a note, or a thing that was added, which waits: the money is of another account of the person's."""
    held = next((of for of in await waiting(user_id) if of.transaction_id == transaction_id), None)
    if held is None or held.receipt:
        raise Invalid("Only a note or a thing that waits can be said to be of another account")
    accounts = {of.id: of for of in await ledger.accounts(user_id)}
    if not (account := accounts.get(account_id)):
        raise NotFound("There is no such account of yours")
    holds = (ledger.AccountType.ASSET, ledger.AccountType.LIABILITY)
    if account.type not in holds or account.nature not in (None, ledger.Nature.BANK, ledger.Nature.CARD):
        raise Invalid(f"The account {account.name} holds no money that could have paid")
    if account.currency != held.currency:
        raise Invalid(f"The account {account.name} is not in {held.currency}")
    note_id = (await _notes(user_id, await ledger.transaction(user_id, transaction_id)))[0]
    subject = note_subject(note_id)
    before = next(
        (of.value for of in await words.holding(user_id) if (of.subject, of.aspect) == (subject, Aspect.ACCOUNT)),
        None,
    )
    typed_on = before["from"] if before and before["to"] == str(held.account_id) else str(held.account_id)
    of_files = await files_of_accounts(user_id)
    async with session() as db:  # it is there also when no file gives rise to it
        await by_hand.speak_of(db, user_id, account, of_files.get(account_id, ()))
    await _add(user_id, transaction_id, [New(subject, Aspect.ACCOUNT, {"from": typed_on, "to": str(account_id)})])


async def looked_at(user_id: UUID, transaction_id: UUID) -> None:
    """The person has seen the transaction as it is now and leaves it so."""
    found = await ledger.transaction(user_id, transaction_id)
    new = [New(_of_transaction(transaction_id), Aspect.REVIEWED, found.history[-1].number)]
    async with session() as db:  # said again also of the same state: a remark may have come since
        await words.add(db, user_id, new, by_person=True, transaction_id=transaction_id)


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
        goes = set(await db.scalars(query))
    goes |= {UUID(of.removeprefix("note ")) for of in apart if of.startswith("note ")}
    goes -= {transaction_id}
    since = max(of.number for of in of_act)
    return [
        of.aspect.value
        for of in sorted(await words.holding(user_id), key=lambda of: of.number)
        if of.number > since and of.by_person and of.transaction_id in goes and of.aspect is not Aspect.REVIEWED
    ]


async def undo(user_id: UUID, transaction_id: UUID, act: UUID, *, with_later: bool = False) -> None:
    """Take one act back: what held before it holds again. A later act on the same is not touched. Where later ones
    would lose what they were done on, it asks first: `with_later` is the answer."""
    mine = await acts(user_id, transaction_id)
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


_RATE_STEP = Decimal("0.000001")


@dataclass(frozen=True)
class Exchange:
    """One exchange of currencies: what was given and got, and the rate of the deal beside that of its day."""

    currency: str  # the base currency, of `difference`
    sold: tuple[str, Decimal]
    bought: tuple[str, Decimal]
    rate_of: str  # one unit of this currency
    rate_in: str  # is so many of this one: the base currency, where one side is in it
    deal_rate: Decimal
    day_rate: Decimal | None
    rate_day: date | None  # of the close that `day_rate` is
    difference: Decimal | None  # what the deal got over the rate of the day; None without that rate


async def exchange(user_id: UUID, transaction_id: UUID) -> Exchange:
    """Of a transaction that changed money of one own account into another currency. Anything else is not found."""
    found = await ledger.transaction(user_id, transaction_id)
    accounts = {of.id: of for of in await ledger.accounts(user_id)}
    lines = [line for part in found.parts for line in part.lines]
    moved = ledger.moved(lines, accounts)
    sides: dict[ledger.Direction, Counter[str]] = {way: Counter() for way in ledger.Direction}
    for line in lines:
        of = accounts[line.account_id]
        owned = of.type in (ledger.AccountType.ASSET, ledger.AccountType.LIABILITY)
        if owned and of.nature is not ledger.Nature.IN_TRANSIT:
            sides[line.direction][line.currency] += line.amount
    gave, got = sides[ledger.Direction.CREDIT], sides[ledger.Direction.DEBIT]
    if not moved.transfer or len(gave) != 1 or len(got) != 1 or gave.keys() == got.keys():
        raise NotFound("This transaction is no exchange of currencies")
    ((sold, paid),), ((bought, came),) = gave.items(), got.items()
    base = found.parts[0].base_currency
    # The rate is of the currency that is not the base one; of two such, of the one that was bought.
    if sold == base or bought != base:
        unit, quote, deal = bought, sold, paid / came
    else:
        unit, quote, deal = sold, bought, came / paid
    async with session() as db:
        rates = await pricing.stored_rates(db, user_id, base)
    closes = {currency: pricing.close_before(rates.get(currency), found.day) for currency in (unit, quote)}
    day_rate = rate_day = difference = None
    if all(close or currency == base for currency, close in closes.items()):
        of_unit, of_quote = (closes[each][1] if each != base else Decimal(1) for each in (unit, quote))
        day_rate = (of_unit / of_quote).quantize(_RATE_STEP)
        rate_day = closes[unit][0]
        gains = (ledger.Nature.FX_GAIN, ledger.Nature.FX_LOSS)
        difference = sum(
            (
                (1 if line.direction is ledger.Direction.CREDIT else -1)
                * (ledger.base_amount(line, base) or Decimal(0))
                for line in lines
                if accounts[line.account_id].nature in gains
            ),
            Decimal(0),
        )
    deal = deal.quantize(_RATE_STEP)
    return Exchange(base, (sold, paid), (bought, came), unit, quote, deal, day_rate, rate_day, difference)


@dataclass(frozen=True)
class RefundSide:
    """The other end of a refund, as it is booked now."""

    transaction_id: UUID
    day: date
    memo: str
    amount: Decimal  # what it moved, without a sign
    currency: str


@dataclass(frozen=True)
class Refunds:
    refund_of: RefundSide | None  # of a refund: the purchase that it gives back
    refunded_by: list[RefundSide]  # of a purchase


async def _subject_transactions(user_id: UUID) -> dict[str, UUID]:
    """The transaction of each movement, by what it is kept under."""
    read = await _read(user_id)
    query = select(ResolutionRow).where(ResolutionRow.user_id == user_id)
    async with session() as db:
        resolved = list(await db.scalars(query))
    found = {read.subjects[of.row_id]: of.transaction_id for of in resolved if of.row_id in read.subjects}
    return found | {note_subject(of.typed_id): of.transaction_id for of in resolved if of.typed_id}


async def _moved(user_id: UUID, transaction_id: UUID) -> tuple[ledger.Transaction, ledger.Moved]:
    found = await ledger.transaction(user_id, transaction_id)
    accounts = {of.id: of for of in await ledger.accounts(user_id)}
    return found, ledger.moved([line for part in found.parts for line in part.lines], accounts)


async def _refund_side(user_id: UUID, transaction_id: UUID) -> RefundSide | None:
    """None: the books have it no more, or it moves no money, as one that was struck out."""
    try:
        found, moved = await _moved(user_id, transaction_id)
    except NotFound:
        return None
    for currency, amount in moved.amounts.items():
        return RefundSide(found.id, found.day, found.memo, abs(amount), currency)
    return None


async def refunds(user_id: UUID, transaction_id: UUID) -> Refunds:
    """What a person linked as given back by this transaction, and what gave this one back."""
    mine = await _subjects_of(user_id, transaction_id)
    links = [of for of in await words.holding(user_id) if of.aspect is Aspect.REFUND]
    if not links:
        return Refunds(None, [])
    known = await _subject_transactions(user_id)

    def at(subject: str) -> UUID | None:  # a note of its own is the transaction that it is named by
        return known.get(subject) or (UUID(subject.removeprefix("note ")) if subject.startswith("note ") else None)

    purchases = {at(of.value) for of in links if of.subject in mine} - {None, transaction_id}
    given_back = {at(of.subject) for of in links if of.value in mine} - {None, transaction_id}
    of_it = [side for each in purchases if (side := await _refund_side(user_id, each))]
    by = [side for each in given_back if (side := await _refund_side(user_id, each))]
    return Refunds(next(iter(of_it), None), sorted(by, key=lambda of: (of.day, str(of.transaction_id))))


async def _root(user_id: UUID, transaction_id: UUID) -> str:
    """What the first movement of a transaction is kept under: its own note, else one that was not put into it."""
    of_subject = await _subjects_of(user_id, transaction_id)
    if not of_subject:
        raise Invalid("This transaction rests on no row of a file and no note")
    if note_subject(transaction_id) in of_subject:
        return note_subject(transaction_id)
    joins = await _joins(user_id)
    return next((key for key in of_subject if key not in joins), next(iter(of_subject)))


async def _bought_as(user_id: UUID, purchase: ledger.Transaction) -> tuple[Category, str | None] | None:
    """The one category of spending of a purchase, with the account of its own where it has one."""
    accounts = {of.id: of for of in await ledger.accounts(user_id)}
    found = set()
    for part in purchase.parts:
        for line in part.lines:
            of = accounts[line.account_id]
            if of.type is ledger.AccountType.EXPENSE and line.category and line.category != Category.TO_CONFIRM:
                category = Category(line.category)
                found.add((category, None if of.name == CATEGORIES[category].account else of.name))
    return found.pop() if len(found) == 1 else None


async def link_refund(user_id: UUID, transaction_id: UUID, purchase_id: UUID | None) -> None:
    """Say which purchase a refund gives back; `None`: none that is known. The refund is then booked under the category
    of the purchase, where that has one. The link and the category are one act: taking it back takes both."""
    if purchase_id == transaction_id:
        raise Invalid("A transaction is no refund of itself")
    found, moved = await _moved(user_id, transaction_id)
    if purchase_id is not None:
        purchase, paid = await _moved(user_id, purchase_id)
        if moved.transfer or not any(amount > 0 for amount in moved.amounts.values()):
            raise Invalid("A refund is money that came back")
        if paid.transfer or not any(amount < 0 for amount in paid.amounts.values()):
            raise Invalid("A purchase is money that was paid out")
    mine = await _subjects_of(user_id, found.id)
    for act in {of.act for of in await words.holding(user_id) if of.aspect is Aspect.REFUND and of.subject in mine}:
        await undo(user_id, transaction_id, act, with_later=True)
    if purchase_id is None:
        return
    link = New(await _root(user_id, transaction_id), Aspect.REFUND, await _root(user_id, purchase_id))
    if (bought := await _bought_as(user_id, purchase)) is None:
        await _add(user_id, transaction_id, [link])
        return
    category, account = bought
    notes = await _noted_of(user_id, transaction_id, None)
    rows, _ = await _rows(user_id, transaction_id, None, or_none=True)
    value = {"category": category.value, "account": account}
    on_notes = [New(note_subject(of.id), Aspect.CATEGORY, value) for of in notes]
    answers = [Answer(row.id, category, False, account) for row in rows]
    await say(user_id, answers, transaction_id=transaction_id, also=[link, *on_notes])
