"""`/reports/.../export`: one report of a period, or of a day, as CSV: the table that a package is exported as.
`/export`: all that is stored of the user, as a ZIP."""

from collections.abc import Iterator
from datetime import date
from typing import IO

from fastapi import APIRouter, Response
from fastapi.responses import StreamingResponse

from wealth_book import book, extraction, reporting
from wealth_book.api.deps import CurrentUser
from wealth_book.api.reports import OneSide, Tags, ViewCurrency
from wealth_book.platform import takeout

router = APIRouter(prefix="/reports", tags=["reports"])
takeout_router = APIRouter(tags=["export"])

_CSV = {"response_class": Response, "responses": {200: {"content": {"text/csv": {}}}}}


async def _csv(user_id: CurrentUser, statement: str, report: dict, days: str) -> Response:
    content = await reporting.report_csv(user_id, statement, report)
    name = f"{statement.replace('_', '-')}-{days}-{report['currency']}.csv"
    headers = {"Content-Disposition": f'attachment; filename="{name}"', "X-Content-Type-Options": "nosniff"}
    return Response(content, media_type="text/csv; charset=utf-8", headers=headers)


@router.get("/balance-sheet/export", **_CSV)
async def balance_sheet(
    user_id: CurrentUser, as_of_date: date | None = None, view: ViewCurrency = None, include_restricted: bool = True
):
    day = as_of_date or date.today()
    report = reporting.balance_sheet(await reporting.books_for(user_id, day, view=view), day, include_restricted)
    return await _csv(user_id, "balance_sheet", report, f"{day}")


@router.get("/income-statement/export", **_CSV)
async def income_statement(
    user_id: CurrentUser,
    start_date: date | None = None,
    end_date: date | None = None,
    view: ViewCurrency = None,
    account_type: OneSide = None,
    tags: Tags = None,
):
    start, end = reporting.period_of(start_date, end_date)
    books = await reporting.books_for(user_id, end, start, view=view)
    report = reporting.income_statement(books, start, end, account_type, tags or ())
    return await _csv(user_id, "income_statement", report, f"{start}-to-{end}")


@router.get("/cash-flow/export", **_CSV)
async def cash_flow(
    user_id: CurrentUser, start_date: date | None = None, end_date: date | None = None, view: ViewCurrency = None
):
    start, end = reporting.period_of(start_date, end_date)
    report = reporting.cash_flow(await reporting.books_for(user_id, end, start, view=view), start, end)
    return await _csv(user_id, "cash_flow", report, f"{start}-to-{end}")


def _in_pieces(made: IO[bytes]) -> Iterator[bytes]:
    with made:
        while piece := made.read(64 * 1024):
            yield piece


@takeout_router.get("/export", response_class=Response, responses={200: {"content": {"application/zip": {}}}})
async def everything(user_id: CurrentUser) -> StreamingResponse:
    """The rows of each table that are the user's, the files that they uploaded and the photos that they added."""
    blobs = [*await extraction.stored_files(user_id), *await book.stored_photos(user_id)]
    made = await takeout.archive(user_id, blobs)
    name = f"wealth_book-{date.today()}.zip"
    headers = {"Content-Disposition": f'attachment; filename="{name}"', "X-Content-Type-Options": "nosniff"}
    return StreamingResponse(_in_pieces(made), media_type="application/zip", headers=headers)
