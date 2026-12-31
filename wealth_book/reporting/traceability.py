"""The appendix of a package: each line of its reports with the entries that make it, and the rows and files that each
one is from. What a person typed is named as that; no file is made up for it."""

from collections.abc import Mapping, Sequence
from datetime import date
from decimal import Decimal
from uuid import UUID

from wealth_book import extraction
from wealth_book.reporting.books import Books
from wealth_book.reporting.trace import behind

# The lists of lines of each report that add up entries of the books, and what a line is called there.
LISTS = {
    "balance_sheet": (("assets", "liabilities", "equity"), "name"),
    "income_statement": (("income", "expenses"), "name"),
    "cash_flow": (("lines",), "description"),
}


def _source(of: extraction.Source) -> dict:
    position, text = (None, None) if of.row is None else (of.row.position, of.row.text)
    return {"file_id": of.file_id, "file_name": of.file_name, "position": position, "text": text}


def _traced(
    where: tuple[str, str, str], currency: str, amount: Decimal | None, items: Sequence[dict], beside: int = 0
) -> dict:
    """One line of the appendix. Its `basis`: from files; typed by a person; `mixed`, from files and, beside them,
    from what a person typed that no file says, as the opening balances can be; or from no entry. The last `beside` of
    the items are shown with the line and are no parts of its amount."""
    entries = [item | {"sources": [_source(of) for of in item["sources"]]} for item in items]
    filed = any(entry["sources"] for entry in entries)
    typed = bool(entries) and all(entry["typed"] for entry in entries)
    by_hand = any(entry["typed"] and not entry["sources"] for entry in entries[: len(entries) - beside])
    statement, section, line = where
    return {
        "statement": statement,
        "section": section,
        "line": line,
        "currency": currency,
        "amount": amount,  # in `currency`, as are the amounts of the entries
        "basis": "mixed" if filed and by_hand else "files" if filed else "typed" if typed else "none",
        "entries": entries,
    }


async def _of_lines(user_id: UUID, statement: str, section: str, lines: Sequence[dict], name: str) -> list[dict]:
    found = []
    for line in lines:
        items = await behind(user_id, line)
        line["files"] = sorted({source.file_name for item in items for source in item["sources"]})
        where = (statement, section, line[name])
        found.append(_traced(where, line["source_currency"], line["native_amount"], items))
    return found


async def name_files(user_id: UUID, statement: str, report: Mapping) -> list[dict]:
    """Give each line of a report the names of the files that it is from, and say each line's part of the appendix."""
    sections, name = LISTS[statement]
    return [of for section in sections for of in await _of_lines(user_id, statement, section, report[section], name)]


def _listed(of: Mapping, files: Mapping[UUID, extraction.Source]) -> dict:
    """A holding of a list, as what a line is made of."""
    units = "" if of["units"] is None else f", {of['units'].normalize():f} units"
    value = ", no value" if of["value"] is None else ""
    return {
        "entry_id": None,
        "typed": of["file_id"] is None,
        "day": of["statement_date"],
        "memo": f"{of['symbol'] or of['name']}{units}{value}",
        "amount": of["value"] or Decimal(0),
        "sources": [files[of["file_id"]]] if of["file_id"] in files else [],
    }


def _of_security(
    books: Books, security: str, held: Sequence[dict], files: Mapping[UUID, extraction.Source], end: date
) -> list[dict]:
    """A security of the investment performance: the lists that hold it at the end and the trades that were typed, in
    one line for each currency. Its amount is what the lists say it is worth; the trades are not parts of it."""
    lists = [of for of in held if (of["symbol"] or of["name"]).upper() == security]
    trades = sorted(
        (of for of in books.holdings.trades if of.symbol == security and of.day <= end), key=lambda of: of.day
    )
    found = []
    for currency in sorted({of["currency"] for of in lists} | {of.currency for of in trades}):
        of_it = [of for of in lists if of["currency"] == currency]
        items = [_listed(of, files) for of in of_it] + [
            {
                "entry_id": None,
                "typed": True,
                "day": of.day,
                "memo": f"{of.side} {of.units.normalize():f} {of.symbol} at {of.price.normalize():f}",
                "amount": of.amount,
                "sources": [],
            }
            for of in trades
            if of.currency == currency
        ]
        values = [of["value"] for of in of_it]
        value = None if None in values else sum(values, Decimal(0))
        where = ("investment_performance", "securities", security)
        found.append(_traced(where, currency, value, items, beside=len(items) - len(of_it)))
    return found


async def appendix(user_id: UUID, books: Books, reports: Mapping) -> dict:
    """Every line of every report of a package with its sources. Each line of a report gets the names of its files."""
    lines = []
    for statement in LISTS:
        lines += await name_files(user_id, statement, reports[statement])

    held = reports["holdings"]["holdings"]
    files = await extraction.sources(user_id, {of["file_id"] for of in held})
    for of in held:
        of["files"] = [files[of["file_id"]].file_name] if of["file_id"] in files else []
        where = ("holdings", of["account"], of["symbol"] or of["name"])
        lines.append(_traced(where, of["currency"], of["value"], [_listed(of, files)]))

    performance = reports["investment_performance"]
    for of in performance["securities"]:
        lines += _of_security(books, of["security"], held, files, performance["end_date"])

    income = reports["annualized_income"]
    lines += await _of_lines(user_id, "annualized_income", "income", income["traced"], "name")
    for of in income["restricted"]:
        items = await behind(user_id, {"typed": of["typed"]})
        lines.append(_traced(("annualized_income", "restricted", of["name"]), of["currency"], of["value"], items))
    return {"currency": books.base, "lines": lines, "fx_warnings": []}
