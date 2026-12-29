"""`/dividends`: the dividends of the books, and what a person says was withheld from them."""

from datetime import date
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, Field

from wealth_book import ledger, portfolio
from wealth_book.api.deps import CurrentUser, Text

router = APIRouter(tags=["portfolio"])

# An amount that is stored, above zero.
AMOUNT = Field(gt=0, max_digits=19, decimal_places=4)


class Withheld(BaseModel):
    day: date  # of the payment, as a statement lists it
    currency: str
    net: Decimal = AMOUNT  # what arrived
    tax: Decimal = AMOUNT  # what was withheld before it did
    security: Text = Field(default="", max_length=200)  # that paid it


class DividendOut(BaseModel):
    id: UUID | None  # of what was said of it; None: nothing was
    day: date
    currency: str
    net: Decimal
    tax: Decimal
    gross: Decimal
    security: str
    memo: str | None  # of the movement in the books; None: no file lists such a payment


class DividendList(BaseModel):
    items: list[DividendOut]  # the newest day first


@router.get("/dividends", response_model=DividendList)
async def dividends(user_id: CurrentUser):
    found = await portfolio.dividends(user_id, *await ledger.journal(user_id, until=date.max))
    return {
        "items": [
            DividendOut(
                id=of.record_id,
                day=of.day,
                currency=of.currency,
                net=of.net,
                tax=of.tax,
                gross=of.gross,
                security=of.security,
                memo=None if of.entry is None else of.entry.memo,
            )
            for of in sorted(found, key=lambda of: of.day, reverse=True)
        ]
    }


@router.put("/dividends", status_code=204)
async def put_withheld(body: Withheld, user_id: CurrentUser) -> None:
    await portfolio.put_withheld(user_id, body.day, body.currency, body.net, body.tax, body.security.strip())


@router.delete("/dividends/{record_id}", status_code=204)
async def delete_withheld(record_id: UUID, user_id: CurrentUser) -> None:
    await portfolio.delete_withheld(user_id, record_id)
