"""The record of an uploaded file: receive it, list it, give it back, say how far it is, and delete it."""

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import PurePath
from uuid import UUID, uuid4

from sqlalchemy import DateTime, ForeignKey, Index, String, delete, select, text, update
from sqlalchemy.dialects.postgresql import JSONB, insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from wealth_book.extraction.pages import LOCKED, MAX_PAGES, page_count, page_pictures, photo_picture, unlocked
from wealth_book.platform import files as store
from wealth_book.platform import users
from wealth_book.platform.database import Base, IdMixin, OwnedMixin, TimeMixin, now, owned, session
from wealth_book.platform.errors import Conflict, Invalid, NotFound, TooLarge

MAX_FILE_BYTES = 10 * 1024 * 1024
_CONTENT_TYPES = {
    ".pdf": "application/pdf",
    ".csv": "text/csv",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
}
_DUPLICATE = "This file is already uploaded"


class Stage(StrEnum):
    UPLOADED = "uploaded"
    READING = "reading"
    READ = "read"
    FAILED = "failed"


class File(IdMixin, OwnedMixin, TimeMixin, Base):
    """A file that a person deleted stays, with all that was read from it, and is shown and counted no more."""

    __tablename__ = "files"
    __table_args__ = (
        # One live file for each content: the bytes of a deleted one can be uploaded again.
        Index("files_live_hash", "user_id", "hash", unique=True, postgresql_where=text("deleted_at IS NULL")),
    )

    hash: Mapped[str] = mapped_column(String(64))  # SHA-256 of the bytes
    stored_key: Mapped[str]
    name: Mapped[str]
    stage: Mapped[str] = mapped_column(default=Stage.UPLOADED)
    stage_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    reason: Mapped[str | None]  # why the file could not be read, for the person
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # The default currency at the upload, else the base one: that of the amounts for which neither the file nor a
    # person names one. A later change of either converts them, and does not rename them.
    taken_currency: Mapped[str] = mapped_column(String(3))
    # What a person said of the file. It holds until they say otherwise, over every reading of it.
    said_currency: Mapped[str | None]  # of the amounts for which the file names no currency
    said_beside: Mapped[UUID | None] = mapped_column(ForeignKey("files.id", ondelete="SET NULL"))  # of its account
    said_account: Mapped[UUID | None]  # of the books: one that the person made, which the file is of
    said_note: Mapped[str | None]  # words for the model that reads it
    said_institution: Mapped[str | None]  # the bank, card issuer or broker, over what the file prints
    said_keywords: Mapped[list[str] | None] = mapped_column(JSONB(none_as_null=True))  # words that the file prints
    said_pages: Mapped[list[int] | None] = mapped_column(JSONB(none_as_null=True))  # to look at closely, from 1


LIVE = File.deleted_at.is_(None)  # every question about the files of a user asks only for these


@dataclass(frozen=True)
class FileState:
    id: UUID
    name: str
    stage: Stage
    stage_at: datetime
    reason: str | None
    uploaded_at: datetime

    @property
    def locked(self) -> bool:
        """Whether it waits for its password."""
        return self.stage is Stage.FAILED and self.reason == LOCKED


@dataclass(frozen=True)
class Original:
    content: bytes
    content_type: str


def content_type_of(name: str) -> str | None:
    return _CONTENT_TYPES.get(PurePath(name).suffix.lower())


def _state(row: File) -> FileState:
    return FileState(
        id=row.id,
        name=row.name,
        stage=Stage(row.stage),
        stage_at=row.stage_at,
        reason=row.reason,
        uploaded_at=row.created_at,
    )


async def add_file(user_id: UUID, name: str, content: bytes, said: Mapping[str, object]) -> tuple[UUID, Stage | None]:
    """Store the bytes and record the file with what was `said` of it, by the name of the column. It gives the id of
    the file, and of a deleted file that is taken back the stage it was deleted in; None for a new one.

    The same bytes twice, under any name, are a conflict. Those of a deleted file take that file back, with its id and
    name, what was read from it and what was said of it; one that was not read waits to be read once more.
    """
    name = PurePath(name).name
    if "\0" in name:
        raise Invalid("A file name has no zero byte")
    if (content_type := content_type_of(name)) is None:
        raise Invalid("Upload a PDF, CSV, PNG or JPEG file")
    if len(content) > MAX_FILE_BYTES:
        raise TooLarge("A file is at most 10 MB")
    digest = hashlib.sha256(content).hexdigest()
    async with session() as db:
        if await db.scalar(select(File.id).where(File.user_id == user_id, File.hash == digest, LIVE)):
            raise Conflict(_DUPLICATE)
        deleted = select(File).where(File.user_id == user_id, File.hash == digest, File.deleted_at.is_not(None))
        if back := await db.scalar(deleted.order_by(File.deleted_at.desc()).limit(1).with_for_update()):
            back.deleted_at = None
            for column, value in said.items():
                setattr(back, column, value)
            if (was := back.stage) is not Stage.READ:
                back.stage, back.stage_at, back.reason = Stage.UPLOADED, now(), None
            return back.id, was
        chosen = await users.settings_of(db, user_id)
        taken = chosen.default_currency or chosen.base_currency
    file_id = uuid4()
    key = f"files/{file_id}"
    await store.put(key, content, content_type)  # no transaction is open while the store is called
    async with session() as db:
        # Two uploads of one file at the same time both pass the check above: the unique key decides.
        added = await db.scalar(
            insert(File)
            .values(
                id=file_id,
                user_id=user_id,
                hash=digest,
                stored_key=key,
                name=name,
                taken_currency=taken,
                **said,
            )
            .on_conflict_do_nothing(index_elements=[File.user_id, File.hash], index_where=LIVE)
            .returning(File.id)
        )
    if added is None:
        raise Conflict(_DUPLICATE)
    return added, None


async def discard(user_id: UUID, file_id: UUID) -> None:
    """Take back the record of an upload that could not be queued, so that the same file can be uploaded again."""
    async with session() as db:
        await db.execute(delete(File).where(File.id == file_id, File.user_id == user_id))


async def _of_user(db: AsyncSession, file_id: UUID, user_id: UUID, *, for_update: bool = False) -> File:
    row = await owned(db, File, file_id, user_id, for_update=for_update)
    if row.deleted_at is not None:
        raise NotFound("File not found")
    return row


async def delete_file(user_id: UUID, file_id: UUID) -> None:
    """Take a file away: it is listed, read and counted no more. The books follow when they are worked out again."""
    async with session() as db:
        (await _of_user(db, file_id, user_id)).deleted_at = now()


async def set_aside(user_id: UUID, file_id: UUID) -> str:
    """The first step of a purge: the file, deleted before or not, is counted no more. It gives its name."""
    async with session() as db:
        row = await owned(db, File, file_id, user_id, for_update=True)
        row.deleted_at = row.deleted_at or now()
        return row.name


async def restore_file(user_id: UUID, file_id: UUID) -> None:
    """Take a deleted file back: it is listed, read and counted again. The books follow when they are worked out."""
    async with session() as db:
        row = await owned(db, File, file_id, user_id, for_update=True)
        if row.deleted_at is None:
            return
        if await db.scalar(select(File.id).where(File.user_id == user_id, File.hash == row.hash, LIVE)):
            raise Conflict(_DUPLICATE)
        row.deleted_at = None


async def purge_file(user_id: UUID, file_id: UUID) -> None:
    """The last step of a purge: the original, the record of the file and, with it, its readings and rows are gone."""
    async with session() as db:
        row = await owned(db, File, file_id, user_id)
    # The bytes go first: should the store fail, the record stays and the person can ask again. An unlocked PDF has a
    # second copy, under the key that its record names.
    for key in {f"files/{file_id}", row.stored_key}:
        await store.delete(key)
    async with session() as db:
        await db.execute(delete(File).where(File.id == file_id, File.user_id == user_id))


async def unlock(user_id: UUID, file_id: UUID, password: str) -> None:
    """Put a copy without the password in the place of a locked PDF. The password is used for that alone."""
    async with session() as db:
        row = await _of_user(db, file_id, user_id)
    if not _state(row).locked:
        raise Invalid("This file is not waiting for a password.")
    content = await unlocked(await store.get(row.stored_key), password)
    key = f"files/{uuid4()}"
    await store.put(key, content, content_type_of(row.name))
    async with session() as db:
        (await _of_user(db, file_id, user_id)).stored_key = key


async def say_of(user_id: UUID, file_id: UUID, said: Mapping[str, object]) -> None:
    """Keep what a person says of a file, by the name of the column, without reading it again."""
    async with session() as db:
        row = await _of_user(db, file_id, user_id)
        for column, value in said.items():
            setattr(row, column, value)


async def queue_again(user_id: UUID, file_id: UUID, said: Mapping[str, object]) -> dict[str, object]:
    """Have a file that was read, or could not be, wait to be read once more, with what is `said` of it now.

    It gives what this changed as it was before.
    """
    async with session() as db:
        row = await _of_user(db, file_id, user_id, for_update=True)  # of two who ask at once, one is told
        if row.stage in (Stage.UPLOADED, Stage.READING):
            raise Conflict("This file is already waiting to be read")
        changed = {"stage": Stage.UPLOADED, "stage_at": now(), "reason": None, **said}
        before = {column: getattr(row, column) for column in changed}
        for column, value in changed.items():
            setattr(row, column, value)
    return before


async def put_back(file_id: UUID, before: Mapping[str, object]) -> None:
    """Take back a `queue_again` whose job could not be queued."""
    async with session() as db:
        await db.execute(update(File).where(File.id == file_id).values(**before))


async def claim(file_id: UUID) -> File | None:
    """Take a file that waits, to read it. None: it does not wait. Of two jobs for one file, one gets it."""
    async with session() as db:
        return await db.scalar(
            update(File)
            .where(File.id == file_id, File.stage == Stage.UPLOADED, LIVE)
            .values(stage=Stage.READING, stage_at=now(), reason=None)
            .returning(File)
        )


async def is_deleted(file_id: UUID) -> bool:
    async with session() as db:
        return (await db.get_one(File, file_id)).deleted_at is not None


async def take_back() -> tuple[list[UUID], list[UUID]]:
    """For a worker that starts: no worker reads a file any more, so each that was being read waits again.

    It gives the files that wait and the files that are read or failed, of all users.
    """
    async with session() as db:
        await db.execute(
            update(File).where(File.stage == Stage.READING, LIVE).values(stage=Stage.UPLOADED, stage_at=now())
        )
        found = (await db.execute(select(File.id, File.stage).where(LIVE).order_by(File.created_at, File.id))).all()
    waiting = [file_id for file_id, stage in found if stage == Stage.UPLOADED]
    return waiting, [file_id for file_id, stage in found if stage != Stage.UPLOADED]


async def set_stage(db: AsyncSession, file_id: UUID, stage: Stage, reason: str | None = None) -> File:
    row = await db.get_one(File, file_id)
    row.stage, row.stage_at, row.reason = stage, now(), reason
    return row


async def list_files(user_id: UUID, *, limit: int, offset: int, deleted: bool = False) -> list[FileState]:
    """The files of a user, the newest first: those that are there, or those that were `deleted`. A deleted record
    whose bytes are there again, left from before an upload took it back, is in neither."""
    gone = File.deleted_at.is_not(None) & File.hash.not_in(select(File.hash).where(File.user_id == user_id, LIVE))
    async with session() as db:
        rows = await db.scalars(
            select(File)
            .where(File.user_id == user_id, gone if deleted else LIVE)
            .order_by(File.created_at.desc(), File.id)
            .limit(limit)
            .offset(offset)
        )
        return [_state(row) for row in rows]


async def stored_files(user_id: UUID) -> list[tuple[str, str]]:
    """Each file of a user, also a deleted one that can be restored: a name that tells it, and its key in the store."""
    query = (
        select(File.id, File.name, File.stored_key).where(File.user_id == user_id).order_by(File.created_at, File.id)
    )
    async with session() as db:
        return [(f"files/{file_id}/{name}", key) for file_id, name, key in await db.execute(query)]


async def get_file(user_id: UUID, file_id: UUID) -> FileState:
    async with session() as db:
        return _state(await _of_user(db, file_id, user_id))


async def is_reading(user_id: UUID) -> bool:
    """Whether a file of the user still waits to be read or is being read."""
    waiting = File.stage.in_([Stage.UPLOADED, Stage.READING])
    async with session() as db:
        return await db.scalar(select(File.id).where(File.user_id == user_id, waiting, LIVE).limit(1)) is not None


async def owner_of(file_id: UUID) -> UUID:
    """Whose file a job is about."""
    async with session() as db:
        return (await db.get_one(File, file_id)).user_id


async def original(user_id: UUID, file_id: UUID) -> Original:
    """The bytes as they were uploaded."""
    async with session() as db:
        row = await _of_user(db, file_id, user_id)
    return Original(content=await store.get(row.stored_key), content_type=content_type_of(row.name))


async def pages(user_id: UUID, file_id: UUID) -> tuple[int, int]:
    """How many pages of the file can be shown, and how many it has: a picture is one, a CSV export none."""
    found = await original(user_id, file_id)
    if found.content_type == "text/csv":
        return 0, 0
    count = await page_count(found.content) if found.content_type == "application/pdf" else 1
    return min(count, MAX_PAGES), count


async def page(user_id: UUID, file_id: UUID, number: int) -> Original:
    """One page of the file as a picture, from 1: a phone browser shows no PDF inside a page."""
    found = await original(user_id, file_id)
    drawn = []
    if found.content_type == "application/pdf" and number <= MAX_PAGES:
        drawn = await page_pictures(found.content, [number])
    elif found.content_type.startswith("image/") and number == 1:
        drawn = [await photo_picture(found.content, found.content_type)]
    if not drawn:
        raise NotFound("The file has no such page")
    return Original(content=drawn[0][1], content_type=drawn[0][0])
