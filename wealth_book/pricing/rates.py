"""Exchange rates of a user: one for a pair of currencies and a day, stated by a person or fetched."""

from collections.abc import Collection, Mapping
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID, uuid4

from sqlalchemy import Numeric, String, UniqueConstraint, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from wealth_book.money import Currency, InvalidCurrencyError
from wealth_book.platform.config import config
from wealth_book.platform.database import Base, IdMixin, OwnedMixin, session
from wealth_book.platform.errors import Invalid
from wealth_book.pricing.yahoo import daily_closes

# How old a stored rate may be for a day before one is fetched: the markets close over weekends and holidays.
_RATE_AGE = timedelta(days=7)
_STEP = Decimal("0.000001")  # as a rate is stored


class ExchangeRateRow(IdMixin, OwnedMixin, Base):
    __tablename__ = "exchange_rates"
    __table_args__ = (UniqueConstraint("user_id", "currency", "quote", "day"),)

    currency: Mapped[str] = mapped_column(String(3))
    quote: Mapped[str] = mapped_column(String(3))  # one unit of `currency` is `rate` units of this
    day: Mapped[date]
    rate: Mapped[Decimal] = mapped_column(Numeric(19, 6))
    stated: Mapped[bool]  # True: a person said it


async def put_rate(user_id: UUID, currency: str, quote: str, day: date, rate: Decimal) -> None:
    try:
        currency = Currency(currency).code
    except InvalidCurrencyError as error:
        raise Invalid("currency is not an ISO 4217 currency code") from error
    async with session() as db:
        await db.execute(
            insert(ExchangeRateRow)
            .values(id=uuid4(), user_id=user_id, currency=currency, quote=quote, day=day, rate=rate, stated=True)
            .on_conflict_do_update(
                index_elements=["user_id", "currency", "quote", "day"], set_={"rate": rate, "stated": True}
            )
        )


async def stored_rates(db: AsyncSession, user_id: UUID, quote: str) -> dict[str, dict[date, Decimal]]:
    """The rates of each currency into ``quote``. One stored the other way round, as before a change of the base
    currency, serves turned round, where the day has none of its own. Where a person stated a rate of a currency,
    stated ones are the only ones that count."""
    stated: dict[str, dict[date, Decimal]] = {}
    fetched: dict[str, dict[date, Decimal]] = {}
    of_pair = or_(ExchangeRateRow.quote == quote, ExchangeRateRow.currency == quote)
    query = select(ExchangeRateRow).where(ExchangeRateRow.user_id == user_id, of_pair)
    # The turned ones come first, so that a rate of the pair itself takes their place.
    for row in sorted(await db.scalars(query), key=lambda row: row.quote == quote):
        currency, rate = row.currency, row.rate
        if row.quote != quote:
            currency, rate = row.quote, (1 / row.rate).quantize(_STEP, rounding=ROUND_HALF_UP)
        if rate:  # turned round, a rate can be too small to say
            (stated if row.stated else fetched).setdefault(currency, {})[row.day] = rate
    return fetched | stated


async def fetch_missing(user_id: UUID, quote: str, days: Mapping[str, Collection[date]]) -> bool:
    """Ask the provider for the days of each currency that have no rate in the week before them, and store what
    it says. True: a rate was stored. A currency of which a person stated a rate is not asked for.
    """
    async with session() as db:
        query = select(ExchangeRateRow.currency, ExchangeRateRow.day, ExchangeRateRow.stated)
        stored = list(await db.execute(query.where(ExchangeRateRow.user_id == user_id, ExchangeRateRow.quote == quote)))
        turned = select(ExchangeRateRow.quote).where(
            ExchangeRateRow.user_id == user_id, ExchangeRateRow.currency == quote, ExchangeRateRow.stated
        )
        by_person = set(await db.scalars(turned))
    by_person |= {currency for currency, _, stated in stored if stated}
    added = False
    for currency, wanted in days.items():
        if currency == quote or currency in by_person:
            continue
        known = [day for of, day, _ in stored if of == currency]
        missing = [day for day in wanted if not any(day - _RATE_AGE <= each <= day for each in known)]
        if not missing:
            continue
        # No transaction is open while the provider is asked.
        first, last = min(missing) - _RATE_AGE, max(missing) + _RATE_AGE
        closes = await daily_closes(config().fx_url, currency, quote, first, last)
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


def rate_of(days: Mapping[date, Decimal] | None, on: date) -> Decimal | None:
    """The rate of a day, else of the nearest day that has one, the earlier of two. `None`: none is stored."""
    if not days:
        return None
    return days[min(days, key=lambda known: (abs((known - on).days), known))]


def average_rate(days: Mapping[date, Decimal] | None, start: date, end: date) -> tuple[Decimal | None, bool]:
    """The mean of the rates of a period. Where it has none: the rate of its last day, and `True`."""
    inside = [rate for day, rate in (days or {}).items() if start <= day <= end]
    if inside:
        return sum(inside, Decimal(0)) / len(inside), False
    return rate_of(days, end), True
