"""What was read from a file: readings, source rows and printed balances. They are added, never edited."""

import asyncio
import logging
from dataclasses import asdict, dataclass
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import DateTime, ForeignKey, Numeric, String, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from wealth_book.extraction import csv_table, statement
from wealth_book.extraction.files import File, Stage, content_type_of, set_stage
from wealth_book.extraction.pages import pictures_of
from wealth_book.extraction.table import Table, moved
from wealth_book.llm import ModelCallFailed, ModelFailureKind
from wealth_book.platform import files as store
from wealth_book.platform.config import config
from wealth_book.platform.database import Base, IdMixin, OwnedMixin, now, session
from wealth_book.platform.errors import AppError

logger = logging.getLogger(__name__)

_AMOUNT = Numeric(19, 4)
_UNEXPECTED = "Reading this file stopped on an unexpected error."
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
    account: Mapped[str | None]  # as the file prints it


class SourceRow(IdMixin, Base):
    __tablename__ = "source_rows"

    reading_id: Mapped[UUID] = mapped_column(ForeignKey("readings.id", ondelete="CASCADE"), index=True)
    position: Mapped[int]
    date: Mapped[date | None]
    direction: Mapped[str | None]
    amount: Mapped[Decimal | None] = mapped_column(_AMOUNT)
    currency: Mapped[str | None] = mapped_column(String(3))
    text: Mapped[str]
    balance_after: Mapped[Decimal | None] = mapped_column(_AMOUNT)
    cells: Mapped[list[str]] = mapped_column(JSONB)  # the line as the file has it


class PrintedBalance(IdMixin, Base):
    __tablename__ = "printed_balances"

    reading_id: Mapped[UUID] = mapped_column(ForeignKey("readings.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str]  # "opening", "closing", "ledger" or "available"
    amount: Mapped[Decimal] = mapped_column(_AMOUNT)
    currency: Mapped[str | None] = mapped_column(String(3))
    on: Mapped[date | None]


@dataclass(frozen=True)
class RowState:
    id: UUID
    file_id: UUID
    position: int
    date: date | None
    direction: str | None
    amount: Decimal | None
    currency: str | None
    text: str
    balance_after: Decimal | None
    cells: list[str]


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
    """What a file says above and beside its rows, and whether that adds up."""

    file_id: UUID
    account: str | None
    balances: list[BalanceState]
    checks: list[Check]


async def _table_of(file: File) -> tuple[Table, str, str]:
    """What the file says, with the model and the prompt that read it."""
    content = await store.get(file.stored_key)
    content_type = content_type_of(file.name)
    if content_type == "text/csv":
        return await csv_table.read_csv(content), config().llm_small_model, csv_table.PROMPT_VERSION
    pictures = await asyncio.to_thread(pictures_of, content, content_type)  # drawing a page takes long
    return await statement.read_statement(pictures), config().llm_multimodal_model, statement.PROMPT_VERSION


async def _save(db: AsyncSession, file: File, table: Table, model: str, prompt_version: str) -> None:
    reading = Reading(
        id=uuid4(),
        user_id=file.user_id,
        file_id=file.id,
        model=model,
        prompt_version=prompt_version,
        account=table.account,
    )
    db.add(reading)
    await db.flush()  # the rows name it
    db.add_all(SourceRow(reading_id=reading.id, **asdict(row)) for row in table.rows)
    db.add_all(PrintedBalance(reading_id=reading.id, **asdict(balance)) for balance in table.balances)


async def read(file_id: UUID) -> Stage:
    """Read a file: it ends as `read` with its rows, or as `failed` with a reason for the person."""
    async with session() as db:
        file = await set_stage(db, file_id, Stage.READING)
    reason = None
    try:
        table, model, prompt_version = await _table_of(file)
        async with session() as db:
            await _save(db, file, table, model, prompt_version)
            await set_stage(db, file_id, Stage.READ)
    except ModelCallFailed as error:
        how = _MODEL_FAILURES.get(error.kind, "failed")
        reason = _NO_MODEL if error.kind is ModelFailureKind.NOT_CONFIGURED else f"The AI model {how}."
    except AppError as error:
        reason = str(error)
    except Exception:
        async with session() as db:  # a file never stays at "reading"
            await set_stage(db, file_id, Stage.FAILED, _UNEXPECTED)
        raise
    if reason is None:
        return Stage.READ
    logger.info("file not read: file_id=%s", file_id)
    async with session() as db:
        await set_stage(db, file_id, Stage.FAILED, reason)
    return Stage.FAILED


def _latest_readings(user_id: UUID):
    """The newest reading of each file of a user."""
    return (
        select(Reading.id)
        .where(Reading.user_id == user_id)
        .distinct(Reading.file_id)
        .order_by(Reading.file_id, Reading.created_at.desc())
    )


async def rows(user_id: UUID, *, limit: int, offset: int) -> list[RowState]:
    """The source rows of a user: file by file in the order of upload, and line by line."""
    query = (
        select(SourceRow, Reading.file_id)
        .join(Reading, Reading.id == SourceRow.reading_id)
        .join(File, File.id == Reading.file_id)
        .where(Reading.id.in_(_latest_readings(user_id)))
        .order_by(File.created_at, File.id, SourceRow.position)
        .limit(limit)
        .offset(offset)
    )
    async with session() as db:
        return [
            RowState(
                id=row.id,
                file_id=file_id,
                position=row.position,
                date=row.date,
                direction=row.direction,
                amount=row.amount,
                currency=row.currency,
                text=row.text,
                balance_after=row.balance_after,
                cells=row.cells,
            )
            for row, file_id in await db.execute(query)
        ]


def _checks(rows: list, balances: list[BalanceState]) -> list[Check]:
    """One check for each currency of which both ends are printed."""
    checks = []
    for currency in dict.fromkeys(balance.currency for balance in balances):
        ends = {balance.kind: balance.amount for balance in balances if balance.currency == currency}
        if "opening" in ends and "closing" in ends:
            own = (row for row in rows if row.currency == currency)
            checks.append(Check(currency, ends["closing"] - ends["opening"] - moved(own)))
    return checks


async def headers(user_id: UUID) -> list[FileHeader]:
    """The header of each file that was read, in the order of upload."""
    async with session() as db:
        readings = await db.scalars(
            select(Reading)
            .join(File, File.id == Reading.file_id)
            .where(Reading.id.in_(_latest_readings(user_id)))
            .order_by(File.created_at, File.id)
        )
        found = {reading.id: reading for reading in readings}
        balances: dict[UUID, list[BalanceState]] = {reading_id: [] for reading_id in found}
        for balance in await db.scalars(
            select(PrintedBalance)
            .where(PrintedBalance.reading_id.in_(found))
            .order_by(PrintedBalance.kind, PrintedBalance.on, PrintedBalance.currency, PrintedBalance.amount)
        ):
            balances[balance.reading_id].append(
                BalanceState(balance.kind, balance.amount, balance.currency, balance.on)
            )
        rows: dict[UUID, list] = {reading_id: [] for reading_id in found}
        for row in await db.execute(
            select(SourceRow.reading_id, SourceRow.currency, SourceRow.direction, SourceRow.amount).where(
                SourceRow.reading_id.in_(found)
            )
        ):
            rows[row.reading_id].append(row)
    return [
        FileHeader(reading.file_id, reading.account, balances[key], _checks(rows[key], balances[key]))
        for key, reading in found.items()
    ]
