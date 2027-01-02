"""The provider of the old application: Yahoo Finance's daily chart, of a currency pair or of a security."""

import logging
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from urllib.parse import quote as url_part

import httpx
from infra2_sdk.http import create_async_http_client

logger = logging.getLogger(__name__)

_TIMEOUT = 5.0  # seconds: a book or a report waits for it
_PLACES = Decimal("0.000001")


def _epoch(day: date) -> int:
    return int(datetime.combine(day, time(), UTC).timestamp())


async def daily_closes(url: str, currency: str, quote: str, start: date, end: date) -> dict[date, Decimal] | None:
    """What one unit of `currency` closed at in `quote` on each day of the range. Empty: the provider has none.
    None: no answer came."""
    found = await _chart(url, f"{currency}{quote}=X", start, end)
    return None if found is None else found[1]


async def last_close(url: str, ticker: str, start: date, end: date) -> tuple[date, str, Decimal] | None:
    """The day, currency and price of the last close of a security in the range. None: none was had."""
    currency, closes = await _chart(url, ticker, start, end) or (None, {})
    if currency is None or not closes:
        return None
    day = max(closes)
    return day, currency, closes[day]


async def _chart(url: str, ticker: str, start: date, end: date) -> tuple[str | None, dict[date, Decimal]] | None:
    """The currency and the closes of the daily chart; none of either for a ticker that the provider does not know
    (404). None when no answer comes, or one that is no chart, such as a web page that says to ask later: the books
    must not wait for the provider."""
    params = {"period1": str(_epoch(start)), "period2": str(_epoch(end + timedelta(days=1))), "interval": "1d"}
    try:
        async with create_async_http_client(timeout=_TIMEOUT, user_agent="wealth-book") as client:
            response = await client.get(f"{url}/{url_part(ticker, safe='=.')}", params=params)
            if response.status_code == 404:
                logger.warning("no close: ticker=%s not known", ticker)
                return None, {}
            response.raise_for_status()
        return _read(response.json(parse_float=Decimal), start, end)
    except (httpx.HTTPError, ValueError, TypeError, AttributeError, KeyError, ArithmeticError) as error:
        logger.warning("no close: ticker=%s error=%s", ticker, type(error).__name__)
        return None


def _read(answer: dict, start: date, end: date) -> tuple[str | None, dict[date, Decimal]]:
    found = (answer.get("chart") or {}).get("result") or [{}]
    closes = ((found[0].get("indicators") or {}).get("quote") or [{}])[0].get("close") or []
    days = {}
    for stamp, close in zip(found[0].get("timestamp") or [], closes, strict=False):
        day = datetime.fromtimestamp(int(stamp), UTC).date()
        if close and start <= day <= end:  # a day without trade has no close
            days[day] = Decimal(close).quantize(_PLACES)
    return (found[0].get("meta") or {}).get("currency"), days
