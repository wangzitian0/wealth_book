"""What a report reads: the accounts, the entries and the rates. And the sums that all three reports take."""

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date
from decimal import Decimal
from uuid import UUID

from wealth_book import book, ledger, portfolio, pricing
from wealth_book.money import to_money
from wealth_book.platform import users
from wealth_book.platform.database import session

ZERO = Decimal(0)


@dataclass(frozen=True)
class Books:
    base: str
    accounts: Mapping[UUID, ledger.Account]
    entries: Sequence[ledger.Entry]  # in the order of their days
    rates: Mapping[str, Mapping[date, Decimal]]  # of each currency, to the base currency
    labels: book.Tagging  # what files each transaction
    holdings: portfolio.Holdings = portfolio.Holdings()
    valuations: Sequence[pricing.Valuation] = ()  # what a person typed things are worth
    standard: book.Standard = book.Standard.HK  # whose upper levels the statements stand under
    nodes: Sequence[book.Node] = ()  # of the person's own in the category tree
    to_reconcile: Sequence[date] = ()  # the days of the trades that no payment has matched yet
    unreconciled: frozenset[UUID] = frozenset()  # the accounts that are the other side of those that count
    # By account: a balance that a statement leaves out and that nobody has spoken of, from that statement's last day on.
    carried: Mapping[UUID, book.LeftOut] = field(default_factory=dict)
    opened: frozenset[UUID] = frozenset()  # the accounts that a person opened: there also with nothing on them
    # By account of a thing that a person added: what they said it is.
    added: Mapping[UUID, str] = field(default_factory=dict)
    # The accounts that are the other side of what a statement does not add up to: no income and no spending.
    on_statements: frozenset[UUID] = frozenset()
    # By typed entry that bought or sold units of a thing: how many; and of each sale, what it gained.
    units: Mapping[UUID, Decimal] = field(default_factory=dict)
    thing_sales: Mapping[UUID, portfolio.ThingSale] = field(default_factory=dict)
    # By account that nothing stated a balance of: from which days on what it held is not known, or is again.
    unknown: Mapping[UUID, Sequence[tuple[date, bool]]] = field(default_factory=dict)
    # The accounts that are the other side of what such a balance leaves open.
    unstated_equity: frozenset[UUID] = frozenset()


@dataclass
class Sum:
    """What the lines of one account in one currency add up to, above zero on the side by which its type grows."""

    native: Decimal = ZERO
    booked: Decimal = ZERO  # in the base currency, at the rate of the day of each line
    category: str | None = None
    entries: list[tuple[ledger.Entry, Decimal]] = field(default_factory=list)  # each with what it adds to `native`


async def load(user_id: UUID, until: date) -> Books:
    from wealth_book.reporting.unstated import with_unknown_balances  # it reads `Books` of this module

    async with session() as db:
        chosen = await users.settings_of(db, user_id)
        rates = await pricing.stored_rates(db, user_id, chosen.base_currency)
        typed = await pricing.stated_valuations(db, user_id)
    accounts, entries = await ledger.journal(user_id, until=until)
    labels = await book.tagging(user_id)
    held = await portfolio.load(user_id)
    accounts, entries = await portfolio.with_withheld_tax(user_id, accounts, entries)
    base = chosen.base_currency
    found = await portfolio.reconciliation(user_id)
    standing = {of.id for of in found.trades if of.id in found.standing and of.day <= until}
    accounts, entries, trades = portfolio.with_unreconciled(
        user_id, base, rates, accounts, entries, found.trades, standing
    )
    held = replace(held, trades=trades)
    # A trade that no movement of these days is, and that no list covers, is in no figure: it waits, or is paid later.
    held = portfolio.counted(held, portfolio.unfound(held, portfolio.payments_of(accounts, entries, trades)))
    accounts, entries, booked = portfolio.with_realized_gains(user_id, accounts, entries, held.trades)
    held = replace(held, booked=booked)
    units = await portfolio.thing_units(user_id)
    accounts, entries, thing_sales = portfolio.with_thing_gains(user_id, accounts, entries, units)
    standard, nodes = book.Standard(chosen.accounting_standard), await book.own_nodes(user_id)
    carried = {key: of for key, of in (await book.left_out(user_id)).items() if of.state == "ask"}
    days = [of.day for of in found.trades if of.id in found.open]
    others = frozenset(portfolio.unreconciled_account(user_id, of.currency).id for of in trades if of.id in standing)
    # A movement of a thing that names no money that paid it waits to be reconciled, as a trade does.
    for entry in entries:
        for line in entry.lines if entry.typed else ():
            against = portfolio.unreconciled_account(user_id, line.currency).id
            if line.account_id == against and entry.id not in {of.entry_id for of in trades}:
                days.append(entry.day)
                others |= {against}
    added = await book.asset_kinds(user_id)
    opened = frozenset(await book.made_accounts(user_id) - added.keys())
    found = Books(base, accounts, entries, rates, labels, held, typed, standard, nodes, days, others, carried, opened)
    on_statements = {book.on_statement_account(user_id, base, each.currency).id for each in accounts.values()}
    on_statements = frozenset(on_statements & accounts.keys())
    found = replace(found, on_statements=on_statements, units=units, thing_sales=thing_sales, added=added)
    return with_unknown_balances(user_id, found, await book.stated_by_files(user_id))


def period_of(start_date: date | None, end_date: date | None) -> tuple[date, date]:
    """Without a start: from the first of January of the last day's year. Without an end: to today."""
    end = end_date or date.today()
    return start_date or date(end.year, 1, 1), end


def in_words(day: date) -> str:
    """A day, as the pages write it: `Mar 31, 2026`."""
    return f"{day:%b} {day.day}, {day.year}"


def unrated(books: Books, entries: Iterable[ledger.Entry]) -> set[str]:
    """The currencies of which no rate was there to book. Their amounts are in no total."""
    return {line.currency for entry in entries for line in entry.lines if ledger.base_amount(line, books.base) is None}


def sums(books: Books, entries: Iterable[ledger.Entry]) -> dict[tuple[UUID, str], Sum]:
    found: dict[tuple[UUID, str], Sum] = {}
    for entry in entries:
        for line in entry.lines:
            of = found.setdefault((line.account_id, line.currency), Sum(category=line.category))
            side = ledger.sign(line, books.accounts[line.account_id].type)
            of.native += side * line.amount
            of.entries.append((entry, side * line.amount))
            of.booked += side * (ledger.base_amount(line, books.base) or ZERO)
    return found


def rated(books: Books, currency: str, day: date) -> bool:
    """Whether an amount of a currency can be said in the base currency on a day."""
    return currency == books.base or pricing.rate_of(books.rates.get(currency), day) is not None


def in_base(books: Books, amount: Decimal, currency: str, day: date, rate: Decimal | None = None) -> Decimal | None:
    """An amount in the base currency: at the `rate` that it is booked with, else at the rate of its day. `None` without
    either."""
    if currency == books.base:
        return amount
    rate = rate or pricing.rate_of(books.rates.get(currency), day)
    return None if rate is None else to_money(amount * rate)


def closing(books: Books, amount: Decimal, currency: str, day: date) -> Decimal:
    """An amount in the base currency at the rate of one day. Zero for a currency without a rate."""
    if currency == books.base:
        return amount
    rate = pricing.rate_of(books.rates.get(currency), day)
    return ZERO if rate is None else to_money(amount * rate)


def line(account: ledger.Account, currency: str, amount: Decimal, of: Sum) -> dict:
    """One line of a report: in the base currency, with what it is in its own and the entries that make it."""
    return {
        "account_id": account.id,
        "parent_id": account.parent_id,
        "name": account.name,
        "type": account.type,
        "nature": account.nature,
        "confirmed": account.confirmed,  # False: what is on it is to confirm
        "amount": amount,
        "source_currency": currency,
        "native_amount": of.native,
        "entries": of.entries,
    }


def told_apart(lines: list[dict], name: str = "name") -> list[dict]:
    """The lines of one part of a report. Where lines of several currencies bear one name, each says its currency."""
    currencies: defaultdict[str, set[str]] = defaultdict(set)
    for of in lines:
        currencies[of[name]].add(of["source_currency"])
    return [
        {**of, name: f"{of[name]} ({of['source_currency']})"} if len(currencies[of[name]]) > 1 else of for of in lines
    ]


def by_name(lines: list[dict]) -> list[dict]:
    """By their names, told apart."""
    return told_apart(sorted(lines, key=lambda of: (of["name"].lower(), of["source_currency"])))


def missing_rates(books: Books, currencies: Iterable[str]) -> list[dict[str, str]]:
    return [
        {
            "type": "missing_fx_rate",
            "base_currency": currency,
            "quote_currency": books.base,
            "message": f"No exchange rate from {currency} to {books.base}: its amounts are in no total.",
        }
        for currency in sorted(currencies)
    ]
