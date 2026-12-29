"""A bank or card statement: a model writes down what the pictures of its pages print, and arithmetic checks it.

The model never computes. Signs, years and directions that it got wrong are put right from what the pages print.
"""

from collections.abc import Sequence
from contextlib import suppress
from dataclasses import dataclass, replace
from datetime import date, timedelta
from decimal import Decimal

from pydantic import BaseModel, ValidationError

from wealth_book import llm
from wealth_book.extraction.cells import amount_of, currency_of, date_of
from wealth_book.extraction.table import Balance, Row, Table, moved
from wealth_book.platform.errors import Invalid

PROMPT_VERSION = "extraction.statement.v1"
_PAGES_PER_CALL = 3
_DIRECTIONS = {
    **dict.fromkeys(("IN", "CREDIT", "CR", "DEPOSIT", "INFLOW"), "in"),
    **dict.fromkeys(("OUT", "DEBIT", "DR", "WITHDRAWAL", "WITHDRAW", "OUTFLOW", "PAYMENT"), "out"),
}
_BEFORE_PERIOD = timedelta(days=7)  # a bank may book a row of the last days before the period

_PROMPT = """The pictures are pages of a statement of a bank account or a card.
Write down what the pages print. Never compute, adjust or invent an amount, a date or a balance.
Leave out the holder's name, address and identity numbers.

Return ONLY one JSON object, no other text (null where the pages print nothing of the kind):
{
  "account": the number of the account or card of this statement, as printed,
  "card": true for the statement of a credit card,
  "currency": the ISO 4217 code of the account,
  "period_start": "YYYY-MM-DD",
  "period_end": "YYYY-MM-DD",
  "opening_balance": "10000.00",
  "closing_balance": "12500.00",
  "balances": only for one account that holds several currencies:
      [{"currency": "USD", "opening": "2000.00", "closing": "3500.00"}],
  "transactions": [
    {"date": "YYYY-MM-DD", "description": "as printed", "reference": "as printed", "amount": "5000.00",
     "direction": "IN" or "OUT", "currency": "SGD", "balance_after": "15000.00"}
  ]
}

Rules:
1. Include EVERY transaction of the pages, in the order printed, also in a long statement. Two rows that look the
   same are two transactions. When a second section only mirrors a movement of this account that a row already
   states, report the movement once.
2. A line that only states a balance ("Balance brought forward", "Balance carried forward", "B/F", "C/F", an
   opening or closing balance) is NOT a transaction.
3. Amounts are strings without commas or currency signs. The amount of a transaction has no sign: "direction" says
   whether it is money in to the account ("IN") or out of it ("OUT"). Where the table has two amount columns (Debit
   and Credit, Withdrawal and Deposit, Paid out and Paid in), the column that holds the amount decides the
   direction, not the words of the description.
4. On a card, purchases, charges, fees and interest are "OUT", and payments, refunds and credits are "IN" - also
   where purchases are printed positive or without a sign, and payments negative or "CR".
5. Write every date as YYYY-MM-DD, whatever its format (2026年01月15日, 15/01/2026, 15 Jan 2026). Read the day
   before the month unless the page shows otherwise. A date printed without a year takes the year of the statement
   period.
6. "balance_after" is the running balance printed on the row of the transaction. NEVER compute it.
7. "opening_balance" and "closing_balance": only as printed. On the last page, a "Balance Carried Forward", "C/F"
   or "Ending Balance" of the whole period is the closing balance. An amount carried from one page to the next is
   neither.
8. An overdrawn account has a balance with a minus sign. On a card, an amount that the holder owes is written
   without a sign, and a balance in the holder's favour with a minus sign.
9. "currency" of a transaction is the one that moved on this statement. Of a conversion, keep the other currency,
   the rate and a fee in "description"; a fee printed on its own line is its own transaction.
10. A list of securities held (symbol, quantity, price, market value) is not money: its lines are no transactions,
    and a market value or a total portfolio value is no balance.
11. Where unsure of a field, use null and keep the transaction."""

_CONTEXT = (
    "The first picture is page 1, shown only for its column headings and currency: report no transaction of it. "
    "The pictures after it are the pages to read."
)
_PART = """These are pages {first} to {last} of {total} pages.
{context}
Report the transactions of pages {first} to {last} only. Report "opening_balance" and "closing_balance" only where
these pages print them for the whole statement: a page total or an amount carried forward is not one."""

# A number of a reply arrives as `Decimal` (`llm.json_objects`), never as `float`.
Said = str | int | Decimal | None


class _Line(BaseModel):
    date: str | None = None
    description: str | None = None
    reference: Said = None
    amount: Said = None
    direction: str | None = None
    currency: str | None = None
    balance_after: Said = None


class _Ends(BaseModel):
    currency: str | None = None
    opening: Said = None
    closing: Said = None


class _Part(BaseModel):
    """What the model read on some pages. Only `transactions` must be there: a reply without it is not one."""

    account: Said = None
    card: bool | None = None
    currency: str | None = None
    period_start: str | None = None
    period_end: str | None = None
    opening_balance: Said = None
    closing_balance: Said = None
    balances: list[_Ends] | None = None
    transactions: list[_Line]


def _prompts(pages: Sequence[llm.Part]) -> list[list[str | llm.Part]]:
    """The content of each call: a few pages, and page 1 again before the later ones."""
    total, calls = len(pages), []
    for start in range(0, total, _PAGES_PER_CALL):
        part = list(pages[start : start + _PAGES_PER_CALL])
        prompt = _PROMPT
        if total > _PAGES_PER_CALL:
            context = _CONTEXT if start else ""
            words = _PART.format(first=start + 1, last=start + len(part), total=total, context=context)
            prompt = f"{_PROMPT}\n\n{words}"
            if start:
                part = [pages[0], *part]
        calls.append([prompt, *part])
    return calls


async def _ask(content: list[str | llm.Part]) -> _Part:
    site = llm.CallSite.EXTRACTION_STATEMENT
    decoding = llm.DecodingSpec(
        decoding_version=PROMPT_VERSION, thinking=False, temperature=0.0, max_tokens=32768, timeout=120.0
    )
    reply = await llm.complete(site, "multimodal", content, decoding=decoding)
    try:
        return _Part.model_validate(next(iter(llm.json_objects(reply)), None))
    except ValidationError as error:
        raise llm.bad_reply(site, "the reply is not a statement") from error


def _amount(said: Said) -> Decimal | None:
    return None if said is None else amount_of(str(said))


def _first(parts: Sequence[_Part], name: str):
    return next((said for part in parts if (said := getattr(part, name)) not in (None, "")), None)


def _row(position: int, line: _Line, currency: str | None) -> Row:
    amount = _amount(line.amount)
    direction = _DIRECTIONS.get((line.direction or "").strip().upper())
    if direction is None and amount is not None and amount < 0:
        direction = "out"
    text = (line.description or "").strip()
    reference = "" if line.reference is None else str(line.reference).strip()
    return Row(
        position=position,
        date=date_of(line.date or ""),
        direction=direction,
        amount=None if amount is None else abs(amount),
        currency=currency_of(line.currency) or currency,
        text=text if reference in text else f"{text} {reference}".strip(),
        balance_after=_amount(line.balance_after),
        cells=[],
    )


@dataclass
class _Currency:
    """The balances that the pages print for one currency."""

    opening: Decimal | None = None
    closing: Decimal | None = None


def _ends(parts: Sequence[_Part], currency: str | None) -> dict[str | None, _Currency]:
    """Per currency: the opening of the first pages that print one, and the closing of the last."""
    ends: dict[str | None, _Currency] = {}
    for part in parts:
        said = [_Ends(currency=currency, opening=part.opening_balance, closing=part.closing_balance)]
        for entry in [*said, *(part.balances or [])]:
            opening, closing = _amount(entry.opening), _amount(entry.closing)
            if opening is None and closing is None:
                continue
            found = ends.setdefault(currency_of(entry.currency) or currency, _Currency())
            found.opening = opening if found.opening is None else found.opening
            found.closing = found.closing if closing is None else closing
    return ends


def _without_balance_lines(rows: list[Row], ends: dict[str | None, _Currency]) -> list[Row]:
    """A line such as "Balance brought forward" repeats the balance before it and moves nothing: it is no row."""
    known = {currency: found.opening for currency, found in ends.items()}
    kept = []
    for row in rows:
        if row.balance_after is not None:
            if row.balance_after == known.get(row.currency) and row.amount in (None, abs(row.balance_after)):
                continue
            known[row.currency] = row.balance_after
        kept.append(row)
    return [replace(row, position=position) for position, row in enumerate(kept, start=1)]


def _within_period(rows: list[Row], start: date | None, end: date | None) -> list[Row]:
    """A page may print a day and a month and no year, and the model then writes any year.

    A date outside the period that is inside it with the year of its start or end gets that year. Not where no row
    at all is inside the period: there the period may be what was misread.
    """
    if not (start and end and any(row.date and start <= row.date <= end for row in rows)):
        return rows

    def moved_in(day: date | None) -> date | None:
        if day is None or start - _BEFORE_PERIOD <= day <= end:
            return day
        for year in (start.year, end.year):
            with suppress(ValueError):  # 29 February is no day of most years
                if start <= (other := day.replace(year=year)) <= end:
                    return other
        return day

    return [replace(row, date=moved_in(row.date)) for row in rows]


def _signed(rows: list[Row], found: _Currency, card: bool) -> tuple[list[Row], _Currency]:
    """Give balances that are owed their minus sign, so that opening + rows = closing.

    A card prints what is owed. When its rows add up only the other way round, the model took purchases as money in.
    A statement that is not said to be a card, and that adds up only with its balances turned, prints what is owed.
    """
    owed, turned_rows = card, False
    if found.opening is not None and found.closing is not None and (net := moved(rows)):
        as_read = found.opening + net == found.closing
        turned = found.opening - net == found.closing
        if card:
            turned_rows = as_read and not turned
        else:
            owed = turned and not as_read and len(rows) >= 2
    if turned_rows:
        other = {"in": "out", "out": "in", None: None}
        rows = [replace(row, direction=other[row.direction]) for row in rows]
    if not owed:
        return rows, found
    rows = [replace(row, balance_after=None if row.balance_after is None else -row.balance_after) for row in rows]
    return rows, _Currency(*(None if end is None else -end for end in (found.opening, found.closing)))


def _proven_directions(rows: list[Row], opening: Decimal | None) -> list[Row]:
    """Set each direction that the printed running balance contradicts.

    A row is proven when the step from the balance before it equals its amount. Nothing changes when half of the
    proven rows or more disagree: then the steps do not mean what they seem, as when the newest row is printed first.
    """
    previous, proven = opening, {}
    for place, row in enumerate(rows):
        if row.balance_after is not None and row.amount and previous is not None:
            step = row.balance_after - previous
            if abs(step) == row.amount:
                proven[place] = "in" if step > 0 else "out"
        previous = row.balance_after
    wrong = {place: way for place, way in proven.items() if rows[place].direction != way}
    if not wrong or len(wrong) * 2 >= len(proven):
        return rows
    return [replace(row, direction=wrong.get(place, row.direction)) for place, row in enumerate(rows)]


def _currency_of_file(parts: Sequence[_Part], lines: Sequence[_Line]) -> str | None:
    """The currency that the pages state for the account, else the one that every row with a currency is in."""
    of_rows = {currency_of(line.currency) for line in lines} - {None}
    return currency_of(_first(parts, "currency")) or (of_rows.pop() if len(of_rows) == 1 else None)


def _table(parts: Sequence[_Part]) -> Table:
    start, end = (date_of(_first(parts, name) or "") for name in ("period_start", "period_end"))
    lines = [line for part in parts for line in part.transactions]
    currency = _currency_of_file(parts, lines)
    ends = _ends(parts, currency)
    rows = [_row(position, line, currency) for position, line in enumerate(lines, start=1)]
    rows = _within_period(_without_balance_lines(rows, ends), start, end)
    card = any(part.card for part in parts)
    balances = []
    for code in dict.fromkeys([*ends, *(row.currency for row in rows)]):
        places = [place for place, row in enumerate(rows) if row.currency == code]
        own, found = _signed([rows[place] for place in places], ends.get(code, _Currency()), card)
        for place, row in zip(places, _proven_directions(own, found.opening), strict=True):
            rows[place] = row
        for kind, amount, on in (("opening", found.opening, start), ("closing", found.closing, end)):
            if amount is not None:
                balances.append(Balance(kind, amount, code, on))
    if not rows and not balances:
        raise Invalid("No transaction and no balance was found in this file.")
    account = str(_first(parts, "account") or "").strip()
    return Table(account or None, rows, balances)


async def read_statement(pages: Sequence[llm.Part]) -> Table:
    """One row for each transaction of the pages. A row keeps what could not be read as `None`."""
    return _table([await _ask(content) for content in _prompts(pages)])
