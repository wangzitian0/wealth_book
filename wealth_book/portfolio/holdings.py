"""What each account holds on a day: what its latest list up to that day says. An older list adds nothing to it, and
a security that the latest one does not have is gone. It all follows from all lists, whatever their order of upload.

A sale that the books have after a list takes its units out of what that list shows, so that they are not there both
as money and as a holding.

A security that no list shows is held as the open lots of its typed trades say (`kept_alone`).

What was paid for a holding is what the lots of the typed trades cost, where they cover the units that are held, and
else what the list says.
"""

from collections import Counter, defaultdict
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

from wealth_book import book, extraction, pricing
from wealth_book.money import to_money
from wealth_book.platform.database import session
from wealth_book.portfolio.trades import Booked, Lot, Sale, Side, Trade, lots_of, stated_trades


@dataclass(frozen=True)
class Listed:
    """One list of holdings of a file, and the account that holds them."""

    holder: book.Holder
    file_id: UUID
    order: int  # the place of the file in the order of upload
    on: date
    dated: bool  # False: the file prints no day, and the day of the upload stands in
    unsaid: frozenset[str]  # the securities whose currency is left out: the one taken at the upload stands in
    holdings: Sequence[extraction.Holding]


@dataclass(frozen=True)
class Holdings:
    """What a report needs to say what is held and what it is worth."""

    lists: Sequence[Listed] = ()
    prices: Sequence[pricing.Price] = ()
    trades: Sequence[Trade] = ()
    booked: Mapping[UUID, Booked] = field(default_factory=dict)  # by trade: the movement of the books that it is
    set_aside: Sequence[Trade] = ()  # the trades that count in no figure (`counted`)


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
    file_id: UUID | None  # None: no list says it, the typed trades do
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
            unsaid=frozenset((of.symbol or of.name).upper() for of in header.listed.holdings if of.currency is None),
            holdings=[replace(of, currency=of.currency or header.taken_currency) for of in header.listed.holdings],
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
    stored = await load(user_id)
    held = [of for of in positions(stored, today) if of.units]
    currencies: defaultdict[str, set[str]] = defaultdict(set)
    # Also what only typed trades hold: which of those the books have paid is not asked here, as a price moves nothing.
    shown = {_security(line) for listed in stored.lists for line in listed.holdings}
    for (symbol, currency), lots in lots_of(stored.trades, today).open.items():
        if lots and (symbol, currency) not in shown:
            currencies[symbol].add(currency)
    for of in held:
        if of.symbol:
            currencies[of.symbol.upper()].add(of.cost_currency)  # the currency of its list
    found, missing = await pricing.fetch_prices(user_id, currencies, today)
    return found, sorted({*missing, *(of.name.upper() for of in held if not of.symbol)})


async def price_of_day(user_id: UUID, symbol: str, currency: str, day: date) -> Decimal | None:
    """What one unit was worth for a trade of a day without a price: the close of the day before, else the latest
    earlier price that is stored or that a list prints. None: none is known."""
    before = day - timedelta(days=1)
    await pricing.fetch_close(user_id, symbol, currency, before)
    held = await load(user_id)
    found = [(of.day, of.price) for of in held.prices if (of.symbol, of.currency) == (symbol, currency)]
    found += [
        (listed.on, of.price)
        for listed in held.lists
        for of in listed.holdings
        if of.price and _security(of) == (symbol, currency)
    ]
    return max((each for each in found if each[0] <= before), key=lambda each: each[0], default=(None, None))[1]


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


def _security(holding: extraction.Holding) -> tuple[str, str]:
    return (holding.symbol or holding.name).upper(), holding.currency


def _shown(held: Holdings, day: date) -> Counter[tuple[UUID, tuple[str, str]]]:
    """The units that the latest list of each account shows of each security."""
    shown: Counter[tuple[UUID, tuple[str, str]]] = Counter()
    for parts in _latest(held.lists, day):
        for listed in parts:
            for holding in listed.holdings:
                shown[listed.holder.id, _security(holding)] += holding.units or 0
    return shown


def _covered(booked: Booked, lists: Sequence[Listed]) -> bool:
    """Whether a movement of the books is in what a list takes the place of: its entry is on an account of a list of
    its day or later, and its line of the investments is a trade or on that account (as `reporting` takes them)."""
    touched = {line.account_id for line in booked.entry.lines}
    traded = booked.line.category == book.Category.INVESTMENT_TRADE.value
    return any(
        booked.entry.day <= of.on and (booked.line.account_id in own or (traded and touched & own))
        for of in lists
        for own in [set(of.holder.account_ids.values())]
    )


def _said(held: Holdings, trade: Trade) -> UUID | None:
    """The account with lists that a trade says, whether or not they show the security; None: it says none. An account
    of a list without a number has another id once its file is read again: then it is the account of the files that the
    said one had, of those whose lists show the security."""
    if trade.account_id is None:
        return None
    found = {of.holder.id for of in held.lists if trade.account_id in of.holder.account_ids.values()}
    if not found:
        security = (trade.symbol, trade.currency)
        showing = [of for of in held.lists if any(_security(line) == security for line in of.holdings)]
        found = {of.holder.id for of in showing if of.file_id in trade.account_files}
    return found.pop() if len(found) == 1 else None


def _accounts_of(held: Holdings, trade: Trade) -> set[UUID]:
    """The account that a trade says; else those that ever showed its security."""
    if said := _said(held, trade):
        return {said}
    security = (trade.symbol, trade.currency)
    return {of.holder.id for of in held.lists if any(_security(line) == security for line in of.holdings)}


async def broker_account(
    user_id: UUID, symbol: str, currency: str, account_id: UUID | None, cash_account_id: UUID | None
) -> UUID | None:
    """The account of the books that the money of a trade goes into or comes out of: that of the broker that the trade
    says, else of the one account that lists the security, else of the broker whose own money paid. None: not told."""
    held, currency = await load(user_id), currency.upper()
    security = (symbol.upper(), currency)
    showing = [of for of in held.lists if any(_security(line) == security for line in of.holdings)]

    def listing(wanted: UUID | None) -> dict[UUID, book.Holder]:
        return {of.holder.id: of.holder for of in held.lists if wanted in of.holder.account_ids.values()}

    sole = {of.holder.id: of.holder for of in showing}
    found = listing(account_id) or (sole if len(sole) == 1 else listing(cash_account_id))
    return next(iter(found.values())).account_ids.get(currency) if len(found) == 1 else None


def unfound(held: Holdings, booked: Collection[UUID]) -> set[UUID]:
    """The trades whose money the books do not have and that no list of their day or a later one covers: they are to
    reconcile. `booked` are those that a movement of the books is."""
    found = set()
    for trade in held.trades:
        accounts = _accounts_of(held, trade)
        covered = any(of.on >= trade.day for of in held.lists if of.holder.id in accounts)
        if trade.id not in booked and not covered:
            found.add(trade.id)
    return found


def counted(held: Holdings, waiting: Collection[UUID]) -> Holdings:
    """What is held with the trades that count, which every figure of a report is made of. `waiting` are those whose
    payment may be a movement of the books, until that is answered: a sale of them took nothing and gained nothing; such
    a purchase stays only where a sale that counts took its units. The others are set aside: they are in the history of
    what was disposed of, and in no figure."""
    trades = [of for of in held.trades if of.side is Side.BUY or of.id not in waiting]
    taken = {lot.purchase for sale in lots_of(trades).sales for lot in sale.taken or ()}
    kept = [of for of in trades if of.id not in waiting or of.id in taken]
    return replace(held, trades=kept, set_aside=[of for of in held.trades if of not in kept])


def _buyer(held: Holdings, trade: Trade, booked: Booked) -> UUID | None:
    """The account that holds what a purchase bought: the one that it says; else the one that the bank names; else the
    one that shows the security. None where that is not one account, or where nobody says it and a list of that day or
    later shows the security: it may be there."""
    if said := _said(held, trade):
        return said
    security = (trade.symbol, trade.currency)
    showing = [of for of in held.lists if any(_security(line) == security for line in of.holdings)]
    if any(of.on >= trade.day for of in showing):
        return None
    touched = {line.account_id for line in booked.entry.lines}
    named = {of.holder.id for of in held.lists if touched & set(of.holder.account_ids.values())}
    found = named if len(named) == 1 else {of.holder.id for of in showing}
    return found.pop() if len(found) == 1 else None


def _bought(held: Holdings, day: date) -> dict[UUID, tuple[Trade, Listed]]:
    """The purchases whose money the books have by a day and whose units the list of their account does not show yet,
    by trade, each with that list. A list that says what a security is worth and not its units has no units to add to:
    what was paid stays beside it."""
    of_account = {of.holder.id: of for of in latest(held, day)}
    unitless = {
        (listed.holder.id, _security(line))
        for parts in _latest(held.lists, day)
        for listed in parts
        for line in listed.holdings
        if line.units is None
    }
    found = {}
    for trade in held.trades:
        booked = held.booked.get(trade.id)
        if trade.side is not Side.BUY or booked is None or max(trade.day, booked.entry.day) > day:
            continue
        of = of_account.get(_buyer(held, trade, booked))
        if of and of.on < trade.day and (of.holder.id, (trade.symbol, trade.currency)) not in unitless:
            found[trade.id] = trade, of
    return found


def _listed_since(held: Holdings, day: date) -> set[UUID]:
    """The purchases that say what paid them and that a list of their account shows by now. Their money can stand on an
    account that no list is of: the trade was typed before the broker's first list was there."""
    of_account = {of.holder.id: of.on for of in latest(held, day)}
    found = set()
    for trade in held.trades:
        booked = held.booked.get(trade.id)
        if trade.side is not Side.BUY or not trade.cash_account_id or booked is None or booked.entry.day > day:
            continue
        accounts = _accounts_of(held, trade)  # of one account only: another's list would not have its units
        if len(accounts) == 1 and of_account.get(next(iter(accounts)), date.min) >= trade.day:
            found.add(trade.id)
    return found


def bought_since(held: Holdings, day: date) -> list[Booked]:
    """What the books carry beside the lists for units that are counted as held, or that a list shows though its money
    stands elsewhere: a list takes the place of it, as of what was paid before it."""
    lists = latest(held, day)
    counted = dict.fromkeys([*_bought(held, day), *_listed_since(held, day)])  # each once
    return [held.booked[key] for key in counted if not _covered(held.booked[key], lists)]


def sold_since(held: Holdings, day: date) -> list[Sold]:
    """What the sales that the books have by a day take from the lists, and from what the books carry beside them.

    A sale may say which account sold: then only that account's list changes. Where it does not, it is of the account
    whose list the bank names, else of one that shows the security, from a list that is older than its entry."""
    shown, found = _shown(held, day), []
    lists = latest(held, day)
    bought = _bought(held, day)
    for trade, of in bought.values():
        shown[of.holder.id, (trade.symbol, trade.currency)] += trade.units
    holder_of = {key: of.holder.id for key, (_, of) in bought.items()}
    counted = {*bought, *_listed_since(held, day)}
    for sale in lots_of(held.trades, day).sales:
        trade, booked = sale.trade, held.booked.get(sale.trade.id)
        if booked is None or booked.entry.day > day:
            continue
        security, left = (trade.symbol, trade.currency), trade.units
        beside = not _covered(booked, lists)  # the money of the sale stands in the books beside the lists
        if seller := _said(held, trade):  # said: no other account loses units
            candidates = [of for of in lists if of.holder.id == seller]
        else:
            touched = {line.account_id for line in booked.entry.lines}
            older = [of for of in lists if of.on < booked.entry.day]
            named = [of for of in older if touched & set(of.holder.account_ids.values())]
            candidates = named or sorted(older, key=lambda of: not shown[of.holder.id, security])
        lots_alone = seller is not None and sale.taken is not None  # their money does not hang on what a list shows
        for of in candidates:
            # Of the lots that the sale took, those that the list knows.
            lots = None
            if sale.taken is not None:
                lots = [lot for lot in sale.taken if lot.day <= of.on or holder_of.get(lot.purchase) == of.holder.id]
            known = left if lots is None else sum((lot.units for lot in lots), Decimal(0))
            already = trade.day <= of.on  # the list shows the sale: only its money is booked after the list
            units = Decimal(0) if already else min(known, left, shown[of.holder.id, security])
            if not known or not (already or units):
                continue
            share = Decimal(1) if already else units / known
            if not beside or lots_alone:
                replaced = Decimal(0)
            else:
                replaced = trade.amount - booked.brought if lots is None else _cost_gone(held, lots, lists, counted)
            found.append(Sold(of.holder.id, security, units, to_money(replaced * share), booked))
            if already:
                break
            shown[of.holder.id, security] -= units
            left -= units
        if beside and lots_alone:  # a list of another account can have taken the place of what was paid
            found.append(
                Sold(seller, security, Decimal(0), to_money(_cost_gone(held, sale.taken, lists, counted)), booked)
            )
    return found


def _cost_gone(held: Holdings, lots: Sequence[Lot], lists: Sequence[Listed], counted: Collection[UUID]) -> Decimal:
    """Of what the books have as paid for these lots, what goes with what the lists take the place of. A purchase that
    the books have beside the lists stays there, unless its units are counted as held: the credit of its sale cancels
    it. One that is not in the books has nothing there."""
    gone = (
        lot
        for lot in lots
        if (paid := held.booked.get(lot.purchase)) and (lot.purchase in counted or _covered(paid, lists))
    )
    return sum((lot.units * lot.unit_cost for lot in gone), Decimal(0))


def _key(of: Position) -> tuple[str, str]:
    return (of.symbol or of.name).upper(), of.cost_currency


def _with_bought(
    found: Sequence[Position], held: Holdings, day: date, bought: Mapping[UUID, tuple[Trade, Listed]]
) -> list[Position]:
    """The positions with what was bought since their lists, each at the price of what the account already holds of
    the security, and a new security at the price of the purchase until there is a later one."""
    result = list(found)
    for trade, listed in bought.values():
        of_it = (listed.holder.id, (trade.symbol, trade.currency))
        at = next((at for at, of in enumerate(result) if (of.holder.id, _key(of)) == of_it), None)
        if at is None:
            paid_at = pricing.Worth(trade.price, trade.day, trade.currency, to_money(trade.units * trade.price))
            now = pricing.worth(paid_at, trade.units, trade.symbol, held.prices, day)
            result.append(
                Position(
                    holder=listed.holder,
                    symbol=trade.symbol,
                    name=None,
                    units=trade.units,
                    price=now.price,
                    price_day=now.price_day,
                    currency=now.currency,
                    value=now.value,
                    paid=((trade.day, trade.amount),),
                    cost_currency=trade.currency,
                    listed_on=listed.on,
                    file_id=listed.file_id,
                    confirmed=listed.holder.confirmed and now.value is not None,
                    sector=None,
                    geography=None,
                )
            )
        elif (of := result[at]).units is not None:
            units = of.units + trade.units
            one = of.value / of.units if of.value is not None and of.units else of.price
            value = None if one is None else to_money(one * units)
            paid = None if of.paid is None else (*of.paid, (trade.day, trade.amount))
            result[at] = replace(of, units=units, value=value, paid=paid)
    return result


def _without_sold(found: Sequence[Position], sold: Sequence[Sold]) -> list[Position]:
    """The positions less the units that were sold since their lists. One that is sold out is gone."""
    units: Counter[tuple[UUID, tuple[str, str]]] = Counter()
    for of in sold:
        units[of.holder_id, of.security] += of.units
    result = []
    for of in found:
        gone = units[of.holder.id, _key(of)]
        if not gone or of.units is None:
            result.append(of)
        elif of.units > gone:
            left = (of.units - gone) / of.units
            paid = None if of.paid is None else tuple((day, to_money(amount * left)) for day, amount in of.paid)
            value = None if of.value is None else to_money(of.value * left)
            result.append(replace(of, units=of.units - gone, value=value, paid=paid))
    return result


def price_source(held: Holdings, of: Position) -> str:
    """Where the price of a position is from: the `list`, a price that was `typed`, or a close that was `fetched`."""
    symbol = (of.symbol or of.name).upper()
    said = [price for price in held.prices if (price.symbol, price.day) == (symbol, of.price_day)]
    if any(price.stated for price in said):
        return "typed"
    if said and of.price_day != of.listed_on:
        return "fetched"
    return "list" if of.file_id else "typed"  # without a list: the price of the purchase that was typed


@dataclass(frozen=True)
class Disposed:
    """A security that an account held, or that was bought and sold, and that is not held on a day."""

    account: str | None  # None: only trades speak of it, and name no account
    symbol: str
    currency: str
    units: Decimal  # that were held last; of one that only trades speak of, all that were sold
    cost: Decimal | None  # of those units
    acquired: date  # first held
    disposed: date


def disposed(held: Holdings, day: date) -> list[Disposed]:
    """What was held before the end of a day and is not at its end, account by account. It was sold on the day of the
    last sale of it, else it is gone on the day of the first list of its account that does not have it."""

    def here(on: date) -> dict[tuple[UUID, tuple[str, str]], Position]:
        # What only trades hold is told from the trades below, as one that no list ever showed.
        return {(of.holder.id, _key(of)): of for of in positions(held, on) if of.units != 0 and of.file_id}

    now = here(day)
    first: dict[tuple[UUID, tuple[str, str]], date] = {}
    last: dict[tuple[UUID, tuple[str, str]], tuple[date, Position]] = {}
    for on in sorted({of.on for of in held.lists if of.on <= day}):
        for key, of in here(on).items():
            first.setdefault(key, on)
            last[key] = on, of
    bought: dict[tuple[str, str], date] = {}
    typed = [*held.trades, *held.set_aside]  # the history has every one that was typed
    for trade in sorted(typed, key=lambda of: of.day):
        if trade.side is Side.BUY:
            bought.setdefault((trade.symbol, trade.currency), trade.day)
    lots = lots_of(typed, day)
    sold: defaultdict[tuple[str, str], list[Sale]] = defaultdict(list)
    for sale in lots.sales:
        sold[sale.trade.symbol, sale.trade.currency].append(sale)
    found = []
    for key, (on, of) in last.items():
        if key in now:
            continue
        holder, security = key
        without = min((at.on for at in held.lists if at.holder.id == holder and on < at.on <= day), default=day)
        days = [sale.trade.day for sale in sold.get(security, ()) if on < sale.trade.day <= without]
        cost = None if of.paid is None else sum((part for _, part in of.paid), Decimal(0))
        acquired = min(first[key], bought.get(security, first[key]))
        gone = max(days, default=without)
        found.append(Disposed(of.holder.name, security[0], security[1], of.units or 0, cost, acquired, gone))
    # One that no list ever showed: its purchases are all sold.
    listed = {security for _, security in [*last, *now]}
    for security, sales in sold.items():
        if security in listed or lots.open.get(security):
            continue
        said = _said(held, sales[-1].trade)
        names = [at.holder.name for at in held.lists if at.holder.id == said]
        costs = [sale.cost for sale in sales]
        units = sum((sale.trade.units for sale in sales), Decimal(0))
        acquired = bought.get(security, sales[0].trade.day)
        found.append(Disposed(next(iter(names), None), *security, units, _sum(costs), acquired, sales[-1].trade.day))
    return sorted(found, key=lambda of: (of.symbol, of.account or "", of.disposed))


def kept_alone(held: Holdings, day: date) -> list[tuple[Trade, Lot, Booked]]:
    """The lots that are open at the end of a day of the securities that no list shows, each with its purchase and the
    movement of the books that paid it. A purchase that says an account with lists, or whose money is on one, is of
    that account's lists."""
    shown = {_security(line) for listed in held.lists for line in listed.holdings}
    listing = {account for listed in held.lists for account in listed.holder.account_ids.values()}
    paid = {key: of for key, of in held.booked.items() if of.entry.day <= day}
    trades = [of for of in held.trades if of.side is Side.BUY or of.id in paid]
    bought = {of.id: of for of in held.trades}
    found = []
    for security, lots in lots_of(trades, day).open.items():
        for lot in lots if security not in shown else ():
            trade, booked = bought[lot.purchase], paid.get(lot.purchase)
            if booked and not _said(held, trade) and not listing & {line.account_id for line in booked.entry.lines}:
                found.append((trade, lot, booked))
    return found


def _of_trades(held: Holdings, day: date) -> list[Position]:
    """What `kept_alone` comes to, by security and account of the books: worth what was paid for it, at the price of the
    newest purchase, until there is a price of that day or later."""
    grouped: defaultdict[tuple[UUID, str, str], list[tuple[Trade, Lot]]] = defaultdict(list)
    for trade, lot, booked in kept_alone(held, day):
        grouped[booked.line.account_id, trade.symbol, trade.currency].append((trade, lot))
    found = []
    for (account_id, symbol, currency), of in grouped.items():
        last = max((trade for trade, _ in of), key=lambda trade: trade.day)
        units = sum((lot.units for _, lot in of), Decimal(0))
        paid = tuple((lot.day, to_money(lot.units * lot.unit_cost)) for _, lot in of)
        bought = pricing.Worth(last.price, last.day, currency, sum((part for _, part in paid), Decimal(0)))
        now = pricing.worth(bought, units, symbol, held.prices, day)
        found.append(
            Position(
                holder=book.Holder(account_id, "Typed trades", True, {currency: account_id}),
                symbol=symbol,
                name=None,
                units=units,
                price=now.price,
                price_day=now.price_day,
                currency=now.currency,
                value=now.value,
                paid=paid,
                cost_currency=currency,
                listed_on=last.day,
                file_id=None,
                confirmed=True,
                sector=None,
                geography=None,
            )
        )
    return found


def positions(held: Holdings, day: date) -> list[Position]:
    """What is held at the end of a day, account by account. A list that leaves a currency out is to confirm."""
    found = []
    for latest in _latest(held.lists, day):
        first = latest[0]
        lines: defaultdict[tuple[str, str], list[extraction.Holding]] = defaultdict(list)
        for of in (holding for listed in latest for holding in listed.holdings):
            lines[(of.symbol or of.name).upper(), of.currency].append(of)
        for (_, currency), of in sorted(lines.items()):
            symbol, name = of[0].symbol, of[0].name
            said = not any((symbol or name).upper() in listed.unsaid for listed in latest)
            units = _sum([line.units for line in of])
            value = _sum([pricing.printed_value(line.value, line.units, line.price) for line in of])
            listed = pricing.Worth(of[0].price, first.on, currency, value)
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
                    cost_currency=currency,
                    listed_on=first.on,
                    file_id=first.file_id,
                    confirmed=first.holder.confirmed and first.dated and said and now.value is not None,
                    sector=next((line.sector for line in of if line.sector), None),
                    geography=next((line.geography for line in of if line.geography), None),
                )
            )
    bought = _bought(held, day)
    found = _without_sold(_with_bought(found, held, day, bought), sold_since(held, day))
    found = _with_recorded_cost(found, held, day, {key: listed.holder.id for key, (_, listed) in bought.items()})
    return found + _of_trades(held, day)


def _with_recorded_cost(
    found: Sequence[Position], held: Holdings, day: date, counted_in: Mapping[UUID, UUID]
) -> list[Position]:
    """The cost of the lots that the list of a holding shows and that are still open, where they cover the units that
    are held: the units of one security in all accounts. More open units than are held cost each their share. A sale
    after the list takes from them once the books have it."""
    keys = [_key(of) for of in found]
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
        lots = [
            lot
            for lot in lots_of(counted, day).open.get(key, ())
            if lot.day <= of.listed_on or counted_in.get(lot.purchase) == of.holder.id
        ]
        units = sum((lot.units for lot in lots), Decimal(0))
        if of.units and lots and units >= units_held[key]:
            share = of.units / units
            of = replace(of, paid=tuple((lot.day, to_money(lot.units * lot.unit_cost * share)) for lot in lots))
        result.append(of)
    return result
