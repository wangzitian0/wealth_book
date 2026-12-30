"""The step of the books after a file was read or failed. Nobody presses anything.

The last file of an upload asks what the payers are, and the books are worked out again. Then the pictures in the files
are looked at, the file with the most money that is to confirm first, while the token budget of the upload lasts: what
they name is judged, and the books follow. A reading is looked at once, and a user has one look at a time.
"""

import asyncio
import logging
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, func, select, update
from sqlalchemy.orm import Mapped, mapped_column

from wealth_book import extraction, llm
from wealth_book.book.books import judge_payers, rebuild, taken_in
from wealth_book.book.tags import ask_model_of_tags
from wealth_book.book.to_confirm import files_to_look_at
from wealth_book.platform import users
from wealth_book.platform.config import config
from wealth_book.platform.database import Base, OwnedMixin, now, session

logger = logging.getLogger(__name__)


class Look(OwnedMixin, Base):
    """A look at the pictures of one reading, and the model tokens that it cost, with what its payers cost."""

    __tablename__ = "looks"

    reading_id: Mapped[UUID] = mapped_column(ForeignKey("readings.id", ondelete="CASCADE"), primary_key=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    done: Mapped[bool] = mapped_column(default=False)
    tokens: Mapped[int] = mapped_column(default=0)


async def _next_look(user_id: UUID) -> UUID | None:
    """The reading to look at now, kept as one more look of this user. None: another look runs, a file is still being
    read, the budget is spent, or no file could help."""
    async with session() as db:
        settings = await users.settings_of(db, user_id)
    budget = settings.look_budget_tokens if settings.ai_classification else 0  # a picture only says who to judge
    if not budget or await extraction.is_reading(user_id):
        return None
    files = await files_to_look_at(user_id)
    readings = await extraction.latest_readings(user_id)
    async with session() as db:
        # Files of one upload finish side by side: one of their jobs looks, so that the budget holds.
        await db.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(f"look:{user_id}", 0))))
        looks = list(await db.scalars(select(Look).where(Look.user_id == user_id)))
        # One that is older than any look can take was left by a worker that stopped.
        running_since = now() - timedelta(seconds=config().read_time_limit_seconds)
        if any(not of.done and of.started_at > running_since for of in looks):
            return None
        # The budget is of one upload: it starts again with each file that is read.
        uploaded = max((of.at for of in readings.values()), default=now())
        if sum(of.tokens for of in looks if of.started_at >= uploaded) >= budget:
            return None
        seen = {of.reading_id for of in looks}
        for file_id in files:
            reading = readings.get(file_id)
            if reading and reading.pdf and reading.id not in seen:
                db.add(Look(reading_id=reading.id, user_id=user_id))
                return reading.id
    return None


async def look_at_pictures(user_id: UUID) -> None:
    """Look at one file after another. A look that fails changes nothing in the books."""
    while reading_id := await _next_look(user_id):
        with llm.token_meter() as used:
            try:
                async with asyncio.timeout(config().read_time_limit_seconds):
                    if await extraction.look(reading_id):
                        await judge_payers(user_id)
                        await rebuild(user_id, "pictures")
                        await ask_model_of_tags(user_id)
            except (llm.ModelCallFailed, TimeoutError) as error:
                logger.warning("pictures not looked at: reading_id=%s error=%s", reading_id, type(error).__name__)
            finally:
                async with session() as db:
                    done = update(Look).where(Look.reading_id == reading_id)
                    await db.execute(done.values(done=True, tokens=used.total_tokens))


async def file_was_read(user_id: UUID, file_id: UUID) -> None:
    """Take a file into the books: the reports are there before its pictures are looked at."""
    if not await extraction.is_reading(user_id):
        await judge_payers(user_id)
    await rebuild(user_id, "file read")
    if not await extraction.is_reading(user_id):
        await ask_model_of_tags(user_id)
    try:
        await look_at_pictures(user_id)
    finally:
        await taken_in(user_id, file_id)
