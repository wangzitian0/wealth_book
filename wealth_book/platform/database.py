"""Database sessions, the table mixins, and the one ownership check."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from functools import lru_cache
from uuid import UUID, uuid4

from infra2_sdk.service import ProbeResult
from infra2_sdk.storage import Postgres
from sqlalchemy import DateTime, ForeignKey
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from wealth_book.platform.config import config
from wealth_book.platform.errors import NotFound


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


@lru_cache
def postgres() -> Postgres:
    return Postgres(url=config().database_url.get_secret_value())


@asynccontextmanager
async def session() -> AsyncIterator[AsyncSession]:
    """One transaction: committed at the end of the block, rolled back when the block raises."""
    async with postgres().async_session() as db, db.begin():
        yield db


async def owned[Row: OwnedMixin](
    db: AsyncSession, model: type[Row], id: UUID, user_id: UUID, *, for_update: bool = False
) -> Row:
    """The row of this user with this id. Another user's row is not found."""
    row = await db.get(model, id, with_for_update=for_update)
    if row is None or row.user_id != user_id:
        raise NotFound("There is nothing of yours with this id")
    return row


def probe() -> ProbeResult:
    """For `/health`, on a connection of its own: a full request pool does not report the database as down."""
    return Postgres(url=config().database_url.get_secret_value(), connect_timeout=1.0, statement_timeout=1.0).probe()
