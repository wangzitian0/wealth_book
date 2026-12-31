"""The typed trades beside the movements of the books: which movement is the payment of each, and which are to
reconcile.

A trade that no movement is, and that no list covers, moves no money: it stands in the books at its worth against an
account of its own, so net worth has it and the change of net worth says so. Where a movement looks like its payment
(the currency and way, near in day and amount) it counts nothing until that is answered: else it would be there twice.
The model judges which movement is the payment where the amount or the day differs; a person's word beats it.
"""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal
from uuid import UUID, uuid5

from wealth_book import book, ledger, llm, pricing
from wealth_book.platform import users
from wealth_book.platform.database import owned, session
from wealth_book.platform.errors import NotFound
from wealth_book.portfolio.holdings import Holdings, load, unfound
from wealth_book.portfolio.trades import Side, Trade, TradeRow, payments_of, pays


@dataclass(frozen=True)
class Payment:
    """A movement of the books beside a trade."""

    entry: ledger.Entry
    amount: Decimal  # what it moves into or out of the investments


@dataclass(frozen=True)
class Reconciliation:
    trades: Sequence[Trade]  # every one, each with the payment that it has
    open: frozenset[UUID]  # to reconcile: no movement of the books is it, and no list covers its day
    waiting: Mapping[UUID, Payment | None]  # of those, which count nothing: the movement that may be its payment
    paid: Mapping[UUID, Payment]  # the movement that is the payment of each other one
    judged: Mapping[UUID, str]  # why the model attached its payment

    @property
    def standing(self) -> frozenset[UUID]:
        """Those that are to reconcile and count at their worth."""
        return frozenset(of.id for of in self.trades if of.id in self.open - self.waiting.keys() and of.amount > 0)


def _movements(accounts: Mapping[UUID, ledger.Account], entries: Sequence[ledger.Entry], trade: Trade) -> list[Payment]:
    """The movements that can be the payment of a trade, with what they move, the nearest in amount and then in day
    first. One that a person said is not is none."""
    found = {
        entry.id: Payment(entry, line.amount)
        for entry in entries
        if entry.id not in trade.refused and abs(entry.day - trade.day) <= book.ALIKE_DAYS
        for line in entry.lines
        if pays(trade, accounts, line)
    }
    return sorted(
        found.values(),
        key=lambda of: (abs(of.amount - trade.amount), abs(of.entry.day - trade.day), str(of.entry.id)),
    )


def _looks_like(trade: Trade, of: Payment) -> bool:
    """As a line is like a note: of the same amount, or of one that is close on a day that is."""
    near = abs(of.entry.day - trade.day) <= book.NEAR
    return of.amount == trade.amount or near and abs(of.amount - trade.amount) <= book.ALIKE_SHARE * trade.amount


async def reconcile(
    user_id: UUID, accounts: Mapping[UUID, ledger.Account], entries: Sequence[ledger.Entry], held: Holdings
) -> Reconciliation:
    chosen, refused = book.trade_payments(await book.words_held(user_id))
    said = [
        replace(
            of,
            entry_id=chosen[of.id][0] if of.id in chosen else of.entry_id,
            refused=frozenset(refused.get(of.id, ())),
        )
        for of in held.trades
    ]
    found = payments_of(accounts, entries, said)
    trades = [
        replace(of, paid=found[of.id][1].amount) if of.id in found and found[of.id][1].amount != of.amount else of
        for of in said
    ]
    unbooked = unfound(replace(held, trades=trades), found)
    taken = {entries[at].id for at, _ in found.values()}
    lineless = {entry.id for entry in entries if not entry.lines}  # a note that waits for an answer
    waiting: dict[UUID, Payment | None] = {}
    for of in trades:
        if of.id not in unbooked:
            continue
        if of.entry_id in lineless:
            waiting[of.id] = None
            continue
        alike = next(
            (
                each
                for each in _movements(accounts, entries, of)
                if each.entry.id not in taken and _looks_like(of, each)
            ),
            None,
        )
        if alike:
            waiting[of.id] = alike
    paid = {key: Payment(entries[at], line.amount) for key, (at, line) in found.items()}
    judged = {
        key: why for key, (entry_id, why) in chosen.items() if why and key in paid and paid[key].entry.id == entry_id
    }
    return Reconciliation(trades, frozenset(unbooked), waiting, paid, judged)


def unreconciled_account(user_id: UUID, currency: str) -> ledger.Account:
    """The other side of the trades that are to reconcile."""
    key = uuid5(user_id, f"trades to reconcile {currency}")
    return ledger.Account(key, ledger.AccountType.EQUITY, None, "Trades to reconcile", currency, True)


def with_unreconciled(
    user_id: UUID,
    base: str,
    rates: Mapping[str, Mapping[date, Decimal]],
    accounts: Mapping[UUID, ledger.Account],
    entries: Sequence[ledger.Entry],
    trades: Sequence[Trade],
    booked: Collection[UUID],
) -> tuple[dict[UUID, ledger.Account], list[ledger.Entry], list[Trade]]:
    """The accounts and entries of the books with one entry for each of the trades `booked`, which are to reconcile and
    count: its worth in the investments, or out of them, and no money moved. The trade is that entry then."""
    accounts, added, kept = dict(accounts), [], []
    for of in trades:
        if of.id not in booked:
            kept.append(of)
            continue
        investments = book.investments_account(user_id, base, of.currency)
        against = unreconciled_account(user_id, of.currency)
        accounts.setdefault(investments.id, investments)
        accounts[against.id] = against
        rate = None if of.currency == base else pricing.rate_of(rates.get(of.currency), of.day)
        way, other = ledger.Direction.DEBIT, ledger.Direction.CREDIT
        if of.side is Side.SELL:
            way, other = other, way
        lines = (
            ledger.Line(investments.id, way, of.amount, of.currency, rate, investments.category),
            ledger.Line(against.id, other, of.amount, of.currency, rate),
        )
        entry_id = uuid5(of.id, "to reconcile")
        memo = f"{'Bought' if of.side is Side.BUY else 'Sold'} {of.units.normalize():f} {of.symbol}, to reconcile"
        added.append(ledger.Entry(entry_id, of.day, memo, entry_id, base, lines, typed=True))
        kept.append(replace(of, entry_id=entry_id, refused=frozenset()))
    return accounts, sorted([*entries, *added], key=lambda entry: entry.day), kept


async def reconciliation(user_id: UUID) -> Reconciliation:
    """Of all trades and all movements: a payment of a later day than a report is of pays its trade all the same."""
    accounts, entries = await ledger.journal(user_id, until=date.max)
    return await reconcile(user_id, accounts, entries, await load(user_id))


async def judge_trades(user_id: UUID) -> None:
    """Have the model judge which movement is the payment of each trade that has none."""
    async with session() as db:
        if not (await users.settings_of(db, user_id)).ai_classification:
            return
    accounts, entries = await ledger.journal(user_id, until=date.max)
    found = await reconcile(user_id, accounts, entries, await load(user_id))
    asked, _ = book.matches_judged(await book.words_held(user_id))
    taken = {of.entry.id for of in found.paid.values()}

    def said(day: date, amount: Decimal, currency: str, money_in: bool, text: str) -> dict[str, str]:
        way = "in" if money_in else "out"
        of = {"day": day.isoformat(), "money": way, "amount": f"{amount.normalize():f}"}
        return of | {"currency": currency, "text": llm.clean_user_text(text, 200)}

    records = []
    for of in found.trades:
        if of.id not in found.open or of.cash_account_id:  # its own note is judged where one was typed
            continue
        money_in = of.side is Side.SELL
        may_be = [each for each in _movements(accounts, entries, of) if each.entry.id not in taken]
        shown = [
            (f"entry {each.entry.id}", said(each.entry.day, each.amount, of.currency, money_in, each.entry.memo))
            for each in may_be[: book.MATCH_LINES]
        ]
        record = f"trade {of.id}"
        if any((record, key) not in asked for key, _ in shown):
            text = f"{'bought' if of.side is Side.BUY else 'sold'} {of.units.normalize():f} {of.symbol}"
            if not of.price_stated:
                text += " (the amount is what that was worth the day before)"
            what = {"kind": "a trade"} | said(of.day, of.amount, of.currency, money_in, text)
            records.append(book.Asked(record, what, shown))
    if records:
        await book.keep_matches(user_id, records, await book.ask_matches(records))


async def say_payment(user_id: UUID, trade_id: UUID, entry_id: UUID, same: bool) -> None:
    """A person says whether a movement of the books is the payment of a trade of theirs."""
    async with session() as db:
        await owned(db, TradeRow, trade_id, user_id)
    accounts, entries = await ledger.journal(user_id, until=date.max)
    if not any(entry.id == entry_id for entry in entries):
        raise NotFound("There is no such transaction of yours")
    await book.say_of_trade(user_id, trade_id, entry_id, same)
