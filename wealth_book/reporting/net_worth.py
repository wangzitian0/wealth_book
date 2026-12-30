"""What was held and owed over a period: the balance sheet at the end of each of its days, or of each of its months."""

from calendar import monthrange
from datetime import date, timedelta

from wealth_book.reporting.balance_sheet import balance_sheet
from wealth_book.reporting.books import Books
from wealth_book.reporting.overview import first_day

_DAILY = timedelta(days=92)  # a period up to this long has a point for each day, a longer one for each month
_OF_SHEET = ("total_assets", "total_liabilities", "net_assets", "net_assets_without_restricted")


def points_of(start: date, end: date) -> list[date]:
    """The days at whose end a period is looked at. The last one of a month still running is the end of the period."""
    if end - start <= _DAILY:
        return [start + timedelta(days=passed) for passed in range((end - start).days + 1)]
    months = range(start.year * 12 + start.month - 1, end.year * 12 + end.month)
    return [min(date(of // 12, of % 12 + 1, monthrange(of // 12, of % 12 + 1)[1]), end) for of in months]


def net_worth(books: Books, start: date, end: date, include_restricted: bool = True) -> dict:
    """Without the days before the books begin."""
    first = first_day(books, end)
    points, warnings = [], {}
    for day in points_of(start, end):
        if first is None or day < first:
            continue
        sheet = balance_sheet(books, day, include_restricted)
        warnings |= {each["base_currency"]: each for each in sheet["fx_warnings"]}
        points.append({"as_of_date": day, **{name: sheet[name] for name in _OF_SHEET}})
    return {
        "start_date": start,
        "end_date": end,
        "currency": books.base,
        "points": points,
        "fx_warnings": list(warnings.values()),
    }
