"""`/files`: upload, list, get, the bytes, delete, and read again."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Response, UploadFile
from pydantic import BaseModel, ConfigDict

from wealth_book import book, extraction
from wealth_book.api.deps import CurrentUser, Offset
from wealth_book.platform import jobs
from wealth_book.platform.errors import Unavailable

router = APIRouter(prefix="/files", tags=["files"])

READ_JOB = "extraction.read"  # the job that reads a file


class Added(BaseModel):
    id: UUID


class FileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    stage: extraction.Stage
    stage_at: datetime
    reason: str | None
    booked: bool = False  # True: the books have taken this reading in


class FileList(BaseModel):
    items: list[FileOut]


@router.post("", status_code=201)
async def upload(file: UploadFile, user_id: CurrentUser) -> Added:
    # One byte past the bound is enough to tell that a file is over it.
    content = await file.read(extraction.MAX_FILE_BYTES + 1)
    file_id = await extraction.add_file(user_id, file.filename or "", content)
    try:
        await jobs.enqueue(READ_JOB, {"file_id": str(file_id)})
    except Unavailable:
        await extraction.discard(user_id, file_id)
        raise
    return Added(id=file_id)


def _out(state: extraction.FileState, booked: set[UUID]) -> FileOut:
    return FileOut.model_validate(state).model_copy(update={"booked": state.id in booked})


@router.get("", response_model=FileList)
async def list_files(
    user_id: CurrentUser,
    limit: Annotated[int, Query(ge=1, le=500)] = 50,
    offset: Offset = 0,
):
    booked = await book.booked_files(user_id)
    return {"items": [_out(of, booked) for of in await extraction.list_files(user_id, limit=limit, offset=offset)]}


@router.get("/{file_id}", response_model=FileOut)
async def get_file(file_id: UUID, user_id: CurrentUser):
    state = await extraction.get_file(user_id, file_id)
    return _out(state, await book.booked_files(user_id))


@router.post("/{file_id}/reading", status_code=202)
async def read_again(file_id: UUID, user_id: CurrentUser) -> None:
    before = await extraction.queue_again(user_id, file_id)
    try:
        await jobs.enqueue(READ_JOB, {"file_id": str(file_id)})
    except Unavailable:
        await extraction.put_back(before)
        raise
    await book.reading_anew(user_id, file_id)


@router.delete("/{file_id}", status_code=204)
async def delete_file(file_id: UUID, user_id: CurrentUser) -> None:
    await extraction.delete_file(user_id, file_id)
    await book.rebuild(user_id)  # what the file brought leaves the books before the answer


@router.get("/{file_id}/content", response_class=Response)
async def get_content(file_id: UUID, user_id: CurrentUser) -> Response:
    original = await extraction.original(user_id, file_id)
    # The type is set as a header so that no charset is added to it: a CSV may be in another one.
    headers = {
        "Content-Type": original.content_type,
        "Content-Disposition": "inline",
        "X-Content-Type-Options": "nosniff",
    }
    return Response(original.content, headers=headers)
