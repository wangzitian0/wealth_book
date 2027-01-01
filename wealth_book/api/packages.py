"""`/reports/packages`: the reports of a period frozen as they were, and their export."""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Query, Response
from pydantic import BaseModel, ConfigDict, model_validator

from wealth_book import pricing, reporting
from wealth_book.api.deps import CurrentUser, Offset, period
from wealth_book.api.reports import (
    BalanceSheet,
    CashFlow,
    CashFlowLine,
    EntryBehind,
    Holding,
    Holdings,
    IncomeLine,
    IncomeStatement,
    Performance,
    Quality,
    ReportLine,
    Share,
)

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

    @model_validator(mode="before")
    @classmethod
    def frozen_at_the_operating_profit(cls, said: dict) -> dict:
        """A package from before the statement went down to net profit has nothing below the operating one."""
        return {"net_profit": said.get("net_income")} | said


class FrozenCashFlow(CashFlow):
    lines: list[FrozenCashLine]


class FrozenHoldings(Holdings):
    holdings: list[FrozenHolding]

    @model_validator(mode="before")
    @classmethod
    def frozen_without_gains(cls, said: dict) -> dict:
        of_none = dict.fromkeys(("total_cost", "total_gain", "total_gain_percent"))
        return of_none | {"without_cost": len(said["holdings"])} | said


class Blocker(BaseModel):
    code: str
    label: str
    reason: str


class Readiness(BaseModel):
    state: Literal["ready", "draft", "blocked"]  # blocked: figures contradict each other; it is frozen all the same
    blockers: list[Blocker]


class OpenPoint(BaseModel):
    kind: Literal[
        "file",
        "currency",
        "which_account",
        "difference",
        "payer",
        "receipt",
        "account",
        "holding",
        "note",
        "omitted",
        "filing",
        "same",
    ]
    says: str
    amount: Decimal | None
    currency: str | None


class Note(BaseModel):
    note_id: str
    label: str
    disclosure: str


class Notes(BaseModel):
    non_compliance_statement: str
    items: list[Note]


class Status(BaseModel):
    readiness: Readiness
    open_points: list[OpenPoint]  # up to the last day of the period


class SecurityPerformance(BaseModel):
    """One security, in the base currency. None: not known, and a note of the section says why."""

    security: str
    units: Decimal | None
    value: Decimal | None  # at the end of the period
    cost: Decimal | None  # of what is held then
    unrealized_gain: Decimal | None
    realized_gain: Decimal | None  # on what was sold in the period
    dividends: Decimal | None  # gross, in the period


class InvestmentPerformance(Performance):
    """The returns of `GET /reports/performance`, with the gains and each security's part."""

    realized_gain: Decimal | None
    unrealized_gain: Decimal | None
    securities: list[SecurityPerformance]
    by_sector: list[Share]
    by_geography: list[Share]
    fx_warnings: list[dict[str, str]]


class RestrictedHolding(BaseModel):
    name: str
    kind: pricing.Kind
    label: str
    currency: str
    value: Decimal
    amount: Decimal | None  # in the base currency; None: there is no rate
    basis: pricing.Basis | None
    note: str | None  # what the person wrote of it: how it vests


class AnnualizedIncome(BaseModel):
    """The income of the 365 days up to the end of the period, in the base currency."""

    start_date: date
    end_date: date
    currency: str
    salary: Decimal
    bonus: Decimal
    dividend: Decimal
    total: Decimal  # all income, also what is none of the three
    restricted: list[RestrictedHolding]
    restricted_total: Decimal
    fx_warnings: list[dict[str, str]]
    notes: list[str]


class TracedSource(BaseModel):
    file_id: UUID
    file_name: str
    position: int | None  # of the row in the file; None: the file prints a balance, or lists what is held
    text: str | None


class TracedEntry(EntryBehind):
    sources: list[TracedSource]


class TracedLine(BaseModel):
    """One line of a report with what it is made of, in `currency`. The entries of a line of a statement add up to its
    `amount`; a security names the lists that hold it and the trades that were typed."""

    statement: Literal[
        "balance_sheet", "income_statement", "cash_flow", "holdings", "investment_performance", "annualized_income"
    ]
    section: str
    line: str
    currency: str
    amount: Decimal | None
    basis: Literal[
        "files", "typed", "mixed", "none"
    ]  # none: there is no entry, or one that names no file and was not typed
    entries: list[TracedEntry]


class Traceability(BaseModel):
    currency: str
    lines: list[TracedLine]
    fx_warnings: list[dict[str, str]]


class Document(BaseModel):
    balance_sheet: FrozenBalanceSheet  # at the end of the period
    income_statement: FrozenIncomeStatement
    cash_flow: FrozenCashFlow
    holdings: FrozenHoldings
    investment_performance: InvestmentPerformance | None = None  # a package of an earlier version has none
    annualized_income: AnnualizedIncome | None = None  # a package of an earlier version has none
    quality: Quality  # of the day that the period ends, when the package was made
    readiness: Readiness | None = None
    open_points: list[OpenPoint] = []
    notes: Notes | None = None
    traceability: Traceability | None = None  # a package of an earlier version has none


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
    currency: str | None = None  # that the reports add up in; None: the base currency
    # True: the balance sheet has what cannot be had; None: that, and what is owed on it, is left off and a note names it
    include_restricted: bool | None = None


async def _books(user_id: CurrentUser, body: Period) -> tuple[date, date, reporting.Books]:
    """The period and the books that a package of it is made from."""
    start, end = period(body.start_date, body.end_date)
    return start, end, await reporting.books_for(user_id, end, start, view=body.currency)


async def _reports(user_id: CurrentUser, body: Period) -> tuple[date, date, str, dict]:
    """The period, the currency and what a package of them holds if it is made now."""
    start, end, books = await _books(user_id, body)
    reports = await reporting.current_reports(user_id, books, start, end, bool(body.include_restricted))
    return start, end, books.base, reports


@router.post("", status_code=201, response_model=Package)
async def freeze(body: Period, user_id: CurrentUser):
    start, end, currency, reports = await _reports(user_id, body)
    document = Document.model_validate(reports).model_dump(mode="json")
    return await reporting.keep(user_id, start, end, currency, document)


@router.get("/status", response_model=Status)
async def status(user_id: CurrentUser, period: Annotated[Period, Query()]):
    """Whether a package of a period would be ready, and what is open, before it is frozen."""
    start, end, books = await _books(user_id, period)
    return await reporting.current_status(user_id, books, start, end, bool(period.include_restricted))


@router.get("/preview", response_model=Document)
async def preview(user_id: CurrentUser, period: Annotated[Period, Query()]):
    """What a package of a period would hold if it were frozen now. Nothing is kept."""
    return (await _reports(user_id, period))[3]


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
