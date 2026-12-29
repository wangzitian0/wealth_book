"""What a unit of a security is worth: the price that a list of holdings prints, and a newer one that a person
states."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import Numeric, String, UniqueConstraint, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from wealth_book.money import Currency, InvalidCurrencyError, to_money
from wealth_book.platform.database import Base, IdMixin, OwnedMixin, session
from wealth_book.platform.errors import Invalid


class PriceRow(IdMixin, OwnedMixin, Base):
    __tablename__ = "prices"
    __table_args__ = (UniqueConstraint("user_id", "symbol", "day"),)

    symbol: Mapped[str]  # in capitals: the symbol, or the name of a security that has none
    day: Mapped[date]
    currency: Mapped[str] = mapped_column(String(3))
    price: Mapped[Decimal] = mapped_column(Numeric(23, 8))


@dataclass(frozen=True)
class Price:
    symbol: str
    day: date
    currency: str
    price: Decimal


@dataclass(frozen=True)
class Worth:
    """What the units of one security are worth, and the price and day that say so."""

    price: Decimal | None
    price_day: date
    currency: str
    value: Decimal | None  # None: neither a value nor a price is there


async def put_price(user_id: UUID, symbol: str, day: date, currency: str, price: Decimal) -> None:
    try:
        currency = Currency(currency).code
    except InvalidCurrencyError as error:
        raise Invalid("currency is not an ISO 4217 currency code") from error
    said = {"currency": currency, "price": price}
    async with session() as db:
        await db.execute(
            insert(PriceRow)
            .values(id=uuid4(), user_id=user_id, symbol=symbol.strip().upper(), day=day, **said)
            .on_conflict_do_update(index_elements=["user_id", "symbol", "day"], set_=said)
        )


async def stated_prices(db: AsyncSession, user_id: UUID) -> list[Price]:
    """Every price that the user stated, day by day."""
    query = select(PriceRow).where(PriceRow.user_id == user_id).order_by(PriceRow.day)
    return [Price(row.symbol, row.day, row.currency, row.price) for row in await db.scalars(query)]


def printed_value(value: Decimal | None, units: Decimal | None, price: Decimal | None) -> Decimal | None:
    """The value that a list prints for a holding; where it prints units and a price only, the one times the other."""
    if value is not None or units is None or price is None:
        return value
    return to_money(units * price)


def worth(listed: Worth, units: Decimal | None, symbol: str, stated: Sequence[Price], on: date) -> Worth:
    """The worth on a day of what a list shows. A price that a person states for a day from that of the list to this
    one is newer than the list, and the last such price counts: on the day of the list a person's word wins."""
    newer = [of for of in stated if of.symbol == symbol.upper() and listed.price_day <= of.day <= on]
    if units is None or not newer:
        return listed
    latest = max(newer, key=lambda of: of.day)
    return Worth(latest.price, latest.day, latest.currency, to_money(units * latest.price))
