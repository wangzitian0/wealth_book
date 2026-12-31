"""The three statements of one period side by side, and what net assets changed by in it."""

from datetime import date, timedelta
from decimal import Decimal

from wealth_book.ledger import AccountType
from wealth_book.money import Ratio
from wealth_book.reporting.balance_sheet import balance_sheet
from wealth_book.reporting.books import ZERO, Books
from wealth_book.reporting.cash_flow import cash_flow
from wealth_book.reporting.holdings import valuation
from wealth_book.reporting.income_statement import income_statement
from wealth_book.reporting.typed_values import out_of_reach, typed_values

ONE_DAY = timedelta(days=1)


def first_day(books: Books, until: date) -> date | None:
    """The day of the first entry, list of holdings or typed value, if there is one on or before `until`."""
    days = [entry.day for entry in books.entries[:1]] + [listed.on for listed in books.holdings.lists]
    days += [typed.day for typed in books.valuations]
    return min((day for day in days if day <= until), default=None)


def _typed_in_sheet(books: Books, day: date, include_restricted: bool) -> list[dict]:
    """The typed lines that the balance sheet of this day has."""
    lines = typed_values(books, day).lines
    if include_restricted:
        return lines
    sides = [[line for line in lines if line["type"] is of] for of in (AccountType.ASSET, AccountType.LIABILITY)]
    left_out = [line for side in out_of_reach(*sides) for line in side]
    return [line for line in lines if line not in left_out]


def _recorded_now(books: Books, after: date, until: date, include_restricted: bool) -> Decimal:
    """What a person owned before and that is recorded after `after`: what the first list of a broker shows over what
    the books had paid for it, and the first value that was typed of a thing. None of it is a gain."""
    total = ZERO
    brokers: dict = {}
    for listed in sorted(books.holdings.lists, key=lambda of: of.on):
        brokers.setdefault(listed.holder.id, (listed.on, listed.holder))
    for day, holder in brokers.values():
        if after < day <= until:
            found, own = valuation(books, day), set(holder.account_ids.values())
            total += sum((line["amount"] for line in found.lines if line["account_id"] in own), ZERO)
            total -= sum((paid.booked for (account_id, _), paid in found.replaced.items() if account_id in own), ZERO)
    things: dict = {}
    for typed in sorted(books.valuations, key=lambda of: of.day):
        things.setdefault((typed.kind, typed.name), typed.day)
    for thing, day in things.items():
        if after < day <= until:
            for line in _typed_in_sheet(books, day, include_restricted):
                if (line["typed"].kind, line["typed"].name) == thing:
                    total += line["amount"] * (1 if line["type"] is AccountType.ASSET else -1)
    return total


def _parts(books: Books, sheet: dict, before: dict, since: date, until: date) -> dict:
    """What net assets changed by after `since`, by what made it: the four add up to the change."""
    income = income_statement(books, since + ONE_DAY, until) if since < until else None
    profit, unexplained = (income["net_income"], income["unexplained"]) if income else (ZERO, ZERO)
    recorded = _recorded_now(books, since, until, sheet["include_restricted"])
    above_paid = ("investment_gain_loss", "valuation_adjustment")
    valued = sum((sheet[name] - before[name] for name in above_paid), ZERO) - recorded
    added = sheet["total_equity"] - before["total_equity"] + recorded
    change = sheet["net_assets"] - before["net_assets"]
    return {
        "profit": profit,
        "unexplained": unexplained,  # of the profit
        "valuation": valued,
        "added": added,  # owned before and recorded now
        "fx": change - profit - valued - added,
    }


def overview(books: Books, start: date, end: date, include_restricted: bool = True) -> dict:
    """The change is from the day before the period. Books that begin later are counted from the end of their first day:
    what they open with is no change."""
    sheet = balance_sheet(books, end, include_restricted)
    income = income_statement(books, start, end)
    since = change = rate = parts = None
    if first := first_day(books, end):
        before = start - ONE_DAY if start > date.min else start
        since = min(max(before, first), end)
        earlier = balance_sheet(books, since, include_restricted)
        change = sheet["net_assets"] - earlier["net_assets"]
        parts = _parts(books, sheet, earlier, since, end)
    if income["total_income"] > 0:
        rate = Ratio.fraction(income["net_income"], income["total_income"]).to_percent()
    return {
        "balance_sheet": sheet,
        "income_statement": income,
        "cash_flow": cash_flow(books, start, end),
        "change_since": since,
        "change_in_net_assets": change,
        "change_parts": parts,
        "savings_rate": rate,
    }
