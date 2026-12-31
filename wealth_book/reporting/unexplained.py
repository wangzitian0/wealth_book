"""What no record says: of a change between two stated balances, of a total that a person noted, and of the units of a
security that a later list shows. It is one line of the income statement and one of the cash flow statement, and on the
balance sheet it stands under its account. Money that moved between own accounts is in none of them.

What a statement does not add up to is no part of it (`of_statements`): it moves the balance and the cash, and never the
profit.
"""

from calendar import monthrange
from collections import defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

from wealth_book import ledger, portfolio
from wealth_book.ledger import AccountType, Nature
from wealth_book.money import to_money
from wealth_book.reporting.books import ZERO, Books


@dataclass(frozen=True)
class Found:
    """What a balance or a holding changed by and no record says, in its currency. Above zero: it came in, or less is
    owed."""

    day: date
    account_id: UUID  # of the balance or the holding
    currency: str
    amount: Decimal
    entry: ledger.Entry | None  # that books it; None: it is of units of a security, and nothing books it
    months: tuple[str, ...]  # that no file covers, or of the noted total


def months_between(first: date | None, last: date | None) -> list[str]:
    """The months that lie between two days."""
    if first is None or last is None:
        return []
    day, months = first + timedelta(days=1), []
    while day < last:
        months.append(f"{day:%Y-%m}")
        day = date(day.year + day.month // 12, day.month % 12 + 1, 1)
    return months


def of_entry(books: Books, entry: ledger.Entry) -> bool:
    return any(books.accounts[line.account_id].nature is Nature.UNEXPLAINED for line in entry.lines)


def on_statement(books: Books, entry: ledger.Entry) -> bool:
    """Whether the entry books what a statement does not add up to."""
    return any(line.account_id in books.on_statements for line in entry.lines)


def of_balances(books: Books, entries: Iterable[ledger.Entry]) -> Iterator[Found]:
    """Of the entries that the books make of a difference between balances and records of days that no file covers."""
    return _found(books, (each for each in entries if of_entry(books, each) and not on_statement(books, each)))


def of_statements(books: Books, entries: Iterable[ledger.Entry]) -> Iterator[Found]:
    """Of the entries that the books make of what a statement does not add up to."""
    return _found(books, (each for each in entries if on_statement(books, each)))


def _found(books: Books, entries: Iterable[ledger.Entry]) -> Iterator[Found]:
    for entry in entries:
        months = tuple(months_between(entry.gap_from, entry.gap_to))
        for line in entry.lines:
            if books.accounts[line.account_id].nature is not Nature.UNEXPLAINED:
                came_in = ledger.sign(line, AccountType.ASSET) * line.amount
                yield Found(entry.day, line.account_id, line.currency, came_in, entry, months)


def _units(lists: Iterable[portfolio.Listed]) -> dict[tuple[str, str], tuple[Decimal, Decimal | None]]:
    """By security and currency: the units that the lists of one day show, and what one of them is worth."""
    units: defaultdict[tuple[str, str], Decimal] = defaultdict(Decimal)
    value: defaultdict[tuple[str, str], Decimal] = defaultdict(Decimal)
    for listed in lists:
        for holding in listed.holdings:
            key = (holding.symbol or holding.name or "").upper(), holding.currency or ""
            if holding.units is None or holding.value is None:
                continue
            units[key] += holding.units
            value[key] += holding.value
    return {key: (held, value[key] / held if held else None) for key, held in units.items()}


def per_account(books: Books, found: Iterable[Found]) -> list[tuple[UUID, str, Decimal, list[str]]]:
    """What was found of each account and currency, with the months that it is of."""
    amounts: defaultdict[tuple[UUID, str], Decimal] = defaultdict(Decimal)
    months: defaultdict[tuple[UUID, str], set[str]] = defaultdict(set)
    for each in found:
        amounts[each.account_id, each.currency] += each.amount
        months[each.account_id, each.currency] |= set(each.months or (f"{each.day:%Y-%m}",))
    return [
        (account_id, currency, amount, sorted(months[account_id, currency]))
        for (account_id, currency), amount in sorted(
            amounts.items(), key=lambda of: (books.accounts[of[0][0]].name, of[0][1])
        )
        if amount
    ]


def _moved(books: Books, others: set[UUID], after: date, until: date) -> set[str]:
    """The currencies of which money went into securities, or out of them, between two days, and no trade says of which
    units. `others`: the accounts of the other holders, whose money is not this one's."""
    traded = {of.entry.id for of in books.holdings.booked.values()}
    return {
        line.currency
        for entry in books.entries
        if after < entry.day <= until and entry.id not in traded and not of_entry(books, entry)
        if all(books.accounts[line.account_id].type is not AccountType.EQUITY for line in entry.lines)  # a balance
        for line in entry.lines
        if line.account_id not in others and books.accounts[line.account_id].nature in ledger.SECURITIES
    }


def of_securities(books: Books, until: date) -> Iterator[Found]:
    """Of the units that a list shows more or fewer of than the one before it, where a month between them has no list:
    what the trades of that security that the books have do not say, unless money went into or out of securities
    without saying of which. They are worth what the later list says of one. A change of the price of what was held is
    no part of it."""
    of_holder: defaultdict[UUID, defaultdict[date, list[portfolio.Listed]]] = defaultdict(lambda: defaultdict(list))
    for listed in sorted(books.holdings.lists, key=lambda of: of.order):
        if listed.on <= until:
            same = of_holder[listed.holder.id][listed.on]
            if same and same[0].order != listed.order:
                same.clear()  # of the files of one day, the one uploaded last counts
            same.append(listed)
    holders = {of.holder.id: set(of.holder.account_ids.values()) for of in books.holdings.lists}
    trades = [of for of in books.holdings.trades if of.id in books.holdings.booked]
    for holder_id, dated in of_holder.items():
        days = sorted(dated)
        own = holders[holder_id]
        others = set().union(*holders.values()) - own
        for before, after in zip(days, days[1:], strict=False):
            if (after.year - before.year) * 12 + after.month - before.month < 2:
                continue
            holder = dated[after][0].holder
            moved = _moved(books, others, before, after)
            had, has = _units(dated[before]), _units(dated[after])
            ends = before.replace(day=monthrange(before.year, before.month)[1])
            months = tuple(months_between(ends, after.replace(day=1)))
            for key in sorted({*had, *has}):
                held, worth = had.get(key, (ZERO, None))
                now, price = has.get(key, (ZERO, None))
                currency = key[1]
                said = [
                    of
                    for of in trades
                    if (of.symbol, of.currency) == key and before < of.day <= after and of.account_id in (None, *own)
                ]
                trades = [of for of in trades if of not in said]  # a trade says the units of one holder
                units = now - held - sum((of.units if of.side == "BUY" else -of.units for of in said), ZERO)
                if units and currency not in moved and (price := price or worth) is not None:
                    account_id = holder.account_ids.get(currency, next(iter(holder.account_ids.values())))
                    yield Found(after, account_id, currency, to_money(units * price), None, months)
