"""`/files`: upload, list, get, the bytes and the pages, delete, read again, and the password of a locked PDF.

With an upload or a second reading a person may say what the file is of. What they leave out stays as it was said
before, and `null` takes it back.
"""

from datetime import datetime
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Form, Path, Query, Response, UploadFile
from pydantic import BaseModel, ConfigDict, Field, SecretStr, StringConstraints

from wealth_book import assistant, book, extraction, ledger, reporting
from wealth_book.api.deps import CurrentUser, Name, Offset, enqueue_job, enqueue_matching
from wealth_book.money import Currency
from wealth_book.platform.errors import Invalid, NotFound, Unavailable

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
    locked: bool  # True: it waits for its password
    uploaded_at: datetime
    rows: int = 0  # the rows that its newest reading lists
    booked: bool = False  # True: the books have taken this reading in
    asks: list[book.Question] = []  # what it does not say and a person is asked


class FileList(BaseModel):
    items: list[FileOut]


class Pages(BaseModel):
    shown: int  # the pages that can be asked for; 0: there is nothing to look at
    count: int  # the pages of the file


class FoundAccount(BaseModel):
    """One account that an attempt read. `difference`: the first that its printed balances leave unexplained."""

    account: str | None  # the last four of its number
    institution: str | None
    difference: Decimal | None  # None: the file prints not both balances
    currency: str | None
    holdings: int


class AttemptOut(BaseModel):
    started_at: datetime
    ended_at: datetime
    reason: str | None  # why it failed
    note: str | None
    keywords: list[str]
    pages: list[int]
    model: str | None
    rows: int
    accounts: list[FoundAccount]


class Attempts(BaseModel):
    items: list[AttemptOut]


class Password(BaseModel):
    password: SecretStr  # in no log and no error


Keyword = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]


class Said(BaseModel):
    """What a person says a file is of."""

    account_id: UUID | None = None  # one of their own accounts
    currency: str | None = None  # of the amounts for which the file names none
    institution: Name | None = None  # the bank, card issuer or broker, over what the file prints
    note: str | None = Field(None, max_length=extraction.NOTE_LENGTH)  # what helps to read it
    keywords: list[Keyword] | None = Field(None, max_length=20)  # words that the file prints
    pages: list[Annotated[int, Field(ge=1, le=500)]] | None = Field(None, max_length=25)  # to look at closely


async def _said(user_id: UUID, said: Said, file_id: UUID | None) -> dict[str, object]:
    """What was said, as the file keeps it. An account or a currency that does not exist is refused."""
    given = said.model_dump(exclude_unset=True)
    kept: dict[str, object] = {}
    if "institution" in given:
        kept["said_institution"] = said.institution
    if "keywords" in given:
        kept["said_keywords"] = said.keywords or None
    if "pages" in given:
        kept["said_pages"] = sorted(set(said.pages or [])) or None
    if "note" in given:
        kept["said_note"] = (said.note or "").strip() or None
    if "currency" in given:
        kept["said_currency"] = None if said.currency is None else Currency(said.currency).code
    if "account_id" in given and said.account_id is None:
        kept["said_beside"] = kept["said_account"] = None
    elif "account_id" in given and said.account_id in await book.made_accounts(user_id):
        of = next(account for account in await ledger.accounts(user_id) if account.id == said.account_id)
        if of.type not in (ledger.AccountType.ASSET, ledger.AccountType.LIABILITY):
            raise Invalid("A file is of an account of the type asset or liability")
        kept["said_beside"], kept["said_account"] = None, of.id
        kept.setdefault("said_currency", of.currency)  # for a file that names none
    elif "account_id" in given:
        kept["said_account"] = None
        if not (files := (await book.files_of_accounts(user_id)).get(said.account_id)):
            raise NotFound("Account not found")
        if file_id in files:  # it is there already: the person says that it is rightly so
            kept["said_beside"] = file_id
        else:
            kept["said_beside"] = files[0]
            of = next(account for account in await ledger.accounts(user_id) if account.id == said.account_id)
            kept.setdefault("said_currency", of.currency)  # for a file that names none
    return kept


@router.post("", status_code=201)
async def upload(
    file: UploadFile,
    user_id: CurrentUser,
    account_id: Annotated[UUID | None, Form()] = None,
    currency: Annotated[str | None, Form()] = None,
    institution: Annotated[Name | None, Form()] = None,
    note: Annotated[str | None, Form(max_length=extraction.NOTE_LENGTH)] = None,
) -> Added:
    given = {"account_id": account_id, "currency": currency, "institution": institution, "note": note}
    said = await _said(user_id, Said(**{name: value for name, value in given.items() if value is not None}), None)
    # One byte past the bound is enough to tell that a file is over it.
    content = await file.read(extraction.MAX_FILE_BYTES + 1)
    file_id, was = await extraction.add_file(user_id, file.filename or "", content, said)
    if was is extraction.Stage.READ:  # a deleted file that was read before: nothing is read again
        await _taken_back(user_id, "file restored")
        return Added(id=file_id)
    try:
        await enqueue_job(READ_JOB, {"file_id": str(file_id)})
    except Unavailable:  # leave things as they were, so that the same file can be uploaded again
        await (extraction.discard if was is None else extraction.delete_file)(user_id, file_id)
        raise
    if was is not None:
        await book.reading_anew(user_id, file_id)
    return Added(id=file_id)


async def _taken_back(user_id: UUID, cause: str) -> None:
    await book.rebuild(user_id, cause)
    await enqueue_matching(user_id)  # files that came while it was away may list its payments


async def _out(user_id: UUID, states: list[extraction.FileState]) -> list[FileOut]:
    booked = await book.booked_files(user_id)
    asked = await book.questions(user_id)
    listed = await extraction.row_counts(user_id)
    return [
        FileOut.model_validate(of).model_copy(
            update={"booked": of.id in booked, "asks": asked.get(of.id, []), "rows": listed.get(of.id, 0)}
        )
        for of in states
    ]


@router.get("", response_model=FileList)
async def list_files(
    user_id: CurrentUser,
    limit: Annotated[int, Query(ge=1, le=500)] = 50,
    offset: Offset = 0,
    deleted: bool = False,  # True: those that were deleted, which can be restored or purged
):
    found = await extraction.list_files(user_id, limit=limit, offset=offset, deleted=deleted)
    return {"items": await _out(user_id, found)}


@router.get("/{file_id}", response_model=FileOut)
async def get_file(file_id: UUID, user_id: CurrentUser):
    [found] = await _out(user_id, [await extraction.get_file(user_id, file_id)])
    return found


@router.patch("/{file_id}", status_code=204)
async def say(file_id: UUID, body: Said, user_id: CurrentUser) -> None:
    """Answer what the file does not say, without reading it again: the books follow before the answer is back. A
    `note` helps only the next reading."""
    await extraction.get_file(user_id, file_id)
    await extraction.say_of(user_id, file_id, await _said(user_id, body, file_id))
    await book.rebuild(user_id, "file")


async def _queue_again(user_id: UUID, file_id: UUID, said: dict[str, object]) -> None:
    before = await extraction.queue_again(user_id, file_id, said)
    try:
        await enqueue_job(READ_JOB, {"file_id": str(file_id)})
    except Unavailable:
        await extraction.put_back(file_id, before)
        raise
    await book.reading_anew(user_id, file_id)


@router.post("/{file_id}/reading", status_code=202)
async def read_again(file_id: UUID, user_id: CurrentUser, body: Said | None = None) -> None:
    await extraction.get_file(user_id, file_id)  # a file of another is not found, whatever is said of it
    await _queue_again(user_id, file_id, await _said(user_id, body or Said(), file_id))


@router.post("/{file_id}/password", status_code=202)
async def unlock(file_id: UUID, body: Password, user_id: CurrentUser) -> None:
    await extraction.unlock(user_id, file_id, body.password.get_secret_value())
    await _queue_again(user_id, file_id, {})


@router.delete("/{file_id}", status_code=204)
async def delete_file(file_id: UUID, user_id: CurrentUser, purge: bool = False) -> None:
    """Delete a file: it is counted no more, and can be restored. With `purge` it is gone for good, the original
    included, with all that was read from it, what was said on it, and each chat and report package that names it; the
    page asks the person first."""
    if not purge:
        await extraction.delete_file(user_id, file_id)
        await book.rebuild(user_id, "file deleted")  # what the file brought leaves the books before the answer
        return
    gone = await book.purge(user_id, file_id)
    await assistant.forget(user_id, gone.mentions)
    await reporting.forget(user_id, gone.mentions)
    await extraction.purge_file(user_id, file_id)


@router.post("/{file_id}/restore", status_code=204)
async def restore_file(file_id: UUID, user_id: CurrentUser) -> None:
    await extraction.restore_file(user_id, file_id)
    await _taken_back(user_id, "file restored")


def _found(header: extraction.FileHeader) -> FoundAccount:
    # The first that does not add up, else one that does.
    check = next((of for of in header.checks if of.difference), next(iter(header.checks), None))
    return FoundAccount(
        account=header.account,
        institution=header.institution,
        difference=check.difference if check else None,
        currency=check.currency if check else None,
        holdings=len(header.listed.holdings) if header.listed else 0,
    )


@router.get("/{file_id}/readings", response_model=Attempts)
async def readings(file_id: UUID, user_id: CurrentUser):
    """Each attempt to read the file, the newest first, with what it found."""
    await extraction.get_file(user_id, file_id)
    return Attempts(
        items=[
            AttemptOut(
                started_at=of.started_at,
                ended_at=of.ended_at,
                reason=of.reason,
                note=of.note,
                keywords=of.keywords,
                pages=of.pages,
                model=of.model,
                rows=of.rows,
                accounts=[_found(header) for header in of.accounts],
            )
            for of in await extraction.attempts(user_id, file_id)
        ]
    )


@router.get("/{file_id}/pages", response_model=Pages)
async def pages(file_id: UUID, user_id: CurrentUser):
    shown, count = await extraction.pages(user_id, file_id)
    return Pages(shown=shown, count=count)


@router.get("/{file_id}/pages/{page}", response_class=Response)
async def page_picture(file_id: UUID, page: Annotated[int, Path(ge=1)], user_id: CurrentUser) -> Response:
    """One page of the file, drawn as a picture."""
    picture = await extraction.page(user_id, file_id, page)
    headers = {"Content-Type": picture.content_type, "X-Content-Type-Options": "nosniff"}
    return Response(picture.content, headers=headers)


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
