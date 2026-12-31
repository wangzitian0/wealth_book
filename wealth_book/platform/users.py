"""Users, and the settings a user chose."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from infra2_sdk.auth import Auth
from sqlalchemy import Column, DateTime, DefaultClause, String, func, select, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession

from wealth_book.money import Currency
from wealth_book.platform.database import Base, now
from wealth_book.platform.errors import NotFound

DEFAULT_BASE_CURRENCY = "SGD"
DEFAULT_LOOK_BUDGET_TOKENS = 150_000

_users = Auth.metadata.tables["users"].to_metadata(Base.metadata)
_users.c.id.server_default = DefaultClause(text("gen_random_uuid()"))
for _col in (
    Column("created_at", DateTime(timezone=True), nullable=False, default=now, server_default=func.now()),
    Column("updated_at", DateTime(timezone=True), nullable=False, default=now, onupdate=now, server_default=func.now()),
    Column("name", String, nullable=True),
    Column("base_currency", String(3), nullable=False, default=DEFAULT_BASE_CURRENCY, server_default=text("'SGD'")),
    Column("settings", JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")),
):
    _users.append_column(_col)
for _table in ("api_keys", "oauth_accounts"):
    Auth.metadata.tables[_table].to_metadata(Base.metadata)


class User(Base):
    __table__ = _users


@dataclass(frozen=True)
class UserSettings:
    base_currency: str
    default_currency: str | None  # of a file that prints none; None: the base currency
    look_budget_tokens: int
    ai_classification: bool
    fetch_prices: bool  # ask the market for prices and exchange rates without being told
    accounting_standard: str  # "HK" or "US": whose upper levels the statements stand under


async def get_user(db: AsyncSession, user_id: UUID) -> User:
    if (user := await db.get(User, user_id)) is None:
        raise NotFound("User not found")
    return user


async def every_id(db: AsyncSession) -> list[UUID]:
    return list(await db.scalars(select(User.id)))


async def settings_of(db: AsyncSession, user_id: UUID) -> UserSettings:
    user = await get_user(db, user_id)
    return UserSettings(
        user.base_currency,
        user.settings.get("default_currency"),
        user.settings.get("look_budget_tokens", DEFAULT_LOOK_BUDGET_TOKENS),
        user.settings.get("ai_classification", True),
        user.settings.get("fetch_prices", True),
        user.settings.get("accounting_standard", "HK"),
    )


async def update_settings(db: AsyncSession, user_id: UUID, changes: Mapping[str, Any]) -> UserSettings:
    user = await get_user(db, user_id)
    if "base_currency" in changes:
        user.base_currency = Currency(changes["base_currency"]).code
    kept = {
        name: changes[name]
        for name in ("look_budget_tokens", "ai_classification", "fetch_prices", "accounting_standard")
        if name in changes
    }
    if "default_currency" in changes:  # None takes it back
        said = changes["default_currency"]
        kept["default_currency"] = None if said is None else Currency(said).code
    if kept:
        user.settings = {**user.settings, **kept}
    return await settings_of(db, user_id)
