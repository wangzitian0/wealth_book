"""The record of an uploaded file: receive it, list it, give it back."""

import hashlib
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import PurePath
from uuid import UUID, uuid4

from sqlalchemy import DateTime, String, UniqueConstraint, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Mapped, mapped_column

from wealth_book.platform import files as store
from wealth_book.platform.database import Base, IdMixin, OwnedMixin, TimeMixin, now, owned, session
from wealth_book.platform.errors import Conflict, Invalid, TooLarge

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


class File(IdMixin, OwnedMixin, TimeMixin, Base):
    __tablename__ = "files"
    __table_args__ = (UniqueConstraint("user_id", "hash"),)

    hash: Mapped[str] = mapped_column(String(64))  # SHA-256 of the bytes
    stored_key: Mapped[str]
    name: Mapped[str]
    stage: Mapped[str] = mapped_column(default=Stage.UPLOADED)
    stage_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


@dataclass(frozen=True)
class FileState:
    id: UUID
    name: str
    stage: Stage
    stage_at: datetime


@dataclass(frozen=True)
class Original:
    content: bytes
    content_type: str


def _content_type(name: str) -> str | None:
    return _CONTENT_TYPES.get(PurePath(name).suffix.lower())


def _state(row: File) -> FileState:
    return FileState(id=row.id, name=row.name, stage=Stage(row.stage), stage_at=row.stage_at)


async def add_file(user_id: UUID, name: str, content: bytes) -> UUID:
    """Store the bytes and record the file. The same bytes twice, under any name, are a conflict."""
    name = PurePath(name).name
    if (content_type := _content_type(name)) is None:
        raise Invalid("Upload a PDF, CSV, PNG or JPEG file")
    if len(content) > MAX_FILE_BYTES:
        raise TooLarge("A file is at most 10 MB")
    digest = hashlib.sha256(content).hexdigest()
    async with session() as db:
        if await db.scalar(select(File.id).where(File.user_id == user_id, File.hash == digest)):
            raise Conflict(_DUPLICATE)
    file_id = uuid4()
    key = f"files/{file_id}"
    await store.put(key, content, content_type)  # no transaction is open while the store is called
    async with session() as db:
        # Two uploads of one file at the same time both pass the check above: the unique key decides.
        added = await db.scalar(
            insert(File)
            .values(id=file_id, user_id=user_id, hash=digest, stored_key=key, name=name)
            .on_conflict_do_nothing(index_elements=[File.user_id, File.hash])
            .returning(File.id)
        )
    if added is None:
        raise Conflict(_DUPLICATE)
    return added


async def list_files(user_id: UUID, *, limit: int, offset: int) -> list[FileState]:
    """The files of a user, the newest first."""
    async with session() as db:
        rows = await db.scalars(
            select(File)
            .where(File.user_id == user_id)
            .order_by(File.created_at.desc(), File.id)
            .limit(limit)
            .offset(offset)
        )
        return [_state(row) for row in rows]


async def get_file(user_id: UUID, file_id: UUID) -> FileState:
    async with session() as db:
        return _state(await owned(db, File, file_id, user_id))


async def original(user_id: UUID, file_id: UUID) -> Original:
    """The bytes as they were uploaded."""
    async with session() as db:
        row = await owned(db, File, file_id, user_id)
    return Original(content=await store.get(row.stored_key), content_type=_content_type(row.name))
