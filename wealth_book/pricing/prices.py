"""What a unit of a security is worth: the price that a list of holdings prints, a newer one that a person states,
and the closes that are fetched from the market."""

import asyncio
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import Numeric, String, UniqueConstraint, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from wealth_book.money import Currency, InvalidCurrencyError, to_money
from wealth_book.platform.config import config
from wealth_book.platform.database import Base, IdMixin, OwnedMixin, session
from wealth_book.platform.errors import Invalid
from wealth_book.pricing.yahoo import last_close

_TICKER = re.compile(r"\^?[A-Za-z0-9]+([.\-=][A-Za-z0-9]+)*")
_LOOKBACK = timedelta(days=6)  # a close of the last week is today's price: markets rest on some days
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
    try:
        currency = Currency(currency).code
    except InvalidCurrencyError as error:
        raise Invalid("currency is not an ISO 4217 currency code") from error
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


def _is_iso(currency: str) -> bool:
    """Whether it is a currency as ISO 4217 writes it. The provider quotes some markets in hundredths, such as `GBp`."""
    try:
        return Currency(currency).code == currency
    except InvalidCurrencyError:
        return False


async def fetch_prices(user_id: UUID, symbols: Sequence[str], today: date) -> tuple[list[Price], list[str]]:
    """Ask the provider for the last close of each security, and keep it. With what is kept, the symbols of which the
    provider has no price."""
    turns = asyncio.Semaphore(_AT_ONCE)

    async def fetch(symbol: str) -> Price | str:
        ticker = _ticker(symbol)
        if ticker is None:
            return symbol
        async with turns:
            found = await last_close(config().fx_url, ticker, today - _LOOKBACK, today)
        if found is None or not _is_iso(found[1]) or found[2] <= 0:
            return symbol
        day, currency, price = found
        await _keep(user_id, symbol, day, {"currency": currency, "price": price, "stated": False})
        return Price(symbol, day, currency, price, stated=False)

    found = await asyncio.gather(*(fetch(symbol) for symbol in symbols))
    return [of for of in found if isinstance(of, Price)], [of for of in found if isinstance(of, str)]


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
    """The worth on a day of what a list shows. A price of a day after that of the list, up to this day, is newer than
    the list, and the last such price counts. On the day of the list a person's word wins, and a fetched price does
    not: the list says what the security was worth then."""
    newer = [
        of
        for of in prices
        if of.symbol == symbol.upper() and listed.price_day <= of.day <= on and (of.stated or of.day > listed.price_day)
    ]
    if units is None or not newer:
        return listed
    latest = max(newer, key=lambda of: of.day)
    return Worth(latest.price, latest.day, latest.currency, to_money(units * latest.price))
