"""`/tags`: the labels of a person, a tree whose tops are groups, and what the model judged of them."""

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict

from wealth_book import book
from wealth_book.api.deps import CurrentUser, Name, enqueue_job
from wealth_book.platform import errors

router = APIRouter(prefix="/tags", tags=["tags"])

TAG_JOB = "book.tag"  # asks the model which payers have which labels


class TagOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    parent_id: UUID | None  # None: a group
    group_id: UUID
    name: str
    built_in: bool  # the product brings it: it can be renamed, not removed
    several: bool  # of a group: a transaction can have several of its labels
    keeps_one: bool  # of a group: it takes one label and cannot be set to take several


class ListedTag(TagOut):
    filed: int  # how many transactions are filed under it, or under a label below it
    asking: bool  # the model is being asked which payers it fits


class JudgedOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tag_id: UUID | None  # the new label that was asked about; None: money whose category changed, or judged again
    at: datetime
    moved: int  # how many transactions got other labels


class TagList(BaseModel):
    items: list[ListedTag]  # a parent before its children
    judging: bool  # the model is judging labels now
    judged: list[JudgedOut]  # the latest judgings that moved something and can be undone, the latest first


class NewTag(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name
    parent_id: UUID | None = None  # None: a new group


class TagChanges(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name | None = None
    several: bool | None = None  # of a group: whether it takes several labels of a transaction


async def _queue(user_id: UUID, run_id: UUID) -> None:
    try:
        await enqueue_job(TAG_JOB, {"user_id": str(user_id), "run_id": str(run_id)})
    except errors.Unavailable:  # what was said is saved already; the next file or judging asks
        await book.labels_not_queued(user_id, run_id)


async def judge_labels_again(user_id: UUID) -> None:
    """After a category was changed: a job asks the model once more about the money that has another one now."""
    if run_id := await book.labels_asked(user_id):
        await _queue(user_id, run_id)


@router.get("", response_model=TagList)
async def tags(user_id: CurrentUser):
    found = await book.tag_tree(user_id)
    counts, asking = await book.filed_counts(user_id), await book.asked_about(user_id)
    return {
        "items": [
            ListedTag(**TagOut.model_validate(of).model_dump(), filed=counts[of.id], asking=of.id in asking)
            for of in found.tags.values()
        ],
        "judging": bool(asking),
        "judged": [JudgedOut.model_validate(of) for of in await book.judged(user_id)],
    }


@router.post("", status_code=201, response_model=TagOut)
async def add(body: NewTag, user_id: CurrentUser):
    """A label of the person's own. A job then asks the model which payers have it."""
    added = await book.add_tag(user_id, body.name, body.parent_id)
    if added.parent_id is not None:  # a group files nothing
        await _queue(user_id, await book.labels_asked(user_id, added.id))
    return added


@router.patch("/{tag_id}", response_model=TagOut)
async def change(tag_id: UUID, body: TagChanges, user_id: CurrentUser):
    return await book.change_tag(user_id, tag_id, name=body.name, several=body.several)


@router.delete("/{tag_id}", status_code=204)
async def remove(tag_id: UUID, user_id: CurrentUser) -> None:
    """Take a label of the person's own away, with what is under it."""
    await book.remove_tag(user_id, tag_id)


@router.post("/judged/{run_id}/undo", status_code=204)
async def undo_judged(run_id: UUID, user_id: CurrentUser) -> None:
    """The labels that the model gave before a judging hold again. What a person said stays."""
    await book.undo_judged(user_id, run_id)
