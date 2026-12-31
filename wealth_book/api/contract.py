"""Routes whose shape is agreed and whose answer is not worked out yet: each takes its input, checks it, and answers
501. A route moves to the module of its subject when it is built. Money here is, as everywhere, worked out by the
server: `amount` is in the currency of the response, `native_amount` in `source_currency`.
"""

from datetime import date
from decimal import Decimal
from typing import Literal
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel

from wealth_book.api.deps import CurrentUser, Name, period
from wealth_book.platform import errors

router = APIRouter(tags=["not built yet"], responses={501: {"description": "Not built yet"}})


def _not_built() -> None:
    raise errors.NotBuilt("Not built yet: the shape of this answer is agreed, what works it out is not written.")


# Income statement and cash flow


class TagEntry(BaseModel):
    transaction_id: UUID
    day: date  # of the transaction
    paid_on: date | None  # when cash moved; None: still owed
    memo: str
    amount: Decimal


class TagFlow(BaseModel):
    money_in: Decimal
    money_out: Decimal
    net: Decimal
    items: list[TagEntry]


class TagChild(BaseModel):
    tag_id: UUID
    name: str
    money_in: Decimal
    money_out: Decimal
    net: Decimal


class TagStatement(BaseModel):
    tag_id: UUID
    path: list[str]
    currency: str
    paid: TagFlow  # cash that moved in the period
    incurred: TagFlow  # dated in the period
    owed: TagFlow  # not paid at its end
    children: list[TagChild]


@router.get("/reports/tag", response_model=TagStatement)
async def tag_statement(user_id: CurrentUser, tag_id: UUID, start_date: date, end_date: date):
    """One label of the cash flow statement, seen three ways."""
    period(start_date, end_date)
    _not_built()


# Kinds of assets of one's own


class NewAssetKind(BaseModel):
    name: Name
    unit: Name  # what one of them is called
    price_source: Literal["typed", "statement", "market"]


class AssetKindOut(NewAssetKind):
    id: UUID


class AssetKindList(BaseModel):
    items: list[AssetKindOut]  # of one's own; the built-in kinds are the values of `kind` of `POST /assets`


@router.get("/asset-kinds", response_model=AssetKindList)
async def asset_kinds(user_id: CurrentUser):
    _not_built()


@router.post("/asset-kinds", response_model=AssetKindOut, status_code=201)
async def add_asset_kind(body: NewAssetKind, user_id: CurrentUser):
    _not_built()


@router.delete("/asset-kinds/{kind_id}", status_code=204)
async def remove_asset_kind(kind_id: UUID, user_id: CurrentUser) -> None:
    _not_built()
