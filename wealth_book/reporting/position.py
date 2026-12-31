"""What is held and owed at the end of a day in the few groups of the home screen. Each group adds up lines of the
balance sheet of that day, so the groups come to its net assets: the debts off, the others on."""

from collections.abc import Sequence
from datetime import date
from decimal import Decimal

from wealth_book import book, pricing
from wealth_book.ledger import AccountType, Nature
from wealth_book.reporting.balance_sheet import balance_sheet
from wealth_book.reporting.books import ZERO, Books
from wealth_book.reporting.overview import first_day

GROUPS = ("property", "investments", "cash", "debts", "other", "in_transit")
_BY_NATURE = {
    Nature.BANK: "cash",
    Nature.PROPERTY: "property",
    Nature.INVESTMENT_PROPERTY: "property",
    Nature.INVESTMENT: "investments",
    Nature.FUND: "investments",
    Nature.RESTRICTED_COMPENSATION: "investments",
    Nature.IN_TRANSIT: "in_transit",
}
_BY_CLASS = {"real_estate": "property", "restricted_comp": "investments", "cash": "cash"}


def group_of(line: dict) -> str:
    if line["type"] is AccountType.LIABILITY:
        return "debts"
    if kind := line.get("kind"):  # a thing whose value a person typed
        return _BY_CLASS.get(pricing.KINDS[kind].asset_class, "other")
    if line.get("holdings"):
        return "investments"
    return _BY_NATURE.get(line["nature"], "other")


def _amounts(sheet: dict) -> dict[str, Decimal]:
    found = dict.fromkeys(GROUPS, ZERO)
    for line in (*sheet["assets"], *sheet["liabilities"]):
        found[group_of(line)] += line["amount"]
    return found


def position(books: Books, day: date, compare_to: date, covered: Sequence[book.Coverage]) -> dict:
    """`covered`: of the accounts that files are of. A balance is carried where no file of its account holds a day of
    the month of `day`: the group says the oldest such day."""
    sheet = balance_sheet(books, day)
    before = None if first_day(books, compare_to) is None else balance_sheet(books, compare_to)
    now, was = _amounts(sheet), None if before is None else _amounts(before)
    month = day.replace(day=1)
    held_until: dict[object, date] = {}
    for of in covered:
        latest = min(of.latest, day)
        if latest < month:
            held_until[of.account_id] = latest
    carried: dict[str, list[date]] = {}
    for line in (*sheet["assets"], *sheet["liabilities"]):
        since = line.get("carried_from") or held_until.get(line["account_id"])
        if since and line["amount"] and not line.get("holdings"):
            carried.setdefault(group_of(line), []).append(since)
    return {
        "as_of_date": day,
        "compare_to": compare_to,
        "currency": books.base,
        "groups": [
            {
                "key": key,
                "amount": now[key],
                "change": None if was is None else now[key] - was[key],
                "carried_from": min(carried[key], default=None) if key in carried else None,
            }
            for key in GROUPS
        ],
        "net_assets": sheet["net_assets"],
        "change": None if before is None else sheet["net_assets"] - before["net_assets"],
    }
