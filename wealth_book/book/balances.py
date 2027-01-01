"""The balances that one account number keeps: what each statement called one, and what a person says of it.

The books sort the files (`accounts`) and find what a later statement leaves out (`omitted`). Here a person reads why,
and says: the name is of that balance or of another one; the balance that is left out is still there or closed. Each
answer is a word, so it can be taken back, and no line of a statement changes.
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select

from wealth_book import extraction
from wealth_book.book import books, words
from wealth_book.book.words import Aspect, New
from wealth_book.extraction.table import name_key
from wealth_book.platform.database import session
from wealth_book.platform.errors import Invalid, NotFound

# Filed there because the balances say so, though the name does not: a person is asked.
ASKED = ("continues", "opens")


@dataclass(frozen=True)
class OnStatement:
    """What one statement called a balance, and on what basis it was filed there."""

    file_id: UUID
    name: str  # as written; empty where the statement names none
    how: str  # "name", "only", "continues", "new", "opens", or what a person said: "same" or "apart"
    end: date | None  # the last day that the statement shows of it


@dataclass(frozen=True)
class LeftOut:
    """A later statement of the number does not list the balance."""

    balance: Decimal
    listed_until: date
    statement_end: date
    file_id: UUID
    state: str  # "ask", "still" or "closed"
    by_total: bool  # the total of the statement says so, and there is nothing to answer


@dataclass(frozen=True)
class Balance:
    holder_id: UUID  # the same for the balances of one number
    currency: str
    statements: tuple[OnStatement, ...]  # the latest first
    left_out: LeftOut | None


async def left_out(user_id: UUID) -> dict[UUID, LeftOut]:
    """By each balance that a later statement of its number leaves out: the last time, where it did so twice."""
    query = select(books.OmittedRow).where(books.OmittedRow.user_id == user_id)
    async with session() as db:
        gone = await db.scalars(query.order_by(books.OmittedRow.listed_until))
        return {
            of.account_id: LeftOut(
                of.balance, of.listed_until, of.statement_end, of.file_id, of.state, by_total=of.by_total
            )
            for of in gone
        }


async def balances(user_id: UUID) -> dict[UUID, Balance]:
    """By each own account that files are of."""
    async with session() as db:
        filed = list(await db.scalars(select(books.FileAccountRow).where(books.FileAccountRow.user_id == user_id)))
    ends = {header.account_id: header.end for header in await extraction.headers(user_id)}
    of_account: defaultdict[UUID, list] = defaultdict(list)
    for row in filed:
        of_account[row.account_id].append(row)
    gone = await left_out(user_id)
    found = {}
    for account_id, rows in of_account.items():
        statements = sorted(
            (OnStatement(row.file_id, row.name, row.how, ends.get(row.reading_account_id)) for row in rows),
            key=lambda of: (of.end or date.min, str(of.file_id)),
            reverse=True,
        )
        found[account_id] = Balance(rows[0].holder_id, rows[0].currency, tuple(statements), gone.get(account_id))
    return found


async def stated_by_files(user_id: UUID) -> set[UUID]:
    """The own accounts of which a file says a balance."""
    said = await extraction.with_balances(user_id)
    query = select(books.FileAccountRow.account_id).where(
        books.FileAccountRow.user_id == user_id, books.FileAccountRow.reading_account_id.in_(said)
    )
    async with session() as db:
        return set(await db.scalars(query))


async def answer_omitted(user_id: UUID, account_id: UUID, answer: str | None) -> None:
    """Say of a balance that a later statement leaves out: "still" there, or "closed". None takes it back."""
    if (found := (await left_out(user_id)).get(account_id)) is None:
        raise NotFound("No statement leaves out an account of yours with this id")
    if found.by_total:
        raise Invalid("The total that the statement prints says this")
    async with session() as db:
        await words.add(db, user_id, [New(f"account {account_id}", Aspect.OMITTED, answer)], by_person=True)
    await books.rebuild(user_id, "account")


async def answer_filing(user_id: UUID, account_id: UUID, name: str, answer: str | None) -> None:
    """Say of a name that statements give a balance of this account: it is the "same" balance as the one that it was
    filed with, or "apart", a balance of its own. None takes it back."""
    query = select(books.FileAccountRow).where(books.FileAccountRow.user_id == user_id)
    async with session() as db:
        rows = list(await db.scalars(query.where(books.FileAccountRow.account_id == account_id)))
    key = name_key(name)
    of_name = [row for row in rows if key and name_key(row.name) == key]
    if not of_name:
        raise NotFound("No statement gives an account of yours with this id that name")
    subjects = sorted({f"filed {row.file_id}|{row.currency}|{key}" for row in of_name})
    async with session() as db:
        await words.add(db, user_id, [New(of, Aspect.FILED, answer) for of in subjects], by_person=True)
    await books.rebuild(user_id, "account")
