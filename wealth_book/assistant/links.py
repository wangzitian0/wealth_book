"""The pages that show what an answer was made from: the page of each tool that the model read, over the same days."""

import json
from datetime import date
from typing import Any
from uuid import UUID

from wealth_book import reporting

# The report that a tool reads, and its name. The days stand in what the tool gave back.
REPORTS = {
    "get_balance_sheet": ("balance-sheet", "Balance sheet"),
    "get_income_statement": ("income-statement", "Income statement"),
    "get_cash_flow": ("cash-flow", "Cash flow"),
    "get_holdings": ("holdings", "Holdings"),
}
_PAGES = {
    "get_statements_overview": ("Files", "/files"),
    "get_accounts": ("Accounts", "/accounts"),
    "search_transactions": ("Audit", "/transactions"),
    "get_payer_history": ("To do", "/todo"),
}
_ORDER = (*REPORTS, *_PAGES)  # of the links under an answer: tools that run side by side end in any order


def _day(text: str) -> str:
    return reporting.in_words(date.fromisoformat(text))


def report_href(tool: str, found: dict) -> str:
    """The page of the report that a tool read, over the days that it read."""
    report, _ = REPORTS[tool]
    page = "/reports?report=holdings&" if report == "holdings" else f"/{report}?"
    if "as_of_date" in found:
        day = found["as_of_date"]
        return f"{page}start={day[:7]}-01&end={day}"
    return f"{page}start={found['start_date']}&end={found['end_date']}"


def _report(tool: str, gave: str) -> tuple[str, str]:
    _, name = REPORTS[tool]
    found = json.loads(gave)
    if "as_of_date" in found:
        label = f"{name}, {_day(found['as_of_date'])}"
    else:
        label = f"{name}, {_day(found['start_date'])} to {_day(found['end_date'])}"
    return label, report_href(tool, found)


async def behind(user_id: UUID, read: list[tuple[str, Any]]) -> list[dict[str, str]]:
    """The links of one answer: each page once, and, under an answer from the books, how much is open. `read` holds each
    tool that gave something back, with what it gave."""
    of_pages = [call for call in read if call[0] in _ORDER]
    of_pages.sort(key=lambda call: (_ORDER.index(call[0]), str(call[1])))
    pages = [_report(tool, gave) if tool in REPORTS else _PAGES[tool] for tool, gave in of_pages]
    found = {href: label for label, href in pages}
    books = of_pages or any(tool == "get_open_points" for tool, _ in read)
    if books and (points := await reporting.open_points(user_id)):
        found["/todo"] = f"{len(points)} open"
    return [{"label": label, "href": href} for href, label in found.items()]
