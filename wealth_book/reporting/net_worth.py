"""What was held and owed over a period: the balance sheet at the end of each of its days, or of each of its months."""

from calendar import monthrange
from datetime import date, timedelta
from typing import Literal

from wealth_book.reporting.balance_sheet import balance_sheet
from wealth_book.reporting.books import Books
from wealth_book.reporting.overview import first_day

_DAILY = timedelta(days=92)  # a period up to this long has a point for each day, a longer one for each month
_OF_SHEET = ("total_assets", "total_liabilities", "net_assets", "net_assets_without_restricted")


By = Literal["day", "week", "month"]


def buckets(start: date, end: date, by: By) -> list[tuple[date, date]]:
    """The period cut into its days, its weeks from Monday, or its months; the first and the last one are cut to it."""
    found, first = [], start
    while first <= end:
        if by == "day":
            last = first
        elif by == "week":
            last = first + timedelta(days=6 - first.weekday())
        else:
            last = date(first.year, first.month, monthrange(first.year, first.month)[1])
        found.append((first, min(last, end)))
        first = min(last, end) + timedelta(days=1)
    return found


def points_of(start: date, end: date, by: By | None = None) -> list[date]:
    """The days at whose end a period is looked at: the last of each bucket. Without `by`, each day of a short period and
    each month of a longer one."""
    return [last for _, last in buckets(start, end, by or ("day" if end - start <= _DAILY else "month"))]


def net_worth(books: Books, start: date, end: date, include_restricted: bool = True, by: By | None = None) -> dict:
    """Without the days before the books begin."""
    first = first_day(books, end)
    points, warnings = [], {}
    for day in points_of(start, end, by):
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
