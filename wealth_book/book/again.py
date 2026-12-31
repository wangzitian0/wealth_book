"""A person can have the model judge the payers once more: after a better model, or after a file was read again with
a hint. It is a job, as the model takes minutes."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, delete, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Mapped, mapped_column

from wealth_book.book.books import judge_payers, rebuild
from wealth_book.book.tags import judge_labels, labels_asked
from wealth_book.platform.config import config
from wealth_book.platform.database import Base, now, session


class JudgeRun(Base):
    """The last time that a user asked for it. `judged` is empty while the job has not ended."""

    __tablename__ = "judge_runs"

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    judged: Mapped[int | None]


@dataclass(frozen=True)
class Judging:
    running: bool
    judged: int | None  # how many payers the last one judged; None: none ran, or it has not ended


async def judging(user_id: UUID) -> Judging:
    async with session() as db:
        run = await db.get(JudgeRun, user_id)
    if run is None:
        return Judging(False, None)
    # One that is older than any job can take was left by a worker that stopped.
    since = now() - timedelta(seconds=config().read_time_limit_seconds)
    return Judging(run.judged is None and run.started_at > since, run.judged)


async def judging_asked(user_id: UUID) -> None:
    asked = insert(JudgeRun).values(user_id=user_id, started_at=now(), judged=None)
    async with session() as db:
        await db.execute(
            asked.on_conflict_do_update(
                index_elements=[JudgeRun.user_id], set_={"started_at": asked.excluded.started_at, "judged": None}
            )
        )


async def judging_not_queued(user_id: UUID) -> None:
    async with session() as db:
        await db.execute(delete(JudgeRun).where(JudgeRun.user_id == user_id))


async def judge_again(user_id: UUID) -> None:
    """Judge every payer that no person said. One that the model gives no answer for stays as it was."""
    judged = await judge_payers(user_id, again=True)
    await rebuild(user_id, "payers judged")
    if run_id := await labels_asked(user_id):
        await judge_labels(user_id, run_id, again=True)
    async with session() as db:
        await db.execute(update(JudgeRun).where(JudgeRun.user_id == user_id).values(judged=judged))
