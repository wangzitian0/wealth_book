"""`/source-rows` and `/file-headers`: what the files of the user say."""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import BaseModel, ConfigDict

from wealth_book import extraction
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


class FileHeaderList(BaseModel):
    items: list[FileHeaderOut]


@router.get("/source-rows", response_model=SourceRowList)
async def source_rows(
    user_id: CurrentUser,
    limit: Annotated[int, Query(ge=1, le=5000)] = 500,
    offset: Offset = 0,
):
    return {"items": await extraction.rows(user_id, limit=limit, offset=offset)}


@router.get("/file-headers", response_model=FileHeaderList)
async def file_headers(user_id: CurrentUser):
    return {"items": await extraction.headers(user_id)}
