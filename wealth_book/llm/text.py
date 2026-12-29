"""Text that goes into a prompt, and JSON that comes out of a reply."""

import json
import re
import unicodedata
from decimal import Decimal

USER_TEXT_LIMIT = 80
_NUMBER_DIGITS = 7  # a run of so many digits is taken for the number of an account or a card
# A day, also with its time, is not such a number.
_DAY = re.compile(
    r"(?<![\d-])(?:\d{4}-\d{1,2}-\d{1,2}|\d{1,2}-\d{1,2}-\d{2,4})(?![\d-])"
    r"|(?<!\d)20\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])(?:\d{4}|\d{6})?(?!\d)"
)
_DIGITS = re.compile(r"\d(?:[ -]?\d)*")  # alone or in groups


def _mask_email(word: str) -> str:
    """A word with an `@` after its start, then a `.` with something on both sides, is an e-mail address."""
    at, dot = word.find("@", 1), word.rfind(".", 0, -1)
    return "<EMAIL>" if 0 < at < dot - 1 else word


def _mask_numbers(text: str) -> str:
    """Each long run of digits with all but its last four as `x`: `6200 0000 1234 9921` is `xxxx xxxx xxxx 9921`."""
    without_days = _DAY.sub(lambda day: "#" * len(day[0]), text)
    pieces, kept = [], 0
    for found in _DIGITS.finditer(without_days):
        start, end = found.span()
        if text[end : end + 1] == "." and text[end + 1 : end + 2].isdigit():
            end = without_days.rfind(" ", start, end)  # the last group is the whole part of an amount that follows
        number = text[start:end] if end > start else ""
        if (digits := sum(char.isdigit() for char in number)) >= _NUMBER_DIGITS:
            pieces += [text[kept:start], re.sub(r"\d", "x", number, count=digits - 4)]
            kept = end
    return "".join([*pieces, text[kept:]])


def clean_user_text(value: object, limit: int = USER_TEXT_LIMIT) -> str:
    """Text of a person or of a file, as data: one line, no control character, no e-mail address, no whole account or
    card number, `limit` characters.
    """
    printable = "".join(" " if unicodedata.category(char).startswith("C") else char for char in str(value))
    # Masked before it is cut, and after the spaces are one: what is left of a number is masked too.
    return _mask_numbers(" ".join(map(_mask_email, printable.split())))[:limit]


def json_objects(reply: str) -> list[dict]:
    """Every whole JSON object in a reply, in order, also with words around them or with the outer brackets lost.

    A number with a fraction is a `Decimal`: an amount is never a `float`.
    """
    found, at, decoder = [], 0, json.JSONDecoder(parse_float=Decimal)
    while (at := reply.find("{", at)) >= 0:
        try:
            value, at = decoder.raw_decode(reply, at)
        except ValueError:
            at += 1
            continue
        found.append(value)
    return found
