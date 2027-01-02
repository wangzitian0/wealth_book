"""The cards under an answer: its figures as data, made from what the tools gave back and never from the words of the
reply. A card holds no sentence: the page names it in the language of the reader."""

import json
from decimal import Decimal
from typing import Any

from wealth_book.assistant import links

_MOST = 4  # cards under one answer
_BARS = 6  # of the holdings of a chart, the largest
_POINTS = 12  # of a chart over months, the latest


def _metric(figure: str, amount: str, currency: str, href: str, **of: Any) -> dict:
    return {"kind": "metric", "figure": figure, "amount": str(amount), "currency": currency, "href": href, **of}


def _chart(figure: str, currency: str, points: list[tuple[str, list]], href: str, **of: Any) -> dict:
    shown = [{"label": label, "values": [str(value) for value in values]} for label, values in points]
    return {"kind": "chart", "figure": figure, "currency": currency, "points": shown, "href": href, **of}


def _missing(what: str, href: str, count: int = 0, **of: Any) -> dict:
    return {"kind": "missing", "what": what, "count": count, "href": href, **of}


def _balance_sheet(found: dict, href: str) -> dict:
    end = found["as_of_date"]
    if not found["assets"] and not found["liabilities"]:
        return _missing("no_records", "/upload", end=end)
    return _metric("net_worth", found["net_assets"], found["currency"], href, end=end)


# What the model says was asked for: the title of the card, and the total of the statement that it shows.
_ASKED = {
    "spending": ("total_out", "total_expenses"),
    "income": ("total_in", "total_income"),
    "profit": ("net_income", "net_income"),
}


def _income_statement(found: dict, href: str) -> dict:
    days = {"start": found["start_date"], "end": found["end_date"]}
    if "note" in found:
        return _missing("no_records", "/upload", **days)
    if found["asked"] in _ASKED:
        figure, total = _ASKED[found["asked"]]
        return _metric(figure, found[total], found["currency"], href, **days)
    months = found["months"]
    points = [(of["period_start"][:7], [of["total_income"], of["total_expenses"]]) for of in months[-_POINTS:]]
    return _chart("income_spending", found["currency"], points, href, **days)


def _cash_flow(found: dict, href: str) -> dict:
    days = {"start": found["start_date"], "end": found["end_date"]}
    if not found["lines"]:
        return _missing("no_records", "/upload", **days)
    return _metric("net_cash_flow", found["summary"]["net_cash_flow"], found["currency"], href, **days)


def _holdings(found: dict, href: str) -> dict | None:
    priced = [of for of in found["holdings"] if of["amount"] is not None]
    if not priced:
        return None
    end = found["as_of_date"]
    if len(priced) == 1:
        return _metric("holdings", found["total"], found["currency"], href, end=end)
    largest = sorted(priced, key=lambda of: Decimal(of["amount"]), reverse=True)[:_BARS]
    points = [(of["name"], [of["amount"]]) for of in largest]
    return _chart("holdings", found["currency"], points, href, end=end)


def _search(found: dict) -> dict | None:
    """One transaction that the search found whole is shown with its lines; else what one side of it adds up to."""
    rows = found["rows"]
    keys = {of.get("transaction_id") for of in rows}
    if len(keys) == 1 and None not in keys and found["matches"] == len(rows):
        first = rows[0]
        lines = [
            {
                "day": of["date"],
                "text": of["text"],
                "amount": of["amount"],
                "currency": of["currency"],
                "money_in": of["direction"] == "in",
                "file": of.get("file"),
            }
            for of in rows
        ]
        return {
            "kind": "transaction",
            "transaction_id": first["transaction_id"],
            "day": first["date"],
            "memo": first["text"],
            "lines": lines,
        }
    # Two currencies or both ways have no one figure: none is picked for the reader.
    sides = [of for of in found["totals"] if not of["between_own_accounts"]]
    if len(sides) != 1:
        return None
    (side,) = sides
    figure = "total_in" if side["direction"] == "in" else "total_out"
    return _metric(figure, side["total"], side["currency"], "/transactions", count=side["movements"])


def _files(found: dict) -> dict | None:
    if not found["could_not_be_read"]:
        return None
    names = [of["name"] for of in found["items"] if of["stage"] == "failed"]
    return _missing("failed_files", "/files", found["could_not_be_read"], name=next(iter(names), None))


def _open_points(found: dict) -> dict | None:
    if not found["open_points"]:
        return None
    name = next((of["name"] for of in found["items"]), None)
    return _missing("open_points", "/todo", found["open_points"], name=name)


# In the order of the cards under an answer.
_MAKERS = {
    "get_balance_sheet": _balance_sheet,
    "get_income_statement": _income_statement,
    "get_cash_flow": _cash_flow,
    "get_holdings": _holdings,
    "search_transactions": _search,
    "get_statements_overview": _files,
    "get_open_points": _open_points,
}


def of(read: list[tuple[str, Any]]) -> list[dict[str, Any]]:
    """The cards of one answer, each once. `read` holds each tool that gave something back, with what it gave."""
    calls = [call for call in read if call[0] in _MAKERS]
    calls.sort(key=lambda call: (list(_MAKERS).index(call[0]), str(call[1])))
    made = []
    for tool, gave in calls:
        found = json.loads(gave)
        args = (found, links.report_href(tool, found)) if tool in links.REPORTS else (found,)
        card = _MAKERS[tool](*args)
        if card and card not in made:
            made.append(card)
    return made[:_MOST]
