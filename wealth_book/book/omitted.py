"""A balance of a number that a later statement of the number does not list.

A number that keeps one balance has nothing to leave out, and an export of one balance says nothing of the others.
A balance that is listed again later is not asked about; where it was closed in between, that holds.

Where that statement prints a total over the whole number, the total says whether the balance is still there. Else its
last balance is carried, and a person is asked once: still there, or closed. Closed, it is nothing from the end of that
statement: money of its amount that reached another own account meanwhile is a transfer from it, and where there is
none, the money is unexplained.
"""

from collections import Counter, defaultdict
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta
from decimal import Decimal
from itertools import pairwise
from uuid import UUID, uuid5

from wealth_book.book.accounts import Listing, Printed
from wealth_book.book.categories import Category
from wealth_book.book.resolution import NAMESPACE, Event, Row


@dataclass(frozen=True)
class Omitted:
    account_id: UUID
    currency: str
    balance: Decimal  # what the last statement that lists it says that it holds
    listed_until: date  # the last day of that statement
    statement: Listing  # of the first later statement of the number that leaves it out
    state: str  # "ask", "still" or "closed"
    by_total: bool  # the total of that statement says the state, and no person does


def closed_id(account_id: UUID, listed_until: date) -> UUID:
    """Of the movement that a closed balance left by: no row of a file."""
    return uuid5(NAMESPACE, f"{account_id} closed {listed_until}")


def _by_total(shown: Sequence[Listing], gone: Sequence[Listing]) -> str | None:
    total, currency = next(((of.total, of.total_currency) for of in shown if of.total is not None), (None, None))
    if total is None or {of.currency for of in (*shown, *gone)} != {currency}:
        return None  # a total over several currencies is at rates of the bank's own
    rest = total - sum(of.printed.closing for of in shown)
    if not rest:
        return "closed"
    return "still" if rest == sum(of.printed.closing for of in gone) else None


def omitted(own: Mapping[UUID, tuple[object, Sequence[Listing]]], said: Mapping[UUID, str]) -> list[Omitted]:
    """`own`: by account, the number that it is of and what files show of it. `said`: what a person answered."""
    statements: defaultdict[object, defaultdict[UUID, list[tuple[UUID, Listing]]]]
    statements = defaultdict(lambda: defaultdict(list))
    balances_of = Counter(holder for holder, _ in own.values())
    several = sorted(account_id for account_id, (holder, _) in own.items() if balances_of[holder] > 1)
    for account_id in several:
        holder, listings = own[account_id]
        for of in listings:
            if of.printed and not of.export:
                statements[holder][of.file_id].append((account_id, of))
    # By the number and the first statement that leaves them out: the balances, each with whether it comes back later.
    left_out: defaultdict[tuple[object, UUID], list[tuple[UUID, Listing, bool]]] = defaultdict(list)
    for account_id in several:
        holder, listings = own[account_id]
        printed = sorted(
            (of for of in listings if of.printed), key=lambda of: (of.printed.end, of.printed.start, of.order)
        )
        without = sorted(
            (max(of.printed.end for _, of in shown), str(file_id), file_id)
            for file_id, shown in statements[holder].items()
            if account_id not in {other for other, _ in shown}
        )
        for last, back in pairwise([*printed, None]):  # each balance that it prints, with the next one
            after = next((of for of in without if of[0] > last.printed.end), None)
            if last.printed.closing and after and (back is None or after[0] < back.printed.end):
                left_out[holder, after[2]].append((account_id, last, back is not None))
    found = []
    for (holder, file_id), gone in left_out.items():
        shown = [of for _, of in statements[holder][file_id]]
        statement = max(shown, key=lambda of: (of.printed.end, of.currency, str(of.reading_account_id)))
        judged = _by_total(shown, [of for _, of, _ in gone])
        for account_id, last, back in gone:
            state = judged or said.get(account_id, "ask")
            if back and state != "closed":
                continue  # it is there again: nothing is carried that was not listed
            balance, until = last.printed.closing, last.printed.end
            found.append(Omitted(account_id, last.currency, balance, until, statement, state, judged is not None))
    return found


def closed_out(
    gone: Sequence[Omitted],
    events: Sequence[Event],
    printed: Mapping[UUID, Sequence[Listing]],
    taken: Collection[UUID],  # the events that something else stands for already
) -> tuple[dict[UUID, list[Listing]], list[Event]]:
    """What the books take for the closed balances: the listings with one more for each, which ends it at nothing, and
    for each whose money reached another own account the movement that it left by, paired with that arrival."""
    found = {key: list(listings) for key, listings in printed.items()}
    left = []
    for of in gone:
        if of.state != "closed":
            continue
        day = of.statement.printed.end
        start = min(of.listed_until + timedelta(days=1), day)
        last = next(one for one in found[of.account_id] if one.printed and one.printed.end == of.listed_until)
        found[of.account_id].append(
            replace(
                last,
                file_id=of.statement.file_id,
                reading_account_id=of.statement.reading_account_id,
                order=of.statement.order,
                rows=(),
                printed=Printed(start, day, of.balance, Decimal(0)),
                closes=True,
            )
        )
        arrived = min(
            (
                event
                for event in events
                if event.other is None
                and not event.void
                and event.id not in taken
                and event.first.money_in
                and event.first.account_id != of.account_id
                and (event.first.currency, event.first.amount) == (of.currency, of.balance)
                and of.listed_until < event.first.on <= day
            ),
            key=lambda event: (event.first.on, str(event.id)),
            default=None,
        )
        if arrived is None:
            continue
        row = Row(
            id=closed_id(of.account_id, of.listed_until),
            file_id=of.statement.file_id,
            reading_account_id=of.statement.reading_account_id,
            on=arrived.first.on,
            money_in=False,
            amount=of.balance,
            currency=of.currency,
            text="Closed balance",
            position=0,
            account_id=of.account_id,
        )
        left.append(Event(row.id, [row], category=Category.TRANSFER, other=arrived))
        arrived.other = left[-1]
    return found, left
