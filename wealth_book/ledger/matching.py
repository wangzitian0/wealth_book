"""Which stored transaction each entry that was just worked out is, by what the two rest on.

The books are worked out from all rows again each time, and what is worked out has no memory. An entry is the stored
transaction with which it shares the most, taken in this order: a row; what a row says of a file, word for word; the id
that its content gives; all but one of what a row says, or the line of a file with one of its figures. So a transaction
stays the same when a second file words it otherwise, when a file is read again, and when a second reading gets a figure
right. What a person typed is the record that they made, and is known by its id alone.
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
    text: str = ""  # of a row, as it was read


@dataclass(frozen=True)
class Candidate:
    """What matching needs of an entry or of a stored transaction."""

    id: UUID  # of an entry: the one that its content gives; of a stored transaction: its own
    derived_id: UUID  # the id that the content of its latest version gave
    evidence: Sequence[Evidence]
    live: bool = True  # False: the books had no such transaction the last time
    typed: bool = False  # a person typed it


def _words(of: Evidence) -> tuple:
    return of.kind, of.file_id, of.currency, of.day, of.money_in, of.amount.normalize(), of.text


def _near(of: Evidence) -> list[tuple]:
    """What two readings of one line still share when one thing of it was read otherwise."""
    at = (of.kind, of.file_id, of.currency)
    if of.position is None:  # a printed balance: a file has one of each kind for each currency
        return [at]
    amount = of.amount.normalize()
    return [
        (*at, "but the amount", of.day, of.money_in, of.text),
        (*at, "but the day", of.money_in, amount, of.text),
        (*at, "but the text", of.day, of.money_in, amount),
        (*at, "the line and its day", of.position, of.day, of.money_in),
        (*at, "the line and its amount", of.position, of.money_in, amount),
    ]


_ROWS, _WORDS, _DERIVED, _NEAR = range(4)


def _shared(of: Candidate, tier: int) -> set:
    if tier == _DERIVED:
        return {of.derived_id}
    if of.typed:
        return set()
    if tier == _ROWS:
        return {one.row_id for one in of.evidence if one.row_id is not None}
    if tier == _WORDS:
        return {_words(one) for one in of.evidence}
    return {key for one in of.evidence for key in _near(one)}


def match(new: Sequence[Candidate], stored: Sequence[Candidate]) -> dict[UUID, UUID]:
    """The stored transaction of each new entry that has one, by the id of the entry. Each is taken once.

    A transaction that the books no longer had is taken up again only by the id that its content gives, after every
    live one has had its chance.
    """
    found: dict[UUID, UUID] = {}
    taken: set[UUID] = set()
    # One whose content gave this id before, and that the entry still rests on a row of, is that one, whatever else the
    # entry has taken in: a transaction that others were put into keeps its own id.
    gave = {of.derived_id: of for of in stored if of.live and not of.typed}
    for entry in new:
        if (of := gave.get(entry.id)) and of.id not in taken and _shared(entry, _ROWS) & _shared(of, _ROWS):
            found[entry.id] = of.id
            taken.add(of.id)
    passes = [(True, tier) for tier in (_ROWS, _WORDS, _DERIVED, _NEAR)] + [(False, _DERIVED)]
    for live, tier in passes:
        by_key: defaultdict[object, list[int]] = defaultdict(list)
        for place, of in enumerate(stored):
            if of.live is live and of.id not in taken:
                for key in _shared(of, tier):
                    by_key[key].append(place)
        pairs: defaultdict[tuple[int, int], int] = defaultdict(int)
        for at, entry in enumerate(new):
            if entry.id not in found:
                for key in _shared(entry, tier):
                    for place in by_key.get(key, ()):
                        pairs[at, place] += 1
        # The most shared first; of two that share as much, the one whose content gave this id.
        ranked = sorted(pairs, key=lambda pair: (-pairs[pair], new[pair[0]].id != stored[pair[1]].derived_id, pair))
        for at, place in ranked:
            entry, of = new[at], stored[place]
            if entry.id not in found and of.id not in taken:
                found[entry.id] = of.id
                taken.add(of.id)
    return found
