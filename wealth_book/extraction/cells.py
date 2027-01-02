"""What one cell of a file says: a date, an amount, a currency, an account number."""

import re
from datetime import date, datetime
from decimal import Decimal

from wealth_book.money import ISO_4217_CODES, normalize_currency_code, to_money

_DATE = re.compile(
    r"(?<!\d)(?:\d{4}[-/.年]\d{1,2}[-/.月]\d{1,2}日?"
    r"|\d{1,2}[-/. ](?:\d{1,2}|[A-Za-z]{3,9})[-/. ]\d{4}"
    r"|(?<![A-Za-z])(?i:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[A-Za-z]{0,6}\.? \d{1,2},? (?:19|20)\d{2}"
    r"|20\d{6})(?!\d)"
)
# What stands between the first and the last day of a range.
_UP_TO = frozenset({"至", "到", "to", "-", "~", "～", "–", "—", "--"})
# Day first: the month comes first only where the day cannot be read as one.
_DATE_FORMATS = (
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%Y.%m.%d",
    "%Y年%m月%d日",
    "%Y%m%d",
    "%d/%m/%Y",
    "%d-%m-%Y",
    "%d.%m.%Y",
    "%d %b %Y",
    "%d-%b-%Y",
    "%d %B %Y",
    "%b %d, %Y",
    "%B %d, %Y",
    "%b. %d, %Y",
    "%b %d %Y",
    "%B %d %Y",
    "%m/%d/%Y",
)
_CURRENCY_MARKS = re.compile(r"\s|US\$|S\$|HK\$|[$¥￥元€£₩₹₫฿₱]|人民币|^[A-Z]{3}|[A-Z]{3}$")
# A comma only between groups of digits, so that "1.234,56" is not read as 1.23456. At most 15 digits: what the
# database column holds.
_PLAIN_NUMBER = re.compile(r"[+-]?(?:\d{1,3}(?:,\d{2,3}){0,3},\d{3}|\d{1,15})(?:\.\d+)?")
# Dots between the groups and a comma before the decimals, as much of Europe writes. A comma before one or two digits
# separates no thousands, so neither form can be read as a number of the other.
_COMMA_DECIMAL = re.compile(r"[+-]?(?:\d{1,3}(?:\.\d{3}){1,4},\d+|\d{1,15},\d{1,2})")
# "CR" or "DR" after a number: which side of the account it is on.
_SIDE = re.compile(r"(?<=[\d)\s])\s*([CD]R)\.?\s*$", re.IGNORECASE)
_NUMBER_IN_TEXT = re.compile(r"-?\d[\d,]*(?:\.\d+)?")
# Groups joined by a space or a hyphen: each ends in a digit, or is mask marks only. A separator between two groups
# is needed, so that a long run of digits is matched in one way and never by trial and error. A number starts where a
# word starts, so that a long word without a digit is read once and not once from each of its characters.
_GROUP = r"(?:[A-Za-z0-9*•]*\d|[Xx*•]+)"
_ACCOUNT_NUMBER = re.compile(rf"(?<![A-Za-z0-9*•])(?<!\d\.){_GROUP}(?:[ -]{_GROUP})*(?![A-Za-z0-9]|\.\d)")
_CURRENCY_WORDS = {"人民币": "CNY"}
_FIRST_YEAR = 1970


def _parse(text: str, date_format: str) -> date | None:
    try:
        return datetime.strptime(text, date_format).date()
    except ValueError:
        return None


def date_of(text: str, date_format: str | None = None) -> date | None:
    """The date of a cell. `None` also for a day before 1970 or after next year: it was misread or made up, and in
    the books a day such as 9999-12-31 overflows the arithmetic on days, so that nothing is booked any more.
    """
    day = _day_of(text, date_format)
    return day if day and _FIRST_YEAR <= day.year <= date.today().year + 1 else None


def end_date_of(text: str) -> date | None:
    """The date of a cell, and of a cell that shows a range, as "2026-12-01 至 2026-12-31", the day that it ends."""
    found = list(_DATE.finditer(text))
    for first, last in zip(found, found[1:]):
        if text[first.end() : last.start()].strip().casefold() in _UP_TO:
            return date_of(last.group())
    return date_of(text)


def _day_of(text: str, date_format: str | None) -> date | None:
    """In the format that the file is said to use, else the first date that the cell shows."""
    if date_format and (said := _parse(text, date_format)):
        return said
    if not (found := _DATE.search(text)):
        return None
    return next((day for known in _DATE_FORMATS if (day := _parse(found.group(), known))), None)


def side_of(text: str) -> tuple[str, str | None]:
    """A cell without the "CR" or "DR" at its end, and which of the two it was."""
    found = _SIDE.search(text)
    return (text, None) if found is None else (text[: found.start()], found[1].upper())


def amount_of(text: str) -> Decimal | None:
    """The amount that is the whole cell, at the stored places. Brackets mean below zero."""
    number = number_of(text)
    return None if number is None else to_money(number)


def number_of(text: str, places: int = 8) -> Decimal | None:
    """The number that is the whole cell, at most this many places: units and unit prices have more than money."""
    bare = _CURRENCY_MARKS.sub("", text.strip())
    owed = bare.startswith("(") and bare.endswith(")")
    if owed:
        bare = bare[1:-1]
    if _PLAIN_NUMBER.fullmatch(bare):
        bare = bare.replace(",", "")
    elif _COMMA_DECIMAL.fullmatch(bare):
        bare = bare.replace(".", "").replace(",", ".")
    else:
        return None
    number = -Decimal(bare) if owed else Decimal(bare)
    return number if -number.as_tuple().exponent <= places else round(number, places)


def amount_in(text: str) -> Decimal | None:
    """The one number that a cell shows, also beside a label or a date."""
    if (whole := amount_of(text)) is not None:
        return whole
    found = _NUMBER_IN_TEXT.findall(_DATE.sub(" ", text))
    return amount_of(found[0]) if len(found) == 1 else None


def currency_of(word: str | None, said: dict[str, str] | None = None) -> str | None:
    """The ISO 4217 code of a word of the file. `said` is what the model says that the words of the file mean."""
    word = (word or "").strip()
    code = normalize_currency_code((said or {}).get(word) or _CURRENCY_WORDS.get(word) or word)
    return code if code in ISO_4217_CODES else None


def last4(number: str) -> str | None:
    """The last four letters or digits of an account number: all that is kept of it."""
    return re.sub(r"[^A-Za-z0-9]", "", number)[-4:] or None


def account_numbers_in(text: str) -> list[str]:
    """The account numbers that a cell shows, as printed. Each ends in four digits and may be masked."""
    found = _ACCOUNT_NUMBER.findall(_DATE.sub("/", text))
    return [number for number in found if re.search(r"\d{4}$", re.sub(r"[ -]", "", number))]


def account_in(text: str) -> str | None:
    """The last four digits of the last account number that a cell shows."""
    found = account_numbers_in(text)
    return last4(found[-1]) if found else None
