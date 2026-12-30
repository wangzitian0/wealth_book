"""Which stored transaction each entry that was just worked out is, by what the two rest on.

The books are worked out from all rows again each time, and what is worked out has no memory. An entry is the stored
transaction with which it shares the most, taken in this order: the id that the content of the entry gives, a row, what
a row says of a file, and its place in a file. So a transaction stays the same when a second file words it otherwise,
when a file is read again, and when a second reading gets a figure right.
"""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID


@dataclass(frozen=True)
class Evidence:
    """One thing that a transaction rests on: a row of a file, or a balance that a file prints."""

    kind: str  # "row", or what a printed balance makes
    file_id: UUID
    day: date
    money_in: bool
    amount: Decimal
    currency: str
    row_id: UUID | None = None
    position: int | None = None
    counted: bool = True  # False: it lists money that something else counts


@dataclass(frozen=True)
class Candidate:
    """What matching needs of an entry or of a stored transaction."""

    id: UUID  # of an entry: the one that its content gives; of a stored transaction: its own
    derived_id: UUID  # the id that the content of its latest version gave
    evidence: Sequence[Evidence]
    live: bool = True  # False: the books had no such transaction the last time


def _keys(of: Evidence) -> tuple[object, object, object]:
    """By the row, by what the row says and by its place."""
    says = (of.kind, of.file_id, of.day, of.money_in, of.amount.normalize(), of.currency)
    place = (of.kind, of.file_id, of.currency if of.position is None else of.position)
    return of.row_id, says, place


def _tiers(of: Candidate):
    yield {of.derived_id}
    for level in range(3):
        yield {key for key in (_keys(one)[level] for one in of.evidence) if key is not None}


def match(new: Sequence[Candidate], stored: Sequence[Candidate]) -> dict[UUID, UUID]:
    """The stored transaction of each new entry that has one, by the id of the entry. Each is taken once.

    A transaction that the books no longer had is taken up again only by the id that its content gives, after every
    live one has had its chance.
    """
    found: dict[UUID, UUID] = {}
    taken: set[UUID] = set()
    passes = [(True, tier) for tier in range(4)] + [(False, 0)]
    for live, tier in passes:
        by_key: defaultdict[object, list[int]] = defaultdict(list)
        for place, of in enumerate(stored):
            if of.live is live and of.id not in taken:
                for key in list(_tiers(of))[tier]:
                    by_key[key].append(place)
        pairs: defaultdict[tuple[int, int], int] = defaultdict(int)
        for at, entry in enumerate(new):
            if entry.id not in found:
                for key in list(_tiers(entry))[tier]:
                    for place in by_key.get(key, ()):
                        pairs[at, place] += 1
        for (at, place), _ in sorted(pairs.items(), key=lambda pair: (-pair[1], pair[0])):
            entry, of = new[at], stored[place]
            if entry.id not in found and of.id not in taken:
                found[entry.id] = of.id
                taken.add(of.id)
    return found
