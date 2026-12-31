"""`/records`: everything that was put in, the files and what was typed, in one list."""

import sys
from datetime import date, datetime
from typing import Literal
from uuid import NAMESPACE_URL, UUID, uuid5

from fastapi import APIRouter
from pydantic import BaseModel

from wealth_book import book, extraction, ledger, portfolio, pricing
from wealth_book.api.deps import CurrentUser
from wealth_book.platform import users
from wealth_book.platform.database import session
from wealth_book.portfolio.added import trade_times

router = APIRouter(tags=["records"])

State = Literal["working", "to_do", "done"]
Status = Literal["queued", "reading", "ask", "fail", "gap", "done", "recorded", "waiting", "draft", "voided"]

_STATES: dict[str, State] = {
    "queued": "working",
    "reading": "working",
    "ask": "to_do",
    "fail": "to_do",
    "gap": "to_do",
    "waiting": "to_do",
    "draft": "to_do",
    "done": "done",
    "recorded": "done",
    "voided": "done",  # it counts nowhere and asks nothing
}


class Record(BaseModel):
    kind: Literal["file", "note", "price", "asset", "trade"]
    id: UUID  # of the file, the typed entry or total, the valuation or the trade; of a price or rate, one of its own
    title: str  # the name of a file, the words of a note, the thing that a price is of; "" where nothing names it
    accounts: list[str]
    first_day: date | None  # None: not known, as of a file that is not read yet
    last_day: date | None
    added_at: datetime | None  # None: no time was kept, as of a price, a rate, a value or a draft
    state: State
    status: Status
    # Of a file that failed, why; of one that asks, what; of a note that waits or was voided, why.
    reason: str
    rows: int  # that a file lists; 1 of what was typed


class RecordList(BaseModel):
    items: list[Record]


def _record(kind: str, key: UUID, title: str, accounts, days: tuple, added: datetime | None, status: str, **more):
    first, last = days
    said = {"reason": "", "rows": 1} | more
    return Record(
        kind=kind,
        id=key,
        title=title,
        accounts=list(accounts),
        first_day=first,
        last_day=last,
        added_at=added,
        state=_STATES[status],
        status=status,
        **said,
    )


async def _files(user_id: UUID) -> list[Record]:
    found = await extraction.list_files(user_id, limit=sys.maxsize, offset=0)
    booked, asked = await book.booked_files(user_id), await book.questions(user_id)
    rows = await extraction.row_counts(user_id)
    headers = await extraction.headers(user_id)
    names = {of.id: of.name for of in await ledger.accounts(user_id)}
    of_accounts = await book.files_of_accounts(user_id)
    records = []
    for file in found:
        mine = [of for of in headers if of.file_id == file.id]
        accounts = [names[key] for key, files in of_accounts.items() if file.id in files and key in names]
        if not accounts:  # not in the books: what the file prints of its account
            printed = (" ".join(filter(None, (of.institution, of.account))) for of in mine)
            accounts = [of for of in dict.fromkeys(printed) if of]
        reason = file.reason or ""
        if file.stage is extraction.Stage.UPLOADED:
            status = "queued"
        elif file.stage is extraction.Stage.READING:
            status = "reading"
        elif file.stage is extraction.Stage.FAILED:
            status = "ask" if file.locked else "fail"
        elif questions := asked.get(file.id):
            status, reason = "ask", ",".join(questions)
        elif file.id not in booked:
            status = "reading"
        else:
            status = "gap" if any(check.difference for of in mine for check in of.checks) else "done"
        first = min((of.start for of in mine if of.start), default=None)
        last = max((of.end for of in mine if of.end), default=None)
        records.append(
            _record(
                "file",
                file.id,
                file.name,
                accounts,
                (first, last),
                file.uploaded_at,
                status,
                reason=reason,
                rows=rows.get(file.id, 0),
            )
        )
    return records


async def _typed(user_id: UUID) -> list[Record]:
    """Notes, things that were added and trades. A trade and the entry that moves its money are one record."""
    typed = {of.id: of for of in await book.typed_records(user_id)}
    times = await trade_times(user_id)
    records = []
    for trade in await portfolio.load_trades(user_id):
        money = typed.pop(trade.entry_id, None)
        days = (trade.day, trade.day)
        records.append(
            _record(
                "trade",
                trade.id,
                trade.symbol,
                money.accounts if money else (),
                days,
                times.get(trade.id),
                "waiting" if money and money.status == "waiting" else "recorded",
                reason=money.reason if money and money.status == "waiting" else "",
            )
        )
    for of in typed.values():
        kind, days = "asset" if of.thing else "note", (of.first_day, of.last_day)
        records.append(_record(kind, of.id, of.title, of.accounts, days, of.added_at, of.status, reason=of.reason))
    return records


async def _prices(user_id: UUID) -> list[Record]:
    """The values, prices and rates that the person stated: what was fetched is no record of theirs."""
    async with session() as db:
        base = (await users.settings_of(db, user_id)).base_currency
        values = await pricing.stated_valuations(db, user_id)
        prices = [of for of in await pricing.stored_prices(db, user_id) if of.stated]
        closes = await pricing.stored_closes(db, user_id, base)
    said = [(of.id, of.name, of.day) for of in values]
    stated = [(of.symbol, of.day) for of in prices]
    stated += [(currency, day) for currency, days in closes.items() for day, close in days.items() if close.stated]
    said += [(uuid5(NAMESPACE_URL, f"{user_id} {of} {day}"), of, day) for of, day in stated]
    return [_record("price", key, name, (), (day, day), None, "recorded") for key, name, day in said]


@router.get("/records", response_model=RecordList)
async def records(
    user_id: CurrentUser,
    order: Literal["period", "added"] = "period",
    state: State | None = None,
):
    """Everything that was put in. `order`: the latest days first, those with none before all; or the latest added
    first, those of no known time last."""
    found = [*await _files(user_id), *await _typed(user_id), *await _prices(user_id)]
    if state:
        found = [of for of in found if of.state == state]
    found.sort(key=lambda of: (of.added_at.timestamp() if of.added_at else 0, of.title), reverse=True)
    if order == "period":
        found.sort(key=lambda of: of.kind != "file")
        found.sort(key=lambda of: of.last_day or date.max, reverse=True)
    return RecordList(items=found)
