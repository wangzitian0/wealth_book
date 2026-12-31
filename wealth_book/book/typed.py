"""What a person types: entries of the journal, and what is known of an account that they spoke of.

Each is a record of its own and one more source of the books. No row of a file is changed by it, and the books are
worked out from both. A voided entry stays, with why, and is in no report. A draft is in none until it is posted.
"""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import ForeignKey, Numeric, String, UniqueConstraint, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from wealth_book.ledger import AccountType, Direction
from wealth_book.platform.database import Base, IdMixin, OwnedMixin


class TypedEntry(IdMixin, OwnedMixin, Base):
    __tablename__ = "typed_entries"

    day: Mapped[date]
    memo: Mapped[str]
    base_currency: Mapped[str] = mapped_column(String(3))  # of the rates that the person typed
    void_reason: Mapped[str | None]  # None: it is in the books, unless it is a draft
    draft: Mapped[bool] = mapped_column(default=False)  # True: it waits for the person to post it
    month_only: Mapped[bool] = mapped_column(default=False)  # the person knows the month alone: `day` is its last


class TypedLine(IdMixin, Base):
    __tablename__ = "typed_lines"

    entry_id: Mapped[UUID] = mapped_column(ForeignKey("typed_entries.id", ondelete="CASCADE"), index=True)
    position: Mapped[int]
    account_id: Mapped[UUID]  # as the account was when it was first spoken of
    direction: Mapped[str]
    amount: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    currency: Mapped[str] = mapped_column(String(3))
    rate: Mapped[Decimal | None] = mapped_column(Numeric(19, 6))


class NotedTotal(IdMixin, OwnedMixin, Base):
    """What a person says an account changed by over a month or months, without saying of what."""

    __tablename__ = "noted_totals"

    account_id: Mapped[UUID]  # as the account was when it was spoken of
    first_day: Mapped[date]  # of the first month
    last_day: Mapped[date]  # of the last one
    change: Mapped[Decimal] = mapped_column(Numeric(19, 4))  # of what it held, or of what was owed on it
    currency: Mapped[str] = mapped_column(String(3))
    void_reason: Mapped[str | None]  # None: it holds


class AccountWord(IdMixin, OwnedMixin, Base):
    """An account that a person spoke of. It says what the account is when no file gives rise to it, and what the
    person said of it."""

    __tablename__ = "account_words"
    __table_args__ = (UniqueConstraint("user_id", "account_id"),)

    account_id: Mapped[UUID]
    made: Mapped[bool]  # a person made it: it is there with nothing on it
    type: Mapped[str]
    currency: Mapped[str] = mapped_column(String(3))
    known_as: Mapped[str]  # its name when it was first spoken of
    name: Mapped[str | None]  # the name that a person gave it
    nature: Mapped[str | None]
    category: Mapped[str | None]
    kind: Mapped[str | None]  # what a person said it is
    suggested_kind: Mapped[str | None]  # what the model says it is: it holds while nobody else says one
    parent_id: Mapped[UUID | None]
    code: Mapped[str | None]
    description: Mapped[str | None]
    active: Mapped[bool | None]  # None: the person said nothing of it
    file_id: Mapped[UUID | None]  # a file of it, by which it is found again when a later file gives it another id
    asset_kind: Mapped[str | None]  # of a thing that a person added: a car, money lent


@dataclass(frozen=True)
class HandLine:
    account_id: UUID
    direction: Direction
    amount: Decimal
    currency: str
    rate: Decimal | None = None


@dataclass(frozen=True)
class Hand:
    """One entry that a person typed."""

    id: UUID
    day: date
    memo: str
    base_currency: str
    lines: tuple[HandLine, ...]
    void_reason: str | None = None
    month_only: bool = False


@dataclass(frozen=True)
class Total:
    """What a person noted an account changed by over a month or months."""

    id: UUID
    account_id: UUID
    first_day: date
    last_day: date
    change: Decimal
    currency: str


@dataclass(frozen=True)
class Known:
    """An account that a person spoke of."""

    account_id: UUID
    made: bool
    type: AccountType
    currency: str
    known_as: str
    nature: str | None
    category: str | None
    file_id: UUID | None
    name: str | None  # as the person named it
    kind: str | None  # as the person said what it is
    parent_id: UUID | None
    code: str | None = None
    description: str | None = None
    active: bool | None = None
    suggested_kind: str | None = None


@dataclass(frozen=True)
class Typed:
    entries: Sequence[Hand] = ()  # those that are in the books
    known: Sequence[Known] = ()
    used: frozenset[UUID] = frozenset()  # the accounts that an entry of theirs names, voided ones too
    totals: Sequence[Total] = ()


async def hands(db: AsyncSession, user_id: UUID, *, voided: bool = False, drafts: bool = False) -> list[Hand]:
    """The entries that are in the books, or the voided ones, or the drafts, day by day."""
    state = TypedEntry.void_reason.is_not(None) if voided else TypedEntry.void_reason.is_(None)
    of_user = select(TypedEntry).where(TypedEntry.user_id == user_id, state, TypedEntry.draft.is_(drafts))
    of_user = of_user.order_by(TypedEntry.day, TypedEntry.id)
    found = list(await db.scalars(of_user))
    lines: defaultdict[UUID, list[HandLine]] = defaultdict(list)
    of_these = select(TypedLine).where(TypedLine.entry_id.in_([entry.id for entry in found]))
    for row in await db.scalars(of_these.order_by(TypedLine.position)):
        lines[row.entry_id].append(
            HandLine(row.account_id, Direction(row.direction), row.amount, row.currency, row.rate)
        )
    return [
        Hand(of.id, of.day, of.memo, of.base_currency, tuple(lines[of.id]), of.void_reason, of.month_only)
        for of in found
    ]


async def known(db: AsyncSession, user_id: UUID) -> list[Known]:
    query = select(AccountWord).where(AccountWord.user_id == user_id).order_by(AccountWord.account_id)
    return [
        Known(
            of.account_id,
            of.made,
            AccountType(of.type),
            of.currency,
            of.known_as,
            of.nature,
            of.category,
            of.file_id,
            of.name,
            of.kind,
            of.parent_id,
            of.code,
            of.description,
            of.active,
            of.suggested_kind,
        )
        for of in await db.scalars(query)
    ]


async def totals(db: AsyncSession, user_id: UUID) -> list[Total]:
    """The totals that hold, the earliest first."""
    of_user = select(NotedTotal).where(NotedTotal.user_id == user_id, NotedTotal.void_reason.is_(None))
    return [
        Total(of.id, of.account_id, of.first_day, of.last_day, of.change, of.currency)
        for of in await db.scalars(of_user.order_by(NotedTotal.first_day, NotedTotal.id))
    ]


async def load(db: AsyncSession, user_id: UUID) -> Typed:
    """What the books take from what a person typed."""
    of_user = select(TypedEntry.id).where(TypedEntry.user_id == user_id)
    used = set(await db.scalars(select(TypedLine.account_id).where(TypedLine.entry_id.in_(of_user)).distinct()))
    noted = await totals(db, user_id)
    used |= {of.account_id for of in noted}
    return Typed(await hands(db, user_id), await known(db, user_id), frozenset(used), noted)
