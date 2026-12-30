"""Secrets of the chat, masked by code: passwords, PINs, keys, and card and account numbers, in a question before it is
kept or sent to the model, and in the reply as it is streamed. The patterns are those of the app before this one.
Amounts and days stay."""

import re

_MASK = "[REDACTED]"
# What a match keeps: the words that say what the secret is.
_PATTERNS = (
    (re.compile(r"(?i)(\bBearer\s+)[A-Za-z0-9._~+/=-]{8,}"), rf"\1{_MASK}"),
    (re.compile(r"(?i)(\bapi[-_]?key\b\s*(?:is|=|:)\s*)\S+"), rf"\1{_MASK}"),
    (re.compile(r"\bsk[-_][A-Za-z0-9_-]{8,}\b"), _MASK),
    # 12 or more digits in a row, or the groups of a card with one separator throughout: two days written as
    # `20260301-20260331` are not one.
    (
        re.compile(r"(?<!\d)(?:\d{12,}|\d{4}([ -])\d{4}\1\d{4}\1\d{4}|\d{4}([ -])\d{6}\2\d{5})(?!\d)"),
        _MASK,
    ),
    (re.compile(r"(?i)(\b(?:pin(?:\s+code)?|otp|cvv2?|cvc2?)\b(?:\s*(?:is|=|:)\s*|\s+))\d{3,8}\b"), rf"\1{_MASK}"),
    (re.compile(r"(?i)(\b(?:password|passcode|passphrase|passwd)\b\s*(?:is|=|:)\s*)\S+"), rf"\1{_MASK}"),
)
# The end of a reply that waits for more of it: longer than any label with its secret before the two can be told apart.
_HELD = 64


def redact(text: str) -> str:
    for pattern, mask in _PATTERNS:
        text = pattern.sub(mask, text)
    return text


class StreamRedactor:
    """The same for a reply that comes in pieces: no secret leaves in two parts, each of which looks like none."""

    def __init__(self) -> None:
        self._waiting = ""

    def process(self, piece: str) -> str:
        """What of the reply can be shown now."""
        text = self._waiting + piece
        cut = len(text) - _HELD
        if cut <= 0:
            self._waiting = text
            return ""
        # What lies over the cut stays whole for later, also when that uncovers another one that does.
        while True:
            over = [
                match.start()
                for pattern, _ in _PATTERNS
                for match in pattern.finditer(text)
                if match.start() < cut < match.end()
            ]
            if not over:
                break
            cut = min(over)
        self._waiting = text[cut:]
        return redact(text[:cut])

    def flush(self) -> str:
        """The rest, when no more comes."""
        rest, self._waiting = self._waiting, ""
        return redact(rest)
