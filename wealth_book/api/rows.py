"""`/source-rows` and `/file-headers`: what the files of the user say, all of them or one."""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import BaseModel, ConfigDict

from wealth_book import book, extraction
from wealth_book.api.deps import CurrentUser, Offset

router = APIRouter(tags=["rows"])


class SourceRowOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    file_id: UUID
    account_id: UUID
    position: int
    date: date | None
    direction: Literal["in", "out"] | None
    amount: Decimal | None
    currency: str | None
    text: str
    balance_after: Decimal | None
    cells: list[str]
    picture: str  # what a picture in the file says of the row; empty without one
    transaction: bool  # false: a total, a limit, a note or a balance of the file, which no count or list takes


class SourceRowList(BaseModel):
    items: list[SourceRowOut]


class BalanceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    kind: Literal["opening", "closing", "ledger", "available"]
    amount: Decimal
    currency: str | None
    on: date | None


class CheckOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    currency: str | None
    difference: Decimal


class HoldingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    position: int
    symbol: str | None
    name: str | None
    units: Decimal | None
    price: Decimal | None
    value: Decimal | None
    cost: Decimal | None
    currency: str | None


class HoldingListOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    on: date | None
    holdings: list[HoldingOut]
    total: Decimal | None  # as the file prints it


class HoldingCheckOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    currency: str | None
    difference: Decimal
    says: str


class FileHeaderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    file_id: UUID
    account_id: UUID
    account: str | None
    institution: str | None
    card: bool
    balances: list[BalanceOut]
    checks: list[CheckOut]
    listed: HoldingListOut | None
    holding_checks: list[HoldingCheckOut]  # what of the list does not add up
    start: date | None  # the first and the last day that the file shows of the account
    end: date | None
    book_account: str | None = None  # the name of the account of the books; None while the file is not in them


class FileHeaderList(BaseModel):
    items: list[FileHeaderOut]


@router.get("/source-rows", response_model=SourceRowList)
async def source_rows(
    user_id: CurrentUser,
    limit: Annotated[int, Query(ge=1, le=5000)] = 500,
    offset: Offset = 0,
    file_id: UUID | None = None,
):
    return {"items": await extraction.rows(user_id, limit=limit, offset=offset, file_id=file_id)}


@router.get("/file-headers", response_model=FileHeaderList)
async def file_headers(user_id: CurrentUser, file_id: UUID | None = None):
    headers = await extraction.headers(user_id, file_id=file_id)
    names = {key: holder.name for key, holder in (await book.holders(user_id)).items()}
    # A receipt that a statement lists has no account of its own: it is on the account that paid, as its row is.
    receipts = {of.file_id for of in headers if of.receipt and of.account_id not in names}
    if receipts:
        on = await book.row_accounts(user_id)
        for receipt in receipts:
            for line in await extraction.rows(user_id, limit=None, offset=0, file_id=receipt):
                if line.id in on:
                    names.setdefault(line.account_id, on[line.id])
    return {
        "items": [
            FileHeaderOut.model_validate(of).model_copy(update={"book_account": names.get(of.account_id)})
            for of in headers
        ]
    }
