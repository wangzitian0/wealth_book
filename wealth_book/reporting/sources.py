"""Where each figure of the performance report is from: the lists and prices behind a value, the typed trades behind
money paid and gained, and the payments behind dividend income."""

from collections.abc import Sequence
from datetime import date
from uuid import UUID

from wealth_book import extraction, portfolio
from wealth_book.reporting.books import Books


def _counted(number: int, one: str) -> str:
    return f"{number} {one}{'' if number == 1 else 's'} that you typed"


def _of_value(books: Books, day: date, figure: str) -> list[tuple[str, str, UUID | None]]:
    found = []
    for of in portfolio.positions(books.holdings, day):
        listed = f"holdings listed on {of.listed_on}" if of.file_id else f"{of.symbol} as you typed its trades"
        found.append((figure, f"{of.holder.name}: {listed}", of.file_id))
        said = portfolio.price_source(books.holdings, of)
        if said != "list":
            how = "typed by you" if said == "typed" else "fetched close"
            found.append((figure, f"Price of {(of.symbol or of.name).upper()} on {of.price_day}, {how}", None))
    return found


def _of_dividends(paid: Sequence[portfolio.Dividend], figure: str) -> list[tuple[str, str, UUID | None]]:
    found = []
    for of in paid:
        how = ", recorded by you" if of.recorded else ", typed by you" if of.entry.typed else ""
        found.append((figure, f"{of.entry.memo} of {of.day}{how}", None if how else of.entry.source_id))
    return found


async def of_performance(
    user_id: UUID,
    books: Books,
    period: tuple[date, date],
    received: Sequence[portfolio.Dividend],  # in the period
    of_year: Sequence[portfolio.Dividend],
    sales: Sequence[portfolio.Sale],  # of the year
) -> list[dict]:
    """One line for each thing that a figure is from, with the file where one says it."""
    start, end = period
    found = _of_value(books, start, "value_at_start") + _of_value(books, end, "value")
    traded = sum(1 for of in books.holdings.trades if of.day <= end)
    if traded:
        found.append(("bought_and_sold", _counted(traded, "trade"), None))
    found += _of_dividends(received, "dividends") + _of_dividends(of_year, "dividend_income")
    for sale in sales:
        of = sale.trade
        units = f"{of.units.normalize():f}"
        found.append(("realized_gain", f"Sale of {units} {of.symbol} on {of.day}, typed by you", None))
    files = await extraction.sources(user_id, {one for _, _, one in found if one})
    return [
        {
            "figure": figure,
            "label": label,
            "file_id": files[one].file_id if one in files else None,
            "file_name": files[one].file_name if one in files else None,
        }
        for figure, label, one in dict.fromkeys(found)
    ]
