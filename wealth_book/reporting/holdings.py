"""What is held at the end of a day, and what it is worth; and how that stands in the balance sheet.

The books carry what the rows of a broker paid for securities. A list of holdings says what they are worth, so on the
balance sheet the list takes the place of what was paid up to its day, and what was paid since stands beside it, at
cost. So everything that is held is there once.
"""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from uuid import UUID

from wealth_book import ledger, portfolio, pricing
from wealth_book.ledger import AccountType, Nature
from wealth_book.reporting.books import ZERO, Books, Sum, closing, missing_rates

# The category of a row that bought or sold securities.
_TRADE = "INVESTMENT_TRADE"


def _rated(books: Books, currency: str, day: date) -> bool:
    return currency == books.base or pricing.rate_of(books.rates.get(currency), day) is not None


def _paid(books: Books, lists: Sequence[portfolio.Listed]) -> dict[tuple[UUID, str], Sum]:
    """What the books carry as paid for securities up to the day of their lists, by the account that carries it: what
    the rows of an account bought, and all that stands on a broker's account that no file shows money on."""
    found: defaultdict[tuple[UUID, str], Sum] = defaultdict(Sum)
    for listed in lists:
        own = set(listed.holder.account_ids.values())
        for entry in books.entries:
            if entry.day > listed.on or not any(line.account_id in own for line in entry.lines):
                continue
            for line in entry.lines:
                unfiled = line.account_id in own and books.accounts[line.account_id].nature is Nature.INVESTMENT
                if line.category == _TRADE or unfiled:
                    of = found[line.account_id, line.currency]
                    side = ledger.sign(line, books.accounts[line.account_id].type)
                    of.native += side * line.amount
                    of.booked += side * (ledger.base_amount(line, books.base) or ZERO)
                    of.entries.append((entry, side * line.amount))
    return found


@dataclass(frozen=True)
class Valuation:
    """What the holdings change in the balance sheet of a day."""

    lines: list[dict]  # one for each account and currency that holds securities
    replaced: dict[tuple[UUID, str], Sum]  # what the books carry that the lists take the place of
    missing: set[str]  # currencies without a rate


def valuation(books: Books, day: date) -> Valuation:
    held = portfolio.positions(books.holdings, day, books.base)
    of_account: defaultdict[tuple[UUID, str], list[portfolio.Position]] = defaultdict(list)
    for position in held:
        of_account[position.holder.id, position.currency].append(position)
    lines, missing = [], set()
    for (_, currency), of in of_account.items():
        holder = of[0].holder
        native = sum((position.value or ZERO for position in of), ZERO)
        rated = _rated(books, currency, day)
        if not rated:
            missing.add(currency)
        account_id = holder.account_ids.get(currency, next(iter(holder.account_ids.values())))
        account = books.accounts.get(account_id)
        lines.append(
            {
                "account_id": account_id,
                "parent_id": None if account is None else account.parent_id,
                "name": f"{holder.name} holdings",
                "type": AccountType.ASSET,
                "nature": Nature.INVESTMENT,
                "confirmed": all(position.confirmed for position in of),
                "amount": closing(books, native, currency, day) if rated else ZERO,
                "source_currency": currency,
                "native_amount": native,
                "holdings": True,  # an account can have a line of its money and one of what it holds
                "positions": of,
                "entries": [],  # it is from the lists, not from entries
            }
        )
    # Of every account with a list, also one that holds nothing: what was paid for what it held is gone too.
    return Valuation(lines, _paid(books, portfolio.latest(books.holdings, day)), missing)


def holdings(books: Books, day: date) -> dict:
    """The holdings report of a day."""
    held = portfolio.positions(books.holdings, day, books.base)
    items, missing, total = [], set(), ZERO
    for of in held:
        amount = None
        if not _rated(books, of.currency, day):
            missing.add(of.currency)
        elif of.value is not None:
            amount = closing(books, of.value, of.currency, day)
            total += amount
        items.append(
            {
                "account_id": of.holder.account_ids.get(of.currency, next(iter(of.holder.account_ids.values()))),
                "account": of.holder.name,
                "symbol": of.symbol,
                "name": of.name,
                "units": of.units,
                "price": of.price,
                "price_date": of.price_day,
                "currency": of.currency,
                "value": of.value,
                "amount": amount,
                "cost": of.cost,
                "statement_date": of.listed_on,
                "file_id": of.file_id,
                "confirmed": of.confirmed,
            }
        )
    return {
        "as_of_date": day,
        "currency": books.base,
        "holdings": sorted(items, key=lambda of: (of["account"].lower(), (of["symbol"] or of["name"]).upper())),
        "total": total,
        "fx_warnings": missing_rates(books, missing),
    }
