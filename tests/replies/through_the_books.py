"""Replies of a model that a person wrote by hand, read and booked in memory: everything between a reply and the books,
with no database, no container and no model. All names, numbers and amounts are invented.

Only `llm.complete`, the one way out to a model, is replaced: a reply arrives as text and is parsed, validated, checked,
read again and booked as a real one is.
"""

import asyncio
import io
import json
import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime, time
from decimal import Decimal
from uuid import UUID, uuid5

import pypdfium2

from wealth_book import extraction, llm
from wealth_book.book import books, payers
from wealth_book.book.resolution import Word
from wealth_book.book.to_confirm import Point, unexplained
from wealth_book.extraction.cells import amount_of

USER = UUID(int=1)
BASE = "SGD"
BANK = "Sample Bank"
NUMBER = "999-000-4417"
NOTHING = {"accounts": []}
_PAGES_PER_CALL = 3


# --- What a reply says ------------------------------------------------------------------------------


def line(day: str, text: str, amount: str, direction: str | None, balance_after: str | None = None) -> dict:
    return {"date": day, "description": text, "amount": amount, "direction": direction, "balance_after": balance_after}


def account(rows: list, opening: str | None = None, closing: str | None = None, number: str = NUMBER, **more) -> dict:
    said = {"account_number": number, "currency": "SGD", "opening_balance": opening, "closing_balance": closing}
    return said | {"transactions": rows} | more


def statement(*accounts: dict, institution: str = BANK) -> dict:
    period = {"period_start": "2026-03-01", "period_end": "2026-03-31"}
    return {"institution": institution, **period, "accounts": list(accounts)}


SALARY = line("2026-03-05", "NORTHWIND PAYROLL", "5000.00", "IN")
RENT = line("2026-03-09", "BLUE DOOR RENTALS", "1000.00", "OUT")


# --- The model --------------------------------------------------------------------------------------


class Model:
    """Answers each call with what the case wrote for it."""

    def __init__(self) -> None:
        self.first: list[dict] = []  # one reply for each call over the pages
        self.balances: dict = NOTHING  # of the call that reads the balances alone
        self.again: list[dict] = []  # one for each call over the pages, at the second look
        self.judges: list[str] = []  # the three answers to the question about the payers
        self.asked: list[str] = []

    async def complete(self, call_site: llm.CallSite, role: str, content: object, **_: object) -> str:
        if call_site is llm.CallSite.BOOK_PAYERS:
            number = int(re.search(r"This is answer (\d+) of", content)[1])
            return self.judges[number - 1]
        prompt = content[0]
        pages = re.search(r"These are pages (\d+) to", prompt)
        batch = (int(pages[1]) - 1) // _PAGES_PER_CALL if pages else 0
        if "HEADER AND BALANCES ONLY" in prompt:
            kind, reply = "balances", self.balances
        elif "Check results of your previous answer" in prompt:
            kind, reply = "again", self.again[batch]
        else:
            kind, reply = "first", self.first[batch]
        self.asked.append(kind)
        return json.dumps(reply)

    def read(self, *first: dict, balances: dict = NOTHING, again: tuple[dict, ...] | None = None) -> list:
        """The accounts of one PDF. Each of `first` is the reply about three pages of it. `again`: what the second look
        says; left out, the model says the same as before."""
        self.first, self.balances, self.again = list(first), balances, list(again or first)
        self.asked = []
        pdf = pypdfium2.PdfDocument.new()
        for _ in range(1 if len(first) == 1 else _PAGES_PER_CALL * len(first)):
            pdf.new_page(200, 200)
        out = io.BytesIO()
        pdf.save(out)
        accounts, _, _ = asyncio.run(extraction.accounts_in(out.getvalue(), "application/pdf"))
        return accounts

    def said_balances(self) -> set[tuple[str, Decimal]]:
        """Each printed balance that the first reading and the reading of the balances alone say, without its sign."""
        found = set()
        for reply in [*self.first, self.balances]:
            for of in reply["accounts"]:
                ends = [(of.get("opening_balance"), of.get("closing_balance"))]
                ends += [(each.get("opening"), each.get("closing")) for each in of.get("balances") or []]
                for said in ends:
                    for kind, text in zip(("opening", "closing"), said, strict=True):
                        if text is not None and (amount := amount_of(re.sub(r"(?i)\s*[CD]R$", "", text))) is not None:
                            found.add((kind, abs(amount)))
        return found


# --- The books --------------------------------------------------------------------------------------


@dataclass
class Booked:
    read: list  # the accounts that reading found, of all files
    rows: list[extraction.RowState]  # their source rows
    built: books.Books
    differences: list[Point]  # what the books list as explained by no row

    def on_own(self, number: str) -> Decimal:
        """What is on the own account with this number: debits less credits, so below zero is owed."""
        return self._sum({key for key, of in self.built.own.items() if of.number == number})

    def on(self, name: str) -> Decimal:
        """The same of the account of the ledger with this name."""
        return self._sum({of.id for of in self.built.accounts if of.name == name})

    def _sum(self, accounts: set[UUID]) -> Decimal:
        return sum(
            (
                of.amount if of.direction == "debit" else -of.amount
                for entry in self.built.entries
                for of in entry.lines
                if of.account_id in accounts
            ),
            Decimal(0),
        )

    def booked_rows(self) -> set[UUID]:
        entries = {entry.id for entry in self.built.entries}
        return {row.id for event in self.built.events if event.id in entries for row in event.rows}


def _stored(files: tuple[list, ...]) -> Iterator[tuple[extraction.FileHeader, list[extraction.RowState]]]:
    """Each account of each file in the shape in which the books take what the database holds."""
    for number, accounts in enumerate(files):
        file_id = uuid5(USER, f"file {number}")
        for place, of in enumerate(accounts):
            key = uuid5(file_id, str(place))
            rows = [
                extraction.RowState(
                    uuid5(key, str(row.position)),
                    file_id,
                    key,
                    row.position,
                    row.date,
                    row.direction,
                    row.amount,
                    row.currency,
                    row.text,
                    row.balance_after,
                    row.cells,
                )
                for row in of.rows
            ]
            balances = [extraction.BalanceState(end.kind, end.amount, end.currency, end.on) for end in of.balances]
            header = extraction.FileHeader(
                file_id,
                key,
                of.number,
                of.institution,
                of.card,
                balances,
                [],
                of.listed,
                datetime.combine(datetime(2026, 4, 1), time()),
                receipt=of.receipt,
                taken_currency=BASE,
            )
            yield header, rows


def book(*files: list, model: Model | None = None, judges: tuple[str, ...] = ()) -> Booked:
    """The books of these files. With `judges`, the three answers about the payers are asked and followed."""
    stored = list(_stored(files))
    rows = [row for _, found in stored for row in found]
    read = books.read_of([header for header, _ in stored], rows)
    words = {}
    if judges:
        model.judges = list(judges)
        judged = asyncio.run(payers.ask(books.movements_of(read), {}))
        words = {who: Word(category) for who, (category, _) in judged.items()}
    built = books.books_of(USER, BASE, read, words, {}, {})
    differences = unexplained(USER, {of.id: of for of in built.accounts}, built.entries, {})
    return Booked([of for accounts in files for of in accounts], rows, built, differences)


def holds(booked: Booked, model: Model, *, accounts: int, rows: int, closing: dict[str, str]) -> None:
    """What holds for every reading and its books. The numbers are the truth of the invented statement: its own
    accounts, its rows, and the closing balance of each account that prints one, below zero where it is owed."""
    assert (len(booked.read), len(booked.built.own)) == (accounts, accounts), "own accounts"
    ids = {row.id for row in booked.rows}
    open_ = {row.id for row in books.unbooked(booked.rows)}
    assert len(ids) == rows, "rows that were read"
    assert ids <= booked.booked_rows() | open_, "a row that is neither booked nor listed as open"
    for number, amount in closing.items():
        listed = any(point.name.endswith(number) for point in booked.differences)
        assert booked.on_own(number) == Decimal(amount) or listed, f"closing balance of {number}"
    said = model.said_balances()
    for of in booked.read:
        for end in of.balances:
            seen = {amount for kind, amount in said if kind == end.kind}
            assert not seen or abs(end.amount) in seen, f"a later reply changed the {end.kind} balance"
