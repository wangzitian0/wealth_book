"""The books seen in another currency than the one that they are kept in. Nothing is stored: a report that is asked
for in another currency is worked out over this view, so it follows the same rules as in the base currency.

A close into the viewed currency is the close into the base currency over that of the viewed currency of the same day.
"""

from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

from wealth_book import book, ledger, portfolio, pricing
from wealth_book.money import Currency, InvalidCurrencyError, to_money
from wealth_book.platform import users
from wealth_book.platform.database import session
from wealth_book.platform.errors import Invalid
from wealth_book.reporting.books import ZERO, Books, load

_ONE_DAY = timedelta(days=1)


def _rates(books: Books, view: str) -> dict[str, dict[date, Decimal]]:
    """The rates of each currency into the viewed one. None at all where the books know no rate of that one."""
    of_view = books.rates.get(view)
    if not of_view:
        return {}
    found = {books.base: {day: 1 / rate for day, rate in of_view.items()}}
    for currency, days in books.rates.items():
        if currency not in (view, books.base):
            # Each day on which one of the two closed, by the last close of each up to it: what prices the day after.
            crossed = (
                (day, pricing.rate_of(days, day + _ONE_DAY), pricing.rate_of(of_view, day + _ONE_DAY))
                for day in {*days, *of_view}
            )
            found[currency] = {day: rate / viewed for day, rate, viewed in crossed if rate and viewed}
    return found


def _line(books: Books, view: str, each: ledger.Line, day: date) -> ledger.Line:
    """The line with its rate into the viewed currency on the day that it was booked."""
    of_view = pricing.rate_of(books.rates.get(view), day)
    to_base = 1 if each.currency == books.base else each.rate
    if each.currency == view or of_view is None or to_base is None:
        return replace(each, rate=None)
    return replace(each, rate=to_base / of_view)


def _entry(books: Books, view: str, entry: ledger.Entry) -> ledger.Entry:
    """An entry that balances in the base currency balances in the view too: where rounding, or a rate of another day,
    leaves a difference, the last line that is not in the viewed currency takes it."""
    lines = [_line(books, view, each, entry.day) for each in entry.lines]
    values = [ledger.base_amount(each, view) for each in lines]
    if ledger.balanced(entry) and None not in values:
        signed = [
            ledger.sign(each, ledger.AccountType.ASSET) * value for each, value in zip(lines, values, strict=True)
        ]
        over = sum(signed, ZERO)
        at = next((at for at in reversed(range(len(lines))) if lines[at].currency != view and lines[at].amount), None)
        if over and at is not None:
            value = values[at] - over * ledger.sign(lines[at], ledger.AccountType.ASSET)
            lines[at] = replace(lines[at], rate=to_money(value) / lines[at].amount)
    return replace(entry, base_currency=view, lines=tuple(lines))


def in_currency(books: Books, view: str) -> Books:
    if view == books.base:
        return books
    entries = [_entry(books, view, entry) for entry in books.entries]
    seen = {entry.part: entry for entry in entries}
    booked = {}
    for trade, of in books.holdings.booked.items():
        entry = seen[of.entry.part]
        # By their places: the line that took what rounding left is not the one that `_line` alone would give.
        line = entry.lines[of.entry.lines.index(of.line)]
        gain = entry.lines[of.entry.lines.index(of.gain)] if of.gain else None
        booked[trade] = portfolio.Booked(entry, line, gain=gain)
    return replace(
        books, base=view, rates=_rates(books, view), entries=entries, holdings=replace(books.holdings, booked=booked)
    )


async def books_for(user_id: UUID, until: date, *days: date, view: str | None = None) -> Books:
    """The books of a report up to `until`, with the exchange rates of its days fetched first. `view`: the currency
    that the report adds up in, where it is not the base currency."""
    if view is not None:
        try:
            view = Currency(view).code
        except InvalidCurrencyError as error:
            raise Invalid("currency is not an ISO 4217 currency code") from error
    await book.refresh_rates(user_id, until, *days, also=await portfolio.trade_days(user_id), view=view)
    books = await load(user_id, until)
    return books if view is None else in_currency(books, view)


async def view_currencies(user_id: UUID) -> list[str]:
    """What a report can be read in without asking for a rate: the base currency and each with a stored rate."""
    # Two questions to the database, not all of the books: the pages ask this beside their reports, and the server
    # works out one request at a time.
    async with session() as db:
        base = (await users.settings_of(db, user_id)).base_currency
        rates = await pricing.stored_rates(db, user_id, base)
    return sorted({base, *rates})
