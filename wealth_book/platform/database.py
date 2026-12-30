"""Database sessions, the table mixins, and the one ownership check."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from functools import lru_cache
from uuid import UUID, uuid4

from sqlalchemy import URL, DateTime, ForeignKey, make_url, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.pool import NullPool

from wealth_book.platform.config import config
from wealth_book.platform.errors import NotFound

# Milliseconds: a statement, a wait for a lock, and a transaction that does nothing.
_TIME_LIMITS = {"statement_timeout": "30000", "lock_timeout": "15000", "idle_in_transaction_session_timeout": "60000"}


class Base(DeclarativeBase):
    pass


class IdMixin:
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)


class OwnedMixin:
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)


def now() -> datetime:
    return datetime.now(UTC)


class TimeMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


def database_url() -> URL:
    return make_url(config().database_url.get_secret_value()).set(drivername="postgresql+asyncpg")


@lru_cache
def _sessions() -> async_sessionmaker[AsyncSession]:
    engine = create_async_engine(
        database_url(),
        hide_parameters=True,  # SQL parameters never appear in error text
        pool_size=15,
        max_overflow=0,
        connect_args={"command_timeout": 30, "server_settings": _TIME_LIMITS},
    )
    return async_sessionmaker(engine, expire_on_commit=False)


@asynccontextmanager
async def session() -> AsyncIterator[AsyncSession]:
    """One transaction: committed at the end of the block, rolled back when the block raises."""
    async with _sessions().begin() as db:
        yield db


async def owned[Row: OwnedMixin](
    db: AsyncSession, model: type[Row], id: UUID, user_id: UUID, *, for_update: bool = False
) -> Row:
    """The row of this user with this id. Another user's row is not found."""
    row = await db.get(model, id, with_for_update=for_update)
    if row is None or row.user_id != user_id:
        raise NotFound("There is nothing of yours with this id")
    return row


async def probe() -> bool:
    """For `/health`, on a connection of its own: a full request pool does not report the database as down."""
    engine = create_async_engine(database_url(), poolclass=NullPool, hide_parameters=True)
    try:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
    finally:
        await engine.dispose()
    return True
