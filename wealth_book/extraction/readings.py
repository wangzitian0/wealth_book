"""What was read from a file: readings, their accounts, source rows, printed balances and holdings, and what the
pictures in it say of rows. Added, never edited."""

import asyncio
import logging
from collections import Counter, defaultdict
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import DateTime, ForeignKey, Numeric, String, false, func, select
from sqlalchemy.dialects.postgresql import JSONB, insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from wealth_book.extraction import csv_table, reread, statement
from wealth_book.extraction.checks import HoldingCheck, holding_checks
from wealth_book.extraction.files import LIVE, File, Stage, claim, content_type_of, is_deleted, set_stage
from wealth_book.extraction.pictures import PicturedRow, match, read_pictures, said_by_picture
from wealth_book.extraction.table import Account, Holding, HoldingList, hinted, moved
from wealth_book.llm import ModelCallFailed, ModelFailureKind
from wealth_book.platform import files as store
from wealth_book.platform.config import config
from wealth_book.platform.database import Base, IdMixin, OwnedMixin, now, session
from wealth_book.platform.errors import AppError

logger = logging.getLogger(__name__)

_AMOUNT = Numeric(19, 4)
_UNITS = Numeric(23, 8)  # a holding can be a small part of one unit
_PRICE = Numeric(23, 8)
_UNEXPECTED = "Reading this file stopped on an unexpected error."
_TOO_LONG = "Reading this file took too long. Split it into smaller files and upload them."
_KEPT = "Reading this file again failed, and what was read before stays in the books."
_NO_MODEL = "This file needs an AI model to be read, and none is set up."
_MODEL_FAILURES = {
    ModelFailureKind.RATE_LIMIT: "was too busy",
    ModelFailureKind.TIMEOUT: "took too long",
    ModelFailureKind.UNAVAILABLE: "could not be reached",
    ModelFailureKind.REJECTED: "refused the request",
    ModelFailureKind.BAD_REPLY: "gave an answer that cannot be used",
}


class Reading(IdMixin, OwnedMixin, Base):
    __tablename__ = "readings"

    file_id: Mapped[UUID] = mapped_column(ForeignKey("files.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    model: Mapped[str]
    prompt_version: Mapped[str]


class ReadingRun(IdMixin, OwnedMixin, Base):
    """One attempt to read a file, also one that failed: what went with it, and what came of it."""

    __tablename__ = "reading_runs"

    file_id: Mapped[UUID] = mapped_column(ForeignKey("files.id", ondelete="CASCADE"), index=True)
    reading_id: Mapped[UUID | None] = mapped_column(ForeignKey("readings.id", ondelete="CASCADE"))  # what it read
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    reason: Mapped[str | None]  # why it failed
    note: Mapped[str | None]
    keywords: Mapped[list[str] | None] = mapped_column(JSONB(none_as_null=True))
    pages: Mapped[list[int] | None] = mapped_column(JSONB(none_as_null=True))


def _run(file: File, *, reading_id: UUID | None = None, reason: str | None = None) -> ReadingRun:
    """The record of the attempt that has just ended, on the file as it was claimed."""
    return ReadingRun(
        user_id=file.user_id,
        file_id=file.id,
        reading_id=reading_id,
        started_at=file.stage_at,
        reason=reason,
        note=file.said_note,
        keywords=file.said_keywords,
        pages=file.said_pages,
    )


class ReadingAccount(IdMixin, Base):
    """One account of a reading: its rows and printed balances name it."""

    __tablename__ = "reading_accounts"

    reading_id: Mapped[UUID] = mapped_column(ForeignKey("readings.id", ondelete="CASCADE"), index=True)
    position: Mapped[int]  # in the order of the file
    number: Mapped[str | None] = mapped_column(String(4))  # the last four of the account number
    institution: Mapped[str | None]  # as printed
    card: Mapped[bool]
    lists_holdings: Mapped[bool] = mapped_column(default=False)
    holdings_on: Mapped[date | None]  # the day that the list is of
    holdings_total: Mapped[Decimal | None] = mapped_column(_AMOUNT)  # as the file prints it under the list
    receipt: Mapped[bool] = mapped_column(server_default=false())
    name: Mapped[str | None]  # of a balance that the number keeps apart, as printed
    total: Mapped[Decimal | None] = mapped_column(_AMOUNT)  # over the whole number, as printed
    total_currency: Mapped[str | None] = mapped_column(String(3))


def _account_id() -> Mapped[UUID]:
    return mapped_column(ForeignKey("reading_accounts.id", ondelete="CASCADE"), index=True)


class SourceRow(IdMixin, Base):
    __tablename__ = "source_rows"

    reading_id: Mapped[UUID] = mapped_column(ForeignKey("readings.id", ondelete="CASCADE"), index=True)
    account_id: Mapped[UUID] = _account_id()
    position: Mapped[int]
    date: Mapped[date | None]
    direction: Mapped[str | None]
    amount: Mapped[Decimal | None] = mapped_column(_AMOUNT)
    currency: Mapped[str | None] = mapped_column(String(3))
    text: Mapped[str]
    balance_after: Mapped[Decimal | None] = mapped_column(_AMOUNT)
    cells: Mapped[list[str]] = mapped_column(JSONB)  # the line as the file has it


class RowPicture(Base):
    """What a picture in the file says of a row: who is on the other side, and what it was for."""

    __tablename__ = "row_pictures"

    row_id: Mapped[UUID] = mapped_column(ForeignKey("source_rows.id", ondelete="CASCADE"), primary_key=True)
    party: Mapped[str]
    memo: Mapped[str]


class SourceHolding(IdMixin, Base):
    __tablename__ = "source_holdings"

    reading_id: Mapped[UUID] = mapped_column(ForeignKey("readings.id", ondelete="CASCADE"), index=True)
    account_id: Mapped[UUID] = _account_id()
    position: Mapped[int]
    symbol: Mapped[str | None]
    name: Mapped[str | None]
    units: Mapped[Decimal | None] = mapped_column(_UNITS)
    price: Mapped[Decimal | None] = mapped_column(_PRICE)
    value: Mapped[Decimal | None] = mapped_column(_AMOUNT)
    cost: Mapped[Decimal | None] = mapped_column(_AMOUNT)
    currency: Mapped[str | None] = mapped_column(String(3))
    sector: Mapped[str | None]
    geography: Mapped[str | None]
    bond: Mapped[bool] = mapped_column(server_default=false())  # its price is per 100 of face value


class PrintedBalance(IdMixin, Base):
    __tablename__ = "printed_balances"

    reading_id: Mapped[UUID] = mapped_column(ForeignKey("readings.id", ondelete="CASCADE"), index=True)
    account_id: Mapped[UUID] = _account_id()
    kind: Mapped[str]  # "opening", "closing", "ledger" or "available"
    amount: Mapped[Decimal] = mapped_column(_AMOUNT)
    currency: Mapped[str | None] = mapped_column(String(3))
    on: Mapped[date | None]


@dataclass(frozen=True)
class RowState:
    id: UUID
    file_id: UUID
    account_id: UUID
    position: int
    date: date | None
    direction: str | None
    amount: Decimal | None
    currency: str | None
    text: str
    balance_after: Decimal | None
    cells: list[str]
    party: str = ""  # who is on the other side, as a picture in the file says
    memo: str = ""  # what it was for, as a picture says

    @property
    def transaction(self) -> bool:
        """Whether the line is one of a movement, to be counted and listed as such."""
        return _is_transaction(self)

    @property
    def picture(self) -> str:
        """What the picture of the file says of this row, in words. Empty without one."""
        return said_by_picture(self.direction == "in", self.party, self.memo)


def _is_transaction(line) -> bool:
    """A line of an export without a day is its total, its limit or a note, and a line that only states a balance
    moves nothing. Both are kept as rows."""
    if line.cells and line.date is None:
        return False
    return not (line.amount is None and line.direction is None and line.balance_after is not None)


async def _transaction_counts(db: AsyncSession, reading_ids) -> Counter[UUID]:
    """How many transactions each of these readings has, by the reading."""
    query = select(
        SourceRow.reading_id,
        SourceRow.date,
        SourceRow.direction,
        SourceRow.amount,
        SourceRow.balance_after,
        SourceRow.cells,
    ).where(SourceRow.reading_id.in_(reading_ids))
    return Counter([line.reading_id for line in await db.execute(query) if _is_transaction(line)])


@dataclass(frozen=True)
class Source:
    """Where an entry of the books is from: a file, and the row of it unless the file only prints a balance."""

    file_id: UUID
    file_name: str
    row: RowState | None


@dataclass(frozen=True)
class BalanceState:
    kind: str
    amount: Decimal
    currency: str | None
    on: date | None


@dataclass(frozen=True)
class Check:
    """Whether the rows of one currency lead from the printed opening balance to the printed closing one."""

    currency: str | None
    difference: Decimal  # closing - (opening + money in - money out): zero when the file adds up


@dataclass(frozen=True)
class FileHeader:
    """What a file says above and beside the rows of one of its accounts, and whether that adds up."""

    file_id: UUID
    account_id: UUID
    account: str | None  # the last four of its number
    institution: str | None
    card: bool
    balances: list[BalanceState]
    checks: list[Check]
    listed: HoldingList | None = None  # what the file says that the account holds
    uploaded_at: datetime | None = None
    beside: UUID | None = None  # a file that a person said is of the same account as this one
    said_account: UUID | None = None  # an account that a person made and said that the file is of
    receipt: bool = False
    currency_unsaid: bool = False  # a movement, a balance or a holding of which neither the file nor a person says it
    taken_currency: str = ""  # what those are read in: the base currency at the upload
    # The days that the file shows of this account: those of its printed balances, else of its first and last row, else
    # that of its list of holdings. None where it says no day at all.
    start: date | None = None
    end: date | None = None
    holding_checks: list[HoldingCheck] = field(default_factory=list)  # what of the list of holdings does not add up
    name: str | None = None  # of a balance that the number keeps apart
    total: Decimal | None = None  # that the file prints over the whole number, in `total_currency`
    total_currency: str | None = None
    export: bool = False  # a CSV export, not a statement


async def accounts_in(
    content: bytes,
    content_type: str,
    note: str | None = None,
    closer: Sequence[int] = (),
    known: Sequence[tuple[str, str, str]] = (),
) -> tuple[list[Account], str, str]:
    """What the bytes of a file say, with the model and the prompt that read them. `note`: what a person said of it.
    `closer`: the pages that they asked to have looked at closely. `known`: the balances that their earlier statements
    named, each by the last four of its number, its currency and its name."""
    if content_type == "text/csv":
        return await csv_table.read_csv(content, note), config().llm_small_model, csv_table.PROMPT_VERSION
    accounts = await reread.read_statement(content, content_type, note, closer, statement.known_balances(known))
    return accounts, config().llm_multimodal_model, statement.PROMPT_VERSION


async def _save(db: AsyncSession, file: File, accounts: list[Account], model: str, prompt_version: str) -> UUID:
    reading = Reading(
        id=uuid4(),
        user_id=file.user_id,
        file_id=file.id,
        model=model,
        prompt_version=prompt_version,
    )
    db.add(reading)
    await db.flush()  # the accounts name it
    ids = [uuid4() for _ in accounts]
    for position, (key, account) in enumerate(zip(ids, accounts, strict=True), start=1):
        db.add(
            ReadingAccount(
                id=key,
                reading_id=reading.id,
                position=position,
                number=account.number,
                institution=account.institution,
                card=account.card,
                lists_holdings=account.listed is not None,
                holdings_on=account.listed.on if account.listed else None,
                holdings_total=account.listed.total if account.listed else None,
                receipt=account.receipt,
                name=account.name,
                total=account.total,
                total_currency=account.total_currency,
            )
        )
    await db.flush()  # the rows, the balances and the holdings name them
    for key, account in zip(ids, accounts, strict=True):
        of = {"reading_id": reading.id, "account_id": key}
        db.add_all(SourceRow(**of, **asdict(row)) for row in account.rows)
        db.add_all(PrintedBalance(**of, **asdict(balance)) for balance in account.balances)
        db.add_all(
            SourceHolding(**of, **asdict(holding)) for holding in (account.listed or HoldingList(None, [])).holdings
        )
    return reading.id


async def _known_balances(user_id: UUID) -> list[tuple[str, str, str]]:
    """The balances that the user's statements name, for a new one to be filed under the same names."""
    query = (
        select(ReadingAccount.number, PrintedBalance.currency, ReadingAccount.name)
        .join(PrintedBalance, PrintedBalance.account_id == ReadingAccount.id)
        .where(
            ReadingAccount.reading_id.in_(_latest_readings(user_id)),
            ReadingAccount.number.is_not(None),
            ReadingAccount.name.is_not(None),
        )
        .distinct()
        .order_by(ReadingAccount.number, ReadingAccount.name, PrintedBalance.currency)
    )
    async with session() as db:
        return [(number, currency or "", name) for number, currency, name in await db.execute(query)]


async def _failed(file: File, reason: str) -> None:
    """A file that was read before stays `read`, with its old reading; any other one is `failed`."""
    async with session() as db:
        db.add(_run(file, reason=reason))
        before = await db.scalar(select(Reading.id).where(Reading.file_id == file.id).limit(1))
        stage = Stage.FAILED if before is None else Stage.READ
        await set_stage(db, file.id, stage, reason if before is None else f"{_KEPT} {reason}")


async def read(file_id: UUID) -> bool:
    """Read a file that waits: it ends as `read` with its rows, or as `failed` with a reason for the person.

    False: another job reads it or has read it, and nothing is left to do.
    """
    if (file := await claim(file_id)) is None:
        return await is_deleted(file_id)  # the books may still have to ask about the files that were read beside it
    reason = None
    try:
        async with asyncio.timeout(config().read_time_limit_seconds):
            accounts, model, prompt_version = await accounts_in(
                await store.get(file.stored_key),
                content_type_of(file.name),
                hinted(file.said_note, file.said_keywords, file.said_pages),
                file.said_pages or (),
                await _known_balances(file.user_id),
            )
            async with session() as db:
                reading_id = await _save(db, file, accounts, model, prompt_version)
                db.add(_run(file, reading_id=reading_id))
                await set_stage(db, file_id, Stage.READ)
    except TimeoutError:
        reason = _TOO_LONG
    except ModelCallFailed as error:
        how = _MODEL_FAILURES.get(error.kind, "failed")
        reason = _NO_MODEL if error.kind is ModelFailureKind.NOT_CONFIGURED else f"The AI model {how}."
    except AppError as error:
        reason = str(error)
    except Exception:
        await _failed(file, _UNEXPECTED)  # a file never stays at "reading"
        raise
    if reason is not None:
        logger.info("file not read: file_id=%s", file_id)
        await _failed(file, reason)
    return True


def _latest_readings(user_id: UUID):
    """The newest reading of each file of a user, without the files that were deleted."""
    return (
        select(Reading.id)
        .join(File, File.id == Reading.file_id)
        .where(Reading.user_id == user_id, LIVE)
        .distinct(Reading.file_id)
        .order_by(Reading.file_id, Reading.created_at.desc())
    )


async def with_balances(user_id: UUID) -> set[UUID]:
    """The accounts of files that say a balance: one that is printed, or one beside a row."""
    of_latest = select(ReadingAccount.id).where(ReadingAccount.reading_id.in_(_latest_readings(user_id)))
    printed = select(PrintedBalance.account_id).where(PrintedBalance.account_id.in_(of_latest))
    beside = select(SourceRow.account_id).where(
        SourceRow.account_id.in_(of_latest), SourceRow.balance_after.is_not(None)
    )
    async with session() as db:
        return set(await db.scalars(printed.union(beside)))


async def row_counts(user_id: UUID) -> dict[UUID, int]:
    """How many transactions the newest reading of each file has, by the file. A file with none has no entry."""
    latest = _latest_readings(user_id)
    async with session() as db:
        of_file = dict((await db.execute(select(Reading.id, Reading.file_id).where(Reading.id.in_(latest)))).all())
        counts = await _transaction_counts(db, of_file)
    return {of_file[reading_id]: count for reading_id, count in counts.items()}


def _row(row: SourceRow, file_id: UUID, said_currency: str | None, picture: RowPicture | None = None) -> RowState:
    return RowState(
        id=row.id,
        file_id=file_id,
        account_id=row.account_id,
        position=row.position,
        date=row.date,
        direction=row.direction,
        amount=row.amount,
        currency=row.currency or said_currency,
        text=row.text,
        balance_after=row.balance_after,
        cells=row.cells,
        party=picture.party if picture else "",
        memo=picture.memo if picture else "",
    )


async def rows(user_id: UUID, *, limit: int | None, offset: int, file_id: UUID | None = None) -> list[RowState]:
    """The source rows of a user: file by file in the order of upload, and line by line. All of them, or those of one
    file."""
    query = (
        select(SourceRow, Reading.file_id, File.said_currency, RowPicture)
        .join(Reading, Reading.id == SourceRow.reading_id)
        .join(File, File.id == Reading.file_id)
        .outerjoin(RowPicture, RowPicture.row_id == SourceRow.id)
        .where(Reading.id.in_(_latest_readings(user_id)))
        .order_by(File.created_at, File.id, SourceRow.position)
        .limit(limit)
        .offset(offset)
    )
    if file_id is not None:
        query = query.where(Reading.file_id == file_id)
    async with session() as db:
        return [_row(*found) for found in await db.execute(query)]


async def earlier_rows(user_id: UUID) -> dict[UUID, list[list[RowState]]]:
    """By file that was read more than once: the rows of each of its readings before the newest, the first first."""
    query = (
        select(SourceRow, Reading.file_id, File.said_currency)
        .join(Reading, Reading.id == SourceRow.reading_id)
        .join(File, File.id == Reading.file_id)
        .where(Reading.user_id == user_id, LIVE, Reading.id.not_in(_latest_readings(user_id)))
        .order_by(Reading.file_id, Reading.created_at, Reading.id, SourceRow.position)
    )
    found: defaultdict[UUID, defaultdict[UUID, list[RowState]]] = defaultdict(lambda: defaultdict(list))
    async with session() as db:
        for row, file_id, currency in await db.execute(query):
            found[file_id][row.reading_id].append(_row(row, file_id, currency))
    return {file_id: list(readings.values()) for file_id, readings in found.items()}


@dataclass(frozen=True)
class Everything:
    """All that was ever read of a user's files, of those that were deleted too: what a purge has to find."""

    rows: dict[UUID, list[list[RowState]]]  # by file: those of each of its readings, the first first
    accounts: dict[UUID, set[UUID]]  # by file: the accounts of all its readings


async def everything_read(user_id: UUID) -> Everything:
    of_rows = (
        select(SourceRow, Reading.file_id, func.coalesce(File.said_currency, File.taken_currency), RowPicture)
        .join(Reading, Reading.id == SourceRow.reading_id)
        .join(File, File.id == Reading.file_id)
        .outerjoin(RowPicture, RowPicture.row_id == SourceRow.id)
        .where(Reading.user_id == user_id)
        .order_by(Reading.created_at, Reading.id, SourceRow.position)
    )
    of_accounts = (
        select(Reading.file_id, ReadingAccount.id)
        .join(ReadingAccount, ReadingAccount.reading_id == Reading.id)
        .where(Reading.user_id == user_id)
    )
    rows: defaultdict[UUID, defaultdict[UUID, list[RowState]]] = defaultdict(lambda: defaultdict(list))
    accounts: defaultdict[UUID, set[UUID]] = defaultdict(set)
    async with session() as db:
        for row, file_id, currency, picture in await db.execute(of_rows):
            rows[file_id][row.reading_id].append(_row(row, file_id, currency, picture))
        for file_id, account_id in await db.execute(of_accounts):
            accounts[file_id].add(account_id)
    return Everything({file_id: list(of.values()) for file_id, of in rows.items()}, dict(accounts))


@dataclass(frozen=True)
class Latest:
    """The newest reading of a file."""

    id: UUID
    at: datetime
    pdf: bool  # its pages can be looked at


async def latest_readings(user_id: UUID) -> dict[UUID, Latest]:
    """The newest reading of each file that was read, by the file."""
    query = select(Reading.file_id, Reading.id, Reading.created_at, File.name)
    query = query.join(File, File.id == Reading.file_id).where(Reading.id.in_(_latest_readings(user_id)))
    async with session() as db:
        return {
            file_id: Latest(reading_id, at, content_type_of(name) == "application/pdf")
            for file_id, reading_id, at, name in await db.execute(query)
        }


async def look(reading_id: UUID) -> int:
    """Look at the pictures of the PDF of this reading, and keep what they say beside its rows. How many rows."""
    async with session() as db:
        key = await db.scalar(
            select(File.stored_key).join(Reading, Reading.file_id == File.id).where(Reading.id == reading_id)
        )
        rows = [
            PicturedRow(row.id, row.date, row.direction == "in", row.amount, row.text)
            for row in await db.scalars(select(SourceRow).where(SourceRow.reading_id == reading_id))
            if row.date and row.direction and row.amount
        ]
    said = match(await read_pictures(await store.get(key)), rows)  # no transaction is open meanwhile
    if said:
        values = [{"row_id": row_id, "party": party, "memo": memo} for row_id, (party, memo) in said.items()]
        async with session() as db:
            await db.execute(insert(RowPicture).values(values).on_conflict_do_nothing())
    return len(said)


async def sources(user_id: UUID, ids: set[UUID]) -> dict[UUID, Source]:
    """Where each of these is from. An id is that of a source row, of the account of a reading for a balance, or of a
    file for what it lists as held.

    A reading that a newer one has replaced is found too: the books hold it until they are worked out anew.
    """
    of_rows = (
        select(SourceRow, File.id, File.name, File.said_currency, RowPicture)
        .join(Reading, Reading.id == SourceRow.reading_id)
        .join(File, File.id == Reading.file_id)
        .outerjoin(RowPicture, RowPicture.row_id == SourceRow.id)
        .where(Reading.user_id == user_id, LIVE, SourceRow.id.in_(ids))
    )
    of_balances = (
        select(ReadingAccount.id, File.id, File.name)
        .join(Reading, Reading.id == ReadingAccount.reading_id)
        .join(File, File.id == Reading.file_id)
        .where(Reading.user_id == user_id, LIVE, ReadingAccount.id.in_(ids))
    )
    of_files = select(File.id, File.id, File.name).where(File.user_id == user_id, File.id.in_(ids))
    async with session() as db:
        found = {key: Source(file_id, name, None) for key, file_id, name in await db.execute(of_files)}
        found |= {key: Source(file_id, name, None) for key, file_id, name in await db.execute(of_balances)}
        for row, file_id, name, said, picture in await db.execute(of_rows):
            found[row.id] = Source(file_id, name, _row(row, file_id, said, picture))
    return found


def _checks(rows: list, balances: list[BalanceState]) -> list[Check]:
    """One check for each currency of which both ends are printed."""
    checks = []
    for currency in dict.fromkeys(balance.currency for balance in balances):
        ends = {balance.kind: balance.amount for balance in balances if balance.currency == currency}
        if "opening" in ends and "closing" in ends:
            own = (row for row in rows if row.currency == currency)
            checks.append(Check(currency, ends["closing"] - ends["opening"] - moved(own)))
    return checks


def _days(
    balances: list[BalanceState], rows: list, listed: HoldingList | None, uploaded: datetime
) -> tuple[date | None, date | None]:
    """The first and the last day that a file shows of one account."""
    of = {balance.kind: balance.on for balance in balances if balance.on}
    days = [row.date for row in rows if row.date]
    if listed is not None and not days and not of:
        days = [listed.on or uploaded.date()]  # a list that prints no day is taken as of the day of its upload
    return of.get("opening") or min(days, default=None), of.get("closing") or max(days, default=None)


async def headers(user_id: UUID, *, file_id: UUID | None = None, reading_id: UUID | None = None) -> list[FileHeader]:
    """A header for each account of each file that was read, in the order of upload. All of them, those of one file, or
    those of one reading, which a newer one may have replaced."""
    query = (
        select(
            ReadingAccount,
            Reading.file_id,
            File.created_at,
            File.said_currency,
            File.said_beside,
            File.said_institution,
            File.said_account,
            File.name,
            File.taken_currency,
        )
        .join(Reading, Reading.id == ReadingAccount.reading_id)
        .join(File, File.id == Reading.file_id)
        .where(Reading.id.in_(_latest_readings(user_id) if reading_id is None else [reading_id]))
        .where(Reading.user_id == user_id)
        .order_by(File.created_at, File.id, ReadingAccount.position)
    )
    if file_id is not None:
        query = query.where(Reading.file_id == file_id)
    async with session() as db:
        accounts = (await db.execute(query)).all()
        balances: dict[UUID, list[BalanceState]] = {account.id: [] for account, *_ in accounts}
        said = {account.id: currency for account, _, _, currency, *_ in accounts}
        rows: dict[UUID, list] = {key: [] for key in balances}
        currency = func.coalesce(SourceRow.currency, File.said_currency).label("currency")
        for row in await db.execute(
            select(SourceRow.account_id, currency, SourceRow.direction, SourceRow.amount, SourceRow.date)
            .join(Reading, Reading.id == SourceRow.reading_id)
            .join(File, File.id == Reading.file_id)
            .where(SourceRow.account_id.in_(balances))
        ):
            rows[row.account_id].append(row)
        for balance in await db.scalars(
            select(PrintedBalance)
            .where(PrintedBalance.account_id.in_(balances))
            .order_by(PrintedBalance.kind, PrintedBalance.on, PrintedBalance.currency, PrintedBalance.amount)
        ):
            # A balance that names no currency is of the one that every movement of its account names, as where an
            # export says the currency in a column.
            of_rows = {row.currency for row in rows[balance.account_id] if row.direction and row.amount}
            currency = balance.currency or said[balance.account_id] or (of_rows.pop() if len(of_rows) == 1 else None)
            balances[balance.account_id].append(BalanceState(balance.kind, balance.amount, currency, balance.on))
        holdings: dict[UUID, list[Holding]] = {key: [] for key in balances}
        for of in await db.scalars(
            select(SourceHolding).where(SourceHolding.account_id.in_(balances)).order_by(SourceHolding.position)
        ):
            currency = of.currency or said[of.account_id]
            holdings[of.account_id].append(
                Holding(
                    of.position,
                    of.symbol,
                    of.name,
                    of.units,
                    of.price,
                    of.value,
                    of.cost,
                    currency,
                    of.sector,
                    of.geography,
                    of.bond,
                )
            )
    found = []
    for account, of, uploaded_at, _, beside, institution, said_account, name, taken_currency in accounts:
        listed = None
        if account.lists_holdings:
            listed = HoldingList(account.holdings_on, holdings[account.id], account.holdings_total)
        start, end = _days(balances[account.id], rows[account.id], listed, uploaded_at)
        found.append(
            FileHeader(
                file_id=of,
                account_id=account.id,
                account=account.number,
                institution=institution or account.institution,
                card=account.card,
                balances=balances[account.id],
                checks=_checks(rows[account.id], balances[account.id]),
                listed=listed,
                uploaded_at=uploaded_at,
                beside=beside,
                said_account=said_account,
                receipt=account.receipt,
                currency_unsaid=any(row.amount and row.currency is None for row in rows[account.id])
                or any(balance.currency is None for balance in balances[account.id])
                or any(holding.currency is None for holding in holdings[account.id]),
                taken_currency=taken_currency,
                start=start,
                end=end,
                # What the model read is checked. A CSV export is copied by code, and names no bond priced per 100.
                holding_checks=holding_checks(listed) if listed and content_type_of(name) != "text/csv" else [],
                name=account.name,
                total=account.total,
                total_currency=account.total_currency,
                export=content_type_of(name) == "text/csv",
            )
        )
    return found


@dataclass(frozen=True)
class Attempt:
    """One attempt to read a file, and what it found: nothing where it failed."""

    started_at: datetime
    ended_at: datetime
    reason: str | None
    note: str | None
    keywords: list[str]
    pages: list[int]
    model: str | None
    rows: int
    accounts: list[FileHeader]


async def attempts(user_id: UUID, file_id: UUID) -> list[Attempt]:
    """The attempts to read a file, the newest first."""
    query = (
        select(ReadingRun, Reading.model)
        .outerjoin(Reading, Reading.id == ReadingRun.reading_id)
        .where(ReadingRun.user_id == user_id, ReadingRun.file_id == file_id)
        .order_by(ReadingRun.started_at.desc())
    )
    async with session() as db:
        found = (await db.execute(query)).all()
        counts = await _transaction_counts(db, [run.reading_id for run, _ in found if run.reading_id])
    return [
        Attempt(
            run.started_at,
            run.ended_at,
            run.reason,
            run.note,
            run.keywords or [],
            run.pages or [],
            model,
            counts[run.reading_id],
            [] if run.reading_id is None else await headers(user_id, reading_id=run.reading_id),
        )
        for run, model in found
    ]
