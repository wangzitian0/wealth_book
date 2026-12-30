"""The three statements of one period side by side, and what net assets changed by in it."""

from datetime import date, timedelta

from wealth_book.money import Ratio
from wealth_book.reporting.balance_sheet import balance_sheet
from wealth_book.reporting.books import Books
from wealth_book.reporting.cash_flow import cash_flow
from wealth_book.reporting.income_statement import income_statement


def first_day(books: Books, until: date) -> date | None:
    """The day of the first entry, list of holdings or typed value, if there is one on or before `until`."""
    days = [entry.day for entry in books.entries[:1]] + [listed.on for listed in books.holdings.lists]
    days += [typed.day for typed in books.valuations]
    return min((day for day in days if day <= until), default=None)


def overview(books: Books, start: date, end: date, include_restricted: bool = True) -> dict:
    """The change is from the day before the period. Books that begin later are counted from the end of their first day:
    what they open with is no change."""
    sheet = balance_sheet(books, end, include_restricted)
    income = income_statement(books, start, end)
    since = change = rate = None
    if first := first_day(books, end):
        before = start - timedelta(days=1) if start > date.min else start
        since = min(max(before, first), end)
        change = sheet["net_assets"] - balance_sheet(books, since, include_restricted)["net_assets"]
    if income["total_income"] > 0:
        rate = Ratio.fraction(income["net_income"], income["total_income"]).to_percent()
    return {
        "balance_sheet": sheet,
        "income_statement": income,
        "cash_flow": cash_flow(books, start, end),
        "change_since": since,
        "change_in_net_assets": change,
        "savings_rate": rate,
    }
