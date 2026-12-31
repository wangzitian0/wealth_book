"""What a person typed, each record with where it stands: in the books, waiting for an answer, a draft or voided."""

from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal
from uuid import UUID

from wealth_book import ledger
from wealth_book.book import books, typed
from wealth_book.platform.database import session

# What a person adds as a thing that they have: an account of one of these, with money put on it.
_THINGS = (
    ledger.Nature.PROPERTY,
    ledger.Nature.INVESTMENT_PROPERTY,
    ledger.Nature.OTHER_ASSET,
    ledger.Nature.RECEIVABLE,
)


@dataclass(frozen=True)
class TypedRecord:
    id: UUID  # of the typed entry, or of the noted total
    title: str  # the person's words; "" where they typed none
    accounts: tuple[str, ...]  # the own accounts that it names
    first_day: date
    last_day: date
    added_at: datetime | None  # None: it was never in the books, as a draft
    status: Literal["recorded", "waiting", "draft", "voided"]
    reason: str  # why it waits, as `resolution.Held` says, or why it was voided
    thing: bool  # it puts a thing on an account of its own: `POST /assets`


async def typed_records(user_id: UUID) -> list[TypedRecord]:
    """Every entry and total that a person typed. A total that they deleted is not listed."""
    async with session() as db:
        standing = await typed.hands(db, user_id)
        voided = await typed.hands(db, user_id, voided=True)
        drafts = await typed.hands(db, user_id, drafts=True)
        totals = await typed.totals(db, user_id)
    accounts = {of.id: of for of in await ledger.accounts(user_id)}
    kept = await ledger.first_kept(user_id)
    waiting = {of.transaction_id: of.why for of in await books.waiting(user_id)}
    own = (ledger.AccountType.ASSET, ledger.AccountType.LIABILITY)

    def names(ids: list[UUID]) -> tuple[str, ...]:
        found = [accounts[key] for key in ids if key in accounts]
        return tuple(dict.fromkeys(of.name for of in found if of.type in own))

    found = []
    for hands, status in ((standing, "recorded"), (voided, "voided"), (drafts, "draft")):
        for of in hands:
            thing = any(
                line.direction is ledger.Direction.DEBIT
                and line.account_id in accounts
                and accounts[line.account_id].nature in _THINGS
                for line in of.lines
            )
            waits = status == "recorded" and of.id in waiting
            found.append(
                TypedRecord(
                    of.id,
                    of.memo,
                    names([line.account_id for line in of.lines]),
                    of.day.replace(day=1) if of.month_only else of.day,
                    of.day,
                    kept.get(of.id),
                    "waiting" if waits else status,
                    waiting[of.id] if waits else of.void_reason or "",
                    thing,
                )
            )
    for total in totals:
        added = kept.get(books.total_entry_id(total.id))
        of = TypedRecord(
            total.id, "", names([total.account_id]), total.first_day, total.last_day, added, "recorded", "", False
        )
        found.append(of)
    return found
