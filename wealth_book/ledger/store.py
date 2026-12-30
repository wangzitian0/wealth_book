"""The three tables of the ledger, how they are written and how they are added up.

The entries of a user are derived, so they are replaced as a whole and never repaired.
"""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import date
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from sqlalchemy import ForeignKey, Numeric, String, delete, insert, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from wealth_book.money import to_money
from wealth_book.platform.database import Base, IdMixin, OwnedMixin, session
from wealth_book.platform.errors import Invalid

_TOLERANCE = Decimal("0.01")


class AccountType(StrEnum):
    ASSET = "asset"
    LIABILITY = "liability"
    EQUITY = "equity"
    INCOME = "income"
    EXPENSE = "expense"


class Nature(StrEnum):
    """What an account is, where its type does not say enough. `IN_TRANSIT`, `OUTSIDE` and `OPENING` are of the books
    alone; a person can say each of the others of an account of its type."""

    # Of an asset.
    BANK = "bank"
    INVESTMENT = "investment"  # listed shares, ETFs and bonds
    FUND = "fund"
    RESTRICTED_COMPENSATION = "restricted_compensation"  # shares or options that an employer gave as pay
    PROPERTY = "property"  # that the person uses
    INVESTMENT_PROPERTY = "investment_property"
    RETIREMENT_AND_INSURANCE = "retirement_and_insurance"
    RECEIVABLE = "receivable"
    OTHER_ASSET = "other_asset"
    TAX_RECEIVABLE = "tax_receivable"
    IN_TRANSIT = "in_transit"  # left one own account and not yet seen on the other
    OUTSIDE = "outside"  # with own accounts that have no statements here
    # Of a liability.
    CARD = "card"
    LOAN = "loan"  # not secured on property
    MORTGAGE = "mortgage"
    TAX_PAYABLE = "tax_payable"
    OTHER_LIABILITY = "other_liability"
    # Of equity.
    OWNER_EQUITY = "owner_equity"
    OPENING = "opening"  # of equity: the other side of a balance that is stated, not of money that moved
    # Of income.
    OPERATING_INCOME = "operating_income"
    INTEREST_INCOME = "interest_income"
    DIVIDEND_INCOME = "dividend_income"
    INVESTMENT_GAIN = "investment_gain"
    FX_GAIN = "fx_gain"
    # Of an expense.
    OPERATING_EXPENSE = "operating_expense"
    INTEREST_EXPENSE = "interest_expense"
    INVESTMENT_FEE = "investment_fee"
    WITHHOLDING_TAX = "withholding_tax"
    INVESTMENT_LOSS = "investment_loss"
    FX_LOSS = "fx_loss"


#: An account of one of these holds securities that trade or are sold back: what a trade or a broker's list is of.
SECURITIES = (Nature.INVESTMENT, Nature.FUND)


class CashFlowType(StrEnum):
    """What a person says the cash was that moved against a typed line."""

    INVESTMENT_TRADE = "INVESTMENT_TRADE"
    LOAN_PRINCIPAL = "LOAN_PRINCIPAL"
    CARD_REPAYMENT = "CARD_REPAYMENT"
    SETTLEMENT = "SETTLEMENT"  # money owed to or by the person, collected or paid


class Direction(StrEnum):
    DEBIT = "debit"
    CREDIT = "credit"


_GROWS_WITH_DEBITS = (AccountType.ASSET, AccountType.EXPENSE)


@dataclass(frozen=True)
class Account:
    id: UUID
    type: AccountType
    nature: Nature | None
    name: str
    currency: str
    confirmed: bool  # False: what is on it is to confirm
    category: str | None = None  # of the categories that the account is of, if any
    parent_id: UUID | None = None  # the account that a person put it under
    code: str | None = None  # a short label of the person's own chart of accounts
    description: str | None = None
    active: bool = True  # False: the person deactivated it, so it is not offered for anything new


@dataclass(frozen=True)
class Line:
    account_id: UUID
    direction: Direction
    amount: Decimal  # without a sign
    currency: str
    rate: Decimal | None = None  # to the base currency; None in the base currency, and where no rate is stored
    category: str | None = None
    cash_flow_type: CashFlowType | None = None  # only a person says it, of a line that they type


@dataclass(frozen=True)
class Entry:
    id: UUID
    day: date
    memo: str
    source_id: UUID  # the source row, or the account of a reading that prints the balance
    base_currency: str
    lines: tuple[Line, ...]
    # The days that no file covers, where money that no row explains moved in them.
    gap_from: date | None = None
    gap_to: date | None = None
    typed: bool = False  # True: a person typed it, and `id` is that of their record


@dataclass(frozen=True)
class Balance:
    """Of one account in one currency, above zero on the side by which its type grows."""

    account_id: UUID
    currency: str
    amount: Decimal
    base_amount: Decimal | None  # None where a line has no rate


class AccountRow(OwnedMixin, Base):
    __tablename__ = "accounts"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    type: Mapped[str]
    nature: Mapped[str | None]
    name: Mapped[str]
    currency: Mapped[str] = mapped_column(String(3))
    confirmed: Mapped[bool]
    category: Mapped[str | None]
    parent_id: Mapped[UUID | None]
    code: Mapped[str | None]
    description: Mapped[str | None]
    active: Mapped[bool]


class EntryRow(OwnedMixin, Base):
    __tablename__ = "journal_entries"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    day: Mapped[date]
    memo: Mapped[str]
    source_id: Mapped[UUID]
    base_currency: Mapped[str] = mapped_column(String(3))
    gap_from: Mapped[date | None]
    gap_to: Mapped[date | None]
    typed: Mapped[bool]


class LineRow(IdMixin, Base):
    __tablename__ = "journal_lines"

    entry_id: Mapped[UUID] = mapped_column(ForeignKey("journal_entries.id", ondelete="CASCADE"), index=True)
    position: Mapped[int]
    account_id: Mapped[UUID] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), index=True)
    direction: Mapped[str]
    amount: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    currency: Mapped[str] = mapped_column(String(3))
    rate: Mapped[Decimal | None] = mapped_column(Numeric(19, 6))
    category: Mapped[str | None]
    cash_flow_type: Mapped[str | None]


def sign(line: Line, kind: AccountType) -> int:
    """+1 where the line makes the balance of an account of this type grow, -1 where it makes it shrink."""
    return 1 if (line.direction is Direction.DEBIT) == (kind in _GROWS_WITH_DEBITS) else -1


def base_amount(line: Line, base: str) -> Decimal | None:
    if line.currency == base:
        return line.amount
    return None if line.rate is None else to_money(line.amount * line.rate)


def differences(entry: Entry) -> dict[str, Decimal]:
    """What the debits exceed the credits by: in the base currency, and in its own currency for a line that has no
    rate."""
    sums: defaultdict[str, Decimal] = defaultdict(Decimal)
    for line in entry.lines:
        value = base_amount(line, entry.base_currency)
        unit, value = (line.currency, to_money(line.amount)) if value is None else (entry.base_currency, value)
        sums[unit] += value if line.direction is Direction.DEBIT else -value
    return dict(sums)


def balanced(entry: Entry) -> bool:
    return all(abs(difference) <= _TOLERANCE for difference in differences(entry).values())


def _check(entry: Entry) -> None:
    if not balanced(entry):
        raise Invalid(f"The debits and credits of the entry of {entry.day} differ")


async def replace(db: AsyncSession, user_id: UUID, new_accounts: Sequence[Account], new: Sequence[Entry]) -> None:
    """Make these the accounts and entries of the user. An entry that does not balance is refused, and nothing changes."""
    for entry in new:
        _check(entry)
    await db.execute(delete(EntryRow).where(EntryRow.user_id == user_id))
    await db.execute(delete(AccountRow).where(AccountRow.user_id == user_id))
    if new_accounts:
        await db.execute(insert(AccountRow), [{**asdict(account), "user_id": user_id} for account in new_accounts])
    if not new:
        return
    await db.execute(
        insert(EntryRow),
        [
            {
                "id": entry.id,
                "user_id": user_id,
                "day": entry.day,
                "memo": entry.memo,
                "source_id": entry.source_id,
                "base_currency": entry.base_currency,
                "gap_from": entry.gap_from,
                "gap_to": entry.gap_to,
                "typed": entry.typed,
            }
            for entry in new
        ],
    )
    await db.execute(
        insert(LineRow),
        [
            {**asdict(line), "entry_id": entry.id, "position": position}
            for entry in new
            for position, line in enumerate(entry.lines, start=1)
        ],
    )


def _line(row: LineRow) -> Line:
    said = None if row.cash_flow_type is None else CashFlowType(row.cash_flow_type)
    return Line(row.account_id, Direction(row.direction), row.amount, row.currency, row.rate, row.category, said)


def _account(row: AccountRow) -> Account:
    nature = None if row.nature is None else Nature(row.nature)
    return Account(
        id=row.id,
        type=AccountType(row.type),
        nature=nature,
        name=row.name,
        currency=row.currency,
        confirmed=row.confirmed,
        category=row.category,
        parent_id=row.parent_id,
        code=row.code,
        description=row.description,
        active=row.active,
    )


def _entry(row: EntryRow, lines: Sequence[Line]) -> Entry:
    return Entry(
        row.id, row.day, row.memo, row.source_id, row.base_currency, tuple(lines), row.gap_from, row.gap_to, row.typed
    )


async def accounts(user_id: UUID) -> list[Account]:
    query = select(AccountRow).where(AccountRow.user_id == user_id)
    async with session() as db:
        return [
            _account(row)
            for row in await db.scalars(query.order_by(AccountRow.type, AccountRow.name, AccountRow.currency))
        ]


async def entries(
    user_id: UUID,
    *,
    limit: int,
    offset: int,
    newest_first: bool = False,
    typed: bool | None = None,
    account_id: UUID | None = None,
) -> list[Entry]:
    """The entries of a user, day by day: all of them, or only those that are `typed` or are not, and with `account_id`
    only those that have a line on that account."""
    order = (EntryRow.day.desc(), EntryRow.id.desc()) if newest_first else (EntryRow.day, EntryRow.id)
    query = select(EntryRow).where(EntryRow.user_id == user_id).order_by(*order)
    if typed is not None:
        query = query.where(EntryRow.typed.is_(typed))
    if account_id is not None:
        query = query.where(EntryRow.id.in_(select(LineRow.entry_id).where(LineRow.account_id == account_id)))
    async with session() as db:
        found = list(await db.scalars(query.limit(limit).offset(offset)))
        lines: defaultdict[UUID, list[Line]] = defaultdict(list)
        of_these = select(LineRow).where(LineRow.entry_id.in_([entry.id for entry in found]))
        for row in await db.scalars(of_these.order_by(LineRow.position)):
            lines[row.entry_id].append(_line(row))
    return [_entry(row, lines[row.id]) for row in found]


async def journal(user_id: UUID, *, until: date) -> tuple[dict[UUID, Account], list[Entry]]:
    """Every entry of that day or earlier, day by day, and the accounts of the user.

    One statement reads the entries with the accounts of their lines, so books that are replaced meanwhile are not seen
    in halves. An account that no line of these days is on is listed too: it can hold securities or other accounts.
    """
    query = (
        select(EntryRow, LineRow, AccountRow)
        .join(LineRow, LineRow.entry_id == EntryRow.id)
        .join(AccountRow, AccountRow.id == LineRow.account_id)
        .where(EntryRow.user_id == user_id, EntryRow.day <= until)
        .order_by(EntryRow.day, EntryRow.id, LineRow.position)
    )
    found: dict[UUID, Account] = {}
    heads: dict[UUID, EntryRow] = {}
    lines: defaultdict[UUID, list[Line]] = defaultdict(list)
    async with session() as db:
        for head, line, account in await db.execute(query):
            heads[head.id] = head
            lines[head.id].append(_line(line))
            found[account.id] = _account(account)
        for row in await db.scalars(select(AccountRow).where(AccountRow.user_id == user_id)):
            found.setdefault(row.id, _account(row))
    return found, [_entry(head, lines[head.id]) for head in heads.values()]


async def balances(user_id: UUID, *, as_of: date | None = None) -> list[Balance]:
    """The balance of each account in each of its currencies, after every entry of that day or earlier."""
    query = (
        select(LineRow, EntryRow.base_currency, AccountRow.type)
        .join(EntryRow, EntryRow.id == LineRow.entry_id)
        .join(AccountRow, AccountRow.id == LineRow.account_id)
        .where(EntryRow.user_id == user_id)
    )
    if as_of is not None:
        query = query.where(EntryRow.day <= as_of)
    sums: dict[tuple[UUID, str], Decimal] = {}
    in_base: dict[tuple[UUID, str], Decimal | None] = {}
    async with session() as db:
        for row, base, kind in await db.execute(query):
            key = (row.account_id, row.currency)
            line, side = _line(row), sign(_line(row), AccountType(kind))
            sums[key] = sums.get(key, Decimal(0)) + side * row.amount
            value, so_far = base_amount(line, base), in_base.get(key, Decimal(0))
            in_base[key] = None if value is None or so_far is None else so_far + side * value
    return [
        Balance(account, currency, sums[account, currency], in_base[account, currency])
        for account, currency in sorted(sums, key=str)
    ]
