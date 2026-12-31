"""The tables of the ledger, how they are written and how they are added up.

A transaction is one real event and keeps its id while the books are worked out again. Nothing stored of it is rewritten:
a change appends a version, and a record says what made it.
"""

from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Numeric,
    String,
    UniqueConstraint,
    and_,
    delete,
    func,
    insert,
    or_,
    select,
    update,
)
from sqlalchemy.dialects.postgresql import insert as upsert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from wealth_book.ledger.matching import Candidate, Evidence, match
from wealth_book.money import to_money
from wealth_book.platform.database import Base, IdMixin, OwnedMixin, now, session
from wealth_book.platform.errors import Invalid, NotFound

_TOLERANCE = Decimal("0.01")
_AMOUNT = Numeric(19, 4)
_RATE = Numeric(19, 6)


class AccountType(StrEnum):
    ASSET = "asset"
    LIABILITY = "liability"
    EQUITY = "equity"
    INCOME = "income"
    EXPENSE = "expense"


class Nature(StrEnum):
    """What an account is, where its type does not say enough. `IN_TRANSIT`, `OUTSIDE`, `OPENING` and `UNEXPLAINED`
    are of the books alone; a person can say each of the others of an account of its type."""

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
    UNEXPLAINED = "unexplained"  # what no record says of a change of a balance or a holding; also negative


#: An account of one of these holds securities that trade or are sold back: what a trade or a broker's list is of.
SECURITIES = (Nature.INVESTMENT, Nature.FUND)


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
    # None: that of the transaction. Only the second side of a transfer between own accounts has others.
    day: date | None = None
    memo: str | None = None
    source_id: UUID | None = None


@dataclass(frozen=True)
class Entry:
    """A transaction as it is booked, or one side of it: every line that is read back is of the day of its entry. Only a
    transfer between own accounts has two sides."""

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
    evidence: tuple[Evidence, ...] = ()  # given when the entry is booked, not read back with it

    @property
    def part(self) -> tuple[UUID, date, UUID]:
        """What tells this entry from every other that is read back: two sides of a transfer have one id."""
        return self.id, self.day, self.source_id


@dataclass(frozen=True)
class Version:
    """One state that a transaction had."""

    number: int
    at: datetime
    cause: str
    gone: bool  # the books had it no more from then on
    lines: tuple[Line, ...] = ()  # as they stood then
    base_currency: str = ""


@dataclass(frozen=True)
class Transaction:
    """A transaction as it is now, with what it rests on and what made each of its states."""

    id: UUID
    day: date
    memo: str
    typed: bool
    parts: Sequence[Entry]  # one for each day; none when the books have it no more
    evidence: Sequence[Evidence]
    history: Sequence[Version]
    successor_id: UUID | None  # the transaction that what it rested on went to


class AccountRow(OwnedMixin, Base):
    """An account of the books. One that nothing gives rise to now stays for the lines of earlier versions."""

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
    listed: Mapped[bool]  # False: the books have it no more


class AuditRow(IdMixin, OwnedMixin, Base):
    """What made the versions of one booking."""

    __tablename__ = "audits"

    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    cause: Mapped[str]


class TransactionRow(OwnedMixin, Base):
    __tablename__ = "transactions"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class VersionRow(IdMixin, OwnedMixin, Base):
    __tablename__ = "transaction_versions"
    __table_args__ = (UniqueConstraint("transaction_id", "number"),)

    transaction_id: Mapped[UUID] = mapped_column(ForeignKey("transactions.id", ondelete="CASCADE"), index=True)
    number: Mapped[int]
    audit_id: Mapped[UUID] = mapped_column(ForeignKey("audits.id", ondelete="CASCADE"))
    derived_id: Mapped[UUID]  # the id that the content of this version gave, by which it is found again
    day: Mapped[date]
    memo: Mapped[str]
    source_id: Mapped[UUID]
    base_currency: Mapped[str] = mapped_column(String(3))
    gap_from: Mapped[date | None]
    gap_to: Mapped[date | None]
    typed: Mapped[bool]
    gone: Mapped[bool]
    successor_id: Mapped[UUID | None]


class LineRow(IdMixin, Base):
    __tablename__ = "journal_lines"

    version_id: Mapped[UUID] = mapped_column(ForeignKey("transaction_versions.id", ondelete="CASCADE"), index=True)
    position: Mapped[int]
    day: Mapped[date]
    account_id: Mapped[UUID] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), index=True)
    direction: Mapped[str]
    amount: Mapped[Decimal] = mapped_column(_AMOUNT)
    currency: Mapped[str] = mapped_column(String(3))
    rate: Mapped[Decimal | None] = mapped_column(_RATE)
    category: Mapped[str | None]
    memo: Mapped[str | None]
    source_id: Mapped[UUID | None]


class EvidenceRow(IdMixin, Base):
    __tablename__ = "transaction_evidence"

    version_id: Mapped[UUID] = mapped_column(ForeignKey("transaction_versions.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str]
    file_id: Mapped[UUID]
    day: Mapped[date]
    money_in: Mapped[bool]
    amount: Mapped[Decimal] = mapped_column(_AMOUNT)
    currency: Mapped[str] = mapped_column(String(3))
    row_id: Mapped[UUID | None]
    position: Mapped[int | None]
    counted: Mapped[bool]
    text: Mapped[str]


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


@dataclass(frozen=True)
class Moved:
    """What a transaction did to a person's own accounts: what they have and owe, not the money on its way between
    them. `transfer`: it left one and reached another, and either went through the money in transit, as between two
    files' rows, where all that differs is the rate of an exchange, or has no line of income, spending or capital."""

    amounts: dict[
        str, Decimal
    ]  # by currency: what the money accounts gained (+) or lost (-); of a transfer, what moved
    paid_from: tuple[UUID, ...]
    paid_to: tuple[UUID, ...]
    transfer: bool


def moved(lines: Sequence[Line], accounts: Mapping[UUID, Account]) -> Moved:
    sides: dict[Direction, defaultdict[str, Decimal]] = {way: defaultdict(Decimal) for way in Direction}
    on: dict[Direction, dict[UUID, None]] = {way: {} for way in Direction}
    for line in lines:
        account = accounts[line.account_id]
        if account.type in (AccountType.ASSET, AccountType.LIABILITY) and account.nature is not Nature.IN_TRANSIT:
            sides[line.direction][line.currency] += line.amount
            on[line.direction][line.account_id] = None
    gained, lost = sides[Direction.DEBIT], sides[Direction.CREDIT]
    # A loan payment moves own money too, but its interest is spending: it is not only a move.
    through = any(accounts[line.account_id].nature is Nature.IN_TRANSIT for line in lines)
    other = {AccountType.INCOME, AccountType.EXPENSE, AccountType.EQUITY}
    transfer = bool(gained) and bool(lost) and (through or not other & {accounts[of.account_id].type for of in lines})
    if transfer:
        amounts = {currency: max(gained[currency], lost[currency]) for currency in sorted({*gained, *lost})}
    else:
        amounts = _net(lines, accounts, (Nature.BANK, Nature.CARD)) or {
            currency: gained[currency] - lost[currency] for currency in sorted({*gained, *lost})
        }
    return Moved(amounts, tuple(on[Direction.CREDIT]), tuple(on[Direction.DEBIT]), transfer)


def _net(lines: Sequence[Line], accounts: Mapping[UUID, Account], natures: Sequence[Nature]) -> dict[str, Decimal]:
    """By currency: what the accounts of these natures gained or lost."""
    found: defaultdict[str, Decimal] = defaultdict(Decimal)
    for line in lines:
        if accounts[line.account_id].nature in natures:
            found[line.currency] += line.amount if line.direction is Direction.DEBIT else -line.amount
    return dict(sorted(found.items()))


def balanced(entry: Entry) -> bool:
    return all(abs(difference) <= _TOLERANCE for difference in differences(entry).values())


def _parts(entry: Entry) -> list[tuple[date, list[Line]]]:
    """The lines of each side: those that have a day or a source of their own apart from those of the entry."""
    parts: dict[tuple[date, UUID | None], list[Line]] = {}
    for line in entry.lines:
        parts.setdefault((line.day or entry.day, line.source_id), []).append(line)
    return [(day, lines) for (day, _), lines in parts.items()]


def _check(entry: Entry) -> None:
    for day, lines in _parts(entry):
        if not balanced(replace(entry, lines=tuple(lines))):
            raise Invalid(f"The debits and credits of the entry of {day} differ")


def _as_stored(entry: Entry) -> Entry:
    """The entry as the columns keep it, so that what is read back compares equal to it."""

    def rounded(value: Decimal | None, column: Numeric) -> Decimal | None:
        return None if value is None else value.quantize(Decimal(1).scaleb(-column.scale))

    lines = tuple(
        replace(
            line,
            amount=rounded(line.amount, _AMOUNT),
            rate=rounded(line.rate, _RATE),
            day=line.day or entry.day,
        )
        for line in entry.lines
    )
    evidence = tuple(replace(of, amount=rounded(of.amount, _AMOUNT)) for of in entry.evidence)
    return replace(entry, lines=lines, evidence=evidence)


def _content(entry: Entry) -> tuple:
    """What a version says. A new one is appended when this differs."""
    head = (entry.day, entry.memo, entry.source_id, entry.base_currency, entry.gap_from, entry.gap_to, entry.typed)
    return (*head, entry.lines, frozenset(entry.evidence))


def _line(row: LineRow) -> Line:
    return Line(
        row.account_id,
        Direction(row.direction),
        row.amount,
        row.currency,
        row.rate,
        row.category,
        row.day,
        row.memo,
        row.source_id,
    )


def _evidence(row: EvidenceRow) -> Evidence:
    of = (row.kind, row.file_id, row.day, row.money_in, row.amount, row.currency)
    return Evidence(*of, row.row_id, row.position, row.counted, row.text)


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


def _part(transaction_id: UUID, head: VersionRow, lines: Sequence[Line]) -> Entry:
    """The entry of the lines of one side. Lines that have a memo and a source of their own say them; the others are of
    those of the transaction."""
    first = lines[0]
    memo, source = first.memo or head.memo, first.source_id or head.source_id
    return Entry(
        transaction_id,
        first.day,
        memo,
        source,
        head.base_currency,
        tuple(lines),
        head.gap_from,
        head.gap_to,
        head.typed,
    )


def _latest(user_id: UUID):
    """The number of the latest version of each transaction of a user."""
    query = select(VersionRow.transaction_id, func.max(VersionRow.number).label("number"))
    return query.where(VersionRow.user_id == user_id).group_by(VersionRow.transaction_id).subquery()


def _is_latest(latest):
    return and_(VersionRow.transaction_id == latest.c.transaction_id, VersionRow.number == latest.c.number)


async def _stored(db: AsyncSession, user_id: UUID) -> dict[UUID, tuple[VersionRow, Entry]]:
    """The latest version of every transaction of a user and what it says, the oldest transaction first."""
    latest = _latest(user_id)
    query = (
        select(VersionRow)
        .join(latest, _is_latest(latest))
        .join(TransactionRow, TransactionRow.id == VersionRow.transaction_id)
        .order_by(TransactionRow.created_at, TransactionRow.id)
    )
    heads = list(await db.scalars(query))

    def of_latest(table):  # joined, not listed: a user can have more transactions than a statement takes parameters
        rows = select(table).join(VersionRow, VersionRow.id == table.version_id).join(latest, _is_latest(latest))
        return rows.where(VersionRow.user_id == user_id)

    lines: defaultdict[UUID, list[Line]] = defaultdict(list)
    for row in await db.scalars(of_latest(LineRow).order_by(LineRow.position)):
        lines[row.version_id].append(_line(row))
    evidence: defaultdict[UUID, list[Evidence]] = defaultdict(list)
    for row in await db.scalars(of_latest(EvidenceRow)):
        evidence[row.version_id].append(_evidence(row))
    return {
        head.transaction_id: (
            head,
            Entry(
                head.transaction_id,
                head.day,
                head.memo,
                head.source_id,
                head.base_currency,
                tuple(lines[head.id]),
                head.gap_from,
                head.gap_to,
                head.typed,
                tuple(evidence[head.id]),
            ),
        )
        for head in heads
    }


async def _keep_accounts(db: AsyncSession, user_id: UUID, accounts: Sequence[Account]) -> None:
    await db.execute(update(AccountRow).where(AccountRow.user_id == user_id).values(listed=False))
    if not accounts:
        return
    rows = [{**asdict(account), "user_id": user_id, "listed": True} for account in accounts]
    added = upsert(AccountRow)
    changed = {name: added.excluded[name] for name in rows[0] if name not in ("id", "user_id")}
    await db.execute(added.on_conflict_do_update(index_elements=[AccountRow.id], set_=changed), rows)


async def record(
    db: AsyncSession, user_id: UUID, accounts: Sequence[Account], new: Sequence[Entry], *, cause: str
) -> dict[UUID, UUID]:
    """Make these the accounts and the transactions of the user, and say which transaction each entry is, by its id.

    An entry that does not balance on each of its days is refused, and nothing changes. A transaction that no entry is
    is in no report from then on, and stays with its history.
    """
    new = [_as_stored(entry) for entry in new]
    for entry in new:
        _check(entry)
    await _keep_accounts(db, user_id, accounts)
    stored = await _stored(db, user_id)
    found = match(
        [Candidate(entry.id, entry.id, entry.evidence, typed=entry.typed) for entry in new],
        [
            Candidate(key, head.derived_id, entry.evidence, not head.gone, head.typed)
            for key, (head, entry) in stored.items()
        ],
    )
    ids = {entry.id: found.get(entry.id) or (uuid4() if entry.id in stored else entry.id) for entry in new}

    made: list[tuple[UUID, int, UUID, Entry | None, UUID | None]] = []  # transaction, number, derived id, content
    for entry in new:
        key = ids[entry.id]
        head, before = stored.get(key, (None, None))
        if head is None or head.gone or head.derived_id != entry.id or _content(before) != _content(entry):
            made.append((key, head.number + 1 if head else 1, entry.id, entry, None))
    now_of_row = {of.row_id: ids[entry.id] for entry in new for of in entry.evidence if of.row_id}
    # A note that was put into another transaction may rest on no row: its lines say where it went.
    now_of_note = {line.source_id: ids[entry.id] for entry in new for line in entry.lines if line.source_id}
    for key, (head, before) in stored.items():
        if not head.gone and key not in ids.values():
            of_rows = (now_of_row[of.row_id] for of in before.evidence if of.row_id in now_of_row)
            successor = next(of_rows, now_of_note.get(key))
            made.append((key, head.number + 1, head.derived_id, None, successor))
    if made:
        await _append(db, user_id, cause, stored, made)
    return ids


async def _append(db: AsyncSession, user_id: UUID, cause: str, stored: dict, made: list) -> None:
    audit_id, at = uuid4(), now()
    await db.execute(insert(AuditRow), [{"id": audit_id, "user_id": user_id, "at": at, "cause": cause}])
    if first := [key for key, number, _, _, _ in made if number == 1]:
        await db.execute(insert(TransactionRow), [{"id": key, "user_id": user_id, "created_at": at} for key in first])
    versions, lines, evidence = [], [], []
    for key, number, derived_id, entry, successor in made:
        version_id = uuid4()
        head = entry or stored[key][1]
        versions.append(
            {
                "id": version_id,
                "user_id": user_id,
                "transaction_id": key,
                "number": number,
                "audit_id": audit_id,
                "derived_id": derived_id,
                "day": head.day,
                "memo": head.memo,
                "source_id": head.source_id,
                "base_currency": head.base_currency,
                "gap_from": head.gap_from,
                "gap_to": head.gap_to,
                "typed": head.typed,
                "gone": entry is None,
                "successor_id": successor,
            }
        )
        if entry:
            lines += [
                {**asdict(line), "version_id": version_id, "position": position}
                for position, line in enumerate(entry.lines, start=1)
            ]
            evidence += [{**asdict(of), "version_id": version_id} for of in entry.evidence]
    await db.execute(insert(VersionRow), versions)
    if lines:
        await db.execute(insert(LineRow), lines)
    if evidence:
        await db.execute(insert(EvidenceRow), evidence)


async def forget(db: AsyncSession, user_id: UUID, file_id: UUID, sources: Sequence[UUID]) -> tuple[set[UUID], set[str]]:
    """Remove for good what the history keeps of a purged file, the one rewrite there is: every state that rests on the
    file or on one of its `sources`, whole each transaction that the books have no more and that did, and each account
    that nothing is left on. Gives the ids of those transactions and the names of those accounts. To be called once the
    books follow without the file."""
    of_user = select(VersionRow.id).where(VersionRow.user_id == user_id)
    rested = set(
        await db.scalars(
            of_user.where(
                or_(
                    VersionRow.source_id.in_(sources),
                    VersionRow.id.in_(select(EvidenceRow.version_id).where(EvidenceRow.file_id == file_id)),
                    VersionRow.id.in_(select(LineRow.version_id).where(LineRow.source_id.in_(sources))),
                )
            )
        )
    )
    touched = select(VersionRow.transaction_id).where(VersionRow.id.in_(rested))
    latest = _latest(user_id)
    query = select(VersionRow.transaction_id).join(latest, _is_latest(latest))
    gone = set(await db.scalars(query.where(VersionRow.gone, VersionRow.transaction_id.in_(touched))))
    await db.execute(delete(VersionRow).where(VersionRow.id.in_(rested)))
    await db.execute(delete(TransactionRow).where(TransactionRow.id.in_(gone)))  # with the states that are left
    await db.execute(update(VersionRow).where(VersionRow.successor_id.in_(gone)).values(successor_id=None))
    used = select(LineRow.account_id)
    unused = delete(AccountRow).where(AccountRow.user_id == user_id, ~AccountRow.listed, AccountRow.id.not_in(used))
    return gone, set(await db.scalars(unused.returning(AccountRow.name)))


async def accounts(user_id: UUID) -> list[Account]:
    query = select(AccountRow).where(AccountRow.user_id == user_id, AccountRow.listed)
    async with session() as db:
        return [
            _account(row)
            for row in await db.scalars(query.order_by(AccountRow.type, AccountRow.name, AccountRow.currency))
        ]


def _current(user_id: UUID):
    """Each line of the transactions that the books have now, with its version."""
    latest = _latest(user_id)
    return (
        select(VersionRow, LineRow)
        .join(latest, _is_latest(latest))
        .join(LineRow, LineRow.version_id == VersionRow.id)
        .where(VersionRow.gone.is_(False))
    )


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
    day, key, side = LineRow.day, VersionRow.transaction_id, LineRow.source_id
    query = _current(user_id).with_only_columns(key, day, side).group_by(key, day, side)
    order = (day.desc(), key.desc(), side.desc()) if newest_first else (day, key, side.asc().nulls_first())
    query = query.order_by(*order)
    if typed is not None:
        query = query.where(VersionRow.typed.is_(typed))
    if account_id is not None:
        query = query.having(func.bool_or(LineRow.account_id == account_id))
    async with session() as db:
        wanted = list((await db.execute(query.limit(limit).offset(offset))).all())
        of_these = _current(user_id).where(VersionRow.transaction_id.in_([key for key, _, _ in wanted]))
        heads: dict[UUID, VersionRow] = {}
        lines: defaultdict[tuple[UUID, date, UUID | None], list[Line]] = defaultdict(list)
        for head, line in await db.execute(of_these.order_by(LineRow.position)):
            heads[head.transaction_id] = head
            lines[head.transaction_id, line.day, line.source_id].append(_line(line))
    # Books that are booked anew between the two reads can have taken one away: it is left out.
    return [_part(part[0], heads[part[0]], lines[part]) for part in map(tuple, wanted) if part in lines]


async def held(user_id: UUID) -> list[tuple[int, Entry]]:
    """Every transaction that the books have now, all its lines in one entry, with the number of its state. One whose
    rows a person struck out has no line."""
    async with session() as db:
        return [(head.number, entry) for head, entry in (await _stored(db, user_id)).values() if not head.gone]


async def journal(user_id: UUID, *, until: date) -> tuple[dict[UUID, Account], list[Entry]]:
    """Every entry of that day or earlier, day by day, and the accounts of the user.

    One statement reads the entries with the accounts of their lines, so books that are booked meanwhile are not seen
    in halves. An account that no line of these days is on is listed too: it can hold securities or other accounts.
    """
    query = (
        _current(user_id)
        .add_columns(AccountRow)
        .join(AccountRow, AccountRow.id == LineRow.account_id)
        .where(LineRow.day <= until)
        .order_by(LineRow.day, VersionRow.transaction_id, LineRow.position)
    )
    found: dict[UUID, Account] = {}
    heads: dict[UUID, VersionRow] = {}
    lines: dict[tuple[UUID, date, UUID | None], list[Line]] = {}
    async with session() as db:
        for head, line, account in await db.execute(query):
            heads[head.transaction_id] = head
            lines.setdefault((head.transaction_id, line.day, line.source_id), []).append(_line(line))
            found[account.id] = _account(account)
        of_user = select(AccountRow).where(AccountRow.user_id == user_id, AccountRow.listed)
        for row in await db.scalars(of_user):
            found.setdefault(row.id, _account(row))
    return found, [_part(key, heads[key], of) for (key, _, _), of in lines.items()]


async def transaction(user_id: UUID, transaction_id: UUID) -> Transaction:
    """One transaction, with its history. Another user's is not found."""
    async with session() as db:
        of_it = select(VersionRow, AuditRow).join(AuditRow, AuditRow.id == VersionRow.audit_id)
        of_it = of_it.where(VersionRow.transaction_id == transaction_id, VersionRow.user_id == user_id)
        versions = list((await db.execute(of_it.order_by(VersionRow.number))).all())
        if not versions:
            raise NotFound("There is no such transaction of yours")
        head = versions[-1][0]
        of_head = select(LineRow).where(LineRow.version_id == head.id).order_by(LineRow.position)
        lines: dict[tuple[date, UUID | None], list[Line]] = {}
        for row in await db.scalars(of_head):
            lines.setdefault((row.day, row.source_id), []).append(_line(row))
        of_all = select(LineRow).where(LineRow.version_id.in_([version.id for version, _ in versions]))
        then: dict[UUID, list[Line]] = {}
        for row in await db.scalars(of_all.order_by(LineRow.position)):
            then.setdefault(row.version_id, []).append(_line(row))
        evidence = select(EvidenceRow).where(EvidenceRow.version_id == head.id)
        rests_on = [_evidence(row) for row in await db.scalars(evidence.order_by(EvidenceRow.day, EvidenceRow.id))]
    return Transaction(
        transaction_id,
        head.day,
        head.memo,
        head.typed,
        [_part(transaction_id, head, of) for _, of in sorted(lines.items(), key=lambda part: part[0][0])],
        rests_on,
        [
            Version(
                version.number,
                audit.at,
                audit.cause,
                version.gone,
                tuple(then.get(version.id, ())),
                version.base_currency,
            )
            for version, audit in versions
        ],
        head.successor_id,
    )


async def first_kept(user_id: UUID) -> dict[UUID, datetime]:
    """When each transaction of a user was first in the books, by its id."""
    query = (
        select(VersionRow.transaction_id, func.min(AuditRow.at))
        .join(AuditRow, AuditRow.id == VersionRow.audit_id)
        .where(VersionRow.user_id == user_id)
        .group_by(VersionRow.transaction_id)
    )
    async with session() as db:
        return dict((await db.execute(query)).tuples().all())
