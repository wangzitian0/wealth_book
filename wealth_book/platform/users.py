"""Users, and the settings a user chose."""

import asyncio
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any
from uuid import UUID

import bcrypt
from sqlalchemy import String, func, select
from sqlalchemy.dialects.postgresql import JSONB, insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from wealth_book.money import Currency, InvalidCurrencyError
from wealth_book.platform.config import config
from wealth_book.platform.database import Base, IdMixin, TimeMixin
from wealth_book.platform.errors import Conflict, Invalid, NotFound

DEFAULT_BASE_CURRENCY = "SGD"
# The model tokens that one upload may spend on a second look, unless the user says otherwise.
DEFAULT_LOOK_BUDGET_TOKENS = 150_000


class User(IdMixin, TimeMixin, Base):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(unique=True)  # case-folded
    password_hash: Mapped[str]
    name: Mapped[str | None]
    base_currency: Mapped[str] = mapped_column(String(3), default=DEFAULT_BASE_CURRENCY)
    reporting_standard: Mapped[str | None]
    settings: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)


@dataclass(frozen=True)
class UserSettings:
    base_currency: str
    reporting_standard: str | None
    look_budget_tokens: int
    ai_classification: bool  # False: the model says of no payer what it is; the person does


def normalize_email(email: str) -> str:
    return email.strip().casefold()


async def register(db: AsyncSession, email: str, password: str, name: str | None) -> User:
    """The first account only, unless the operator enables more: one household is one login."""
    if not config().registration_open:
        # One at a time: registrations that arrive together would each find the table empty.
        await db.execute(select(func.pg_advisory_xact_lock(func.hashtextextended("register", 0))))
        if await db.scalar(select(User.id).limit(1)):
            raise Conflict("Registration is closed")
    password_hash = await asyncio.to_thread(bcrypt.hashpw, password.encode(), bcrypt.gensalt())
    user = await db.scalar(
        insert(User)
        .values(email=normalize_email(email), password_hash=password_hash.decode(), name=name)
        .on_conflict_do_nothing(index_elements=[User.email])
        .returning(User)
    )
    if user is None:
        raise Conflict("Email already registered")
    return user


async def get_user(db: AsyncSession, user_id: UUID) -> User:
    user = await db.get(User, user_id)
    if user is None:
        raise NotFound("User not found")
    return user


async def every_id(db: AsyncSession) -> list[UUID]:
    """Who the app has: for what it does for each of them without being asked."""
    return list(await db.scalars(select(User.id)))


async def settings_of(db: AsyncSession, user_id: UUID) -> UserSettings:
    user = await get_user(db, user_id)
    return UserSettings(
        base_currency=user.base_currency,
        reporting_standard=user.reporting_standard,
        look_budget_tokens=user.settings.get("look_budget_tokens", DEFAULT_LOOK_BUDGET_TOKENS),
        ai_classification=user.settings.get("ai_classification", True),
    )


async def update_settings(db: AsyncSession, user_id: UUID, changes: Mapping[str, Any]) -> UserSettings:
    """Change the settings that `changes` names; the others stay."""
    user = await get_user(db, user_id)
    if "base_currency" in changes:
        try:
            user.base_currency = Currency(changes["base_currency"]).code
        except InvalidCurrencyError as error:
            raise Invalid("base_currency is not an ISO 4217 currency code") from error
    if "reporting_standard" in changes:
        user.reporting_standard = changes["reporting_standard"]
    kept = {name: changes[name] for name in ("look_budget_tokens", "ai_classification") if name in changes}
    if kept:
        user.settings = {**user.settings, **kept}
    return await settings_of(db, user_id)
