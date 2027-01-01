"""An own account of which no file and no person ever stated a balance. The books start it at zero, so what came back
from it would make it an asset below zero. What it held is not known, so it counts as nothing there: an entry against
equity takes up the difference, which every report adds up like any other.

A balance that a person types for such an account is what it held at the start of that day, so what moved before the
day no longer adds to it.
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
        if account.type is AccountType.ASSET
        and account.nature is not Nature.IN_TRANSIT
        and account.id not in {*stated, *listed, *books.added}
    }
    openings = {account.id for account in books.accounts.values() if account.nature is Nature.OPENING}
    # What was bought and was there already stands against the opening balances too, and says no balance.
    bought = {of.entry_id for of in books.holdings.trades} | books.units.keys()
    typed: dict[UUID, date] = {}  # the first day that a person said the balance of
    moved: defaultdict[UUID, defaultdict[date, Decimal]] = defaultdict(lambda: defaultdict(lambda: ZERO))
    for entry in books.entries:
        opening = entry.typed and entry.id not in bought and any(line.account_id in openings for line in entry.lines)
        for line in entry.lines:
            if line.account_id not in own:
                continue
            if opening:
                typed[line.account_id] = min(entry.day, typed.get(line.account_id, entry.day))
            else:
                moved[line.account_id][entry.day] += ledger.sign(line, AccountType.ASSET) * line.amount
    accounts, added, unknown = dict(books.accounts), [], {}
    for account_id, of_days in moved.items():
        currency, said = own[account_id].currency, typed.get(account_id)
        balance = taken_up = ZERO
        changes = []
        for day in sorted({*of_days, *([said] if said else [])}):
            if said is None or day < said:
                balance += of_days[day]
                wanted = max(ZERO, -balance)
                changes.append((day, balance < 0))
            else:  # from the typed balance on, only what moved since adds to it
                wanted = -balance
                changes.append((day, False))
            if not (delta := wanted - taken_up):
                continue
            taken_up = wanted
            equity = _equity(user_id, currency)
            accounts[equity.id] = equity
            rate = None if currency == books.base else pricing.rate_of(books.rates.get(currency), day)
            way, back = (Direction.DEBIT, Direction.CREDIT) if delta > 0 else (Direction.CREDIT, Direction.DEBIT)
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
