"""Report packages: the reports of one period, frozen. What a package holds is kept as it was made and never worked
out again, so it stays the same while the books change. Each of its lines names the files that it is from, and the
appendix names the entries and rows of each.
"""

import csv
import hashlib
import json
import zipfile
from collections.abc import Callable, Iterator, Mapping, Sequence
from datetime import date, datetime
from decimal import Decimal
from io import BytesIO, StringIO
from uuid import UUID

from sqlalchemy import DateTime, String, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from wealth_book.platform.database import Base, IdMixin, OwnedMixin, now, owned, session
from wealth_book.reporting.annualized_income import annualized_income
from wealth_book.reporting.balance_sheet import balance_sheet
from wealth_book.reporting.books import Books
from wealth_book.reporting.cash_flow import cash_flow
from wealth_book.reporting.disclosures import disclosures, status
from wealth_book.reporting.holdings import holdings
from wealth_book.reporting.income_statement import income_statement
from wealth_book.reporting.performance import performance_section
from wealth_book.reporting.quality import quality
from wealth_book.reporting.traceability import appendix, name_files

# The reports of a package that are tables, by the name that its document gives them.
STATEMENTS = (
    "balance_sheet",
    "income_statement",
    "cash_flow",
    "holdings",
    "investment_performance",
    "annualized_income",
    "traceability",
)
_COLUMNS = (
    "statement",
    "section",
    "line",
    "amount",
    "currency",
    "native_amount",
    "native_currency",
    "units",
    "price",
    "to_confirm",
    "files",
    "day",  # of an entry of the appendix, and the rows that it is from
    "source_row",
)
# The classes of the things that can be left out as restricted or illiquid.
_CLASSES = {
    "real_estate": "Real estate",
    "restricted_comp": "Restricted compensation",
    "retirement_and_benefit_assets": "Retirement and benefit assets",
    "other": "Other things",
}


class ReportPackage(IdMixin, OwnedMixin, Base):
    __tablename__ = "report_packages"

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    start_date: Mapped[date]
    end_date: Mapped[date]
    currency: Mapped[str] = mapped_column(String(3))
    document: Mapped[dict] = mapped_column(JSONB)  # written once


def _statements(books: Books, start: date, end: date, include_restricted: bool) -> dict:
    """The four statements of a period: what readiness is judged by."""
    return {
        "balance_sheet": balance_sheet(books, end, include_restricted),
        "income_statement": income_statement(books, start, end),
        "cash_flow": cash_flow(books, start, end),
        "holdings": holdings(books, end),
    }


async def current_status(user_id: UUID, books: Books, start: date, end: date, include_restricted: bool = False) -> dict:
    """Whether a package made now would be ready, and what is open: none of what only the package itself holds."""
    return await status(user_id, _statements(books, start, end, include_restricted), end)


async def current_reports(
    user_id: UUID, books: Books, start: date, end: date, include_restricted: bool = False
) -> dict:
    """What a package of a period holds if it is made now."""
    statements = _statements(books, start, end, include_restricted)
    reports = statements | {
        "investment_performance": await performance_section(user_id, books, statements["holdings"], start, end),
        "annualized_income": annualized_income(books, end, include_restricted),
        "quality": await quality(user_id, books, end),
    }
    reports["traceability"] = await appendix(user_id, books, reports)
    return reports | await disclosures(user_id, books, reports, start, end)


async def keep(user_id: UUID, start: date, end: date, currency: str, document: Mapping) -> ReportPackage:
    package = ReportPackage(user_id=user_id, start_date=start, end_date=end, currency=currency, document=dict(document))
    async with session() as db:
        db.add(package)
    return package


async def forget(user_id: UUID, mentions: Callable[[str], bool]) -> None:
    """Remove each package that names what a purge takes away: a package is never rewritten."""
    async with session() as db:
        found = await db.scalars(select(ReportPackage).where(ReportPackage.user_id == user_id))
        for of in found:
            if mentions(json.dumps(of.document, ensure_ascii=False, default=str)):
                await db.delete(of)


async def packages(user_id: UUID, *, limit: int, offset: int) -> list[ReportPackage]:
    """The packages of a user, the newest first."""
    query = select(ReportPackage).where(ReportPackage.user_id == user_id)
    query = query.order_by(ReportPackage.created_at.desc(), ReportPackage.id).limit(limit).offset(offset)
    async with session() as db:
        return list(await db.scalars(query))


async def package(user_id: UUID, package_id: UUID) -> ReportPackage:
    async with session() as db:
        return await owned(db, ReportPackage, package_id, user_id)


def _line(section: str, of: Mapping, name: str = "name") -> dict:
    return {
        "section": section,
        "line": of[name],
        "amount": of["amount"],
        "native_amount": of["native_amount"],
        "native_currency": of["source_currency"],
        "to_confirm": "" if of["confirmed"] else "yes",
        "files": "; ".join(of["files"]),
    }


def _totals(section: str, of: Mapping, *fields: tuple[str, str]) -> Iterator[dict]:
    for label, field in fields:
        yield {"section": section, "line": label, "amount": of[field]}


def _balance_sheet(of: Mapping) -> Iterator[dict]:
    for side in ("assets", "liabilities", "equity"):
        yield from (_line(side.capitalize(), line) for line in of[side])
    kept = of.get("include_restricted", True)
    typed = (
        "Typed values, less what is typed as owed" if kept else "Typed values and what is left out",
        "valuation_adjustment",
    )
    yield from _totals(
        "Totals",
        of,
        ("Total assets", "total_assets"),
        ("Total liabilities", "total_liabilities"),
        ("Total equity", "total_equity"),
        ("Net assets", "net_assets"),
        ("Net income", "net_income"),
        *(
            (("Unexplained on statements", "statement_difference"),)
            if Decimal(of.get("statement_difference", 0))
            else ()
        ),
        ("Holdings above what was paid for them", "investment_gain_loss"),
        *((typed,) if Decimal(of.get(typed[1], 0)) else ()),  # only where something is typed
        ("Unrealized exchange gain or loss", "unrealized_fx_gain_loss"),
        ("Translation adjustment", "cta_adjustment"),
        ("Difference", "equation_delta"),
    )
    yield from _left_out(of)


def _left_out(of: Mapping) -> Iterator[dict]:
    """What the sheet leaves out as restricted or illiquid: each class with what it is worth net of what is owed on it,
    and, where something is owed, how much."""
    for each in of.get("excluded_holdings", ()):
        row = {"section": "Left out as restricted or illiquid", "line": _CLASSES[each["asset_class"]]}
        if each["net_worth"] is None:
            said = f"{row['line']}: no exchange rate for {', '.join(each['without_rate'])}"
            yield row | {"line": said}
            continue
        yield row | {"amount": each["net_worth"]}
        if Decimal(each["total_liabilities"]):
            yield row | {"line": f"{row['line']}: owed on it", "amount": each["total_liabilities"]}


def _income_statement(of: Mapping) -> Iterator[dict]:
    for side in ("income", "expenses"):
        yield from (_line(side.capitalize(), line) for line in of[side])

    def where_some(*fields: tuple[str, str]) -> list[tuple[str, str]]:
        return [each for each in fields if Decimal(of.get(each[1], 0))]

    yield from _totals(
        "Totals",
        of,
        ("Total income", "total_income"),
        ("Total expenses", "total_expenses"),
        *where_some(("Unexplained", "unexplained")),
        ("Operating profit", "net_income"),
        *where_some(("Fair value change", "fair_value_change"), ("Exchange gain", "exchange_gain")),
        # A package from before the statement went further has its operating profit only.
        *((("Net profit", "net_profit"),) if "net_profit" in of else ()),
        *where_some(("Other comprehensive income", "other_comprehensive_income")),
        *where_some(("Unexplained on statements, in no profit", "statement_difference")),
    )


def _cash_flow(of: Mapping) -> Iterator[dict]:
    yield from (_line("Cash flow", line, "description") for line in of["lines"])
    yield from _totals(
        "Cash", of["summary"], ("Cash at the start", "beginning_cash"), ("Net cash flow", "net_cash_flow")
    )
    apart = (("Unexplained", "unexplained"), ("Unexplained on statements", "statement_difference"))
    yield from _totals(
        "Cash",
        of["cash_bridge"],
        ("Of which from exchange rates", "fx_effect"),
        *(each for each in apart if Decimal(of["cash_bridge"].get(each[1], 0))),
        ("Balances of accounts that start inside the period", "opening_stock_adjustment"),
    )
    yield from _totals("Cash", of["summary"], ("Cash at the end", "ending_cash"))
    for each in of["unconverted_cash"]:  # in no total, so in its own currency only
        for label, field in (("Cash at the start", "beginning_cash"), ("Cash at the end", "ending_cash")):
            row = {"section": "Cash without a rate", "line": label, "native_amount": each[field]}
            yield row | {"native_currency": each["currency"]}


def _holdings(of: Mapping) -> Iterator[dict]:
    for each in of["holdings"]:
        yield {
            "section": each["account"],
            "line": each["symbol"] or each["name"],
            "amount": each["amount"],
            "native_amount": each["value"],
            "native_currency": each["currency"],
            "units": each["units"],
            "price": each["price"],
            "to_confirm": "" if each["confirmed"] else "yes",
            "files": "; ".join(each["files"]),
        }
    yield from _totals("Totals", of, ("Total value", "total"))


def _investment_performance(of: Mapping) -> Iterator[dict]:
    yield from _totals(
        "Returns",
        of,
        ("Money-weighted return a year (XIRR), %", "xirr"),
        ("Time-weighted return of the period, %", "time_weighted_return"),
        ("Dividend yield of 12 months, %", "dividend_yield"),
    )
    yield from _totals(
        "Gains and income",
        of,
        ("Market value", "value"),
        ("Realized gain", "realized_gain"),
        ("Unrealized gain", "unrealized_gain"),
        ("Dividends", "dividends"),
    )
    for each in of["securities"]:
        fields = (("Market value", "value"), ("Cost", "cost"), ("Unrealized gain", "unrealized_gain"))
        fields += (("Realized gain", "realized_gain"), ("Dividends", "dividends"))
        for label, field in fields:
            row = {"section": each["security"], "line": label, "amount": each[field]}
            yield row | ({"units": each["units"]} if field == "value" else {})
    for section, shares in (("By sector", of["by_sector"]), ("By country or region", of["by_geography"])):
        yield from (
            {"section": section, "line": each["name"] or "Not said", "amount": each["amount"]} for each in shares
        )
    yield from ({"section": "Note", "line": note} for note in of["notes"])


def _annualized_income(of: Mapping) -> Iterator[dict]:
    yield from _totals(
        "Income of 365 days",
        of,
        ("Salary", "salary"),
        ("Bonus", "bonus"),
        ("Dividends and coupons", "dividend"),
        ("All income", "total"),
    )
    for each in of["restricted"]:
        yield {
            "section": "Restricted holdings",
            "line": each["name"],
            "amount": each["amount"],
            "native_amount": each["value"],
            "native_currency": each["currency"],
        }
    yield from _totals("Restricted holdings", of, ("Total restricted", "restricted_total"))
    yield from ({"section": "Note", "line": note} for note in of["notes"])


def _traceability(of: Mapping) -> Iterator[dict]:
    """One row for each entry of each line, so that the amounts of a line's rows add up to it."""
    for line in of["lines"]:
        where = f"{line['statement']} / {line['section']} / {line['line']}"
        head = {"section": where, "native_currency": line["currency"]}
        if not line["entries"]:
            yield head | {"line": "No entry", "native_amount": line["amount"]}
        for entry in line["entries"]:
            sources = entry["sources"]
            rows = [f"{each['position']}: {each['text']}" for each in sources if each["position"] is not None]
            yield head | {
                "line": entry["memo"],
                "day": entry["day"],
                "native_amount": entry["amount"],
                "files": "; ".join(dict.fromkeys(each["file_name"] for each in sources)),
                "source_row": "; ".join(rows) or ("typed by hand" if entry["typed"] and not sources else ""),
            }


_ROWS = dict(
    zip(
        STATEMENTS,
        (
            _balance_sheet,
            _income_statement,
            _cash_flow,
            _holdings,
            _investment_performance,
            _annualized_income,
            _traceability,
        ),
        strict=True,
    )
)


def _of_the_document(document: Mapping, statements: Sequence[str] = STATEMENTS) -> list[str]:
    """Those of the reports that a document holds: a package of an earlier version has not all of them."""
    return [name for name in statements if document.get(name) is not None]


def as_csv(document: Mapping, statements: Sequence[str] = STATEMENTS) -> str:
    """These reports of a document as one table, with what a report warns of under it."""
    out = StringIO()
    writer = csv.DictWriter(out, _COLUMNS)
    writer.writeheader()
    for statement in _of_the_document(document, statements):
        of = document[statement]
        warnings = [{"section": "Warning", "line": each["message"]} for each in of["fx_warnings"]]
        for row in (*_ROWS[statement](of), *warnings):
            writer.writerow({"statement": statement, "currency": of["currency"], **row})
    return out.getvalue()


async def report_csv(user_id: UUID, statement: str, report: dict) -> str:
    """One report as it is now, as the table of a package: each line with the files that it is from."""
    await name_files(user_id, statement, report)
    return as_csv({statement: report}, [statement])


def as_zip(kept: ReportPackage) -> bytes:
    """A package as an archive: one CSV for each report, and a manifest with the SHA-256 and size of each of them.

    Its files are dated when the package was made, so the archive of a package is the same bytes each time.
    """
    contents = {f"{name}.csv": as_csv(kept.document, [name]).encode() for name in _of_the_document(kept.document)}
    quality_then = kept.document["quality"]
    manifest = {
        "package_id": str(kept.id),
        "created_at": kept.created_at.isoformat(),
        "start_date": kept.start_date.isoformat(),
        "end_date": kept.end_date.isoformat(),
        "as_of_date": kept.end_date.isoformat(),
        "tax_year": kept.end_date.year,
        "reporting_currency": kept.currency,
        "data_quality": {"score": quality_then["score"], "grade": quality_then["grade"]},
        "readiness": readiness["state"] if (readiness := kept.document.get("readiness")) else None,
        "blockers": readiness["blockers"] if readiness else [],
        "files": [
            {"filename": name, "sha256": hashlib.sha256(data).hexdigest(), "size_bytes": len(data)}
            for name, data in contents.items()
        ],
    }
    contents["manifest.json"] = json.dumps(manifest, indent=2, sort_keys=True).encode()
    out = BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        for name, data in contents.items():
            archive.writestr(zipfile.ZipInfo(name, date_time=kept.created_at.timetuple()[:6]), data)
    return out.getvalue()
