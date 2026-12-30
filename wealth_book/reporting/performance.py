"""How the investments did. The money is that of the typed trades and of the dividends of the books, the values are
those of the holdings lists. A return is worked out only where both have the same units, so that it is of one whole.
"""

import re
from collections import defaultdict
from collections.abc import Sequence
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

from wealth_book import ledger, portfolio
from wealth_book.money import Ratio, to_money
from wealth_book.reporting.books import ZERO, Books, closing, in_words, missing_rates, rated
from wealth_book.reporting.holdings import holdings
from wealth_book.reporting.sources import of_performance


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
        return None, f"Not every holding has a value in {books.base} on {in_words(day)}."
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
    securities = ", ".join(sorted(other))
    return f"On {in_words(day)} the holdings lists and the typed trades do not have the same units of {securities}."


def _price(books: Books, symbol: str, currency: str, day: date) -> tuple[Decimal, str] | None:
    """What one unit was worth on a day, as far as the day itself says: the price that a person states for it, else
    that of a list of that day, else the close that was fetched, else that of a trade of that day."""
    of_day = next((of for of in books.holdings.prices if (of.symbol, of.day) == (symbol, day)), None)
    if of_day and not of_day.stated and of_day.currency != currency:
        of_day = None  # a close that was fetched for what is held in another currency
    if of_day and of_day.stated:
        return of_day.price, of_day.currency
    for listed in books.holdings.lists:
        for of in listed.holdings if listed.on == day else ():
            price = of.price or (of.value / of.units if of.value and of.units else None)
            if price and (of.symbol or of.name).upper() == symbol:
                return price, of.currency or books.base
    if of_day:
        return of_day.price, of_day.currency
    traded = [of for of in books.holdings.trades if (of.symbol, of.day) == (symbol, day)]
    return (traded[-1].price, traded[-1].currency) if traded else None


def _value_of_lots(books: Books, day: date) -> tuple[Decimal, str | None]:
    """What the units that are held at the end of a day are worth, at the prices of that day; or why not."""
    total = ZERO
    for (symbol, currency), lots in portfolio.lots_of(books.holdings.trades, day).open.items():
        units = sum((lot.units for lot in lots), ZERO)
        if not units:
            continue
        found = _price(books, symbol, currency, day)
        if found is None or not rated(books, found[1], day):
            when = in_words(day)
            return ZERO, f"The return of the period needs the price of {symbol} on {when}, when money went in or out."
        total += closing(books, to_money(units * found[0]), found[1], day)
    return total, None


def _time_weighted(
    books: Books,
    period: tuple[date, date],
    values: tuple[Decimal, Decimal],  # at its two ends
    traded: Sequence[tuple[date, Decimal]],
    received: Sequence[tuple[date, Decimal]],
) -> tuple[Decimal | None, str | None]:
    """The return of a period, whatever money went in or out of it, as a fraction. It is cut at each day of a purchase
    or a sale, the parts are worked out from what was there at their start, and their growths are multiplied. A part
    gains what is there at its end, and its dividends, over what was there and what was put in."""
    start, end = period
    since, before, growth = start, values[0], Decimal(1)
    for day in sorted({end, *(day for day, _ in traded if start < day <= end)}):
        after, why = (values[1], None) if day == end else _value_of_lots(books, day)
        if why:
            return None, why
        put_in = -sum((amount for on, amount in traded if on == day), ZERO)
        gained = after + sum((amount for on, amount in received if since < on <= day), ZERO) - put_in - before
        base = before or put_in  # nothing was there: the return is on what was put in that day
        if base > 0:
            growth *= 1 + gained / base
        elif gained:
            span = f"from {in_words(since)} to {in_words(day)}"
            return None, f"The return of the period cannot be told: nothing was invested {span}."
        since, before = day, after
    return growth - 1, None


def _aliases(books: Books, securities: set[str]) -> set[str]:
    """Securities by each way that they are said: a list gives a symbol and a name."""
    found = set(securities)
    for listed in books.holdings.lists:
        for of in listed.holdings:
            said = {word.upper() for word in (of.symbol, of.name) if word}
            if said & securities:
                found |= said
    return found


def _of(dividend: portfolio.Dividend, securities: set[str]) -> bool:
    """Whether a dividend is of one of the securities: the person who said its tax named it, or the movement does."""
    memo = dividend.entry.memo.upper()
    named = (re.search(rf"(?<!\w){re.escape(of)}(?!\w)", memo) for of in securities)
    return dividend.security.upper() in securities or any(named)


async def _paid_dividends(user_id: UUID, until: date) -> list[portfolio.Dividend]:
    """The dividends that the books hold up to a day."""
    accounts, entries = await ledger.journal(user_id, until=until)
    return [of for of in await portfolio.dividends(user_id, accounts, entries) if of.entry]


def _first_bought(books: Books) -> dict[str, date]:
    """The day of the first purchase of each security that was bought, by each way that it is said."""
    bought: dict[str, date] = {}
    for trade in sorted(books.holdings.trades, key=lambda of: of.day):
        if trade.side is portfolio.Side.BUY:
            for said in _aliases(books, {trade.symbol}):
                bought.setdefault(said, trade.day)
    return bought


async def performance(user_id: UUID, books: Books, start: date, end: date) -> dict:
    """The return of all that was invested up to `end`, the return from `start` to `end`, what the dividends of
    the 365 days up to `end` are of what is held then, and what was gained by sales and paid as dividends from
    1 January to `end`. A figure that cannot be told is None, and a note says why."""
    paid = await _paid_dividends(user_id, end)
    # What went into the investments is below zero, what came out of them above.
    traded = [
        (of.day, -of.amount if of.side is portfolio.Side.BUY else of.amount, of.currency)
        for of in books.holdings.trades
        if of.day <= end
    ]
    # A return is of the dividends of what was bought, and the yield of those of what is held: income of the books
    # that no security of them paid, such as a coupon of a note, is in neither.
    bought = _first_bought(books)
    positions = portfolio.positions(books.holdings, end, books.base)
    held = _aliases(books, {(of.symbol or of.name).upper() for of in positions})
    left_out = sum(1 for of in paid if not _of(of, held | set(bought)))
    year = [(of.day, of.gross, of.currency) for of in paid if of.day > end - timedelta(days=365) and _of(of, held)]
    returned = [of for of in paid if _of(of, {said for said, day in bought.items() if day <= of.day})]
    received = [(of.day, of.gross, of.currency) for of in returned]
    of_year = [of for of in paid if of.day.year == end.year and _of(of, held | set(bought))]
    income = [(of.day, of.gross, of.currency) for of in of_year]
    sales = [of for of in portfolio.lots_of(books.holdings.trades, end).sales if of.trade.day.year == end.year]
    gains = [(of.trade.day, of.gain, of.trade.currency) for of in sales if of.gain is not None]
    amounts = [*traded, *received, *year, *income]
    unrated = {currency for day, _, currency in amounts if not rated(books, currency, day)}
    traded, received, year, income, gains = (
        [(day, closing(books, amount, currency, day)) for day, amount, currency in of]
        for of in (traded, received, year, income, gains)
    )
    flows = [*traded, *received]

    value, why = _value(books, end)
    value_at_start, why_at_start = _value(books, start)
    unmatched, unmatched_at_start = _unmatched(books, end), _unmatched(books, start)
    notes = [f"No exchange rate from {currency} to {books.base}." for currency in sorted(unrated)]
    notes += [why, why_at_start, unmatched]
    if left_out:
        many = (
            "1 dividend names no security that was bought or is held: it is"
            if left_out == 1
            else f"{left_out} dividends name no security that was bought or is held: they are"
        )
        notes.append(f"{many} in no figure of the investments.")
    unknown = sorted({of.trade.symbol for of in sales if of.gain is None})
    if unknown:
        notes.append(f"More of {', '.join(unknown)} was sold than is recorded as bought: the gain is not known.")

    rate = weighted = dividend_yield = None
    if not traded:
        notes.append("A return needs the trades that bought what is held.")
    elif not (unrated or unmatched or value is None):
        rate = _yearly_rate([*flows, (end, value)])
        if rate is None:
            notes.append("No yearly rate fits these payments.")
        if value_at_start is not None:
            if not value_at_start:
                notes.append(f"The return of the period needs holdings on {in_words(start)}.")
            elif unmatched_at_start:
                notes.append(unmatched_at_start)
            else:
                grown, why_not = _time_weighted(books, (start, end), (value_at_start, value), traded, received)
                weighted = None if grown is None else Ratio(grown).to_percent()
                notes.append(why_not)
    if value and not unrated:
        dividend_yield = Ratio.fraction(sum((amount for _, amount in year), ZERO), value).to_percent()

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
        "realized_gain": None if unrated or unknown else sum((amount for _, amount in gains), ZERO),
        "dividend_income": None if unrated else sum((amount for _, amount in income), ZERO),
        "xirr": None if rate is None else Ratio(rate).to_percent(),
        "time_weighted_return": weighted,
        "dividend_yield": dividend_yield,
        "notes": list(dict.fromkeys(note for note in notes if note)),
        "sources": await of_performance(
            user_id, books, (start, end), [of for of in returned if of.day > start], of_year, sales
        ),
    }


def _sum(amounts: Sequence[Decimal | None]) -> Decimal | None:
    """Their sum; None where one of them is not known."""
    return None if None in amounts else sum(amounts, ZERO)


async def performance_section(user_id: UUID, books: Books, held: dict, start: date, end: date) -> dict:
    """How the investments did, as a package says it: the returns of `performance`, what was gained on what was sold in
    the period and is not yet on what is `held` at its end, and each security with its part of these."""
    found = await performance(user_id, books, start, end)
    bought = _first_bought(books)
    sales = [of for of in portfolio.lots_of(books.holdings.trades, end).sales if start <= of.trade.day <= end]
    positions: defaultdict[str, list[dict]] = defaultdict(list)
    for of in held["holdings"]:
        positions[(of["symbol"] or of["name"]).upper()].append(of)
    unrated = {of.trade.currency for of in sales if not rated(books, of.trade.currency, of.trade.day)}
    gains: defaultdict[str, list[Decimal | None]] = defaultdict(list)
    uncosted = set()
    for of in sales:
        known = of.gain is not None and of.trade.currency not in unrated
        gains[of.trade.symbol].append(closing(books, of.gain, of.trade.currency, of.trade.day) if known else None)
        if of.gain is None:
            uncosted.add(of.trade.symbol)

    # The same dividends as in `performance`: after the first day, of what was bought by their day.
    paid: defaultdict[str, list[Decimal]] = defaultdict(list)
    securities = sorted({*positions, *gains, *(trade.symbol for trade in books.holdings.trades if trade.day <= end)})
    for of in await _paid_dividends(user_id, end):
        if of.day <= start or not rated(books, of.currency, of.day):
            continue
        so_far = {said for said, day in bought.items() if day <= of.day}
        for security in securities:
            if _of(of, _aliases(books, {security}) & so_far):
                paid[security].append(closing(books, of.gross, of.currency, of.day))
                break

    rows = []
    for security in securities:
        of_it = positions.get(security, [])
        if not (of_it or security in gains or security in paid):
            continue
        units = [of["units"] for of in of_it]
        rows.append(
            {
                "security": security,
                "units": _sum(units),
                "value": _sum([of["amount"] for of in of_it]),
                "cost": _sum([of["cost_amount"] for of in of_it]),
                "unrealized_gain": _sum([of["gain"] for of in of_it]),
                "realized_gain": _sum(gains.get(security, [])),
                "dividends": None if found["dividends"] is None else sum(paid.get(security, []), ZERO),
            }
        )

    notes = list(found["notes"])
    notes += [
        f"No purchase is recorded for {security}: its cost and unrealized gain are not known."
        for security, of_it in sorted(positions.items())
        if any(of["cost_amount"] is None and of["value"] is not None for of in of_it)
    ]
    notes += [f"No purchase is recorded for what was sold of {of}: its gain is not known." for of in sorted(uncosted)]
    return found | {
        "notes": notes,
        "realized_gain": _sum([gain for of in gains.values() for gain in of]),
        "unrealized_gain": held["total_gain"],
        "securities": rows,
        "by_sector": held["by_sector"],
        "by_geography": held["by_geography"],
        "fx_warnings": missing_rates(books, unrated),
    }
