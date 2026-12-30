"""`/reports/.../export`: one report of a period, or of a day, as CSV: the table that a package is exported as."""

from datetime import date

from fastapi import APIRouter, Response

from wealth_book import reporting
from wealth_book.api.deps import CurrentUser
from wealth_book.api.reports import OneSide, Tags, ViewCurrency

router = APIRouter(prefix="/reports", tags=["reports"])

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
    books = await reporting.books_for(user_id, end, view=view)
    report = reporting.income_statement(books, start, end, account_type, tags or ())
    return await _csv(user_id, "income_statement", report, f"{start}-to-{end}")


@router.get("/cash-flow/export", **_CSV)
async def cash_flow(
    user_id: CurrentUser, start_date: date | None = None, end_date: date | None = None, view: ViewCurrency = None
):
    start, end = reporting.period_of(start_date, end_date)
    report = reporting.cash_flow(await reporting.books_for(user_id, end, start, view=view), start, end)
    return await _csv(user_id, "cash_flow", report, f"{start}-to-{end}")
