"""SHA-256 digests, as hex."""

import hashlib
import json
from collections.abc import Callable
from typing import Any


def text_digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def canonical_json_digest(value: object, *, default: Callable[[Any], Any] | None = None) -> str:
    """The digest of the canonical JSON of a value: sorted keys, no spaces."""
    return text_digest(json.dumps(value, sort_keys=True, separators=(",", ":"), default=default))
