"""`/valuations`: what a person types a thing is worth on a day, and the list of what was typed."""

from datetime import date
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from wealth_book import pricing
from wealth_book.api.deps import CurrentUser, Name, Text
from wealth_book.platform.database import session

router = APIRouter(prefix="/valuations", tags=["valuations"])

SourceText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=120, pattern=r"^[^\x00]*$")]


class TypedValue(BaseModel):
    kind: pricing.Kind
    name: Name  # which thing of this kind: the next value of the same one takes its place from its day
    day: date
    currency: str
    value: Decimal = Field(ge=0, max_digits=19, decimal_places=4)  # zero: the thing is gone
    basis: pricing.Basis | None = None
    note: Text | None = None
    # The document or account that says the value, and where in it.
    source: SourceText | None = None
    evidence_sha256: str | None = Field(default=None, pattern=r"^[0-9a-fA-F]{64}$")  # of that document


class ValuationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    kind: pricing.Kind
    name: str
    day: date
    currency: str
    value: Decimal
    basis: pricing.Basis | None
    note: str | None
    source: str | None
    evidence_sha256: str | None


class KindOut(BaseModel):
    kind: pricing.Kind
    label: str
    liquidity: pricing.Liquidity


class ValuationList(BaseModel):
    items: list[ValuationOut]  # the newest day first
    kinds: list[KindOut]  # what a value can be typed of


@router.get("", response_model=ValuationList)
async def valuations(user_id: CurrentUser):
    async with session() as db:
        stated = await pricing.stated_valuations(db, user_id)
    return {
        "items": stated[::-1],
        "kinds": [KindOut(kind=kind, label=of.label, liquidity=of.liquidity) for kind, of in pricing.KINDS.items()],
    }


@router.put("", status_code=204)
async def put_valuation(body: TypedValue, user_id: CurrentUser) -> None:
    await pricing.put_valuation(user_id, **dict(body))


@router.delete("/{valuation_id}", status_code=204)
async def delete_valuation(valuation_id: UUID, user_id: CurrentUser) -> None:
    await pricing.delete_valuation(user_id, valuation_id)
