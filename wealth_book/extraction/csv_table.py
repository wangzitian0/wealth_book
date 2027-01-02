"""A CSV export: the model says where things are, and every date and amount is read from the file's own cells."""

import csv
import io
from dataclasses import replace
from datetime import date
from decimal import Decimal
from itertools import islice

from pydantic import BaseModel, NonNegativeInt, ValidationError

from wealth_book import llm
from wealth_book.extraction.cells import (
    account_in,
    account_numbers_in,
    amount_in,
    amount_of,
    currency_of,
    date_of,
    end_date_of,
    last4,
    number_of,
)
from wealth_book.extraction.table import (
    Account,
    Balance,
    Holding,
    HoldingList,
    Row,
    guidance,
    named_as_card,
    owes_at_both_ends,
)
from wealth_book.platform.errors import Invalid

PROMPT_VERSION = "extraction.csv_mapping.v3"
# Column names that hold the number of an account, whether or not the model points at the column.
_ACCOUNT_COLUMNS = frozenset(
    {"account number", "account no", "account #", "bank account", "card number", "card no", "账号", "卡号"}
)
_LONGEST_NUMBER = 64  # characters: no account number is printed longer
# What a prompt shows of a file at most, far above any real export: columns, and characters of one line.
_SHOWN_COLUMNS = 64
_SHOWN_LINE = 2_000
_MAX_LINES = 50_000  # a year of a busy account is some thousands
_EMPTY_AMOUNT = frozenset({"", "-", "--", "/"})
_BALANCE_KINDS = ("opening", "closing", "ledger", "available")  # anything else is not a balance

_PROMPT = """The lines below are a CSV export from a bank, a card, a payment app or a broker.
Say where things are. Never write an amount or a date: the program reads them from the cells that you point at.

Each line is shown as `L<line>: [<column>] "<cell>" ...`. Lines and columns are counted from 0.

Return ONLY one JSON object with these keys (null where the file has nothing of the kind):
{
  "header_line": line of the column names,
  "date": column of the transaction date, or of the day of a holding,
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
  "institution": the name of the bank, card issuer, app or broker, only as the file states it,
  "card": true when the file is of a credit card,
  "account_column": column that holds, on each row, the number of the account that the row is of, never the other party's,
  "account_cell": [line, column] of the cell above the table that holds the number of the account of this file,
  "holdings": only when the lines of the table are securities that are held on a day, never for trades or payments:
      {"symbol": column, "name": column, "units": column, "price": column of the price of one unit,
       "value": column of the market value, "cost": column of what was paid,
       "sector": column of the sector of the security, "geography": column of its country or region,
       "date_cell": [line, column] of the day that the list is of, when no column says it},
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


class _Held(BaseModel):
    symbol: Column = None
    name: Column = None
    units: Column = None
    price: Column = None
    value: Column = None
    cost: Column = None
    sector: Column = None
    geography: Column = None
    date_cell: Cell | None = None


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
    institution: str | None = None
    card: bool | None = None
    account_column: Column = None
    account_cell: Cell | None = None
    balances: list[_Balance] | None = None
    holdings: _Held | None = None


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
        lines = list(islice(csv.reader(io.StringIO(text, newline="")), _MAX_LINES + 1))
    except csv.Error as error:
        raise Invalid("This file is not a CSV table.") from error
    # Every report loads every row: hundreds of thousands of rows take the memory of the server.
    if len(lines) > _MAX_LINES:
        raise Invalid(
            f"This file has more than {_MAX_LINES} lines. At most {_MAX_LINES} are read: split it and upload the parts."
        )
    if sum(any(cell.strip() for cell in cells) for cells in lines) < 2:
        raise Invalid("This file has no rows.")
    return lines


def _prompt(lines: list[list[str]]) -> str:
    """The first and the last lines of the file, and the words of each column that has only a few."""
    numbered = list(enumerate(lines))
    shown = numbered if len(numbered) <= 45 else [*numbered[:40], *numbered[-5:]]
    listed = []
    for number, cells in shown:
        of_line = enumerate(cells[:_SHOWN_COLUMNS])
        said = " ".join(f'[{column}] "{llm.clean_user_text(cell)}"' for column, cell in of_line if cell.strip())
        listed.append(f"L{number}: {said}"[:_SHOWN_LINE])
    words = []
    for column in range(min(_SHOWN_COLUMNS, max(len(cells) for cells in lines))):
        found = {cells[column].strip() for cells in lines if column < len(cells) and cells[column].strip()}
        short = sorted(word for word in found if len(word) <= 20 and not any(char.isdigit() for char in word))
        if short and len(short) <= 12:
            words.append(f"column {column}: {' | '.join(map(llm.clean_user_text, short))}")
    return "\n".join([_PROMPT, "", *listed, "", "Short words that repeat in a column, over the whole file:", *words])


async def _layout(lines: list[list[str]], note: str | None) -> _Layout:
    site = llm.CallSite.CSV_COLUMN_MAPPING
    decoding = llm.DecodingSpec(decoding_version=PROMPT_VERSION, thinking=False, timeout=60.0)
    reply = await llm.complete(site, "small", _prompt(lines) + guidance(note), decoding=decoding)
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


def _account(lines: list[list[str]], layout: _Layout, table_from: int, column: int | None) -> str | None:
    """The account that the file says it is of: in a cell above the table, else one and the same in a column."""
    # Only above the table: a cell inside it may be the other party's account.
    if layout.account_cell and layout.account_cell[0] < table_from:
        if number := account_in(_at(lines, layout.account_cell)):
            return number
    found = {account_in(_cell(cells, column)) for cells in lines[table_from:]} - {None}
    return found.pop() if len(found) == 1 else None


def _account_columns(lines: list[list[str]], layout: _Layout) -> list[int]:
    """The column that the model points at, and each column that is named as one of account numbers."""
    header = lines[layout.header_line] if layout.header_line is not None and layout.header_line < len(lines) else []
    named = [at for at, name in enumerate(header) if name.strip(" .:\t").casefold() in _ACCOUNT_COLUMNS]
    return list(dict.fromkeys([*([] if layout.account_column is None else [layout.account_column]), *named]))


def _cut(cell: str, numbers: set[str], lengths: list[int]) -> str:
    """The cell with each of the numbers that stands in it cut to its last four: the longest at each place."""
    pieces, at = [], 0
    while at < len(cell):
        number = next((cell[at : at + length] for length in lengths if cell[at : at + length] in numbers), None)
        pieces.append(last4(number) if number else cell[at])
        at += len(number) if number else 1
    return "".join(pieces)


def _masked(lines: list[list[str]], layout: _Layout, columns: list[int]) -> list[list[str]]:
    """The lines with each account number of the file cut to its last four, wherever it is repeated.

    Each cell is read once, however many numbers the file has.
    """
    held = [_cell(cells, column) for cells in lines for column in columns]
    found = {number for text in [*held, _at(lines, layout.account_cell)] for number in account_numbers_in(text)}
    numbers = {number for number in found if len(number) <= _LONGEST_NUMBER}
    lengths = sorted({len(number) for number in numbers}, reverse=True)
    return [[_cut(cell, numbers, lengths) for cell in cells] for cells in lines]


def _balances(lines: list[list[str]], layout: _Layout) -> list[Balance]:
    stated = []
    for said in layout.balances or []:
        if said.kind in _BALANCE_KINDS and (amount := amount_in(_at(lines, said.cell))) is not None:
            # The opening balance is of the first day of a range of days, every other one of the last.
            on = (date_of if said.kind == "opening" else end_date_of)(_at(lines, said.date_cell))
            stated.append(Balance(said.kind, -amount if said.owed else amount, currency_of(layout.currency), on))
    return stated


def _holding(cells: list[str], layout: _Layout) -> Holding | None:
    """A line that names a security and says how many units of it: any other line, such as a total, is none."""
    of = layout.holdings
    symbol, name, units = _cell(cells, of.symbol), _cell(cells, of.name), number_of(_cell(cells, of.units))
    if not (symbol or name) or units is None:
        return None
    own = currency_of(_cell(cells, layout.currency_column), layout.currencies)
    return Holding(
        position=0,  # given when the list of the account is whole
        symbol=symbol or None,
        name=name or None,
        units=units,
        price=number_of(_cell(cells, of.price)),
        value=amount_of(_cell(cells, of.value)),
        cost=amount_of(_cell(cells, of.cost)),
        currency=own or currency_of(layout.currency),
        sector=_cell(cells, of.sector) or None,
        geography=_cell(cells, of.geography) or None,
    )


def _holdings(
    lines: list[list[str]], layout: _Layout, table_from: int, own: str | None, numbers: list[str | None]
) -> list[Account]:
    """One list for each account: a line of the table is a holding, not a movement."""
    said = end_date_of(_at(lines, layout.holdings.date_cell))
    of: dict[str | None, list[Holding]] = {}
    days: dict[str | None, date] = {}
    for number, cells in enumerate(lines):
        if number >= table_from and (holding := _holding(cells, layout)):
            key = numbers[number] or own
            listed = of.setdefault(key, [])
            listed.append(replace(holding, position=len(listed) + 1))
            if day := date_of(_cell(cells, layout.date), layout.date_format) or said:
                days[key] = max(day, days.get(key, day))
    if not of:
        raise Invalid("No line of this file names a security and says how many units of it are held.")
    institution = (layout.institution or "").strip() or None
    balances = _balances(lines, layout)
    if balances:
        of.setdefault(own, [])
    accounts = []
    for number, holdings in of.items():
        listed = HoldingList(days.get(number, said), holdings)
        accounts.append(Account(number, institution, False, [], balances if number == own else [], listed))
    return accounts


async def read_csv(content: bytes, note: str | None) -> list[Account]:
    """One row for each line below the column names, or one holding for each line of a list of securities. A line
    keeps what it does not say as `None`."""
    lines = _lines(content)
    layout = await _layout(lines, note)
    of_holdings = layout.holdings is not None and layout.holdings.units is not None
    if not of_holdings:
        if layout.date is None:
            raise Invalid("No column with the date of a transaction was found in this file.")
        if layout.amount is None and layout.debit is None and layout.credit is None:
            raise Invalid("No column with an amount was found in this file.")
    table_from = 0 if layout.header_line is None else layout.header_line + 1
    columns = _account_columns(lines, layout)
    column = columns[0] if columns else None
    own = _account(lines, layout, table_from, column)
    numbers = [account_in(_cell(cells, column)) for cells in lines]  # read before the numbers are cut
    lines_kept = _masked(lines, layout, columns)
    if of_holdings:
        return _holdings(lines_kept, layout, table_from, own, numbers)
    of: dict[str | None, list[Row]] = {}
    for number, cells in enumerate(lines_kept):
        if number >= table_from and any(cell.strip() for cell in cells):
            of.setdefault(numbers[number] or own, []).append(_row(number, cells, layout))
    if not any(row.date and row.amount is not None for rows in of.values() for row in rows):
        raise Invalid("No line of this file has both a date and an amount that can be read.")
    institution = (layout.institution or "").strip() or None
    balances = _balances(lines, layout)
    card = bool(layout.card) or named_as_card(institution) or owes_at_both_ends(balances)
    if balances:  # what a file prints beside its table is of the account that it says it is of
        of.setdefault(own, [])
    return [Account(number, institution, card, rows, balances if number == own else []) for number, rows in of.items()]
