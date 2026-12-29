"""The things that are worth what a person typed, in the balance sheet of a day. The books hold nothing of them."""

from dataclasses import dataclass
from datetime import date

from wealth_book import pricing
from wealth_book.ledger import AccountType
from wealth_book.reporting.books import ZERO, Books, closing


@dataclass(frozen=True)
class TypedValues:
    lines: list[dict]  # one for each thing, on the side of the balance sheet that it is of
    missing: set[str]  # currencies without a rate


def typed_values(books: Books, day: date) -> TypedValues:
    lines, missing = [], set()
    for of in pricing.latest_valuations(books.valuations, day):
        if not of.value:  # gone
            continue
        rated = of.currency == books.base or pricing.rate_of(books.rates.get(of.currency), day) is not None
        if not rated:
            missing.add(of.currency)
        kind = pricing.KINDS[of.kind]
        owed = kind.liquidity is pricing.Liquidity.LIABILITY
        lines.append(
            {
                "account_id": of.id,
                "parent_id": None,
                "name": f"{of.name} ({kind.label.lower()})",
                "type": AccountType.LIABILITY if owed else AccountType.ASSET,
                "nature": None,
                "confirmed": True,  # a person said it
                "amount": closing(books, of.value, of.currency, day) if rated else ZERO,
                "source_currency": of.currency,
                "native_amount": of.value,
                "liquidity": kind.liquidity,
                "typed": of,
                "entries": [],  # it is from what was typed, not from entries
            }
        )
    return TypedValues(lines, missing)
