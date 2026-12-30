"""Run the migrations on the database of the app."""

import asyncio

from alembic import context
from sqlalchemy import Connection

import wealth_book.api  # noqa: F401  -- loads the tables of every package that the app uses
from wealth_book.platform.database import Base, postgres


def _run(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


async def _migrate() -> None:
    engine = postgres().thread_async_engine()
    async with engine.connect() as connection:
        await connection.run_sync(_run)
    await engine.dispose()


asyncio.run(_migrate())
