"""`/reports/packages`: the reports of a period frozen as they were, and their export."""

from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Query, Response
from pydantic import BaseModel, ConfigDict, model_validator

from wealth_book import reporting
from wealth_book.api.deps import CurrentUser, Offset
from wealth_book.api.reports import (
    BalanceSheet,
    CashFlow,
    CashFlowLine,
    Holding,
    Holdings,
    IncomeLine,
    IncomeStatement,
    Quality,
    ReportLine,
)
from wealth_book.platform.errors import Invalid

router = APIRouter(prefix="/reports/packages", tags=["reports"])


# A package is stored as this document and read back through it: a field that a report gets later needs a default here.


class FrozenLine(ReportLine):
    files: list[str]  # the names of the files that the line is from


class FrozenIncomeLine(IncomeLine):
    files: list[str]


class FrozenCashLine(CashFlowLine):
    files: list[str]


class FrozenHolding(Holding):
    files: list[str]

    @model_validator(mode="before")
    @classmethod
    def frozen_without_gains(cls, said: dict) -> dict:
        return dict.fromkeys(("cost_amount", "gain", "gain_percent")) | said


class FrozenBalanceSheet(BalanceSheet):
    assets: list[FrozenLine]
    liabilities: list[FrozenLine]
    equity: list[FrozenLine]

    @model_validator(mode="before")
    @classmethod
    def frozen_without_typed_values(cls, said: dict) -> dict:
        """A package from before a person could type what things are worth has nothing of it."""
        of_none = {"restricted_assets": 0, "valuation_adjustment": 0}
        return of_none | {"net_assets_without_restricted": said.get("net_assets")} | said


class FrozenIncomeStatement(IncomeStatement):
    income: list[FrozenIncomeLine]
    expenses: list[FrozenIncomeLine]


class FrozenCashFlow(CashFlow):
    operating: list[FrozenCashLine]
    investing: list[FrozenCashLine]
    financing: list[FrozenCashLine]


class FrozenHoldings(Holdings):
    holdings: list[FrozenHolding]

    @model_validator(mode="before")
    @classmethod
    def frozen_without_gains(cls, said: dict) -> dict:
        of_none = dict.fromkeys(("total_cost", "total_gain", "total_gain_percent"))
        return of_none | {"without_cost": len(said["holdings"])} | said


class Document(BaseModel):
    reporting_standard: str | None
    balance_sheet: FrozenBalanceSheet  # at the end of the period
    income_statement: FrozenIncomeStatement
    cash_flow: FrozenCashFlow
    holdings: FrozenHoldings
    quality: Quality  # of the day that the period ends, when the package was made


class PackageSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: datetime
    start_date: date
    end_date: date
    currency: str


class Package(PackageSummary):
    document: Document


class PackageList(BaseModel):
    items: list[PackageSummary]


class Period(BaseModel):
    start_date: date | None = None  # 1 January of the last day's year
    end_date: date | None = None  # today


@router.post("", status_code=201, response_model=Package)
async def freeze(body: Period, user_id: CurrentUser):
    start, end = reporting.period_of(body.start_date, body.end_date)
    if start > end:
        raise Invalid("start_date is after end_date")
    books = await reporting.books_for(user_id, end, start)
    reports = await reporting.current_reports(user_id, books, start, end)
    document = Document.model_validate(reports).model_dump(mode="json")
    return await reporting.keep(user_id, start, end, books.base, document)


@router.get("", response_model=PackageList)
async def list_packages(
    user_id: CurrentUser,
    limit: Annotated[int, Query(ge=1, le=500)] = 50,
    offset: Offset = 0,
):
    return {"items": await reporting.packages(user_id, limit=limit, offset=offset)}


@router.get("/{package_id}", response_model=Package)
async def read(package_id: UUID, user_id: CurrentUser):
    return await reporting.package(user_id, package_id)


@router.get(
    "/{package_id}/export",
    response_class=Response,
    responses={200: {"content": {"text/csv": {}, "application/json": {}, "application/zip": {}}}},
)
async def export(package_id: UUID, user_id: CurrentUser, format: Literal["csv", "json", "zip"] = "csv") -> Response:
    kept = await reporting.package(user_id, package_id)
    if format == "json":
        content, media_type = Package.model_validate(kept).model_dump_json(), "application/json"
    elif format == "zip":
        content, media_type = reporting.as_zip(kept), "application/zip"
    else:
        content, media_type = reporting.as_csv(kept.document), "text/csv; charset=utf-8"
    name = f"report-package-{kept.end_date}-{kept.id}.{format}"
    return Response(
        content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{name}"', "X-Content-Type-Options": "nosniff"},
    )
