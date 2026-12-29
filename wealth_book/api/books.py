"""`/accounts`, `/journal-entries`, `/resolutions`, `/to-confirm`, and what a person says back to the books."""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import BaseModel, ConfigDict, Field

from wealth_book import book, ledger, pricing
from wealth_book.api.deps import CurrentUser, Offset
from wealth_book.platform import users
from wealth_book.platform.database import session

router = APIRouter(tags=["books"])


class BalanceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    currency: str
    amount: Decimal
    base_amount: Decimal | None


class AccountOut(BaseModel):
    id: UUID
    type: ledger.AccountType
    nature: ledger.Nature | None
    name: str
    currency: str
    confirmed: bool
    file_ids: list[UUID]
    balances: list[BalanceOut]


class AccountList(BaseModel):
    items: list[AccountOut]


class LineOut(BaseModel):
    account_id: UUID
    direction: ledger.Direction
    amount: Decimal
    currency: str
    rate: Decimal | None
    base_amount: Decimal | None
    category: str | None


class EntryOut(BaseModel):
    id: UUID
    day: date
    memo: str
    source_id: UUID
    base_currency: str
    lines: list[LineOut]
    gap_from: date | None
    gap_to: date | None


class EntryList(BaseModel):
    items: list[EntryOut]


class ResolutionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    row_id: UUID
    account_id: UUID
    event_id: UUID
    other_event_id: UUID | None
    reason: str


class ResolutionList(BaseModel):
    items: list[ResolutionOut]


class MovementOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    row_id: UUID
    file_id: UUID
    day: date
    text: str
    amount: Decimal


class PointOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    kind: Literal["file", "difference", "payer"]
    name: str
    file_id: UUID | None
    reason: str | None
    money_in: bool | None
    currency: str | None
    amount: Decimal | None
    base_amount: Decimal | None
    day: date | None
    gap_from: date | None
    gap_to: date | None
    movements: list[MovementOut]


class PointList(BaseModel):
    items: list[PointOut]


class Word(BaseModel):
    row_id: UUID
    category: book.Category | None  # None takes the word back
    for_payer: bool = False  # True: it holds for every movement of the payer of this row


class Rate(BaseModel):
    currency: str
    day: date
    rate: Decimal = Field(gt=0, max_digits=19, decimal_places=6)  # one unit of it in the base currency


@router.get("/accounts", response_model=AccountList)
async def accounts(user_id: CurrentUser, as_of: date | None = None):
    files = await book.files_of_accounts(user_id)
    balances: dict[UUID, list] = {}
    for balance in await ledger.balances(user_id, as_of=as_of):
        balances.setdefault(balance.account_id, []).append(BalanceOut.model_validate(balance))
    return {
        "items": [
            AccountOut(
                id=account.id,
                type=account.type,
                nature=account.nature,
                name=account.name,
                currency=account.currency,
                confirmed=account.confirmed,
                file_ids=files.get(account.id, []),
                balances=balances.get(account.id, []),
            )
            for account in await ledger.accounts(user_id)
        ]
    }


@router.get("/journal-entries", response_model=EntryList)
async def journal_entries(
    user_id: CurrentUser,
    limit: Annotated[int, Query(ge=1, le=5000)] = 500,
    offset: Offset = 0,
):
    return {
        "items": [
            EntryOut(
                id=entry.id,
                day=entry.day,
                memo=entry.memo,
                source_id=entry.source_id,
                base_currency=entry.base_currency,
                lines=[
                    LineOut(
                        account_id=line.account_id,
                        direction=line.direction,
                        amount=line.amount,
                        currency=line.currency,
                        rate=line.rate,
                        base_amount=ledger.base_amount(line, entry.base_currency),
                        category=line.category,
                    )
                    for line in entry.lines
                ],
                gap_from=entry.gap_from,
                gap_to=entry.gap_to,
            )
            for entry in await ledger.entries(user_id, limit=limit, offset=offset)
        ]
    }


@router.get("/resolutions", response_model=ResolutionList)
async def resolutions(
    user_id: CurrentUser,
    limit: Annotated[int, Query(ge=1, le=5000)] = 500,
    offset: Offset = 0,
):
    return {"items": await book.resolutions(user_id, limit=limit, offset=offset)}


@router.get("/to-confirm", response_model=PointList)
async def to_confirm(user_id: CurrentUser):
    return {"items": await book.to_confirm(user_id)}


@router.put("/judgements", status_code=204)
async def say(body: Word, user_id: CurrentUser) -> None:
    await book.say(user_id, body.row_id, body.category, for_payer=body.for_payer)


@router.put("/exchange-rates", status_code=204)
async def put_rate(body: Rate, user_id: CurrentUser) -> None:
    async with session() as db:
        base = (await users.settings_of(db, user_id)).base_currency
    await pricing.put_rate(user_id, body.currency, base, body.day, body.rate)
    await book.rebuild(user_id)
