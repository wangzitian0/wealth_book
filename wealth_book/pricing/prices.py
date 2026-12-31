"""What a unit of a security is worth: the price that a list of holdings prints, a newer one that a person states,
and the closes that are fetched from the market."""

import asyncio
import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import Numeric, String, UniqueConstraint, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from wealth_book.money import Currency, to_money
from wealth_book.platform.config import config
from wealth_book.platform.database import Base, IdMixin, OwnedMixin, session
from wealth_book.pricing.yahoo import last_close

_TICKER = re.compile(r"\^?[A-Za-z0-9]+([.\-=][A-Za-z0-9]+)*")
_LOOKBACK = timedelta(days=7)  # a close of the week before prices a day: markets rest on some days
_AT_ONCE = 4


class PriceRow(IdMixin, OwnedMixin, Base):
    __tablename__ = "prices"
    __table_args__ = (UniqueConstraint("user_id", "symbol", "day"),)

    symbol: Mapped[str]  # in capitals: the symbol, or the name of a security that has none
    day: Mapped[date]
    currency: Mapped[str] = mapped_column(String(3))
    price: Mapped[Decimal] = mapped_column(Numeric(23, 8))
    stated: Mapped[bool] = mapped_column(default=True)  # False: fetched from the market


@dataclass(frozen=True)
class Price:
    symbol: str
    day: date
    currency: str
    price: Decimal
    stated: bool = True


@dataclass(frozen=True)
class Worth:
    """What the units of one security are worth, and the price and day that say so."""

    price: Decimal | None
    price_day: date
    currency: str
    value: Decimal | None  # None: neither a value nor a price is there


async def put_price(user_id: UUID, symbol: str, day: date, currency: str, price: Decimal) -> None:
    currency = Currency(currency).code
    await _keep(user_id, symbol.strip().upper(), day, {"currency": currency, "price": price, "stated": True})


async def _keep(user_id: UUID, symbol: str, day: date, said: dict) -> None:
    """One price of a day and security. What a person states is never replaced by what is fetched."""
    async with session() as db:
        await db.execute(
            insert(PriceRow)
            .values(id=uuid4(), user_id=user_id, symbol=symbol, day=day, **said)
            .on_conflict_do_update(
                index_elements=["user_id", "symbol", "day"],
                set_=said,
                where=None if said["stated"] else PriceRow.stated.is_(False),
            )
        )


def _ticker(symbol: str) -> str | None:
    """What the provider calls a security, or None for one that it cannot know: a fund that a list names in words.
    A list has a Hong Kong security as its number."""
    if len(symbol) > 15 or not _TICKER.fullmatch(symbol):
        return None
    if symbol.isdigit() and len(symbol) <= 5 and int(symbol):
        return f"{int(symbol):04d}.HK"
    return symbol


async def fetch_prices(
    user_id: UUID, held: Mapping[str, Collection[str]], today: date
) -> tuple[list[Price], list[str]]:
    """Ask the provider for the close of each security that prices `today`, the last one before it, and keep it where
    it is in a currency that the security is
    held in: a quote in another is of another company, or of another market, or in hundredths, such as `GBp`. With
    what is kept, the symbols of which the provider has no such price."""
    turns = asyncio.Semaphore(_AT_ONCE)

    async def fetch(symbol: str) -> Price | str:
        ticker = _ticker(symbol)
        if ticker is None:
            return symbol
        async with turns:
            # A day that still runs has no close yet.
            found = await last_close(config().fx_url, ticker, today - _LOOKBACK, today - timedelta(days=1))
        if found is None or found[1] not in held[symbol] or found[2] <= 0:
            return symbol
        day, currency, price = found
        await _keep(user_id, symbol, day, {"currency": currency, "price": price, "stated": False})
        return Price(symbol, day, currency, price, stated=False)

    found = await asyncio.gather(*(fetch(symbol) for symbol in sorted(held)))
    return [of for of in found if isinstance(of, Price)], [of for of in found if isinstance(of, str)]


async def fetch_close(user_id: UUID, symbol: str, currency: str, day: date) -> None:
    """Ask the provider for the close of a security on a day, else of the last day before on which it traded, and keep
    it where it is in this currency."""
    if ticker := _ticker(symbol):
        found = await last_close(config().fx_url, ticker, day - _LOOKBACK, day)
        if found and found[1] == currency and found[2] > 0:
            await _keep(user_id, symbol, found[0], {"currency": currency, "price": found[2], "stated": False})


async def stored_prices(db: AsyncSession, user_id: UUID) -> list[Price]:
    """Every price of the user, stated and fetched, day by day."""
    query = select(PriceRow).where(PriceRow.user_id == user_id).order_by(PriceRow.day)
    return [Price(row.symbol, row.day, row.currency, row.price, row.stated) for row in await db.scalars(query)]


def printed_value(value: Decimal | None, units: Decimal | None, price: Decimal | None) -> Decimal | None:
    """The value that a list prints for a holding; where it prints units and a price only, the one times the other."""
    if value is not None or units is None or price is None:
        return value
    return to_money(units * price)


def worth(listed: Worth, units: Decimal | None, symbol: str, prices: Sequence[Price], on: date) -> Worth:
    """The worth on a day of what a list shows. A close of a day after that of the list and before this day is newer
    than the list, and the last such close prices the day. Of the day of the list a person's word wins, and a fetched
    close does not: the list says what the security was worth then."""
    newer = [
        of
        for of in prices
        if of.symbol == symbol.upper()
        and listed.price_day <= of.day < on
        and (of.stated or (of.day > listed.price_day and of.currency == listed.currency))
    ]
    if units is None or not newer:
        return listed
    latest = max(newer, key=lambda of: of.day)
    return Worth(latest.price, latest.day, latest.currency, to_money(units * latest.price))
