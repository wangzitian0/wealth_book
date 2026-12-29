"""Exchange rates of a user: one for a pair of currencies and a day."""

from collections.abc import Mapping
from datetime import date
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import Numeric, String, UniqueConstraint, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from wealth_book.money import Currency, InvalidCurrencyError
from wealth_book.platform.database import Base, IdMixin, OwnedMixin, session
from wealth_book.platform.errors import Invalid


class ExchangeRateRow(IdMixin, OwnedMixin, Base):
    __tablename__ = "exchange_rates"
    __table_args__ = (UniqueConstraint("user_id", "currency", "quote", "day"),)

    currency: Mapped[str] = mapped_column(String(3))
    quote: Mapped[str] = mapped_column(String(3))  # one unit of `currency` is `rate` units of this
    day: Mapped[date]
    rate: Mapped[Decimal] = mapped_column(Numeric(19, 6))


async def put_rate(user_id: UUID, currency: str, quote: str, day: date, rate: Decimal) -> None:
    try:
        currency = Currency(currency).code
    except InvalidCurrencyError as error:
        raise Invalid("currency is not an ISO 4217 currency code") from error
    async with session() as db:
        await db.execute(
            insert(ExchangeRateRow)
            .values(id=uuid4(), user_id=user_id, currency=currency, quote=quote, day=day, rate=rate)
            .on_conflict_do_update(index_elements=["user_id", "currency", "quote", "day"], set_={"rate": rate})
        )


async def stored_rates(db: AsyncSession, user_id: UUID, quote: str) -> dict[str, dict[date, Decimal]]:
    found: dict[str, dict[date, Decimal]] = {}
    query = select(ExchangeRateRow).where(ExchangeRateRow.user_id == user_id, ExchangeRateRow.quote == quote)
    for row in await db.scalars(query):
        found.setdefault(row.currency, {})[row.day] = row.rate
    return found


def rate_of(days: Mapping[date, Decimal] | None, on: date) -> Decimal | None:
    """The rate of a day, else of the nearest day that has one, the earlier of two. `None`: none is stored."""
    if not days:
        return None
    return days[min(days, key=lambda known: (abs((known - on).days), known))]
