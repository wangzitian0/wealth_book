"""An own account or debt of which no file ever stated a balance. The books start it at zero, so more that leaves it
than they saw come in would make it an asset below zero, and more that is repaid than they saw borrowed a debt below
zero, which adds to net worth. What was there is not known, so it counts as nothing: an entry against equity takes up
the difference, which every report adds up like any other.

A balance that a person types for such an account is what it held, or what was owed on it, at the start of that day, so
what moved before the day no longer adds to it. More that leaves it afterwards than was typed and came in is not known
either.
"""

from collections import defaultdict
from collections.abc import Collection
from dataclasses import replace
from datetime import date
from decimal import Decimal
from uuid import UUID, uuid5

from wealth_book import ledger, pricing
from wealth_book.ledger import AccountType, Direction, Nature
from wealth_book.reporting.books import ZERO, Books
from wealth_book.reporting.holdings import valuation

# The source of the entries made here: they are no transaction of the person's, and of no file.
UNSTATED = uuid5(UUID(int=0), "balance not stated")


def _equity(user_id: UUID, currency: str) -> ledger.Account:
    key = uuid5(UNSTATED, f"{user_id} {currency}")
    return ledger.Account(key, AccountType.EQUITY, Nature.OPENING, "Balances not stated", currency, True)


def is_unknown(books: Books, account_id: UUID, day: date) -> bool:
    """Whether what the account held at the end of a day is not known."""
    return next((unknown for on, unknown in reversed(books.unknown.get(account_id, ())) if on <= day), False)


def with_unknown_balances(user_id: UUID, books: Books, stated: Collection[UUID]) -> Books:
    """`stated`: the accounts that a file prints a balance of."""
    # A list of holdings says what the account holds, and takes the place of what the books carry as paid for it.
    listed = {key for of in books.holdings.lists for key in of.holder.account_ids.values()}
    listed |= {key for key, _ in valuation(books, date.max).replaced}
    own = {
        account.id: account
        for account in books.accounts.values()
        if account.type in (AccountType.ASSET, AccountType.LIABILITY)
        and account.nature is not Nature.IN_TRANSIT
        and account.id not in {*stated, *listed, *books.added}
    }
    openings = {account.id for account in books.accounts.values() if account.nature is Nature.OPENING}
    # What was bought and was there already stands against the opening balances too, and says no balance.
    bought = {of.entry_id for of in books.holdings.trades} | books.units.keys()
    # By account and day, above zero where it holds or owes more: what moved, and the balances that a person typed.
    moved: defaultdict[UUID, defaultdict[date, Decimal]] = defaultdict(lambda: defaultdict(lambda: ZERO))
    typed: defaultdict[UUID, defaultdict[date, Decimal]] = defaultdict(lambda: defaultdict(lambda: ZERO))
    for entry in books.entries:
        opening = entry.typed and entry.id not in bought and any(line.account_id in openings for line in entry.lines)
        for line in entry.lines:
            if (account := own.get(line.account_id)) is not None:
                of = typed if opening else moved
                of[account.id][entry.day] += ledger.sign(line, account.type) * line.amount
    # A typed mortgage balance is less what was repaid beyond what was borrowed (`typed_values.repaid`): from the first
    # one of a currency on, a loan of that currency below zero is counted there.
    mortgages: dict[str, date] = {}
    for value in books.valuations:
        if value.kind is pricing.Kind.MORTGAGE_BALANCE:
            mortgages[value.currency] = min(value.day, mortgages.get(value.currency, value.day))
    accounts, added, unknown = dict(books.accounts), [], {}
    for account_id, of_days in moved.items():
        account = own[account_id]
        currency, said = account.currency, typed.get(account_id, {})
        first_said = min(said, default=date.max)
        netted = mortgages.get(currency, date.max) if account.nature in (Nature.LOAN, Nature.MORTGAGE) else date.max
        before = balance = taken_up = ZERO  # before: what moved before the first typed balance
        changes = []
        for day in sorted({*of_days, *said, *([netted] if netted < date.max else [])}):
            if day < first_said:
                before += of_days.get(day, ZERO)
                balance = before
                in_books = ZERO
            else:  # from the typed balance on, only what moved since adds to it
                balance = (ZERO if day == first_said else balance) + of_days.get(day, ZERO) + said.get(day, ZERO)
                in_books = before
            short = max(ZERO, -balance) if day < netted else ZERO
            changes.append((day, short > 0))
            if not (delta := short - in_books - taken_up):
                continue
            taken_up += delta
            equity = _equity(user_id, currency)
            accounts[equity.id] = equity
            rate = None if currency == books.base else pricing.rate_of(books.rates.get(currency), day)
            way, back = Direction.DEBIT, Direction.CREDIT
            if (delta > 0) != (account.type is AccountType.ASSET):
                way, back = back, way
            lines = (
                ledger.Line(account_id, way, abs(delta), currency, rate),
                ledger.Line(equity.id, back, abs(delta), currency, rate),
            )
            entry_id = uuid5(account_id, f"unstated {day}")
            added.append(ledger.Entry(entry_id, day, "Balance not stated", UNSTATED, books.base, lines))
        unknown[account_id] = changes
    if not added:
        return books
    entries = sorted([*books.entries, *added], key=lambda entry: entry.day)
    equity = frozenset(accounts.keys() - books.accounts.keys())
    return replace(books, accounts=accounts, entries=entries, unknown=unknown, unstated_equity=equity)
