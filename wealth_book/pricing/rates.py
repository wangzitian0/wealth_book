"""Exchange rates of a user: the close of a pair of currencies on a day, fetched or set by a person.

The price used on a day is the close of the day before it: that of the day itself, and any later one, never is.
"""

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID, uuid4

from sqlalchemy import Numeric, String, UniqueConstraint, and_, delete, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from wealth_book.money import Currency
from wealth_book.platform import users
from wealth_book.platform.config import config
from wealth_book.platform.database import Base, IdMixin, OwnedMixin, session
from wealth_book.platform.errors import NotFound
from wealth_book.pricing.yahoo import daily_closes

# How old a stored close may be for a day before one is fetched: the markets rest over weekends and holidays.
_RATE_AGE = timedelta(days=7)
_STEP = Decimal("0.000001")  # as a rate is stored
_ONE_DAY = timedelta(days=1)


class ExchangeRateRow(IdMixin, OwnedMixin, Base):
    __tablename__ = "exchange_rates"
    # The fetched close of a day and the one that a person set stand beside each other: theirs counts while it is there.
    __table_args__ = (UniqueConstraint("user_id", "currency", "quote", "day", "stated"),)

    currency: Mapped[str] = mapped_column(String(3))
    quote: Mapped[str] = mapped_column(String(3))  # one unit of `currency` is `rate` units of this
    day: Mapped[date]
    rate: Mapped[Decimal] = mapped_column(Numeric(19, 6))
    stated: Mapped[bool]  # True: a person said it


@dataclass(frozen=True)
class Close:
    """What one unit of a currency closed at on a day, in another one."""

    rate: Decimal
    stated: bool  # True: a person set it


async def put_rate(user_id: UUID, currency: str, quote: str, day: date, rate: Decimal) -> None:
    currency = Currency(currency).code
    async with session() as db:
        await db.execute(
            insert(ExchangeRateRow)
            .values(id=uuid4(), user_id=user_id, currency=currency, quote=quote, day=day, rate=rate, stated=True)
            .on_conflict_do_update(
                index_elements=["user_id", "currency", "quote", "day", "stated"], set_={"rate": rate}
            )
        )


async def remove_rate(user_id: UUID, currency: str, quote: str, day: date) -> None:
    """Take back the close that a person set for a day, in whichever way round the pair was stored."""
    currency = Currency(currency).code
    pair = or_(
        and_(ExchangeRateRow.currency == currency, ExchangeRateRow.quote == quote),
        and_(ExchangeRateRow.currency == quote, ExchangeRateRow.quote == currency),
    )
    query = delete(ExchangeRateRow).where(
        ExchangeRateRow.user_id == user_id, pair, ExchangeRateRow.day == day, ExchangeRateRow.stated
    )
    async with session() as db:
        if not (await db.execute(query.returning(ExchangeRateRow.id))).all():
            raise NotFound("You set no rate of this currency for this day")


def _turned(rate: Decimal) -> Decimal:
    """The rate of the pair the other way round, as it is stored. Zero: too small to say."""
    return (1 / rate).quantize(_STEP, rounding=ROUND_HALF_UP)


def _lacking(wanted: Collection[date], known: Collection[date]) -> list[date]:
    """The wanted days that have no close in the week before them."""
    return [day for day in wanted if not any(day - _RATE_AGE <= each < day for each in known)]


async def _asked(currency: str, quote: str, days: Collection[date]) -> dict[date, Decimal]:
    """What the provider says for these days. Of some pairs it has no history, or only a recent day: where its answer
    leaves a day without a close, the pair is asked the other way round and turned. The pair's own close of a day wins.
    """
    # The last day that is asked for is the one before: a day that still runs has no close yet, and what is stored of
    # it would stay as one.
    first, last = min(days) - _RATE_AGE, max(days) - _ONE_DAY
    closes = await daily_closes(config().fx_url, currency, quote, first, last)
    if _lacking(days, closes):
        reverse = await daily_closes(config().fx_url, quote, currency, first, last)
        turned = {day: _turned(rate) for day, rate in reverse.items()}
        closes = {day: rate for day, rate in turned.items() if rate} | closes
    return closes


async def stored_closes(db: AsyncSession, user_id: UUID, quote: str) -> dict[str, dict[date, Close]]:
    """The closes of each currency into ``quote``, day by day. A close that a person set wins over a fetched one of its
    day. One stored the other way round, as before a change of the base currency, serves turned round, where the day has
    none of its own."""
    stated: dict[str, dict[date, Close]] = {}
    fetched: dict[str, dict[date, Close]] = {}
    of_pair = or_(ExchangeRateRow.quote == quote, ExchangeRateRow.currency == quote)
    query = select(ExchangeRateRow).where(ExchangeRateRow.user_id == user_id, of_pair)
    # The turned ones come first, so that a rate of the pair itself takes their place.
    for row in sorted(await db.scalars(query), key=lambda row: row.quote == quote):
        currency, rate = row.currency, row.rate
        if row.quote != quote:
            currency, rate = row.quote, _turned(row.rate)
        if rate:
            (stated if row.stated else fetched).setdefault(currency, {})[row.day] = Close(rate, row.stated)
    return {currency: fetched.get(currency, {}) | stated.get(currency, {}) for currency in fetched | stated}


async def stored_rates(db: AsyncSession, user_id: UUID, quote: str) -> dict[str, dict[date, Decimal]]:
    """The rates of `stored_closes`, without who said them."""
    found = await stored_closes(db, user_id, quote)
    return {currency: {day: of.rate for day, of in days.items()} for currency, days in found.items()}


async def fetch_missing(user_id: UUID, quote: str, days: Mapping[str, Collection[date]]) -> bool:
    """Ask the provider for the days of each currency that have no close in the week before them, and store what it
    says. True: a rate was stored. A stored close, fetched or set, is not replaced. Nothing is asked for a user who
    turned the fetching off.
    """
    async with session() as db:
        if not (await users.settings_of(db, user_id)).fetch_prices:
            return False
        query = select(ExchangeRateRow.currency, ExchangeRateRow.day)
        stored = list(await db.execute(query.where(ExchangeRateRow.user_id == user_id, ExchangeRateRow.quote == quote)))
    added = False
    for currency, wanted in days.items():
        if currency == quote:
            continue
        known = [day for of, day in stored if of == currency]
        missing = _lacking(wanted, known)
        if not missing:
            continue
        closes = await _asked(currency, quote, missing)  # no transaction is open while the provider is asked
        if not closes:
            continue
        values = [
            {
                "id": uuid4(),
                "user_id": user_id,
                "currency": currency,
                "quote": quote,
                "day": day,
                "rate": rate,
                "stated": False,
            }
            for day, rate in closes.items()
        ]
        async with session() as db:
            # As a list of rows, so that SQLAlchemy splits years of days into statements that the driver can send.
            new = await db.scalars(
                insert(ExchangeRateRow).on_conflict_do_nothing().returning(ExchangeRateRow.id), values
            )
            added = bool(new.all()) or added
    return added


def close_before(days: Mapping[date, Decimal] | None, on: date) -> tuple[date, Decimal] | None:
    """What prices a day, with the day that it closed on: the last close before it. `None`: none is stored."""
    known = max((day for day in days or () if day < on), default=None)
    return None if known is None else (known, days[known])


def rate_of(days: Mapping[date, Decimal] | None, on: date) -> Decimal | None:
    """The rate of a day, which is that of `close_before`."""
    found = close_before(days, on)
    return None if found is None else found[1]
