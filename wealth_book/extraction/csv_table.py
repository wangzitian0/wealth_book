"""A CSV export: the model says where things are, and every date and amount is read from the file's own cells."""

import csv
import io
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from pydantic import BaseModel, NonNegativeInt, ValidationError

from wealth_book import llm
from wealth_book.extraction.cells import account_in, amount_in, amount_of, currency_of, date_of
from wealth_book.platform.errors import Invalid

PROMPT_VERSION = "extraction.csv_mapping.v1"
_EMPTY_AMOUNT = frozenset({"", "-", "--", "/"})
_BALANCE_KINDS = ("opening", "closing", "ledger", "available")  # anything else is not a balance

_PROMPT = """The lines below are a CSV export of one account from a bank, a card or a payment app.
Say where things are. Never write an amount or a date: the program reads them from the cells that you point at.

Each line is shown as `L<line>: [<column>] "<cell>" ...`. Lines and columns are counted from 0.

Return ONLY one JSON object with these keys (null where the file has nothing of the kind):
{
  "header_line": line of the column names,
  "date": column of the transaction date,
  "date_format": the strptime format of that column, for example "%d/%m/%Y" or "%Y%m%d",
  "description": [columns that say who or what a row is about],
  "amount": column of a single amount, null when money out and money in have their own columns,
  "debit": column of money out,
  "credit": column of money in,
  "direction": column whose words say whether a row is money in or out,
  "money_in": [the words of that column that mean money in to the account of this file],
  "money_out": [the words of that column that mean money out of it],
  "positive_is": "in" or "out": what a positive number of "amount" means,
  "balance": column of the balance after each row,
  "currency_column": column of the currency of each row,
  "currencies": {each word of that column: its ISO 4217 code},
  "currency": ISO 4217 code of the account, only when the file states it,
  "account_column": column that holds the number of the account of this file, never of the other party,
  "account_cell": [line, column] of the cell above the table that holds the number of the account of this file,
  "balances": [each balance that the file prints outside the table, as
      {"kind": "opening" | "closing" | "ledger" | "available",
       "cell": [line, column] of the number,
       "date_cell": [line, column] of the day that the balance is of,
       "owed": true when the number is an amount that the holder owes}]
}

"opening" is the balance before the first row of the period, "closing" the balance after its last row, "ledger"
and "available" the balances on the day of the export. A credit limit, an available credit, a minimum payment and a
total of the rows are not balances."""

Cell = tuple[NonNegativeInt, NonNegativeInt]
Column = NonNegativeInt | None


class _Balance(BaseModel):
    kind: str
    cell: Cell
    date_cell: Cell | None = None
    owed: bool | None = False


class _Layout(BaseModel):
    header_line: Column = None
    date: Column = None
    date_format: str | None = None
    description: list[NonNegativeInt] | None = None
    amount: Column = None
    debit: Column = None
    credit: Column = None
    direction: Column = None
    money_in: list[str] | None = None
    money_out: list[str] | None = None
    positive_is: str | None = None
    balance: Column = None
    currency_column: Column = None
    currencies: dict[str, str] | None = None
    currency: str | None = None
    account_column: Column = None
    account_cell: Cell | None = None
    balances: list[_Balance] | None = None


@dataclass(frozen=True)
class Row:
    position: int  # the line of the file, from 1
    date: date | None
    direction: str | None  # "in" or "out"
    amount: Decimal | None
    currency: str | None
    text: str
    balance_after: Decimal | None
    cells: list[str]


@dataclass(frozen=True)
class Balance:
    kind: str
    amount: Decimal
    currency: str | None
    on: date | None


@dataclass(frozen=True)
class Table:
    account: str | None
    rows: list[Row]
    balances: list[Balance]


def _text(content: bytes) -> str:
    for encoding in ("utf-8-sig", "gb18030"):
        try:
            text = content.decode(encoding)
        except UnicodeDecodeError:
            continue
        if "\0" not in text:  # a binary file can decode: a text has no zero byte
            return text
    raise Invalid("This file is not a text file in UTF-8 or GB18030.")


def _lines(content: bytes) -> list[list[str]]:
    text = _text(content)
    try:
        lines = list(csv.reader(io.StringIO(text, newline="")))
    except csv.Error as error:
        raise Invalid("This file is not a CSV table.") from error
    if sum(any(cell.strip() for cell in cells) for cells in lines) < 2:
        raise Invalid("This file has no rows.")
    return lines


def _prompt(lines: list[list[str]]) -> str:
    """The first and the last lines of the file, and the words of each column that has only a few."""
    numbered = list(enumerate(lines))
    shown = numbered if len(numbered) <= 45 else [*numbered[:40], *numbered[-5:]]
    listed = [
        f"L{number}: "
        + " ".join(f'[{column}] "{llm.clean_user_text(cell)}"' for column, cell in enumerate(cells) if cell.strip())
        for number, cells in shown
    ]
    words = []
    for column in range(max(len(cells) for cells in lines)):
        found = {cells[column].strip() for cells in lines if column < len(cells) and cells[column].strip()}
        short = sorted(word for word in found if len(word) <= 20 and not any(char.isdigit() for char in word))
        if short and len(short) <= 12:
            words.append(f"column {column}: {' | '.join(map(llm.clean_user_text, short))}")
    return "\n".join([_PROMPT, "", *listed, "", "Short words that repeat in a column, over the whole file:", *words])


async def _layout(lines: list[list[str]]) -> _Layout:
    site = llm.CallSite.CSV_COLUMN_MAPPING
    decoding = llm.DecodingSpec(decoding_version=PROMPT_VERSION, thinking=False, timeout=60.0)
    reply = await llm.complete(site, "small", _prompt(lines), decoding=decoding)
    try:
        return _Layout.model_validate(next(iter(llm.json_objects(reply)), None))
    except ValidationError as error:
        raise llm.bad_reply(site, "the reply is not a layout") from error


def _cell(cells: list[str], column: int | None) -> str:
    return cells[column].strip() if column is not None and column < len(cells) else ""


def _moved(cells: list[str], layout: _Layout) -> tuple[Decimal | None, str | None]:
    """The amount of a line, without a sign, and which way it went. `None` where the line does not say."""
    sides = {"out": _cell(cells, layout.debit), "in": _cell(cells, layout.credit)}
    if filled := {way: text for way, text in sides.items() if text not in _EMPTY_AMOUNT}:
        values = {way: amount_of(text) for way, text in filled.items()}
        if None in values.values():
            return None, None
        moved = [(abs(value), way) for way, value in values.items() if value]
        if len(moved) == 1:
            return moved[0]
        return (None if moved else Decimal(0)), None
    signed = amount_of(_cell(cells, layout.amount))
    if signed is None:
        return None, None
    if layout.direction is None:
        return abs(signed), "out" if (signed < 0) != (layout.positive_is == "out") else "in"
    word = _cell(cells, layout.direction).casefold()
    for way, words in (("in", layout.money_in), ("out", layout.money_out)):
        if word in {said.strip().casefold() for said in words or []}:
            return abs(signed), way
    return abs(signed), None


def _row(number: int, cells: list[str], layout: _Layout) -> Row:
    amount, direction = _moved(cells, layout)
    own = currency_of(_cell(cells, layout.currency_column), layout.currencies)
    return Row(
        position=number + 1,
        date=date_of(_cell(cells, layout.date), layout.date_format),
        direction=direction,
        amount=amount,
        currency=own or currency_of(layout.currency),
        text=" ".join(filter(None, (_cell(cells, column) for column in layout.description or []))),
        balance_after=amount_of(_cell(cells, layout.balance)),
        cells=cells,
    )


def _at(lines: list[list[str]], where: tuple[int, int] | None) -> str:
    return _cell(lines[where[0]], where[1]) if where and where[0] < len(lines) else ""


def _account(lines: list[list[str]], layout: _Layout, table_from: int) -> str | None:
    """The account that the file says it is of: in a cell above the table, else one and the same in a column."""
    # Only above the table: a cell inside it may be the other party's account.
    if layout.account_cell and layout.account_cell[0] < table_from:
        if number := account_in(_at(lines, layout.account_cell)):
            return number
    found = {account_in(_cell(cells, layout.account_column)) for cells in lines[table_from:]} - {None}
    return found.pop() if len(found) == 1 else None


def _balances(lines: list[list[str]], layout: _Layout) -> list[Balance]:
    stated = []
    for said in layout.balances or []:
        if said.kind in _BALANCE_KINDS and (amount := amount_in(_at(lines, said.cell))) is not None:
            on = date_of(_at(lines, said.date_cell))
            stated.append(Balance(said.kind, -amount if said.owed else amount, currency_of(layout.currency), on))
    return stated


async def read_csv(content: bytes) -> Table:
    """One row for each line below the column names. A line keeps what it does not say as `None`."""
    lines = _lines(content)
    layout = await _layout(lines)
    if layout.date is None:
        raise Invalid("No column with the date of a transaction was found in this file.")
    if layout.amount is None and layout.debit is None and layout.credit is None:
        raise Invalid("No column with an amount was found in this file.")
    table_from = 0 if layout.header_line is None else layout.header_line + 1
    rows = [
        _row(number, cells, layout)
        for number, cells in enumerate(lines)
        if number >= table_from and any(cell.strip() for cell in cells)
    ]
    if not any(row.date and row.amount is not None for row in rows):
        raise Invalid("No line of this file has both a date and an amount that can be read.")
    return Table(_account(lines, layout, table_from), rows, _balances(lines, layout))
