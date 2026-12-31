"""The exchange rates of each currency in use: what prices today, the closes behind it, and what is held or owed in it."""

from collections import defaultdict
from datetime import date
from uuid import UUID

from wealth_book import pricing
from wealth_book.ledger import Nature
from wealth_book.platform.database import session
from wealth_book.reporting.balance_sheet import balance_sheet
from wealth_book.reporting.books import Books

# Money on its way, or at an account that is not in the books, is at no account that a person knows.
_NOWHERE = (Nature.IN_TRANSIT, Nature.OUTSIDE)
_LAST = 5  # the newest closes that are listed, besides the last of each month and those that a person set


def _used(books: Books, today: date) -> dict[str, set[str]]:
    """Of each other currency of the balance sheet: the names of the accounts and things in it."""
    sheet = balance_sheet(books, today)
    found: defaultdict[str, set[str]] = defaultdict(set)
    for each in (*sheet["assets"], *sheet["liabilities"]):
        names = found[each["source_currency"]]
        account = books.accounts.get(each["account_id"])
        if "typed" in each:
            names.add(each["typed"].name)
        elif each["nature"] not in _NOWHERE:
            names.add(account.name if account else each["name"])
    return found


def _listed(closes: dict[date, pricing.Close]) -> list[dict]:
    """The closes that a person reads, the newest first."""
    days = sorted(closes)
    ends = {(day.year, day.month): day for day in days}  # the last one of each month
    shown = {*ends.values(), *days[-_LAST:], *(day for day in days if closes[day].stated)}
    return [{"day": day, "rate": closes[day].rate, "stated": closes[day].stated} for day in sorted(shown, reverse=True)]


async def exchange_rates(user_id: UUID, books: Books, today: date) -> dict:
    """A currency is in use where the balance sheet of today holds it, or where a close of it is stored."""
    async with session() as db:
        stored = await pricing.stored_closes(db, user_id, books.base)
    used = _used(books, today)
    items = []
    for currency in sorted({*used, *stored} - {books.base}):
        closes = stored.get(currency, {})
        priced = max((day for day in closes if day < today), default=None)
        current = (
            None if priced is None else {"day": priced, "rate": closes[priced].rate, "stated": closes[priced].stated}
        )
        item = {"currency": currency, "used_by": sorted(used.get(currency, ())), "current": current}
        items.append(item | {"closes": _listed(closes)})
    return {"currency": books.base, "as_of_date": today, "items": items}
