"""`/files`: upload, list, get, and the bytes."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Response, UploadFile
from pydantic import BaseModel, ConfigDict

from wealth_book import extraction
from wealth_book.api.deps import CurrentUser

router = APIRouter(prefix="/files", tags=["files"])


class Added(BaseModel):
    id: UUID


class FileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    stage: extraction.Stage
    stage_at: datetime


class FileList(BaseModel):
    items: list[FileOut]


@router.post("", status_code=201)
async def upload(file: UploadFile, user_id: CurrentUser) -> Added:
    # One byte past the bound is enough to tell that a file is over it.
    content = await file.read(extraction.MAX_FILE_BYTES + 1)
    return Added(id=await extraction.add_file(user_id, file.filename or "", content))


@router.get("", response_model=FileList)
async def list_files(
    user_id: CurrentUser,
    limit: Annotated[int, Query(ge=1, le=500)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    return {"items": await extraction.list_files(user_id, limit=limit, offset=offset)}


@router.get("/{file_id}", response_model=FileOut)
async def get_file(file_id: UUID, user_id: CurrentUser):
    return await extraction.get_file(user_id, file_id)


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
