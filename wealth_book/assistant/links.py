"""The pages that show what an answer was made from: the page of each tool that the model read, over the same days."""

import json
from datetime import date
from typing import Any
from uuid import UUID

from wealth_book import reporting

# The report that a tool reads, and its name on Home. The days stand in what the tool gave back.
_REPORTS = {
    "get_balance_sheet": ("balance-sheet", "Balance sheet"),
    "get_income_statement": ("income-statement", "Income statement"),
    "get_cash_flow": ("cash-flow", "Cash flow"),
    "get_holdings": ("holdings", "Holdings"),
}
_PAGES = {
    "get_statements_overview": ("Files", "/files"),
    "get_accounts": ("Accounts", "/accounts"),
    "search_transactions": ("审计", "/transactions"),
    "get_payer_history": ("Payers", "/payers"),
}
_ORDER = (*_REPORTS, *_PAGES)  # of the links under an answer: tools that run side by side end in any order


def _day(text: str) -> str:
    return reporting.in_words(date.fromisoformat(text))


def _report(tool: str, gave: str) -> tuple[str, str]:
    report, name = _REPORTS[tool]
    found = json.loads(gave)
    if "as_of_date" in found:
        return f"{name}, {_day(found['as_of_date'])}", f"/?report={report}&end={found['as_of_date']}"
    start, end = found["start_date"], found["end_date"]
    page = "/cash-flow?" if report == "cash-flow" else f"/?report={report}&"
    return f"{name}, {_day(start)} to {_day(end)}", f"{page}start={start}&end={end}"


async def behind(user_id: UUID, read: list[tuple[str, Any]]) -> list[dict[str, str]]:
    """The links of one answer: each page once, and, under an answer from the books, how much is open. `read` holds each
    tool that gave something back, with what it gave."""
    of_pages = [call for call in read if call[0] in _ORDER]
    of_pages.sort(key=lambda call: (_ORDER.index(call[0]), str(call[1])))
    pages = [_report(tool, gave) if tool in _REPORTS else _PAGES[tool] for tool, gave in of_pages]
    found = {href: label for label, href in pages}
    books = of_pages or any(tool == "get_open_points" for tool, _ in read)
    if books and (points := await reporting.open_points(user_id)):
        found["/to-confirm"] = f"{len(points)} open"
    return [{"label": label, "href": href} for href, label in found.items()]
