"""A purge: nothing that was read from a file stays. The one place where records are removed and not added to.

The books first work out without the file. Then what history, words and accounts keep of it is removed. What another
file of the user says too stays: it is that file's. The file and its bytes go last, by `extraction`, so that a purge
that stopped halfway can be asked for again.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select

from wealth_book import extraction, ledger
from wealth_book.book import typed, words
from wealth_book.book.books import FileAccountRow, _can_be_booked, _first_read, _subjects, rebuild
from wealth_book.book.resolution import Row, payer
from wealth_book.book.words import Said
from wealth_book.platform import files as store
from wealth_book.platform.database import session

# A chat or a package is removed whole and cannot be brought back, so only a long text of the file tells one: a shorter
# one, a payer name among them, is in too many others.
_SHORTEST = 8


@dataclass(frozen=True)
class Gone:
    """What tells a purged file in words that others wrote about the books."""

    needles: frozenset[str]

    def mentions(self, text: str) -> bool:
        folded = text.casefold()
        return any(needle in folded for needle in self.needles)


@dataclass(frozen=True)
class _Says:
    """What the files of one side say: what words are kept under, the payers, and their texts."""

    subjects: frozenset[str]
    payers: frozenset[str]
    texts: frozenset[str]


def _says(of_files: Sequence[list[list[extraction.RowState]]]) -> _Says:
    subjects, payers, texts = set[str](), set[str](), set[str]()

    def booked(found: Sequence[extraction.RowState]) -> list[Row]:
        return [
            Row(of.id, of.file_id, of.account_id, of.date, of.direction == "in", of.amount, of.currency, of.text,
                position=of.position)
            for of in found
            if _can_be_booked(of)
        ]  # fmt: skip

    for readings in of_files:
        *earlier, latest = readings
        first = _first_read(latest, {latest[0].file_id: earlier}) if earlier else {}
        subjects.update(_subjects(booked(latest), first).values())
        for reading in readings:
            subjects.update(_subjects(booked(reading), {}).values())
            for of in reading:
                texts.update(filter(None, (of.text, of.memo, of.party)))
                payers.update(filter(None, (payer(of.text), payer(of.party))))
    return _Says(frozenset(subjects), frozenset(payers), frozenset(texts))


def _on(of: Said, subjects: frozenset[str], payers: frozenset[str], file_id: UUID) -> bool:
    """Whether a word is kept under, or names, something that only the purged file says."""
    subject, value = of.subject, of.value
    way, _, name = subject.removeprefix("said ").partition(" ")
    if subject in subjects or (way in ("in", "out") and name in payers):
        return True
    if subject.startswith("pair "):
        return subject.split(" ", 2)[2] in subjects
    if subject.startswith("same "):
        return any(each in subjects for each in subject.removeprefix("same ").split("\n"))
    if subject.startswith("tag "):
        ends = [*subjects, *(f"payer {way} {name}" for name in payers for way in ("in", "out"))]
        return any(subject.endswith(f" {end}") for end in ends)
    if subject.startswith(f"filed {file_id}|"):
        return True
    if isinstance(value, str):  # put into the transaction of another movement
        return value in subjects
    if isinstance(value, dict):  # a remark, or what the model judged of a record and a line
        named = (value.get("of"), value.get("line"), str(value.get("record", "")).removeprefix("receipt "))
        return any(each in subjects for each in named)
    return False


def _on_transaction(of: Said, gone: set[UUID]) -> bool:
    """Whether a word is of a transaction that is no more: what the model says of one can quote its text."""
    named = [of.subject]
    if isinstance(of.value, dict):
        named += [str(of.value.get("line", "")), str(of.value.get("record", ""))]
    return any(str(key) in each for key in gone for each in named)


async def _keep_accounts_said(db, user_id: UUID, file_id: UUID) -> None:
    """An account that a person spoke of and that was found by this file: it is found by another file of it, or stays
    without the file's name for it where the person typed on it, or goes."""
    used = (await typed.load(db, user_id)).used
    query = select(typed.AccountWord).where(typed.AccountWord.user_id == user_id, typed.AccountWord.file_id == file_id)
    for of in await db.scalars(query):
        others = select(FileAccountRow.file_id).where(
            FileAccountRow.account_id == of.account_id, FileAccountRow.file_id != file_id
        )
        if other := await db.scalar(others.limit(1)):
            of.file_id = other
        elif of.made or of.account_id in used:
            of.file_id = None
            of.known_as = of.known_as if of.made else "Removed account"
        else:
            await db.delete(of)


async def purge(user_id: UUID, file_id: UUID) -> Gone:
    """Take out of the books all that was read from a file. It says what tells the file, for those who wrote about the
    books; the caller then has `extraction` remove the file."""
    name = await extraction.set_aside(user_id, file_id)
    everything = await extraction.everything_read(user_id)
    goes = _says([everything.rows[file_id]] if file_id in everything.rows else [])
    stays = _says([of for key, of in everything.rows.items() if key != file_id])
    subjects, payers = goes.subjects - stays.subjects, goes.payers - stays.payers
    for remark in await words.every_remark(user_id):
        if remark.get("key") and remark["of"] in subjects:
            await store.delete(remark["key"])
    async with session() as db:
        await _keep_accounts_said(db, user_id, file_id)
        await words.forget(db, user_id, lambda of: _on(of, subjects, payers, file_id))
    await rebuild(user_id, "file purged")
    rows = [of.id for reading in everything.rows.get(file_id, []) for of in reading]
    sources = [*rows, *everything.accounts.get(file_id, ())]
    async with session() as db:
        transactions, accounts = await ledger.forget(db, user_id, file_id, sources)
        await words.forget(db, user_id, lambda of: _on_transaction(of, transactions))

    stored = [path for path, _ in await extraction.stored_files(user_id) if str(file_id) not in path]
    others = [path.split("/", 2)[2] for path in stored]
    kept = [each.casefold() for each in (*stays.texts, *others, *(of.name for of in await ledger.accounts(user_id)))]
    texts = {
        each.casefold()
        for each in (name, *accounts, *goes.texts)
        if len(each) >= _SHORTEST and not any(each.casefold() in other for other in kept)
    }
    ids = {str(each) for each in (file_id, *sources, *transactions)}
    return Gone(frozenset(texts | ids))
