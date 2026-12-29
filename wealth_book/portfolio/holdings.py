"""What each account holds on a day: what its latest list up to that day says. An older list adds nothing to it, and
a security that the latest one does not have is gone. It all follows from all lists, whatever their order of upload.

What was paid for a holding is what the lots of the typed trades cost, where they cover the units that are held, and
else what the list says.
"""

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal
from uuid import UUID

from wealth_book import book, extraction, pricing
from wealth_book.money import to_money
from wealth_book.platform.database import session
from wealth_book.portfolio.trades import Trade, lots_of, stated_trades


@dataclass(frozen=True)
class Listed:
    """One list of holdings of a file, and the account that holds them."""

    holder: book.Holder
    file_id: UUID
    order: int  # the place of the file in the order of upload
    on: date
    dated: bool  # False: the file prints no day, and the day of the upload stands in
    holdings: Sequence[extraction.Holding]


@dataclass(frozen=True)
class Holdings:
    """What a report needs to say what is held and what it is worth."""

    lists: Sequence[Listed] = ()
    prices: Sequence[pricing.Price] = ()
    trades: Sequence[Trade] = ()


@dataclass(frozen=True)
class Position:
    """What one account holds of one security on a day, and what that is worth."""

    holder: book.Holder
    symbol: str | None
    name: str | None
    units: Decimal | None
    price: Decimal | None
    price_day: date
    currency: str
    value: Decimal | None  # in `currency`
    cost: Decimal | None  # what was paid for them, in `cost_currency`
    cost_currency: str  # of the list: a price that a person states can be in another
    cost_day: date  # whose rate the cost is taken at
    listed_on: date
    file_id: UUID
    confirmed: bool  # False: the value, the currency, the day or the account is to confirm


def lists_of(headers: Sequence[extraction.FileHeader], holders: Mapping[UUID, book.Holder]) -> list[Listed]:
    """The lists of holdings of the files, of those whose accounts are in the books."""
    files = {file_id: order for order, file_id in enumerate(dict.fromkeys(header.file_id for header in headers))}
    return [
        Listed(
            holder=holders[header.account_id],
            file_id=header.file_id,
            order=files[header.file_id],
            on=header.listed.on or header.uploaded_at.date(),
            dated=header.listed.on is not None,
            holdings=header.listed.holdings,
        )
        for header in headers
        if header.listed is not None and header.account_id in holders
    ]


async def load(user_id: UUID) -> Holdings:
    lists = lists_of(await extraction.headers(user_id), await book.holders(user_id))
    async with session() as db:
        return Holdings(lists, await pricing.stated_prices(db, user_id), await stated_trades(db, user_id))


def _latest(lists: Iterable[Listed], day: date) -> list[list[Listed]]:
    """For each account: its latest lists up to a day. Of the files of one day, the one uploaded last counts; a file
    that shows the account twice says it in two parts."""
    of_holder: dict[UUID, list[Listed]] = {}
    for listed in sorted(lists, key=lambda of: (of.on, of.order)):
        if listed.on > day:
            continue
        found = of_holder.get(listed.holder.id)
        if found and (found[0].on, found[0].order) == (listed.on, listed.order):
            found.append(listed)
        else:
            of_holder[listed.holder.id] = [listed]
    return list(of_holder.values())


def latest(held: Holdings, day: date) -> list[Listed]:
    """The list of each account that says what it holds at the end of a day, also one that says nothing is held."""
    return [lists[0] for lists in _latest(held.lists, day)]


def _sum(amounts: Sequence[Decimal | None]) -> Decimal | None:
    """The total, or nothing where a part is not said."""
    return None if None in amounts else sum(amounts, Decimal(0))


def positions(held: Holdings, day: date, base: str) -> list[Position]:
    """What is held at the end of a day, account by account. A line that names no currency is in the base currency,
    and is to confirm."""
    found = []
    for latest in _latest(held.lists, day):
        first = latest[0]
        lines: defaultdict[tuple[str, str | None], list[extraction.Holding]] = defaultdict(list)
        for of in (holding for listed in latest for holding in listed.holdings):
            lines[(of.symbol or of.name).upper(), of.currency].append(of)
        for (_, currency), of in sorted(lines.items(), key=lambda item: (item[0][0], item[0][1] or "")):
            symbol, name = of[0].symbol, of[0].name
            units = _sum([line.units for line in of])
            value = _sum([pricing.printed_value(line.value, line.units, line.price) for line in of])
            listed = pricing.Worth(of[0].price, first.on, currency or base, value)
            now = pricing.worth(listed, units, symbol or name, held.prices, day)
            found.append(
                Position(
                    holder=first.holder,
                    symbol=symbol,
                    name=name,
                    units=units,
                    price=now.price,
                    price_day=now.price_day,
                    currency=now.currency,
                    value=now.value,
                    cost=_sum([line.cost for line in of]),
                    cost_currency=currency or base,
                    cost_day=first.on,
                    listed_on=first.on,
                    file_id=first.file_id,
                    confirmed=(
                        first.holder.confirmed and first.dated and currency is not None and now.value is not None
                    ),
                )
            )
    return _with_recorded_cost(found, held.trades)


def _with_recorded_cost(found: Sequence[Position], trades: Sequence[Trade]) -> list[Position]:
    """The cost of the lots that are open on the day of a list, for the holdings that they cover: the units of one
    security in all accounts. More open units than are held cost each their share."""
    keys = [((of.symbol or of.name).upper(), of.cost_currency) for of in found]
    held: defaultdict[tuple[str, str], Decimal] = defaultdict(Decimal)
    for key, of in zip(keys, found, strict=True):
        held[key] += of.units or 0
    result = []
    for key, of in zip(keys, found, strict=True):
        lots = lots_of(trades, of.listed_on).open.get(key)
        units = sum((lot.units for lot in lots or ()), Decimal(0))
        if of.units and lots and units >= held[key]:
            cost = sum((lot.units * lot.unit_cost for lot in lots), Decimal(0))
            of = replace(of, cost=to_money(cost * of.units / units), cost_day=lots[0].day)
        result.append(of)
    return result
