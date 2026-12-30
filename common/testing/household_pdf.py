"""The household's statements as PDF files: what each page prints, the file, and its marker.

The product sends a model images of the pages, so a model stub can not read them. Each page
therefore carries a row of black and white squares that names the statement and the page. The
stub reads the squares from the image it was sent and answers with what that page prints.

The layout of an institution is format metadata in
``tests/fixtures/pdf/templates/household_<institution>.yaml``.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from functools import cache
from io import BytesIO
from pathlib import Path
from typing import Any

import yaml
from PIL import Image
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from common.testing.household_ledger import Ledger, Position, Statement

TEMPLATES = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "pdf" / "templates"
NOTICES = (
    "Please check this statement and report any error within 14 days.",
    "Deposits are insured up to the limit set by the deposit insurance scheme.",
    "This is a computer generated statement and needs no signature.",
)

# The marker: squares of CELL points, PITCH points apart, at MARKER_X from the left and MARKER_Y from the top.
CELL, PITCH, MARKER_X, MARKER_Y = 10.0, 13.0, 40.0, 14.0
_SYNC = (1, 0, 1, 0)
_STATEMENT_BITS, _PAGE_BITS, _CHECK_BITS = 8, 6, 6
_PAGE_WIDTH, _PAGE_HEIGHT = 595.2756, 841.8898


@dataclass(frozen=True, slots=True)
class PrintedRow:
    day: date
    text: str
    # Signed, in the currency of the account: positive is money into the account.
    amount: Decimal
    balance_after: Decimal | None


# A month of days takes three pages, as a bank runs such a table over several.
_DAYS_PER_PAGE = 12


@dataclass(frozen=True, slots=True)
class Day:
    day: date
    balance: Decimal  # at the end of the day before
    interest: Decimal


@dataclass(frozen=True, slots=True)
class Page:
    """What one page prints. A balance that the page does not print is None."""

    number: int
    rows: tuple[PrintedRow, ...] = ()
    opening: Decimal | None = None
    closing: Decimal | None = None
    brought_forward: Decimal | None = None
    carried_forward: Decimal | None = None
    # A broker's page lists holdings where a bank's lists rows.
    positions: tuple[Position, ...] = ()
    # How the interest that a row books was worked out. Its lines are no transactions.
    daily: tuple[Day, ...] = ()


@dataclass(frozen=True, slots=True)
class Document:
    """One statement as printed. ``index`` is its position among the ledger's statements."""

    index: int
    statement: Statement
    institution: str
    account_number: str
    currency: str
    # A card prints what is owed, so its balances are the ledger's with the sign turned.
    debt: bool
    pages: tuple[Page, ...]

    @property
    def last4(self) -> str:
        return "".join(c for c in self.account_number if c.isalnum())[-4:]


@cache
def _layout(institution: str) -> dict[str, Any]:
    name = institution.lower().split()[0]
    return yaml.safe_load((TEMPLATES / f"household_{name}.yaml").read_text(encoding="utf-8"))


def _days(ledger: Ledger, statement: Statement) -> list[Day]:
    """Each day of the period, with its share of the interest that the statement books."""
    interest = sum((row.amount for row, _ in ledger.listed(statement) if row.category == "INTEREST"), Decimal("0"))
    days = [statement.start + timedelta(days=n) for n in range((statement.end - statement.start).days + 1)]
    cents, over = divmod(int(interest * 100), len(days))
    return [
        Day(day, ledger.balance(statement.account, day - timedelta(days=1)), Decimal(cents + (n < over)).scaleb(-2))
        for n, day in enumerate(days)
    ]


def document(ledger: Ledger, statement: Statement) -> Document:
    """What the pages of one statement print, from the ledger."""
    account = ledger.accounts[statement.account]
    layout = _layout(account.institution)

    def printed_document(pages: Sequence[Page], debt: bool = False) -> Document:
        return Document(
            index=ledger.statements.index(statement),
            statement=statement,
            institution=account.institution,
            account_number=account.number,
            currency=account.currency,
            debt=debt,
            pages=tuple(pages),
        )

    if account.brokerage:
        total = sum((p.market_value for p in statement.positions), Decimal("0"))
        return printed_document([Page(1, closing=total, positions=statement.positions)])
    debt = bool(layout.get("debt"))
    sign = -1 if debt else 1
    opening = ledger.balance(account.key, statement.start - timedelta(days=1))
    running, printed = opening, []
    for row, text in ledger.listed(statement):
        running += row.amount
        printed.append(PrintedRow(row.day, text, row.amount, None if debt or statement.interest_by_day else running))
    closing = running

    size = int(layout["rows_per_page"])
    chunks = [tuple(printed[start : start + size]) for start in range(0, len(printed), size)] or [()]
    pages: list[Page] = []
    if layout.get("summary_page"):
        pages.append(Page(1, opening=sign * opening, closing=sign * closing))
    before = opening
    for position, chunk in enumerate(chunks):
        after = before + sum((r.amount for r in chunk), Decimal("0"))
        first, last = position == 0, position == len(chunks) - 1
        carried = bool(layout.get("carried_forward")) and not statement.interest_by_day
        pages.append(
            Page(
                len(pages) + 1,
                rows=chunk,
                opening=sign * opening if first else None,
                closing=sign * closing if last else None,
                brought_forward=sign * before if carried else None,
                carried_forward=sign * after if carried else None,
            )
        )
        before = after
    if statement.interest_by_day:
        days = _days(ledger, statement)
        for start in range(0, len(days), _DAYS_PER_PAGE):
            pages.append(Page(len(pages) + 1, daily=tuple(days[start : start + _DAYS_PER_PAGE])))
    if layout.get("notices_page"):
        pages.append(Page(len(pages) + 1))
    return printed_document(pages, debt)


# --- The marker ----------------------------------------------------------------------------------


def _bits(value: int, count: int) -> list[int]:
    if not 0 <= value < 2**count:
        raise ValueError(f"{value} does not fit in {count} bits of the page marker")
    return [(value >> shift) & 1 for shift in range(count - 1, -1, -1)]


def _checksum(index: int, page: int) -> int:
    return (index * 7 + page * 11 + 5) % 2**_CHECK_BITS


def marker_bits(index: int, page: int) -> list[int]:
    return [
        *_SYNC,
        *_bits(index, _STATEMENT_BITS),
        *_bits(page, _PAGE_BITS),
        *_bits(_checksum(index, page), _CHECK_BITS),
    ]


def read_marker(image: bytes) -> tuple[int, int] | None:
    """(position of the statement, page) of one rendered page image, or None."""
    picture = Image.open(BytesIO(image)).convert("L")
    count = len(_SYNC) + _STATEMENT_BITS + _PAGE_BITS + _CHECK_BITS
    y = int((MARKER_Y + CELL / 2) / _PAGE_HEIGHT * picture.height)
    bits = []
    for cell in range(count):
        x = int((MARKER_X + cell * PITCH + CELL / 2) / _PAGE_WIDTH * picture.width)
        bits.append(int(picture.getpixel((x, y)) < 128))
    if tuple(bits[: len(_SYNC)]) != _SYNC:
        return None

    def number(start: int, size: int) -> int:
        return int("".join(map(str, bits[start : start + size])), 2)

    index = number(len(_SYNC), _STATEMENT_BITS)
    page = number(len(_SYNC) + _STATEMENT_BITS, _PAGE_BITS)
    check = number(len(_SYNC) + _STATEMENT_BITS + _PAGE_BITS, _CHECK_BITS)
    return (index, page) if check == _checksum(index, page) else None


# --- The file ------------------------------------------------------------------------------------

# The statements carry real institution names, so every page says that it is not a real one.
SPECIMEN = "SPECIMEN - invented data, not issued by any institution"


def _money(value: Decimal) -> str:
    return f"{value:,.2f}"


def _cell(field: str, row: PrintedRow, layout: dict[str, Any]) -> str:
    if field == "date":
        return row.day.strftime(layout["date_format"])
    if field == "description":
        return row.text
    if field == "balance":
        return _money(row.balance_after) if row.balance_after is not None else ""
    if field == "out":
        return _money(-row.amount) if row.amount < 0 else ""
    if field == "in":
        return _money(row.amount) if row.amount > 0 else ""
    if layout["amounts"] == "credit_suffix":
        return _money(abs(row.amount)) + (" CR" if row.amount > 0 else "")
    return ("-" if row.amount < 0 else "") + _money(abs(row.amount))


def _holding(field: str, position: Position) -> str:
    if field == "symbol":
        return position.symbol
    if field == "quantity":
        return str(position.quantity)
    return _money(getattr(position, field))


class _Printer:
    """One institution's layout."""

    def __init__(self, institution: str) -> None:
        self.layout = _layout(institution)

    def build(self, printed: Document) -> bytes:
        layout = self.layout
        styles = getSampleStyleSheet()
        heading_font, heading_size = self._font("header")
        body_font, body_size = self._font("body")
        heading = ParagraphStyle("Heading", parent=styles["Heading1"], fontName=heading_font, fontSize=heading_size)
        body = ParagraphStyle("Body", parent=styles["Normal"], fontName=body_font, fontSize=body_size)
        statement = printed.statement
        elements: list[Any] = []

        def line(text: str) -> None:
            elements.append(Paragraph(text, body))
            elements.append(Spacer(1, 4))

        for position, page in enumerate(printed.pages):
            if position:
                elements.append(PageBreak())
            if position == 0:
                elements.append(Paragraph(layout["heading"], heading))
                line(f"Account Holder: {statement.holder}")
                line(f"{layout['number_label']}: {printed.account_number}")
                line(f"{layout['currency_label']}: {printed.currency}")
                line(f"Statement Period: {statement.start:%d %b %Y} to {statement.end:%d %b %Y}")
                for note in layout.get("notes", ()):
                    line(note)
            else:
                line(f"{layout['heading']} - {layout['number_label']}: {printed.account_number}")
            if page.opening is not None:
                line(f"{layout['opening_label']}: {printed.currency} {_money(page.opening)}")
            if page.brought_forward is not None:
                line(f"Brought Forward: {printed.currency} {_money(page.brought_forward)}")
            if page.rows:
                cells = [[_cell(c["field"], row, layout) for c in self._columns()] for row in page.rows]
                elements.append(self._table(cells, body_font, body_size))
            if page.positions:
                cells = [[_holding(c["field"], position) for c in self._columns()] for position in page.positions]
                elements.append(self._table(cells, body_font, body_size))
            if page.daily:
                if page.daily[0].day == statement.start:
                    line("Interest Details")
                elements.append(self._daily(page.daily, body_font, body_size))
                if page.daily[-1].day == statement.end:
                    total = sum((of.interest for one in printed.pages for of in one.daily), Decimal("0"))
                    line(f"Total Interest Credited: {printed.currency} {_money(total)}")
            if page.carried_forward is not None:
                line(f"Carried Forward: {printed.currency} {_money(page.carried_forward)}")
            if page.closing is not None:
                line(f"{layout['closing_label']}: {printed.currency} {_money(page.closing)}")
            if not page.rows and not page.positions and not page.daily and page.opening is None:
                for notice in NOTICES:
                    line(notice)

        out = BytesIO()
        margins = {f"{side}Margin": size for side, size in layout["page"]["margins"].items()}
        # invariant: the same ledger gives the same bytes, so a second upload is the same file.
        built = SimpleDocTemplate(out, pagesize=A4, invariant=1, **margins)

        def draw_marker(canvas: Any, _doc: Any) -> None:
            canvas.saveState()
            canvas.setFillColor(colors.black)
            for cell, bit in enumerate(marker_bits(printed.index, canvas.getPageNumber())):
                if bit:
                    canvas.rect(MARKER_X + cell * PITCH, _PAGE_HEIGHT - MARKER_Y - CELL, CELL, CELL, stroke=0, fill=1)
            canvas.setFont("Helvetica-Bold", 8)
            canvas.drawCentredString(_PAGE_WIDTH / 2, 14, SPECIMEN)
            canvas.restoreState()

        built.build(elements, onFirstPage=draw_marker, onLaterPages=draw_marker)
        return out.getvalue()

    def _font(self, role: str) -> tuple[str, int]:
        font = self.layout["fonts"][role]
        return font["family"], font["size"]

    def _columns(self) -> list[dict[str, Any]]:
        return self.layout["tables"]["transaction_details"]["columns"]

    def _daily(self, days: Sequence[Day], font: str, size: int) -> Table:
        style = self.layout["date_format"]
        data = [["Date", "Day-end Balance", "Interest"]]
        data += [[of.day.strftime(style), _money(of.balance), _money(of.interest)] for of in days]
        return Table(data, style=[("FONTNAME", (0, 0), (-1, -1), font), ("FONTSIZE", (0, 0), (-1, -1), size)])

    def _table(self, cells: Sequence[list[str]], font: str, size: int) -> Table:
        config = self.layout["tables"]["transaction_details"]
        head_font, head_size = self._font("table_header")
        data = [[column["name"] for column in self._columns()], *cells]
        table = Table(data, colWidths=[column["width"] for column in self._columns()])
        commands = [
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(config["header_style"]["background"])),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor(config["header_style"]["text_color"])),
            ("FONTNAME", (0, 0), (-1, 0), head_font),
            ("FONTSIZE", (0, 0), (-1, 0), head_size),
            ("BOTTOMPADDING", (0, 0), (-1, 0), 12),
            ("TOPPADDING", (0, 0), (-1, 0), 12),
            ("FONTNAME", (0, 1), (-1, -1), font),
            ("FONTSIZE", (0, 1), (-1, -1), size),
        ]
        if config["row_style"].get("border"):
            commands.append(("GRID", (0, 0), (-1, -1), 1, colors.black))
        for number, column in enumerate(self._columns()):
            commands.append(("ALIGN", (number, 1), (number, -1), column["align"].upper()))
        table.setStyle(TableStyle(commands))
        return table


def render(printed: Document) -> bytes:
    """The PDF file of one statement."""
    printer = _Printer(printed.institution)
    if printed.statement.interest_by_day:  # no running balance: nothing on a row then tells a breakdown from a row
        table = printer.layout["tables"]["transaction_details"]
        columns = [column for column in table["columns"] if column["field"] != "balance"]
        printer.layout = {**printer.layout, "tables": {"transaction_details": {**table, "columns": columns}}}
    return printer.build(printed)
