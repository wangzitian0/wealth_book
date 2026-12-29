"""What each account holds on a day: what its latest list up to that day says. An older list adds nothing to it, and
a security that the latest one does not have is gone. It all follows from all lists, whatever their order of upload.

A sale that the books have after a list takes its units out of what that list shows, so that they are not there both
as money and as a holding.

What was paid for a holding is what the lots of the typed trades cost, where they cover the units that are held, and
else what the list says.
"""

from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date
from decimal import Decimal
from uuid import UUID

from wealth_book import book, extraction, pricing
from wealth_book.money import to_money
from wealth_book.platform import users
from wealth_book.platform.database import session
from wealth_book.portfolio.trades import Booked, Lot, Side, Trade, lots_of, stated_trades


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
    booked: Mapping[UUID, Booked] = field(default_factory=dict)  # by trade: the movement of the books that it is


@dataclass(frozen=True)
class Sold:
    """What a sale that the books have takes from a list of holdings that is older than its entry."""

    holder_id: UUID
    security: tuple[str, str]  # symbol and currency
    units: Decimal  # that the list shows and that are sold since; none: the list shows the sale already
    replaced: Decimal  # of what the books credit for the sale, what goes with what the list takes the place of
    booked: Booked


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
    paid: tuple[tuple[date, Decimal], ...] | None  # for them, in `cost_currency`: each part and its day, whose rate
    cost_currency: str  # of the list: a price that a person states can be in another
    listed_on: date
    file_id: UUID
    confirmed: bool  # False: the value, the currency, the day or the account is to confirm
    sector: str | None  # as a list says it
    geography: str | None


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
        return Holdings(lists, await pricing.stored_prices(db, user_id), await stated_trades(db, user_id))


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


async def fetch_prices(user_id: UUID, today: date) -> tuple[list[pricing.Price], list[str]]:
    """Ask the market for the price of what is held today, in units, by its symbol. A holding that a list only names
    is not asked for: a name is no ticker, and it stays here. With the prices, what has none."""
    async with session() as db:
        base = (await users.settings_of(db, user_id)).base_currency
    held = [of for of in positions(await load(user_id), today, base) if of.units]
    currencies: defaultdict[str, set[str]] = defaultdict(set)
    for of in held:
        if of.symbol:
            currencies[of.symbol.upper()].add(of.cost_currency)  # the currency of its list
    found, missing = await pricing.fetch_prices(user_id, currencies, today)
    return found, sorted({*missing, *(of.name.upper() for of in held if not of.symbol)})


def listing_accounts(held: Holdings) -> list[tuple[UUID, str, list[str]]]:
    """The accounts that lists of holdings are of: one of its ledger accounts, its name, and every security that one of
    its lists ever showed. A trade can say that it is of one."""
    found: dict[UUID, tuple[book.Holder, set[str]]] = {}
    for listed in held.lists:
        symbols = found.setdefault(listed.holder.id, (listed.holder, set()))[1]
        symbols |= {(of.symbol or of.name).upper() for of in listed.holdings}
    accounts = [(next(iter(of.account_ids.values())), of.name, sorted(symbols)) for of, symbols in found.values()]
    return sorted(accounts, key=lambda of: (of[1], str(of[0])))


def latest(held: Holdings, day: date) -> list[Listed]:
    """The list of each account that says what it holds at the end of a day, also one that says nothing is held."""
    return [lists[0] for lists in _latest(held.lists, day)]


def _sum(amounts: Sequence[Decimal | None]) -> Decimal | None:
    """The total, or nothing where a part is not said."""
    return None if None in amounts else sum(amounts, Decimal(0))


def _security(holding: extraction.Holding, base: str) -> tuple[str, str]:
    return (holding.symbol or holding.name).upper(), holding.currency or base


def _shown(held: Holdings, day: date, base: str) -> Counter[tuple[UUID, tuple[str, str]]]:
    """The units that the latest list of each account shows of each security."""
    shown: Counter[tuple[UUID, tuple[str, str]]] = Counter()
    for parts in _latest(held.lists, day):
        for listed in parts:
            for holding in listed.holdings:
                shown[listed.holder.id, _security(holding, base)] += holding.units or 0
    return shown


def _covered(booked: Booked, lists: Sequence[Listed]) -> bool:
    """Whether a movement of the books is in what a list takes the place of."""
    return any(booked.line.account_id in of.holder.account_ids.values() and booked.entry.day <= of.on for of in lists)


def _seller(held: Holdings, trade: Trade, base: str) -> UUID | None:
    """The account with lists that a sale says, whether or not they show the security; None: it says none. An account
    of a list without a number has another id once its file is read again: then it is the account of the files that the
    said one had, of those whose lists show the security."""
    if trade.account_id is None:
        return None
    found = {of.holder.id for of in held.lists if trade.account_id in of.holder.account_ids.values()}
    if not found:
        security = (trade.symbol, trade.currency)
        showing = [of for of in held.lists if any(_security(line, base) == security for line in of.holdings)]
        found = {of.holder.id for of in showing if of.file_id in trade.account_files}
    return found.pop() if len(found) == 1 else None


def sold_since(held: Holdings, day: date, base: str) -> list[Sold]:
    """What the sales that the books have by a day take from the lists, and from what the books carry beside them.

    A sale may say which account sold: then only that account's list changes. Where it does not, it is of the account
    whose list the bank names, else of one that shows the security, from a list that is older than its entry."""
    shown, found = _shown(held, day, base), []
    lists = latest(held, day)
    for sale in lots_of(held.trades, day).sales:
        trade, booked = sale.trade, held.booked.get(sale.trade.id)
        if booked is None or booked.entry.day > day:
            continue
        security, left = (trade.symbol, trade.currency), trade.units
        beside = not _covered(booked, lists)  # the money of the sale stands in the books beside the lists
        if seller := _seller(held, trade, base):  # said: no other account loses units
            candidates = [of for of in lists if of.holder.id == seller]
        else:
            touched = {line.account_id for line in booked.entry.lines}
            older = [of for of in lists if of.on < booked.entry.day]
            named = [of for of in older if touched & set(of.holder.account_ids.values())]
            candidates = named or sorted(older, key=lambda of: not shown[of.holder.id, security])
        lots_alone = seller is not None and sale.taken is not None  # their money does not hang on what a list shows
        for of in candidates:
            # Of the lots that the sale took, those that the list knows.
            lots = None if sale.taken is None else [lot for lot in sale.taken if lot.day <= of.on]
            known = left if lots is None else sum((lot.units for lot in lots), Decimal(0))
            already = trade.day <= of.on  # the list shows the sale: only its money is booked after the list
            units = Decimal(0) if already else min(known, left, shown[of.holder.id, security])
            if not known or not (already or units):
                continue
            share = Decimal(1) if already else units / known
            if not beside or lots_alone:
                replaced = Decimal(0)
            else:
                replaced = trade.amount if lots is None else _cost_gone(held, lots, lists)
            found.append(Sold(of.holder.id, security, units, to_money(replaced * share), booked))
            if already:
                break
            shown[of.holder.id, security] -= units
            left -= units
        if beside and lots_alone:  # a list of another account can have taken the place of what was paid
            found.append(Sold(seller, security, Decimal(0), to_money(_cost_gone(held, sale.taken, lists)), booked))
    return found


def _cost_gone(held: Holdings, lots: Sequence[Lot], lists: Sequence[Listed]) -> Decimal:
    """Of what these lots cost, what goes with what the lists take the place of. A purchase that the books have beside
    the lists stays there: the credit of its sale cancels it."""
    gone = (lot for lot in lots if not _beside(held.booked.get(lot.purchase), lists))
    return sum((lot.units * lot.unit_cost for lot in gone), Decimal(0))


def _beside(purchase: Booked | None, lists: Sequence[Listed]) -> bool:
    """Whether what was paid for a purchase stands in the books beside the lists, and not in what they replace."""
    return purchase is not None and not _covered(purchase, lists)  # one not in the books, the lists alone know


def _without_sold(found: Sequence[Position], sold: Sequence[Sold]) -> list[Position]:
    """The positions less the units that were sold since their lists. One that is sold out is gone."""
    units: Counter[tuple[UUID, tuple[str, str]]] = Counter()
    for of in sold:
        units[of.holder_id, of.security] += of.units
    result = []
    for of in found:
        key = of.holder.id, ((of.symbol or of.name).upper(), of.cost_currency)
        gone = units[key]
        if not gone or of.units is None:
            result.append(of)
        elif of.units > gone:
            left = (of.units - gone) / of.units
            paid = None if of.paid is None else tuple((day, to_money(amount * left)) for day, amount in of.paid)
            value = None if of.value is None else to_money(of.value * left)
            result.append(replace(of, units=of.units - gone, value=value, paid=paid))
    return result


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
            # A fetched price is of a symbol: what a list only names has what a person states.
            prices = held.prices if symbol else [price for price in held.prices if price.stated]
            now = pricing.worth(listed, units, symbol or name, prices, day)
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
                    paid=None if (cost := _sum([line.cost for line in of])) is None else ((first.on, cost),),
                    cost_currency=currency or base,
                    listed_on=first.on,
                    file_id=first.file_id,
                    confirmed=(
                        first.holder.confirmed and first.dated and currency is not None and now.value is not None
                    ),
                    sector=next((line.sector for line in of if line.sector), None),
                    geography=next((line.geography for line in of if line.geography), None),
                )
            )
    return _with_recorded_cost(_without_sold(found, sold_since(held, day, base)), held, day)


def _with_recorded_cost(found: Sequence[Position], held: Holdings, day: date) -> list[Position]:
    """The cost of the lots that the list of a holding shows and that are still open, where they cover the units that
    are held: the units of one security in all accounts. More open units than are held cost each their share. A sale
    after the list takes from them once the books have it."""
    keys = [((of.symbol or of.name).upper(), of.cost_currency) for of in found]
    units_held: defaultdict[tuple[str, str], Decimal] = defaultdict(Decimal)
    for key, of in zip(keys, found, strict=True):
        units_held[key] += of.units or 0
    result = []
    for key, of in zip(keys, found, strict=True):
        counted = [
            trade
            for trade in held.trades
            if trade.side is Side.BUY
            or trade.day <= of.listed_on
            or (trade.id in held.booked and held.booked[trade.id].entry.day <= day)
        ]
        lots = [lot for lot in lots_of(counted, day).open.get(key, ()) if lot.day <= of.listed_on]
        units = sum((lot.units for lot in lots), Decimal(0))
        if of.units and lots and units >= units_held[key]:
            share = of.units / units
            of = replace(of, paid=tuple((lot.day, to_money(lot.units * lot.unit_cost * share)) for lot in lots))
        result.append(of)
    return result
