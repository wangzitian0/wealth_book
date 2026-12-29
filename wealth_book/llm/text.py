"""Text that goes into a prompt, and JSON that comes out of a reply."""

import json
import unicodedata
from decimal import Decimal

USER_TEXT_LIMIT = 80


def _mask_email(word: str) -> str:
    """A word with an `@` after its start, then a `.` with something on both sides, is an e-mail address."""
    at, dot = word.find("@", 1), word.rfind(".", 0, -1)
    return "<EMAIL>" if 0 < at < dot - 1 else word


def clean_user_text(value: object, limit: int = USER_TEXT_LIMIT) -> str:
    """Text of a person or of a file, as data: one line, no control character, no e-mail address, `limit` characters."""
    printable = "".join(" " if unicodedata.category(char).startswith("C") else char for char in str(value))
    return " ".join(map(_mask_email, printable.split()))[:limit]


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
