"""How good the books of a day are, from 0 to 100, and what takes points away. It stands beside the reports: none
waits for it or changes with it.
"""

import sys
from datetime import date
from decimal import ROUND_HALF_EVEN, Decimal
from uuid import UUID

from wealth_book import book, extraction
from wealth_book.reporting.balance_sheet import unbalanced
from wealth_book.reporting.books import Books
from wealth_book.reporting.overview import first_day

# The points of each part, and the score from which each grade starts.
EQUATION, BALANCES, CATEGORIES, FILES = 40, 25, 20, 15
_GRADES = ((95, "A"), (80, "B"), (60, "C"), (0, "D"))


def _months(point: book.Point) -> set[str]:
    """The months of a difference: those that no file covers, else that of the balance that the rows do not reach."""
    found = set()
    if point.gap_from and point.gap_to:
        year, month = point.gap_from.year, point.gap_from.month
        while (following := (year + month // 12, month % 12 + 1)) < (point.gap_to.year, point.gap_to.month):
            year, month = following
            found.add(f"{year}-{month:02d}")
    return found or {f"{point.day:%Y-%m}"}


def _part(part: str, points: int, of: int, open_: int, summary: str) -> dict:
    return {"part": part, "points": points, "of": of, "open": open_, "summary": summary}


def _equation(books: Books, day: date) -> dict:
    sheet = unbalanced(books, day)
    off, balanced = len(sheet["entries"]), not sheet["native_amount"]
    summary = (
        "The balance sheet adds up."
        if balanced
        else f"The balance sheet does not add up: debits and credits differ in {off} of the entries."
    )
    return _part("equation", EQUATION if balanced else 0, EQUATION, off, summary)


def _balances(differences: list[book.Point], empty: bool) -> dict:
    months = sorted(set().union(*(_months(of) for of in differences)))
    if empty:
        points, summary = 15, "No statement is in the books yet."
    elif not months:
        points, summary = BALANCES, "The balances of the files follow from their rows and from each other."
    else:
        points = 15 if len(months) == 1 else max(0, BALANCES - 10 * len(months))
        summary = f"Figures of the files do not add up, in {', '.join(months)}."
    return _part("balances", points, BALANCES, len(months), summary)


def _categories(movements: int, unknown: int, empty: bool) -> dict:
    if not movements:
        points = 10 if empty else CATEGORIES
        summary = "No movement of money yet."
    else:
        share = Decimal(CATEGORIES * (movements - unknown)) / movements
        points = int(share.quantize(Decimal(1), ROUND_HALF_EVEN))
        summary = f"{unknown} of {movements} movements have no category." if unknown else "Every movement has one."
    return _part("categories", points, CATEGORIES, unknown, summary)


def _files(files: int, out: int) -> dict:
    if not files:
        points, summary = 5, "No file is uploaded yet."
    elif out:
        points, summary = 5, f"{out} of {files} files are not in the books."
    else:
        points, summary = FILES, "Every file is in the books."
    return _part("files", points, FILES, out, summary)


async def quality(user_id: UUID, books: Books, day: date) -> dict:
    """The score of the books of a day. The equation, the differences and the movements are those up to that day; a
    file has no day, so each one counts.
    """
    empty = first_day(books, day) is None
    differences = [of for of in await book.to_confirm(user_id) if of.kind == "difference" and of.day <= day]
    payers = await book.payer_list(user_id)
    movements = sum(of.day <= day for payer in payers for of in payer.movements)
    unknown = sum(
        of.day <= day
        for payer in payers
        if payer.category is book.Category.TO_CONFIRM and not payer.transfer
        for of in payer.movements
    )
    files = await extraction.list_files(user_id, limit=sys.maxsize, offset=0)
    booked = await book.booked_files(user_id)
    out = sum(of.stage is extraction.Stage.FAILED or of.id not in booked for of in files)
    parts = [
        _equation(books, day),
        _balances(differences, empty),
        _categories(movements, unknown, empty),
        _files(len(files), out),
    ]
    score = sum(of["points"] for of in parts)
    grade = next(grade for start, grade in _GRADES if score >= start)
    return {"as_of_date": day, "score": score, "grade": grade, "parts": parts}
