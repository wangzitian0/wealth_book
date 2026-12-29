"""Text that goes into a prompt, and JSON that comes out of a reply."""

import json
import re
import unicodedata

USER_TEXT_LIMIT = 80
_EMAIL = re.compile(r"\S+@\S+\.\S+")


def clean_user_text(value: object) -> str:
    """Text of a person or of a file, as data: one line, no control character, no e-mail address, 80 characters."""
    printable = "".join(" " if unicodedata.category(char).startswith("C") else char for char in str(value))
    return _EMAIL.sub("<EMAIL>", " ".join(printable.split()))[:USER_TEXT_LIMIT]


def json_objects(reply: str) -> list[dict]:
    """Every whole JSON object in a reply, in order, also with words around them or with the outer brackets lost."""
    found, at, decoder = [], 0, json.JSONDecoder()
    while (at := reply.find("{", at)) >= 0:
        try:
            value, at = decoder.raw_decode(reply, at)
        except ValueError:
            at += 1
            continue
        found.append(value)
    return found
