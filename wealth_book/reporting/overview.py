"""The three statements of one period side by side, and what net assets changed by in it."""

from datetime import date, timedelta

from wealth_book.money import Ratio
from wealth_book.reporting.balance_sheet import balance_sheet
from wealth_book.reporting.books import ZERO, Books
from wealth_book.reporting.cash_flow import cash_flow
from wealth_book.reporting.changes import recorded_now
from wealth_book.reporting.income_statement import earned, income_statement

ONE_DAY = timedelta(days=1)


def first_day(books: Books, until: date) -> date | None:
    """The day of the first entry, list of holdings or typed value, if there is one on or before `until`."""
    days = [entry.day for entry in books.entries[:1]] + [listed.on for listed in books.holdings.lists]
    days += [typed.day for typed in books.valuations]
    return min((day for day in days if day <= until), default=None)


def _parts(books: Books, sheet: dict, before: dict, since: date, until: date) -> dict:
    """What net assets changed by after `since`, by what made it: all but `unexplained` add up to the change."""
    income = earned(books, since + ONE_DAY, until) if since < until else None
    figures = ("net_income", "unexplained", "statement_difference")
    profit, unexplained, stated = (income[name] for name in figures) if income else (ZERO, ZERO, ZERO)
    brokers, things = recorded_now(books, since, until, sheet["include_restricted"])
    recorded = brokers + sum(things.values(), ZERO)
    above_paid = ("investment_gain_loss", "valuation_adjustment")
    valued = sum((sheet[name] - before[name] for name in above_paid), ZERO) - recorded
    added = sheet["total_equity"] - before["total_equity"] + recorded
    # The trades that no payment has matched stand against equity too, and are said apart.
    unmatched = [
        sum((line["amount"] for line in of["equity"] if line["account_id"] in books.unreconciled), ZERO)
        for of in (sheet, before)
    ]
    reconcile = unmatched[0] - unmatched[1]
    added -= reconcile
    # What accounts with no stated balance leave open stands against equity too, and is said apart.
    open_ = [
        sum((line["amount"] for line in of["equity"] if line["account_id"] in books.unstated_equity), ZERO)
        for of in (sheet, before)
    ]
    unstated = open_[0] - open_[1]
    added -= unstated
    change = sheet["net_assets"] - before["net_assets"]
    return {
        "profit": profit,
        "unexplained": unexplained,  # of the profit
        "valuation": valued,
        "added": added,  # owned before and recorded now
        "reconcile": reconcile,  # trades that no payment has matched
        "unstated": unstated,  # came from or went to accounts whose balance is not known
        "statement_difference": stated,  # what statements do not add up to: no profit
        "fx": change - profit - valued - added - reconcile - unstated - stated,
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
