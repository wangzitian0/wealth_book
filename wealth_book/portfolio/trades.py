"""What a person types of a purchase or a sale, the lots that they leave, and what a sale gained.

A statement lists the money of a trade, not the units. So the units are typed, as their own record, and no row and no
entry of the books is changed. A purchase opens a lot at its cost, fees included. A sale takes units from the open
lots by the method that it names, and gains what it brought, less its fees, over their cost. Where a movement of
the books is that money, the reports take the lots' cost out of the investments and have the rest as a realized gain.
A purchase is such a movement too. Which movement that is, `payments_of` says; a trade that has none and that no list
covers is to reconcile (`reconcile`).
"""

from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta
from decimal import Decimal
from enum import StrEnum
from uuid import UUID, uuid4, uuid5

from sqlalchemy import ARRAY, Numeric, String, Uuid, select, true
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from wealth_book import book, ledger, pricing
from wealth_book.money import Currency, Money, for_display, to_money
from wealth_book.platform import users
from wealth_book.platform.database import Base, IdMixin, OwnedMixin, TimeMixin, session
from wealth_book.platform.database import owned as owned_row
from wealth_book.platform.errors import Invalid, NotFound


class Side(StrEnum):
    BUY = "BUY"
    SELL = "SELL"


class Method(StrEnum):
    """Which units a sale takes."""

    FIFO = "FIFO"  # the oldest first
    LIFO = "LIFO"  # the newest first
    AVERAGE = "AvgCost"  # any of them, each at the mean cost of all


# What `add_trade` writes of a trade that says one anew.
_SAID = ("day", "side", "symbol", "units", "price", "price_stated", "currency", "fees", "method", "kind")
_SAID += ("account_id", "account_files", "cash_account_id", "entry_id")


class TradeRow(IdMixin, OwnedMixin, TimeMixin, Base):
    __tablename__ = "trades"

    day: Mapped[date]
    side: Mapped[str]
    symbol: Mapped[str]  # in capitals, as a price names it
    units: Mapped[Decimal] = mapped_column(Numeric(23, 6))
    price: Mapped[Decimal] = mapped_column(Numeric(23, 8))  # of one unit
    # False: the person said no price, and that of the day stands there.
    price_stated: Mapped[bool] = mapped_column(default=True, server_default=true())
    currency: Mapped[str] = mapped_column(String(3))
    fees: Mapped[Decimal] = mapped_column(Numeric(19, 4))
    method: Mapped[str]  # of a sale
    account_id: Mapped[UUID | None]  # of the ledger, that bought or sold; None: not said
    account_files: Mapped[list[UUID]] = mapped_column(ARRAY(Uuid), default=list)  # of that account, when it was said
    cash_account_id: Mapped[UUID | None]  # that paid it or received its money; None: not said
    entry_id: Mapped[UUID | None]  # the typed entry that moves the money on that account
    kind: Mapped[str | None]  # "stock" or "fund", where the person said which the security is


@dataclass(frozen=True)
class Trade:
    id: UUID
    day: date
    side: Side
    symbol: str
    units: Decimal
    price: Decimal
    currency: str
    fees: Decimal
    method: Method
    account_id: UUID | None = None
    account_files: tuple[UUID, ...] = ()
    cash_account_id: UUID | None = None
    entry_id: UUID | None = None  # the movement that is its money, where one is typed with it or said to be it
    price_stated: bool = True  # False: the person said none, and the price of the day stands in
    paid: Decimal | None = None  # what its payment moved, where that is another amount than price and units make
    refused: frozenset[UUID] = frozenset()  # the movements that a person said are not its payment
    kind: str | None = None  # "stock" or "fund", where the person said which the security is

    @property
    def amount(self) -> Decimal:
        """The money of the trade: what a purchase cost, or what a sale brought, in the smallest unit of its currency,
        as a bank moves it. A payment that is attached says it."""
        if self.paid is not None:
            return self.paid
        fees = self.fees if self.side is Side.BUY else -self.fees
        return to_money(for_display(Money(self.units * self.price + fees, self.currency)))


@dataclass(frozen=True)
class Lot:
    """Units of one purchase: those that are not sold, or those that a sale took."""

    purchase: UUID
    day: date
    units: Decimal
    unit_cost: Decimal


@dataclass(frozen=True)
class Sale:
    trade: Trade
    taken: tuple[Lot, ...] | None  # None: more were sold than are recorded as bought

    @property
    def cost(self) -> Decimal | None:
        """Of the units that it took."""
        return None if self.taken is None else to_money(sum((of.units * of.unit_cost for of in self.taken), Decimal(0)))

    @property
    def gain(self) -> Decimal | None:
        return None if self.cost is None else self.trade.amount - self.cost


@dataclass(frozen=True)
class Lots:
    open: Mapping[tuple[str, str], Sequence[Lot]]  # by symbol and currency, the oldest first
    sales: Sequence[Sale]  # in the order of their days


def _take(lots: list[Lot], units: Decimal, method: Method) -> tuple[Lot, ...] | None:
    """Take units out of the lots, and say which. None, and nothing is left, where there are not enough."""
    held = sum((lot.units for lot in lots), Decimal(0))
    if held < units:
        lots.clear()
        return None
    if method is Method.AVERAGE:  # from then on every unit that is left has cost the mean
        mean = sum((lot.units * lot.unit_cost for lot in lots), Decimal(0)) / held
        lots[:] = [replace(lot, unit_cost=mean) for lot in lots]
    taken, at = [], -1 if method is Method.LIFO else 0
    while units:
        lot = lots[at]
        part = min(lot.units, units)
        taken.append(replace(lot, units=part))
        units -= part
        if part == lot.units:
            del lots[at]
        else:
            lots[at] = replace(lot, units=lot.units - part)
    return tuple(taken)


def lots_of(trades: Sequence[Trade], until: date = date.max) -> Lots:
    """The lots and sales up to the end of a day. The purchases of a day come before its sales."""
    open_: defaultdict[tuple[str, str], list[Lot]] = defaultdict(list)
    sales = []
    for of in sorted(trades, key=lambda of: (of.day, of.side is Side.SELL)):  # else in the order they were typed
        if of.day > until:
            continue
        lots = open_[of.symbol, of.currency]
        if of.side is Side.BUY:
            lots.append(Lot(of.id, of.day, of.units, of.amount / of.units))
        else:
            sales.append(Sale(of, _take(lots, of.units, of.method)))
    return Lots(open_, sales)


async def stated_trades(db: AsyncSession, user_id: UUID) -> list[Trade]:
    """Every trade that the user typed, in the order of typing."""
    query = select(TradeRow).where(TradeRow.user_id == user_id).order_by(TradeRow.created_at, TradeRow.id)
    return [
        Trade(
            row.id,
            row.day,
            Side(row.side),
            row.symbol,
            row.units,
            row.price,
            row.currency,
            row.fees,
            Method(row.method),
            row.account_id,
            tuple(row.account_files),
            row.cash_account_id,
            row.entry_id,
            row.price_stated,
            kind=row.kind,
        )
        for row in await db.scalars(query)
    ]


async def load_trades(user_id: UUID) -> list[Trade]:
    async with session() as db:
        return await stated_trades(db, user_id)


async def trade_days(user_id: UUID) -> dict[str, set[date]]:
    """The days of each currency whose rate a report needs for what was paid."""
    found: defaultdict[str, set[date]] = defaultdict(set)
    for of in await load_trades(user_id):
        found[of.currency].add(of.day)
    return found


async def add_trade(
    user_id: UUID,
    day: date,
    side: Side,
    symbol: str,
    units: Decimal,
    price: Decimal,
    currency: str,
    fees: Decimal,
    method: Method,
    account_id: UUID | None = None,
    cash_account_id: UUID | None = None,
    into_id: UUID | None = None,  # the account of the broker, where the money of `cash_account_id` moves
    price_stated: bool = True,
    owned: bool = False,  # True: it was had already, so it moves the opening balances and no money
    kind: str | None = None,
    replaces: UUID | None = None,  # the trade of theirs that this one says anew, under its id
) -> UUID:
    accounts = {of.id: of for of in await ledger.accounts(user_id)} if account_id or cash_account_id else {}
    if account_id and account_id not in accounts:
        raise Invalid("There is no such account of yours")
    currency = Currency(currency).code
    row = TradeRow(user_id=user_id, day=day, side=side, symbol=symbol.upper(), units=units, price=price)
    row.currency, row.fees, row.method, row.account_id = currency, fees, method, account_id
    row.account_files = (await book.files_of_accounts(user_id)).get(account_id, []) if account_id else []
    row.price_stated, row.kind = price_stated, kind
    async with session() as db:
        base = (await users.settings_of(db, user_id)).base_currency
    await pricing.fetch_missing(user_id, base, {currency: {day}})  # its worth counts before any money moves
    if cash_account_id or owned:
        cash, buys = accounts.get(cash_account_id), side is Side.BUY
        amount = Trade(uuid4(), day, side, row.symbol, units, price, currency, fees, method).amount
        if cash_account_id and (cash is None or cash.currency != currency):
            raise Invalid("There is no such account of yours in the currency of the trade")
        if amount <= 0:
            raise Invalid("a trade that moves no money has no account that paid it")
        memo = f"{'Added' if owned else 'Bought' if buys else 'Sold'} {units:f} {row.symbol}"
        row.cash_account_id = cash_account_id
        row.entry_id = await book.type_trade(user_id, day, memo, cash_account_id, into_id, amount, buys, currency)
    async with session() as db:
        if replaces is None:
            db.add(row)
            await db.flush()
            return row.id
        old = await owned_row(db, TradeRow, replaces, user_id)
        before = old.entry_id
        for name in _SAID:
            setattr(old, name, getattr(row, name))
    if before:
        await book.void_entry(user_id, before, "The trade was changed")
    return replaces


async def said_of_trade(user_id: UUID, trade_id: UUID) -> Trade:
    """One trade of the user, as they typed it."""
    async with session() as db:
        await owned_row(db, TradeRow, trade_id, user_id)
        return next(of for of in await stated_trades(db, user_id) if of.id == trade_id)


async def delete_trade(user_id: UUID, trade_id: UUID) -> None:
    """With the money that it moved."""
    async with session() as db:
        row = await owned_row(db, TradeRow, trade_id, user_id)
        entry_id = row.entry_id
        await db.delete(row)
    if entry_id:
        await book.void_entry(user_id, entry_id, "The trade was deleted")


async def set_method(user_id: UUID, symbol: str, method: Method) -> None:
    """Which units the sales of a holding take, said afterwards: of every trade of the security. Lots and gains are
    worked out from the trades when they are read, so they follow; no entry and no frozen package is changed.
    """
    query = select(TradeRow).where(TradeRow.user_id == user_id, TradeRow.symbol == symbol.upper())
    async with session() as db:
        rows = list(await db.scalars(query))
        if not rows:
            raise NotFound("No trade of yours is of this security")
        for row in rows:
            row.method = method


@dataclass(frozen=True)
class Booked:
    """The movement of the books that a trade is: its entry, and the line of it that puts the money into the
    investments or takes it out of them."""

    entry: ledger.Entry
    line: ledger.Line
    brought: Decimal = Decimal(0)  # of a sale: what of its line came from the opening balances
    gain: ledger.Line | None = None  # of a sale: the line that has what it gained or lost


def pays(trade: Trade, accounts: Mapping[UUID, ledger.Account], line: ledger.Line) -> bool:
    """Whether a line of the books can be the money of a trade: it puts money of its currency into investments, for a
    purchase, or takes it out of them, for a sale."""
    way = ledger.Direction.DEBIT if trade.side is Side.BUY else ledger.Direction.CREDIT
    of_securities = accounts[line.account_id].nature in ledger.SECURITIES
    return of_securities and (line.direction, line.currency) == (way, trade.currency)


def payments_of(
    accounts: Mapping[UUID, ledger.Account], entries: Sequence[ledger.Entry], trades: Sequence[Trade]
) -> dict[UUID, tuple[int, ledger.Line]]:
    """For each trade that a movement of the books is: the place of its entry, and its line of the investments. A trade
    that moved money itself, or whose payment is said, is that entry, whatever it moves. Else a movement of its amount,
    the nearest day first, within `book.NEAR` as for any two records of one movement. An entry answers one trade."""
    found: dict[UUID, tuple[int, ledger.Line]] = {}
    own = {of.entry_id for of in trades if of.entry_id}
    taken = {at for at, entry in enumerate(entries) if entry.id in own}
    at_entry: defaultdict[UUID, list[int]] = defaultdict(list)
    for at in sorted(taken):
        at_entry[entries[at].id].append(at)  # a transfer has two sides under one id
    for of in sorted(trades, key=lambda of: of.day):
        said = of.entry_id in at_entry
        if said:
            near = [(timedelta(), at) for at in at_entry[of.entry_id]]
        else:
            near = sorted((abs(entry.day - of.day), at) for at, entry in enumerate(entries) if at not in taken)
        for apart, at in near:
            if apart > book.NEAR:
                break
            if entries[at].id in of.refused:
                continue
            line = next(
                (line for line in entries[at].lines if pays(of, accounts, line) and (said or line.amount == of.amount)),
                None,
            )
            if line:
                found[of.id] = at, line
                taken.add(at)
                break
    return found


def with_realized_gains(
    user_id: UUID,
    accounts: Mapping[UUID, ledger.Account],
    entries: Sequence[ledger.Entry],
    trades: Sequence[Trade],
) -> tuple[dict[UUID, ledger.Account], list[ledger.Entry], dict[UUID, Booked]]:
    """The accounts and entries of the books, with each sale split into the cost of what was sold and its gain; and
    the movement of each trade that the books have.

    A sale takes out of the investments what was put into them. What it takes of units that no movement of the books
    paid for comes into them from the opening balances on its day, so that their account does not end below zero."""
    accounts, entries = dict(accounts), list(entries)
    found = payments_of(accounts, entries, trades)
    brought: dict[UUID, Decimal] = {}
    gains: dict[UUID, ledger.Line] = {}
    extra: list[ledger.Entry] = []
    for sale in lots_of(trades).sales:
        if sale.trade.id not in found:
            continue
        at, line = found[sale.trade.id]
        if sale.gain:
            key = uuid5(user_id, f"realized {line.currency}")
            name = "Income - Realized Capital Gains"
            accounts[key] = ledger.Account(key, ledger.AccountType.INCOME, None, name, line.currency, True)
            way = ledger.Direction.CREDIT if sale.gain > 0 else ledger.Direction.DEBIT
            income = book.Category.INVESTMENT_INCOME.value
            gain = ledger.Line(key, way, abs(sale.gain), line.currency, line.rate, income)
            cost = replace(line, amount=sale.cost)
            lines = [cost if each is line else each for each in entries[at].lines]
            entries[at] = replace(entries[at], lines=(*lines, gain))
            line, gains[sale.trade.id] = cost, gain
            found[sale.trade.id] = at, line
        entry = entries[at]
        if sale.taken is None:  # no purchases say what it cost: all that the account lacks
            standing = sum(
                (
                    ledger.sign(each, ledger.AccountType.ASSET) * each.amount
                    for of in (*entries, *extra)
                    if of.day <= entry.day
                    for each in of.lines
                    if (each.account_id, each.currency) == (line.account_id, line.currency)
                ),
                Decimal(0),
            )
            amount = max(Decimal(0), min(-standing, line.amount))
        else:
            unpaid = (lot.units * lot.unit_cost for lot in sale.taken if lot.purchase not in found)
            amount = to_money(sum(unpaid, Decimal(0)))
        if amount:
            opening = book.opening_account(user_id, entry.base_currency, line.currency)
            accounts.setdefault(opening.id, opening)
            paid = replace(line, direction=ledger.Direction.DEBIT, amount=amount)
            other = replace(paid, account_id=opening.id, direction=ledger.Direction.CREDIT, category=None)
            memo = f"What the sold {sale.trade.symbol} cost and no file or entry paid"
            entry_id = uuid5(entry.id, f"brought {sale.trade.id}")
            extra.append(replace(entry, id=entry_id, memo=memo, lines=(paid, other)))
            brought[sale.trade.id] = amount
    booked = {
        trade: Booked(entries[at], line, brought.get(trade, Decimal(0)), gains.get(trade))
        for trade, (at, line) in found.items()
    }
    return accounts, sorted([*entries, *extra], key=lambda entry: entry.day), booked
