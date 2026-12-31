"""All that is stored of one user, as one ZIP: the rows of each table that are theirs as JSON, and the files that the
caller names. A table is read when its rows are the user's own, or hang on rows that are: a new table is in without
a word here, and one whose owner cannot be told stops the export."""

import json
import tempfile
import zipfile
from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from typing import IO
from uuid import UUID

from sqlalchemy import ColumnElement, Table, select

from wealth_book.platform import files as store
from wealth_book.platform.database import Base, session
from wealth_book.platform.users import get_user

# What signs a person in is not their data to carry: the password hash, the keys and the tokens of other services.
_SIGN_IN = frozenset({"users", "api_keys", "oauth_accounts"})
_IN_MEMORY = 16 * 1024 * 1024  # a larger export goes to a file that is gone when it is closed


def _theirs(table: Table, user_id: UUID) -> ColumnElement[bool]:
    """Which rows of the table are of the user."""
    if "user_id" in table.c:
        return table.c.user_id == user_id
    for key in sorted(table.foreign_keys, key=lambda key: key.parent.name):
        parent = key.column.table
        return key.parent.in_(select(key.column).where(_theirs(parent, user_id)))
    raise RuntimeError(f"nothing says whose the rows of {table.name} are")


def _plain(value: object) -> str:
    """What JSON has no type for, as text. Money stays exact."""
    if isinstance(value, Decimal):
        return f"{value:f}"
    if isinstance(value, date):  # a moment too
        return value.isoformat()
    if isinstance(value, UUID):
        return str(value)
    raise TypeError(f"no text for {type(value).__name__}")


def _written(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, indent=1, default=_plain)


async def archive(user_id: UUID, blobs: Sequence[tuple[str, str]]) -> IO[bytes]:
    """The ZIP, at its start. `blobs`: each stored file of the user to put in, by the name that it has in the ZIP and
    its key in the file store. Close it when it is sent."""
    out = tempfile.SpooledTemporaryFile(max_size=_IN_MEMORY)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as made:
        async with session() as db:
            user = await get_user(db, user_id)
            said = {"email": user.email, "name": user.name, "base_currency": user.base_currency}
            made.writestr("settings.json", _written({**said, "settings": user.settings}))
            for table in Base.metadata.sorted_tables:
                if table.name not in _SIGN_IN:
                    found = await db.execute(select(table).where(_theirs(table, user_id)))
                    made.writestr(f"data/{table.name}.json", _written([dict(row._mapping) for row in found]))
        for name, key in blobs:  # no transaction is open while the store is called
            made.writestr(name, await store.get(key))
    out.seek(0)
    return out
