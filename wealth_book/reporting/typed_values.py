"""The things that are worth what a person typed, in the balance sheet of a day.

The books hold nothing of them, but for a thing that a person added as an account and then typed a value of, as a home:
from the day of that value on, the value stands in the place of what the books carried of it up to then (`typed_over`),
so the thing is there once. What is added to it later stands on top.

What the books saw repaid of a loan and never saw borrowed is the one thing that both may have: a mortgage balance that
is typed as of that day or later is what is left after it (`repaid`).
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID

from wealth_book import pricing
from wealth_book.ledger import Account, AccountType, Nature
from wealth_book.reporting.books import ZERO, Books, Sum, closing, sums

_OUT_OF_REACH = (pricing.Liquidity.RESTRICTED, pricing.Liquidity.ILLIQUID)
# The accounts of a thing that a person added that a typed value of this kind can be of, by the name of the thing.
_HOMES = (Nature.PROPERTY, Nature.INVESTMENT_PROPERTY)
_ADDED_AS = {
    pricing.Kind.PROPERTY_VALUE: _HOMES,
    pricing.Kind.LET_PROPERTY_VALUE: _HOMES,
    pricing.Kind.OTHER_ASSET: (Nature.OTHER_ASSET,),
}


@dataclass(frozen=True)
class TypedValues:
    lines: list[dict]  # one for each thing, on the side of the balance sheet that it is of
    missing: set[str]  # currencies without a rate
    replaces: dict[UUID, pricing.Valuation]  # by account of an added thing: the value that stands for what it carries


def _account_of(books: Books, of: pricing.Valuation) -> Account | None:
    """The account of the added thing that a typed value is of, if it is of one."""
    natures, name = _ADDED_AS.get(of.kind, ()), of.name.casefold()
    same = (
        account
        for account in books.accounts.values()
        if account.type is AccountType.ASSET and account.nature in natures and account.name.casefold() == name
    )
    return next(same, None)


def typed_values(books: Books, day: date) -> TypedValues:
    lines, missing, replaces = [], set(), {}
    for of in pricing.latest_valuations(books.valuations, day):
        if account := _account_of(books, of):
            replaces[account.id] = of
        if not of.value:  # gone
            continue
        rated = of.currency == books.base or pricing.rate_of(books.rates.get(of.currency), day) is not None
        if not rated:
            missing.add(of.currency)
        kind = pricing.KINDS[of.kind]
        owed = kind.liquidity is pricing.Liquidity.LIABILITY
        lines.append(
            {
                "account_id": account.id if account else of.id,
                "parent_id": None,
                "name": account.name if account else f"{of.name} ({kind.label.lower()})",
                "type": AccountType.LIABILITY if owed else AccountType.ASSET,
                "nature": account.nature if account else None,
                "confirmed": True,  # a person said it
                "amount": closing(books, of.value, of.currency, day) if rated else ZERO,
                "source_currency": of.currency,
                "native_amount": of.value,
                "liquidity": kind.liquidity,
                "kind": of.kind,
                "typed": of,
                "entries": [],  # it is from what was typed, not from entries
            }
        )
    return TypedValues(lines, missing, replaces)


def typed_over(books: Books, replaces: dict[UUID, pricing.Valuation]) -> dict[tuple[UUID, str], Sum]:
    """What the books carry of an added thing up to the day of the value that a person typed of it, by its account and
    currency."""
    found = {}
    for account_id, value in replaces.items():
        entries = [
            entry
            for entry in books.entries
            if entry.day <= value.day and any(line.account_id == account_id for line in entry.lines)
        ]
        found |= {key: of for key, of in sums(books, entries).items() if key[0] == account_id}
    return found


def repaid(books: Books, day: date) -> dict[tuple[UUID, str], Sum]:
    """What the typed mortgage balances of a day have already taken off: by loan account and currency, what was repaid
    beyond what was borrowed, up to the day of the newest balance in that currency. A later repayment lowers the typed
    balance until a newer one is typed."""
    typed_on = {
        of.currency: of.day  # in the order of their days
        for of in books.valuations
        if of.kind is pricing.Kind.MORTGAGE_BALANCE and of.day <= day
    }
    found = {}
    for currency, on in typed_on.items():
        for key, of in sums(books, [entry for entry in books.entries if entry.day <= on]).items():
            loan = books.accounts[key[0]].nature in (Nature.LOAN, Nature.MORTGAGE)
            if loan and key[1] == currency and of.native < 0:
                of.entries = [(entry, amount) for entry, amount in of.entries if entry.day <= on]
                found[key] = of
    return found


def out_of_reach(assets: Sequence[dict], liabilities: Sequence[dict]) -> tuple[list[dict], list[dict]]:
    """What cannot be had, and what is owed on it: what a figure without the restricted leaves out."""
    typed = [of for of in assets if "typed" in of]
    held = [of for of in typed if of["liquidity"] in _OUT_OF_REACH]
    owed = [debt for debt in liabilities if (of := _financed(debt, typed)) and of["liquidity"] in _OUT_OF_REACH]
    return held, owed


def excluded(assets: Sequence[dict], liabilities: Sequence[dict], unrated: set[str]) -> list[dict]:
    """What a figure without the restricted leaves out, by the class of the thing: its value, what is owed on it, and
    what of the two is left. A class with a value in a currency without a rate has no amount, and names the currency.
    """
    typed = [of for of in assets if "typed" in of]
    held, owed = out_of_reach(assets, liabilities)
    found: dict[str, tuple[list[dict], list[dict]]] = {}
    for side, lines in enumerate((held, owed)):
        for of in lines:
            thing = of if side == 0 else _financed(of, typed)  # a debt is of the class of what it paid for
            found.setdefault(pricing.KINDS[thing["typed"].kind].asset_class, ([], []))[side].append(of)
    rows = []
    for asset_class, (things, debts) in sorted(found.items()):
        missing = sorted({of["source_currency"] for of in (*things, *debts)} & unrated)
        worth, owes = (sum((of["amount"] for of in lines), ZERO) for lines in (things, debts))
        amounts: tuple[Decimal | None, ...] = (None, None, None) if missing else (worth, owes, worth - owes)
        row = dict(zip(("total_assets", "total_liabilities", "net_worth"), amounts, strict=True))
        rows.append({"asset_class": asset_class, **row, "without_rate": missing})
    return rows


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
