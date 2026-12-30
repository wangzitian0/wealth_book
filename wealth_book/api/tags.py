"""`/tags`: the labels of a person, a tree whose tops are groups."""

from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict

from wealth_book import book
from wealth_book.api.deps import CurrentUser, Name, enqueue_job
from wealth_book.platform import errors

router = APIRouter(prefix="/tags", tags=["tags"])

TAG_JOB = "book.tag"  # asks the model which payers a new label fits


class TagOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    parent_id: UUID | None  # None: a group
    group_id: UUID
    name: str
    built_in: bool  # the product brings it: it can be renamed, not removed


class ListedTag(TagOut):
    filed: int  # how many transactions are filed under it, or under a label below it
    asking: bool  # the model is being asked which payers it fits


class TagList(BaseModel):
    items: list[ListedTag]  # a parent before its children


class NewTag(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name
    parent_id: UUID | None = None  # None: a new group


class Renamed(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name


@router.get("", response_model=TagList)
async def tags(user_id: CurrentUser):
    found = await book.tag_tree(user_id)
    counts, asking = await book.filed_counts(user_id), await book.asked_about(user_id)
    return {
        "items": [
            ListedTag(**TagOut.model_validate(of).model_dump(), filed=counts[of.id], asking=of.id in asking)
            for of in found.tags.values()
        ]
    }


@router.post("", status_code=201, response_model=TagOut)
async def add(body: NewTag, user_id: CurrentUser):
    """A label of the person's own. A job then asks the model which payers have it."""
    added = await book.add_tag(user_id, body.name, body.parent_id)
    if added.parent_id is not None:  # a group files nothing
        await book.tag_asked(user_id, added.id)
        try:
            await enqueue_job(TAG_JOB, {"user_id": str(user_id), "tag_id": str(added.id)})
        except errors.Unavailable:  # the label is kept; the next file or judging asks about it
            await book.tag_not_queued(user_id, added.id)
    return added


@router.patch("/{tag_id}", response_model=TagOut)
async def rename(tag_id: UUID, body: Renamed, user_id: CurrentUser):
    return await book.rename_tag(user_id, tag_id, body.name)


@router.delete("/{tag_id}", status_code=204)
async def remove(tag_id: UUID, user_id: CurrentUser) -> None:
    """Take a label of the person's own away, with what is under it."""
    await book.remove_tag(user_id, tag_id)
