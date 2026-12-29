"""The rate provider of the old application: Yahoo Finance's daily chart of a currency pair."""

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


async def daily_closes(url: str, currency: str, quote: str, start: date, end: date) -> dict[date, Decimal]:
    """What one unit of `currency` closed at in `quote` on each day of the range. Nothing when no answer comes, or one
    that is no chart, such as a web page that says to ask later: the books must not wait for the provider."""
    params = {"period1": str(_epoch(start)), "period2": str(_epoch(end + timedelta(days=1))), "interval": "1d"}
    try:
        async with create_async_http_client(timeout=_TIMEOUT, user_agent="wealth-book") as client:
            response = await client.get(f"{url}/{url_part(currency + quote, safe='')}=X", params=params)
            response.raise_for_status()
        return _rates(response.json(parse_float=Decimal), start, end)
    except (httpx.HTTPError, ValueError, TypeError, AttributeError, KeyError, ArithmeticError) as error:
        logger.warning("no exchange rate: pair=%s%s error=%s", currency, quote, type(error).__name__)
        return {}


def _rates(answer: dict, start: date, end: date) -> dict[date, Decimal]:
    found = (answer.get("chart") or {}).get("result") or [{}]
    closes = ((found[0].get("indicators") or {}).get("quote") or [{}])[0].get("close") or []
    rates = {}
    for stamp, close in zip(found[0].get("timestamp") or [], closes, strict=False):
        day = datetime.fromtimestamp(int(stamp), UTC).date()
        if close and start <= day <= end:  # a day without trade has no close
            rates[day] = Decimal(close).quantize(_PLACES)
    return rates
