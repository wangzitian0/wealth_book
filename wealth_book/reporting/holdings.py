"""What is held at the end of a day, and what it is worth; and how that stands in the balance sheet.

The books carry what the rows of a broker paid for securities. A list of holdings says what they are worth, so on the
balance sheet the list takes the place of what was paid up to its day, and what was paid since stands beside it, at
cost. A typed sale of listed units after the list takes them out of it, and the cost that the books credit for them
goes with what the list replaces. So everything that is held is there once.
"""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

from wealth_book import ledger, portfolio
from wealth_book.ledger import SECURITIES, AccountType, Nature
from wealth_book.money import Ratio, to_money
from wealth_book.reporting.books import ZERO, Books, Sum, closing, missing_rates, rated

_ONE_DAY = timedelta(days=1)
# The category of a row that bought or sold securities.
_TRADE = "INVESTMENT_TRADE"
# What stands on a broker's account of these, that no file shows money on, is what was paid for what it lists.
_HELD = (*SECURITIES, Nature.RESTRICTED_COMPENSATION)


def _paid(books: Books, lists: Sequence[portfolio.Listed]) -> dict[tuple[UUID, str], Sum]:
    """What the books carry as paid for securities up to the day of their lists, by the account that carries it: what
    the rows of an account bought, and all that stands on a broker's account that no file shows money on."""
    found: defaultdict[tuple[UUID, str], Sum] = defaultdict(Sum)
    for listed in lists:
        own = set(listed.holder.account_ids.values())
        # Also what a sale brought in from the opening balances: it is of the same source as the sale.
        sources = {entry.source_id for entry in books.entries if any(line.account_id in own for line in entry.lines)}
        for entry in books.entries:
            if entry.day > listed.on or entry.source_id not in sources:
                continue
            for line in entry.lines:
                unfiled = line.account_id in own and books.accounts[line.account_id].nature in _HELD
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
    held = portfolio.positions(books.holdings, day)
    of_account: defaultdict[tuple[UUID, str], list[portfolio.Position]] = defaultdict(list)
    for position in held:
        of_account[position.holder.id, position.currency].append(position)
    lines, missing = [], set()
    for (_, currency), of in of_account.items():
        holder = of[0].holder
        native = sum((position.value or ZERO for position in of), ZERO)
        known = rated(books, currency, day)
        if not known:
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
                "amount": closing(books, native, currency, day) if known else ZERO,
                "source_currency": currency,
                "native_amount": native,
                "holdings": True,  # an account can have a line of its money and one of what it holds
                "positions": of,
                "entries": [],  # it is from the lists, not from entries
            }
        )
    # Of every account with a list, also one that holds nothing: what was paid for what it held is gone too.
    replaced = _paid(books, portfolio.latest(books.holdings, day))
    for of in portfolio.bought_since(books.holdings, day):
        into = replaced[of.line.account_id, of.line.currency]
        into.native += of.line.amount  # it puts money into the investments: a debit of an asset
        into.booked += ledger.base_amount(of.line, books.base) or ZERO
        into.entries.append((of.entry, of.line.amount))
    for _, lot, booked in portfolio.kept_alone(books.holdings, day):  # its cost: the holding stands for it
        line, amount = booked.line, to_money(lot.units * lot.unit_cost)
        into = replaced[line.account_id, line.currency]
        into.native += amount
        into.booked += ledger.base_amount(replace(line, amount=amount), books.base) or ZERO
        into.entries.append((booked.entry, amount))
    for of in portfolio.sold_since(books.holdings, day):
        line, entry = of.booked.line, of.booked.entry
        if of.replaced:
            into = replaced[line.account_id, line.currency]
            into.native -= of.replaced
            into.booked -= ledger.base_amount(replace(line, amount=of.replaced), books.base) or ZERO
            into.entries.append((entry, -of.replaced))
    return Valuation(lines, replaced, missing)


def security_lines(books: Books, day: date, account_id: UUID, currency: str, security: str) -> list[dict]:
    """The line of what an account holds in a currency, of one security alone: what is behind a line of the holdings
    report. None where the account holds no such thing on the day.
    """
    found = []
    for line in valuation(books, day).lines:
        if (line["account_id"], line["source_currency"]) != (account_id, currency):
            continue
        of = [held for held in line["positions"] if (held.symbol or held.name).upper() == security.upper()]
        if of:
            value = sum((held.value or ZERO for held in of), ZERO)
            found.append(line | {"positions": of, "native_amount": value})
    return found


def _percent(gain: Decimal, cost: Decimal) -> Decimal | None:
    return Ratio.fraction(gain, cost).to_percent() if cost else None


def _shares(items: Sequence[dict], by: str) -> list[dict]:
    """What the holdings are worth by their sector or by their country or region, the largest first, each with its
    part of the whole. A holding that no list says it of is under no name; one without a value in the base currency is
    in no share."""
    found: dict[str, list[dict]] = defaultdict(list)
    for of in items:
        if of["amount"] is not None:
            found[(of[by] or "").casefold()].append(of)  # one name in capitals and not is one name
    amounts = {key: sum((of["amount"] for of in same), ZERO) for key, same in found.items()}
    total = sum(amounts.values(), ZERO)
    return [
        {
            "name": found[key][0][by],
            "amount": amount,
            "percent": _percent(amount, total),
            "count": len(found[key]),
        }
        for key, amount in sorted(amounts.items(), key=lambda item: (-item[1], item[0]))
    ]


def holdings(books: Books, day: date, include_disposed: bool = False) -> dict:
    """The holdings report of a day.

    The unrealized gain of a holding is its value at the rate of the day less what was paid for it, each part at the
    rate of its day: of the list, or of the purchases whose lots are open. Without a recorded cost there is none, and
    then there is none of the total either.
    """
    held = portfolio.positions(books.holdings, day)
    items, missing, total = [], set(), ZERO
    for of in held:
        amount = cost = gain = percent = None
        if not rated(books, of.currency, day):
            missing.add(of.currency)
        elif of.value is not None:
            amount = closing(books, of.value, of.currency, day)
            total += amount
        if of.paid is not None:
            if not all(rated(books, of.cost_currency, day) for day, _ in of.paid):
                missing.add(of.cost_currency)
            else:
                cost = sum((closing(books, part, of.cost_currency, day) for day, part in of.paid), ZERO)
        if amount is not None and cost is not None:
            gain = amount - cost
            percent = _percent(gain, cost)
        items.append(
            {
                "account_id": of.holder.account_ids.get(of.currency, next(iter(of.holder.account_ids.values()))),
                "account": of.holder.name,
                "symbol": of.symbol,
                "name": of.name,
                "units": of.units,
                "price": of.price,
                "price_date": of.price_day,
                "price_source": portfolio.price_source(books.holdings, of),
                "stale": of.price_day < day - _ONE_DAY,  # older than the close that prices the day
                "currency": of.currency,
                "value": of.value,
                "amount": amount,
                "cost": None if of.paid is None else sum((part for _, part in of.paid), ZERO),
                "cost_amount": cost,
                "gain": gain,
                "gain_percent": percent,
                "statement_date": of.listed_on,
                "file_id": of.file_id,
                "confirmed": of.confirmed,
                "sector": of.sector,
                "geography": of.geography,
            }
        )
    without_cost = sum(1 for of in items if of["gain"] is None)
    paid = gained = percent = None
    if not without_cost:
        paid = sum((of["cost_amount"] for of in items), ZERO)
        gained = sum((of["gain"] for of in items), ZERO)
        percent = _percent(gained, paid)
    return {
        "as_of_date": day,
        "currency": books.base,
        "total_cost": paid,
        "total_gain": gained,
        "total_gain_percent": percent,
        "without_cost": without_cost,
        "holdings": sorted(items, key=lambda of: (of["account"].lower(), (of["symbol"] or of["name"]).upper())),
        "total": total,
        "by_sector": _shares(items, "sector"),
        "by_geography": _shares(items, "geography"),
        "disposed": portfolio.disposed(books.holdings, day) if include_disposed else [],
        "fx_warnings": missing_rates(books, missing),
    }
