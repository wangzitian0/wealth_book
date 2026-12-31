"""What a person or the model says: of a payer, of a movement, of a transaction.

A word is added and never changed. The latest of its subject and aspect holds, and one that says nothing takes it back.
So what was said before is always there, and taking a change back is one more word.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import BigInteger, DateTime, Identity, delete, func, insert, or_, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from wealth_book.platform.database import Base, IdMixin, OwnedMixin, now, session


class Aspect(StrEnum):
    CATEGORY = "category"  # {"category": "DINING", "account": null or the name of one of its accounts}
    SPLIT = "split"  # [{"category": ..., "amount": "12.50", "account": ...}]: the money over several categories
    VOID = "void"  # true: the row is not real
    ALONE = "alone"  # true: the row is a movement of its own, whatever else says the same
    MERGE = "merge"  # "row ..." or "note <id>": its transaction is part of that of this other movement
    CASH = "cash"  # the id of the cash account that the money of the row went to
    REFUND = "refund"  # of a movement: "row ..." or "note <id>" of the purchase that it gives back
    COUNTERPARTY = "counterparty"  # of "note <id>": who is on the other side, as the person typed it
    AMOUNT = "amount"  # "12.50": what the row moved in truth
    # Of "note <id>": {"from": the id of the account that the money was typed on, "to": the id of the one that it is of}
    ACCOUNT = "account"
    # Of "remark <uuid>": {"of": the movement, "kind": "receipt" or "remark", "text": ..., "amount": "12.50" or null}
    REMARK = "remark"
    DAY = "day"  # "2026-01-12": the day it moved in truth
    MERGED_ACCOUNT = "merged_account"  # of "account <id>": the id of the account that it is part of
    REVIEWED = "reviewed"  # of a transaction: the number of the state that the person has seen
    # Of a movement, a posting of a movement, or a payer in one group of labels: the ids of the labels, [] for none
    TAG = "tag"
    # Of a label: {"name": ..., "parent": id or null}; "several": true of a group that takes several
    TAG_NODE = "tag_node"
    # Of "pair <typed entry id> <movement subject>": true, the line is what the note says; false, it is not. Of
    # "trade <id> <entry id>": whether that movement of the books is the payment of the trade.
    PAIR = "pair"
    CATEGORY_NODE = "category_node"  # of "category node <uuid>": {"name": ..., "parent": ..., "category": ...}
    # The model's answer, of "judged <record> | <line>": {"record": ..., "line": ..., "same": bool}. Only it says these.
    JUDGED = "judged"
    # Of "filed <file id>|<currency>|<name>": "same", the name is of the balance that it goes on from, or "apart"
    FILED = "filed"
    OMITTED = "omitted"  # of "account <id>": "still" or "closed", where a later statement leaves it out


# The words that change what is booked of a row.
OF_ROW = (
    Aspect.CATEGORY,
    Aspect.SPLIT,
    Aspect.VOID,
    Aspect.ALONE,
    Aspect.MERGE,
    Aspect.AMOUNT,
    Aspect.DAY,
    Aspect.CASH,
    Aspect.REFUND,
)


class WordRow(IdMixin, OwnedMixin, Base):
    __tablename__ = "words"

    number: Mapped[int] = mapped_column(BigInteger, Identity(), unique=True)  # the order in which they were said
    subject: Mapped[str]  # of a movement "row ...", of a note "note <id>", of a payer "in NAME", "transaction <id>"
    aspect: Mapped[str]
    value: Mapped[Any] = mapped_column(JSONB(none_as_null=True), nullable=True)  # null: taken back
    by_person: Mapped[bool]
    reason: Mapped[str]
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    act: Mapped[UUID] = mapped_column(index=True)  # the words of one act are added, and taken back, together
    transaction_id: Mapped[UUID | None]  # the transaction that a person said it of, where they did it on one
    undoes: Mapped[int | None] = mapped_column(BigInteger)  # the number of the word that this one takes back


@dataclass(frozen=True)
class Said:
    id: UUID
    number: int
    subject: str
    aspect: Aspect
    value: Any  # None: taken back
    by_person: bool
    reason: str
    at: datetime
    act: UUID
    transaction_id: UUID | None
    undoes: int | None


@dataclass(frozen=True)
class New:
    subject: str
    aspect: Aspect
    value: Any
    reason: str = ""
    undoes: int | None = None


def _said(row: WordRow) -> Said:
    return Said(
        row.id,
        row.number,
        row.subject,
        Aspect(row.aspect),
        row.value,
        row.by_person,
        row.reason,
        row.at,
        row.act,
        row.transaction_id,
        row.undoes,
    )


async def holding(user_id: UUID) -> list[Said]:
    """What holds now: the latest word of each subject and aspect, where it says something."""
    query = select(WordRow).where(WordRow.user_id == user_id).distinct(WordRow.subject, WordRow.aspect)
    async with session() as db:
        found = await db.scalars(query.order_by(WordRow.subject, WordRow.aspect, WordRow.number.desc()))
        return [_said(row) for row in found if row.value is not None]


async def every_remark(user_id: UUID) -> list[dict]:
    """What every remark of a user holds, taken back or not, the first said first."""
    query = select(WordRow.value).where(WordRow.user_id == user_id, WordRow.aspect == Aspect.REMARK)
    async with session() as db:
        return [value for value in await db.scalars(query.order_by(WordRow.number)) if value is not None]


async def last_said(user_id: UUID, aspects: Sequence[Aspect]) -> dict[UUID, int]:
    """By transaction: the number of the latest word of these aspects that was said on it, taken back or not."""
    query = (
        select(WordRow.transaction_id, func.max(WordRow.number))
        .where(WordRow.user_id == user_id, WordRow.aspect.in_(aspects), WordRow.transaction_id.is_not(None))
        .group_by(WordRow.transaction_id)
    )
    async with session() as db:
        return dict((await db.execute(query)).tuples().all())


async def history(user_id: UUID, subjects: Sequence[str], transaction_id: UUID) -> list[Said]:
    """Every word of these subjects, every remark on them and every word said on this transaction, the first said
    first."""
    remarked = select(WordRow.subject).where(
        WordRow.user_id == user_id, WordRow.aspect == Aspect.REMARK, WordRow.value["of"].astext.in_(subjects)
    )
    of_it = or_(WordRow.subject.in_(subjects), WordRow.subject.in_(remarked), WordRow.transaction_id == transaction_id)
    query = select(WordRow).where(WordRow.user_id == user_id, of_it)
    async with session() as db:
        return [_said(row) for row in await db.scalars(query.order_by(WordRow.number))]


async def of_act(user_id: UUID, act: UUID) -> list[Said]:
    query = select(WordRow).where(WordRow.user_id == user_id, WordRow.act == act)
    async with session() as db:
        return [_said(row) for row in await db.scalars(query.order_by(WordRow.number))]


async def of_subjects(user_id: UUID, subjects: Sequence[str]) -> list[Said]:
    """Every word of these subjects, the first said first."""
    query = select(WordRow).where(WordRow.user_id == user_id, WordRow.subject.in_(subjects))
    async with session() as db:
        return [_said(row) for row in await db.scalars(query.order_by(WordRow.number))]


async def forget(db: AsyncSession, user_id: UUID, goes: Callable[[Said], bool]) -> list[Any]:
    """Remove for good every word of each subject and aspect of which one word `goes`: only a purge does. Gives the
    values that they had."""
    found = [_said(row) for row in await db.scalars(select(WordRow).where(WordRow.user_id == user_id))]
    keys = {(of.subject, of.aspect) for of in found if goes(of)}
    gone = [of for of in found if (of.subject, of.aspect) in keys]
    if gone:
        await db.execute(delete(WordRow).where(WordRow.id.in_([of.id for of in gone])))
    return [of.value for of in gone if of.value is not None]


def changes(holding: Sequence[Said], said: Sequence[New]) -> list[New]:
    """Those of the words that change what holds: what is so already needs no word."""
    now_so = {(of.subject, of.aspect): of.value for of in holding}
    found = []
    for of in said:
        if now_so.get((of.subject, of.aspect)) != of.value:
            now_so[of.subject, of.aspect] = of.value
            found.append(of)
    return found


async def add(
    db: AsyncSession,
    user_id: UUID,
    said: Sequence[New],
    *,
    by_person: bool,
    transaction_id: UUID | None = None,
    act: UUID | None = None,  # None: these words are an act of their own
) -> None:
    """Add the words of one act."""
    if not said:
        return
    at, act = now(), act or uuid4()
    await db.execute(
        insert(WordRow),
        [
            {
                "id": uuid4(),
                "user_id": user_id,
                "subject": of.subject,
                "aspect": of.aspect.value,
                "value": of.value,
                "by_person": by_person,
                "reason": of.reason,
                "at": at,
                "act": act,
                "transaction_id": transaction_id,
                "undoes": of.undoes,
            }
            for of in said
        ],
    )


def standing(said: Sequence[Said]) -> dict[tuple[str, Aspect], list[Said]]:
    """For each subject and aspect, the words that were not taken back, the first said first: the last of them holds,
    and taking it back leaves the one before. `said` is a whole history in its order."""
    found: dict[tuple[str, Aspect], list[Said]] = {}
    for of in said:
        stack = found.setdefault((of.subject, of.aspect), [])
        if of.undoes is None:
            stack.append(of)
        else:
            stack[:] = [each for each in stack if each.number != of.undoes]
    return found
