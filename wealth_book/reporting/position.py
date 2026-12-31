"""What is held and owed at the end of a day in the few groups of the home screen. Each group adds up lines of the
balance sheet of that day, so the groups come to its net assets: the debts off, the others on."""

from collections.abc import Sequence
from datetime import date
from decimal import Decimal

from wealth_book import book
from wealth_book.reporting.balance_sheet import balance_sheet
from wealth_book.reporting.books import ZERO, Books
from wealth_book.reporting.overview import first_day
from wealth_book.reporting.tree import HOME_GROUPS, home_group


def _amounts(sheet: dict) -> dict[str, Decimal]:
    found = dict.fromkeys(HOME_GROUPS, ZERO)
    for line in (*sheet["assets"], *sheet["liabilities"]):
        found[home_group(line)] += line["amount"]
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
            carried.setdefault(home_group(line), []).append(since)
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
            for key in HOME_GROUPS
        ],
        "net_assets": sheet["net_assets"],
        "change": None if before is None else sheet["net_assets"] - before["net_assets"],
    }
