"""`/accounts`, `/journal-entries`, `/resolutions`, `/categories`, `/payers`, `/to-confirm`, and what a person says
back to the books and to the prices."""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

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


# The database holds no zero byte in a text.
AccountName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, pattern=r"^[^\x00]*$")]


class MovementOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    row_id: UUID
    file_id: UUID
    day: date
    text: str
    amount: Decimal
    by_person: bool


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
    row_id: UUID | None
    category: book.Category | None
    account: str | None
    by_person: bool
    transfer: bool
    movements: list[MovementOut]


class PointList(BaseModel):
    items: list[PointOut]


class CategoryOut(BaseModel):
    code: book.Category
    label: str
    side: Literal["in", "out", "either"]  # income, spending, or neither earned nor spent
    meaning: str
    takes_account: bool  # a person can name an account of their own under it
    accounts: list[str]  # those that they have named


class CategoryList(BaseModel):
    items: list[CategoryOut]


class Word(BaseModel):
    row_id: UUID
    category: book.Category | None  # None takes the word back
    for_payer: bool = False  # True: it holds for every movement of the payer of this row
    account: AccountName | None = None  # an account of the category; one that is not there yet is made


class Words(BaseModel):
    items: list[Word]


class Rate(BaseModel):
    currency: str
    day: date
    rate: Decimal = Field(gt=0, max_digits=19, decimal_places=6)  # one unit of it in the base currency


class Price(BaseModel):
    symbol: str = Field(min_length=1, max_length=200)  # or the name of a security that has no symbol
    day: date
    currency: str
    price: Decimal = Field(gt=0, max_digits=19, decimal_places=8)  # of one unit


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


_SIDES = {ledger.AccountType.INCOME: "in", ledger.AccountType.EXPENSE: "out"}


@router.get("/categories", response_model=CategoryList)
async def categories(user_id: CurrentUser):
    """The categories that a person can choose."""
    named = await book.named_accounts(user_id)
    return {
        "items": [
            CategoryOut(
                code=code,
                label=code.value.replace("_", " ").capitalize(),
                side=_SIDES.get(of.type, "either"),
                meaning=of.meaning,
                takes_account=of.type is not None,
                accounts=named.get(code, []),
            )
            for code, of in book.CATEGORIES.items()
            if code is not book.Category.TO_CONFIRM
        ]
    }


@router.get("/payers", response_model=PointList)
async def payers(user_id: CurrentUser):
    return {"items": await book.payer_list(user_id)}


@router.get("/to-confirm", response_model=PointList)
async def to_confirm(user_id: CurrentUser):
    return {"items": await book.to_confirm(user_id)}


@router.put("/judgements", status_code=204)
async def say(body: Words, user_id: CurrentUser) -> None:
    answers = [book.Answer(of.row_id, of.category, of.for_payer, of.account) for of in body.items]
    await book.say(user_id, answers)


@router.put("/exchange-rates", status_code=204)
async def put_rate(body: Rate, user_id: CurrentUser) -> None:
    async with session() as db:
        base = (await users.settings_of(db, user_id)).base_currency
    await pricing.put_rate(user_id, body.currency, base, body.day, body.rate)
    await book.rebuild(user_id)


@router.put("/prices", status_code=204)
async def put_price(body: Price, user_id: CurrentUser) -> None:
    await pricing.put_price(user_id, body.symbol, body.day, body.currency, body.price)
