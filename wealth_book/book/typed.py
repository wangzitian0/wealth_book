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

from wealth_book.ledger import AccountType, CashFlowType, Direction
from wealth_book.platform.database import Base, IdMixin, OwnedMixin


class TypedEntry(IdMixin, OwnedMixin, Base):
    __tablename__ = "typed_entries"

    day: Mapped[date]
    memo: Mapped[str]
    base_currency: Mapped[str] = mapped_column(String(3))  # of the rates that the person typed
    void_reason: Mapped[str | None]  # None: it is in the books, unless it is a draft
    draft: Mapped[bool] = mapped_column(default=False)  # True: it waits for the person to post it


class TypedLine(IdMixin, Base):
    __tablename__ = "typed_lines"

    entry_id: Mapped[UUID] = mapped_column(ForeignKey("typed_entries.id", ondelete="CASCADE"), index=True)
    position: Mapped[int]
    account_id: Mapped[UUID]  # as the account was when it was first spoken of
    direction: Mapped[str]
    amount: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    currency: Mapped[str] = mapped_column(String(3))
    rate: Mapped[Decimal | None] = mapped_column(Numeric(19, 6))
    cash_flow_type: Mapped[str | None]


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


@dataclass(frozen=True)
class HandLine:
    account_id: UUID
    direction: Direction
    amount: Decimal
    currency: str
    rate: Decimal | None = None
    cash_flow_type: CashFlowType | None = None


@dataclass(frozen=True)
class Hand:
    """One entry that a person typed."""

    id: UUID
    day: date
    memo: str
    base_currency: str
    lines: tuple[HandLine, ...]
    void_reason: str | None = None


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


async def hands(db: AsyncSession, user_id: UUID, *, voided: bool = False, drafts: bool = False) -> list[Hand]:
    """The entries that are in the books, or the voided ones, or the drafts, day by day."""
    state = TypedEntry.void_reason.is_not(None) if voided else TypedEntry.void_reason.is_(None)
    of_user = select(TypedEntry).where(TypedEntry.user_id == user_id, state, TypedEntry.draft.is_(drafts))
    of_user = of_user.order_by(TypedEntry.day, TypedEntry.id)
    found = list(await db.scalars(of_user))
    lines: defaultdict[UUID, list[HandLine]] = defaultdict(list)
    of_these = select(TypedLine).where(TypedLine.entry_id.in_([entry.id for entry in found]))
    for row in await db.scalars(of_these.order_by(TypedLine.position)):
        said = None if row.cash_flow_type is None else CashFlowType(row.cash_flow_type)
        lines[row.entry_id].append(
            HandLine(row.account_id, Direction(row.direction), row.amount, row.currency, row.rate, said)
        )
    return [Hand(of.id, of.day, of.memo, of.base_currency, tuple(lines[of.id]), of.void_reason) for of in found]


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


async def load(db: AsyncSession, user_id: UUID) -> Typed:
    """What the books take from what a person typed."""
    of_user = select(TypedEntry.id).where(TypedEntry.user_id == user_id)
    used = await db.scalars(select(TypedLine.account_id).where(TypedLine.entry_id.in_(of_user)).distinct())
    return Typed(await hands(db, user_id), await known(db, user_id), frozenset(used))
