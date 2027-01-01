"""From a line of a report to what it is made of: its entries, and the rows and files that each one is from."""

from decimal import Decimal
from uuid import UUID

from wealth_book import book, extraction, ledger, portfolio, pricing
from wealth_book.reporting.unstated import UNSTATED


def _typed(of: pricing.Valuation) -> dict:
    basis = "" if of.basis is None else f", {of.basis.replace('_', ' ')}"
    said = {"entry_id": None, "typed": True, "day": of.day, "amount": of.value, "sources": []}
    source = "" if of.source is None else f", from {of.source}"
    document = "" if of.evidence_sha256 is None else f", document {of.evidence_sha256}"
    return said | {"memo": f"{of.name}, typed{basis}{source}{document}"}


def _holding(position: portfolio.Position) -> str:
    units = "" if position.units is None else f", {position.units.normalize():f} units"
    value = ", no value" if position.value is None else ""
    return f"{position.symbol or position.name}{units}{value}"


async def behind(user_id: UUID, line: dict) -> list[dict]:
    """The entries of a line, day by day, each with what it adds to the line in the line's own currency.

    An entry of a movement is from its source row, and from each other file that lists the same movement. Of a line of
    an own account, only from the rows on that account: a transfer has rows on two. A typed one is from the rows that
    it stands for, if any. One of a printed balance is from the file that prints it. A line of
    holdings has no entries: each of its securities is from the file that lists it. A typed value has none either, and
    no file: it is what was typed. Of an added thing, what was added after the day of its value stands beside it.
    """
    typed = [_typed(line["typed"])] if "typed" in line else []
    if "entries" not in line:  # a typed value of its own: nothing else is behind it
        return typed
    held: dict[tuple, tuple[ledger.Entry, Decimal]] = {}  # by `Entry.part`
    for entry, amount in line["entries"]:
        held[entry.part] = entry, amount + held.get(entry.part, (entry, Decimal(0)))[1]
    ids = list({entry.id for entry, _ in held.values()})
    listed = await book.rows_of_transactions(user_id, ids)
    here = await book.rows_of_transactions(user_id, ids, on=line["account_id"]) if "account_id" in line else {}
    of_entry = {}
    for key, (entry, _) in held.items():
        rows = here.get(entry.id) or listed.get(entry.id, [])
        elsewhere = set(listed.get(entry.id, [])) - set(rows)
        first = [] if entry.source_id in elsewhere else [entry.source_id]
        of_entry[key] = [*first, *(row for row in rows if row != entry.source_id)]
    positions = line.get("positions", [])
    ids = {one for of in of_entry.values() for one in of} | {position.file_id for position in positions}
    sources = await extraction.sources(user_id, ids)
    listed_as_held = [
        {
            "entry_id": None,
            "typed": position.file_id is None,
            "day": position.listed_on,
            "memo": _holding(position),
            "amount": position.value or Decimal(0),
            "sources": [sources[position.file_id]] if position.file_id in sources else [],
        }
        for position in positions
    ]
    return (
        typed
        + listed_as_held
        + [
            {
                "entry_id": None if entry.source_id == UNSTATED else entry.id,
                "typed": entry.typed,
                "day": entry.day,
                "memo": entry.memo,
                "amount": amount,
                "sources": [sources[one] for one in of_entry[key] if one in sources],
                "paid_for": line.get("paid_for", {}).get(key, []),
            }
            for key, (entry, amount) in held.items()
        ]
    )
