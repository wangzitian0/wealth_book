"""What the pages call what the books hold in codes or in English, in the language of the reply. The words are the
pages' own: `frontend/src/i18n/messages/<language>/names.json`."""

import json
import re
from pathlib import Path

_FILES = Path(__file__).parents[2] / "frontend/src/i18n/messages"
_NAMES = {
    language: json.loads((_FILES / language / "names.json").read_text(encoding="utf-8")) for language in ("en", "zh")
}
_CURRENCY = re.compile(r"(.*?)( \([A-Z]{3}\))?")  # where an account keeps several, its name says which one


class Names:
    def __init__(self, language: str) -> None:
        self._shown = _NAMES[language]
        # The server writes the names that it makes up in English.
        self._named, self._label = (
            {english: self._shown[part][key] for key, english in _NAMES["en"][part].items()}
            for part in ("named", "label")
        )

    def category(self, code: str | None) -> str | None:
        return None if code is None else self._shown["category"][code]

    def categories(self) -> list[str]:
        return list(self._shown["category"].values())

    def account(self, name: str | None) -> str | None:
        """A name that the app gave an account, as the pages say it. A name of the person stays."""
        if name is None:
            return None
        plain, currency = _CURRENCY.fullmatch(name).groups("")
        return self._named.get(plain, plain) + currency

    def labels(self, path: str) -> str:
        """The names of a label and those above it, as the cash flow gives them."""
        return " › ".join(self._label.get(name, name) for name in path.split(" › "))

    def account_type(self, code: str) -> str:
        return self._shown["accountType"][code]

    def account_kind(self, code: str | None) -> str | None:
        """`None` for an account that the books alone have: its name says what it is."""
        return self._shown["accountKind"].get(code)

    def page(self, key: str) -> str:
        return self._shown["nav"][key]
