"""`/settings`: what the user chose."""

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from wealth_book import book, pricing
from wealth_book.api.deps import CurrentUser
from wealth_book.platform import users
from wealth_book.platform.database import session

router = APIRouter(prefix="/settings", tags=["settings"])


class Settings(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    base_currency: str
    default_currency: str | None
    look_budget_tokens: int
    ai_classification: bool
    fetch_prices: bool
    accounting_standard: book.Standard


class SettingsChanges(BaseModel):
    base_currency: str | None = None
    default_currency: str | None = None  # null takes it back
    look_budget_tokens: int | None = Field(default=None, ge=0)
    ai_classification: bool | None = None
    fetch_prices: bool | None = None
    accounting_standard: book.Standard | None = None


@router.get("", response_model=Settings)
async def read(user_id: CurrentUser):
    async with session() as db:
        return await users.settings_of(db, user_id)


@router.patch("", response_model=Settings)
async def change(body: SettingsChanges, user_id: CurrentUser):
    async with session() as db:
        said = body.model_dump(exclude_unset=True)
        changes = {name: value for name, value in said.items() if value is not None or name == "default_currency"}
        changed = await users.update_settings(db, user_id, changes)
    if body.base_currency is not None:
        # Every entry is worth something else in another base currency.
        await book.rebuild(user_id, "base currency")
    elif body.fetch_prices:
        # What was not asked of the market while this was off is asked now.
        pricing.ask_again()
        await book.rebuild(user_id, "rates")
    return changed
