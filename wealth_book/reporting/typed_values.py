"""The things that are worth what a person typed, in the balance sheet of a day. The books hold nothing of them."""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from wealth_book import pricing
from wealth_book.ledger import AccountType, Nature
from wealth_book.reporting.books import ZERO, Books, closing

_OUT_OF_REACH = (pricing.Liquidity.RESTRICTED, pricing.Liquidity.ILLIQUID)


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


def out_of_reach(assets: Sequence[dict], liabilities: Sequence[dict]) -> tuple[list[dict], list[dict]]:
    """What cannot be had, and what is owed on it: what a figure without the restricted leaves out."""
    typed = [of for of in assets if "typed" in of]
    held = [of for of in typed if of["liquidity"] in _OUT_OF_REACH]
    owed = [debt for debt in liabilities if (of := _financed(debt, typed)) and of["liquidity"] in _OUT_OF_REACH]
    return held, owed


def _words(line: dict) -> set[str]:
    name = line["typed"].name if "typed" in line else line["name"]  # without the kind that the line adds to it
    return set(re.findall(r"[^\W_]+", name.lower()))


def _financed(debt: dict, assets: Sequence[dict]) -> dict | None:
    """The thing that a debt paid for: the typed one whose whole name the debt's name has, the longest such. A word
    that the two share does not say it: a card of a bank is not owed on the pension of the same bank. A card pays for
    no thing at all.

    A typed mortgage that names none goes with the property, when none of the property can be had.
    """
    if debt.get("nature") is Nature.CARD:
        return None
    named = sorted(((len(_words(of)), at) for at, of in enumerate(assets) if _words(of) <= _words(debt)), reverse=True)
    if named and named[0][0] and (len(named) == 1 or named[0][0] > named[1][0]):
        return assets[named[0][1]]
    if "typed" in debt and debt["typed"].kind is pricing.Kind.MORTGAGE_BALANCE:
        property_ = [of for of in assets if pricing.KINDS[of["typed"].kind].asset_class == "real_estate"]
        if property_ and all(of["liquidity"] in _OUT_OF_REACH for of in property_):
            return property_[0]
    return None
