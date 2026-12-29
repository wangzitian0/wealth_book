"""How the investments did. The money is that of the typed trades and of the dividends of the books, the values are
those of the holdings lists. A return is worked out only where both have the same units, so that it is of one whole.
"""

from collections import defaultdict
from collections.abc import Sequence
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

from wealth_book import ledger, portfolio
from wealth_book.money import Ratio
from wealth_book.reporting.books import ZERO, Books, closing, rated
from wealth_book.reporting.holdings import holdings


def _yearly_rate(flows: Sequence[tuple[date, Decimal]]) -> Decimal | None:
    """The XIRR of money paid in (below zero) and money that came back: the yearly rate at which they are worth nothing
    together, as a fraction. Found by halving, between losing all but a millionth and gaining a thousandfold in a year.
    None where there is no such rate."""
    first, last = min(day for day, _ in flows), max(day for day, _ in flows)
    if first == last or not (any(amount < 0 for _, amount in flows) and any(amount > 0 for _, amount in flows)):
        return None

    def worth(rate: Decimal) -> Decimal:
        growth = (1 + rate).ln()
        return sum((amount / (growth * (day - first).days / 365).exp() for day, amount in flows), ZERO)

    low, high = Decimal("-0.999999"), Decimal(1000)
    above = worth(low) > 0
    if (worth(high) > 0) == above:
        return None
    while high - low > Decimal("1e-8"):
        middle = (low + high) / 2
        if (worth(middle) > 0) == above:
            low = middle
        else:
            high = middle
    return (low + high) / 2


def _value(books: Books, day: date) -> tuple[Decimal | None, str | None]:
    """What the holdings are worth at the end of a day; or nothing, and why."""
    found = holdings(books, day)
    if found["fx_warnings"] or any(of["amount"] is None for of in found["holdings"]):
        return None, f"Not every holding has a value in {books.base} on {day}."
    return found["total"], None


def _unmatched(books: Books, day: date) -> str | None:
    """Which securities the holdings lists and the typed trades do not agree on at the end of a day. A return over them
    would be of money paid for one thing and the value of another."""
    listed: defaultdict[tuple[str, str], Decimal] = defaultdict(Decimal)
    other = set()
    for of in portfolio.positions(books.holdings, day, books.base):
        symbol = (of.symbol or of.name).upper()
        listed[symbol, of.cost_currency] += of.units or 0
        if of.units is None:
            other.add(symbol)
    lots = portfolio.lots_of(books.holdings.trades, day)
    bought = {key: sum((lot.units for lot in of), ZERO) for key, of in lots.open.items()}
    other |= {key[0] for key in listed.keys() | bought.keys() if listed.get(key, ZERO) != bought.get(key, ZERO)}
    other |= {sale.trade.symbol for sale in lots.sales if sale.cost is None}
    if not other:
        return None
    return f"On {day} the holdings lists and the typed trades do not have the same units of {', '.join(sorted(other))}."


async def performance(user_id: UUID, books: Books, start: date, end: date) -> dict:
    """The return of all that was invested up to `end`, the return from `start` to `end`, and what the dividends of
    the year up to `end` are of what is held then. A figure that cannot be told is None, and a note says why."""
    accounts, entries = await ledger.journal(user_id, until=end)
    paid = [of for of in await portfolio.dividends(user_id, accounts, entries) if of.entry]
    # What went into the investments is below zero, what came out of them above.
    traded = [
        (of.day, -of.amount if of.side is portfolio.Side.BUY else of.amount, of.currency)
        for of in books.holdings.trades
        if of.day <= end
    ]
    received = [(of.day, of.gross, of.currency) for of in paid]
    unrated = {currency for day, _, currency in [*traded, *received] if not rated(books, currency, day)}
    traded = [(day, closing(books, amount, currency, day)) for day, amount, currency in traded]
    received = [(day, closing(books, amount, currency, day)) for day, amount, currency in received]
    flows = [*traded, *received]

    value, why = _value(books, end)
    value_at_start, why_at_start = _value(books, start)
    unmatched, unmatched_at_start = _unmatched(books, end), _unmatched(books, start)
    notes = [f"No exchange rate from {currency} to {books.base}." for currency in sorted(unrated)]
    notes += [why, why_at_start, unmatched]

    rate = weighted = dividend_yield = None
    if not traded:
        notes.append("A return needs the trades that bought what is held.")
    elif not (unrated or unmatched or value is None):
        rate = _yearly_rate([*flows, (end, value)])
        if rate is None:
            notes.append("No yearly rate fits these payments.")
        if value_at_start is not None:
            if not value_at_start:
                notes.append(f"The return of the period needs holdings on {start}.")
            elif unmatched_at_start:
                notes.append(unmatched_at_start)
            else:
                put_in = -sum((amount for day, amount in flows if day > start), ZERO)
                weighted = Ratio.fraction(value - value_at_start - put_in, value_at_start).to_percent()
    if value and not unrated:
        year = sum((amount for day, amount in received if day > end - timedelta(days=365)), ZERO)
        dividend_yield = Ratio.fraction(year, value).to_percent()

    def of_period(amounts: Sequence[tuple[date, Decimal]]) -> Decimal | None:
        return None if unrated else sum((abs(amount) for day, amount in amounts if day > start), ZERO)

    return {
        "start_date": start,
        "end_date": end,
        "currency": books.base,
        "value_at_start": value_at_start,
        "value": value,
        "bought": of_period([(day, amount) for day, amount in traded if amount < 0]),
        "sold": of_period([(day, amount) for day, amount in traded if amount > 0]),
        "dividends": of_period(received),
        "xirr": None if rate is None else Ratio(rate).to_percent(),
        "time_weighted_return": weighted,
        "dividend_yield": dividend_yield,
        "notes": list(dict.fromkeys(note for note in notes if note)),
    }
