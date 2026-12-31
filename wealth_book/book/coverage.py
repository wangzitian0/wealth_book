"""What the files cover of each own account: the months that they hold, the days that two of them both show, the days
that none of them does, how old the latest one is and the balance that it ends with. All of it follows from the files
and is worked out when asked.
"""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select

from wealth_book import extraction, ledger
from wealth_book.book.balances import left_out
from wealth_book.book.books import FileAccountRow, read_of
from wealth_book.platform.database import session

# A monthly statement comes within this many days of the end of its month.
STALE_AFTER_DAYS = 45
_DAY = timedelta(days=1)


@dataclass(frozen=True)
class Shown:
    """What one file shows of one account in one currency."""

    start: date
    end: date
    opening: Decimal | None = None  # the balances at those days, printed or worked back from the running ones
    closing: Decimal | None = None
    # A list of holdings alone, of one day: it says what is held then, and covers no stretch of days.
    snapshot: bool = False


@dataclass(frozen=True)
class Span:
    start: date
    end: date


@dataclass(frozen=True)
class Coverage:
    account_id: UUID
    name: str
    currency: str
    months: tuple[str, ...]  # "2026-01": those of which a file holds a day
    missing: tuple[str, ...]  # those of which none does, between the first and the last one held
    gaps: tuple[Span, ...]
    overlaps: tuple[Span, ...]
    latest: date
    days_old: int
    stale: bool
    balance: Decimal | None  # what the latest file says the account ends with: none where it says none
    institution: str | None = None  # of the latest file that names one
    number_ending: str | None = None  # the last four of the account's number, likewise
    # The last day that a statement is expected for: of a balance that is at zero, or closed. None: still expected.
    ended: date | None = None


def _months(span: Span) -> list[str]:
    first, last = (of.year * 12 + of.month - 1 for of in (span.start, span.end))
    return [f"{of // 12}-{of % 12 + 1:02d}" for of in range(first, last + 1)]


def _same(closing: Decimal | None, opening: Decimal | None) -> bool:
    return closing is not None and closing == opening


def _joined(spans: list[Span]) -> tuple[Span, ...]:
    found: list[Span] = []
    for span in sorted(spans, key=lambda of: (of.start, of.end)):
        if found and span.start <= found[-1].end + _DAY:
            found[-1] = Span(found[-1].start, max(found[-1].end, span.end))
        else:
            found.append(span)
    return tuple(found)


def _covered(files: Sequence[Shown]) -> tuple[list[Span], tuple[Span, ...], tuple[Span, ...]]:
    """The stretches of days that are held, those that are not, and those that two files both show."""
    stretches = sorted((of for of in files if not of.snapshot), key=lambda of: (of.start, of.end))
    held = [Span(of.start, of.end) for of in files]
    gaps, overlaps = [], []
    reach = stretches[0] if stretches else None  # of the files so far, the one that ends last
    for file in stretches[1:]:
        if file.start > reach.end + _DAY:
            between = Span(reach.end + _DAY, file.start - _DAY)
            # Where one file ends with the balance that the next opens with, no money moved: nothing is lacking.
            (held if _same(reach.closing, file.opening) else gaps).append(between)
        # A bank may open a statement on the day that the one before it ends, with its closing balance.
        elif file.start <= reach.end and not (file.start == reach.end and _same(reach.closing, file.opening)):
            overlaps.append(Span(file.start, min(reach.end, file.end)))
        if file.end > reach.end:
            reach = file
    return held, tuple(gaps), _joined(overlaps)


def _of_account(account: ledger.Account, files: Sequence[Shown], on: date, named: tuple) -> Coverage:
    held, gaps, overlaps = _covered(files)
    months = sorted({month for span in held for month in _months(span)})
    latest = max(of.end for of in files)
    between = _months(Span(min(of.start for of in held), latest))
    closings = [of.closing for of in files if of.end == latest and of.closing is not None]
    return Coverage(
        account_id=account.id,
        name=account.name,
        currency=account.currency,
        months=tuple(months),
        missing=tuple(month for month in between if month not in months),
        gaps=gaps,
        overlaps=overlaps,
        latest=latest,
        days_old=(on - latest).days,
        stale=(on - latest).days > STALE_AFTER_DAYS,
        balance=closings[-1] if closings else None,
        institution=named[0],
        number_ending=named[1],
    )


async def coverage(user_id: UUID, on: date) -> list[Coverage]:
    """The coverage of each account that files are of, by name, with the age of each as it is on the day `on`. A
    receipt is no statement, and covers nothing."""
    headers = await extraction.headers(user_id)
    async with session() as db:
        query = select(FileAccountRow).where(FileAccountRow.user_id == user_id)
        of_listing = {(of.reading_account_id, of.currency): of.account_id for of in await db.scalars(query)}
    read = read_of(headers, await extraction.rows(user_id, limit=None, offset=0))
    days = {header.account_id: (header.start, header.end) for header in headers}
    files: defaultdict[UUID, list[Shown]] = defaultdict(list)
    said = {header.account_id: header for header in sorted(headers, key=lambda of: of.end or date.min)}
    named: defaultdict[UUID, dict] = defaultdict(dict)  # the reading accounts of each account, the latest last
    for listing in read.listings:
        key = (listing.reading_account_id, listing.currency)
        start, end = days[listing.reading_account_id]
        if listing.receipt or key not in of_listing or start is None or end is None:
            continue
        printed = listing.printed
        named[of_listing[key]][listing.reading_account_id] = said[listing.reading_account_id]
        files[of_listing[key]].append(
            Shown(
                start,
                end,
                printed.opening if printed else None,
                printed.closing if printed else None,
                snapshot=listing.holds and not listing.rows and printed is None and start == end,
            )
        )
    accounts = [account for account in await ledger.accounts(user_id) if account.id in files]
    gone = await left_out(user_id)
    found = []
    for account in accounts:
        of = _of_account(account, files[account.id], on, _named(named[account.id].values()))
        ended = of.latest if of.balance == 0 else None
        left = gone.get(account.id)
        if left and left.state == "closed" and of.latest <= left.listed_until:
            ended = left.listed_until
        found.append(replace(of, ended=ended))
    return found


def _named(headers) -> tuple[str | None, str | None]:
    """The institution and the last four of the number, each as the latest file that says it says it."""
    latest = sorted(headers, key=lambda of: of.end or date.min, reverse=True)
    return (
        next((of.institution for of in latest if of.institution), None),
        next((of.account for of in latest if of.account), None),
    )
