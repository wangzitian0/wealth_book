"""`/reports`: the three statements and the holdings, in the base currency of the user."""

from datetime import date
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel

from wealth_book import book, ledger, reporting
from wealth_book.api.deps import CurrentUser

router = APIRouter(prefix="/reports", tags=["reports"])


class ReportLine(BaseModel):
    account_id: UUID
    name: str
    type: ledger.AccountType
    nature: ledger.Nature | None
    confirmed: bool
    amount: Decimal
    source_currency: str
    native_amount: Decimal


class IncomeLine(ReportLine):
    category: str | None


class BalanceSheet(BaseModel):
    as_of_date: date
    currency: str
    assets: list[ReportLine]
    liabilities: list[ReportLine]
    equity: list[ReportLine]
    total_assets: Decimal
    total_liabilities: Decimal
    total_equity: Decimal
    net_income: Decimal
    unrealized_fx_gain_loss: Decimal
    cta_adjustment: Decimal
    investment_gain_loss: Decimal
    fx_warnings: list[dict[str, str]]
    equation_delta: Decimal
    is_balanced: bool


class Trend(BaseModel):
    period_start: date
    period_end: date
    total_income: Decimal
    total_expenses: Decimal
    net_income: Decimal


class IncomeStatement(BaseModel):
    start_date: date
    end_date: date
    currency: str
    income: list[IncomeLine]
    expenses: list[IncomeLine]
    total_income: Decimal
    total_expenses: Decimal
    net_income: Decimal
    fx_warnings: list[dict[str, str]]
    trends: list[Trend]


class CashFlowLine(BaseModel):
    line_id: str
    category: str
    subcategory: str
    description: str
    account_id: UUID
    confirmed: bool
    amount: Decimal
    source_currency: str
    native_amount: Decimal


class CashFlowSummary(BaseModel):
    operating_activities: Decimal
    investing_activities: Decimal
    financing_activities: Decimal
    net_cash_flow: Decimal
    beginning_cash: Decimal
    ending_cash: Decimal


class CashBridge(BaseModel):
    classified_activity: Decimal
    fx_effect: Decimal
    opening_stock_adjustment: Decimal
    opening_gap_months: list[str]
    cash_delta: Decimal
    discrepancy: Decimal
    reconciles: bool


class UnconvertedCash(BaseModel):
    currency: str
    beginning_cash: Decimal
    ending_cash: Decimal


class CashFlow(BaseModel):
    start_date: date
    end_date: date
    currency: str
    operating: list[CashFlowLine]
    investing: list[CashFlowLine]
    financing: list[CashFlowLine]
    summary: CashFlowSummary
    cash_bridge: CashBridge
    unconverted_cash: list[UnconvertedCash]
    proof_state: str
    proof_reasons: list[str]
    fx_warnings: list[dict[str, str]]


class Holding(BaseModel):
    account_id: UUID
    account: str
    symbol: str | None
    name: str | None
    units: Decimal | None
    price: Decimal | None
    price_date: date
    currency: str
    value: Decimal | None
    amount: Decimal | None  # in the base currency; None without a value or a rate
    cost: Decimal | None
    statement_date: date
    file_id: UUID
    confirmed: bool


class Holdings(BaseModel):
    as_of_date: date
    currency: str
    holdings: list[Holding]
    total: Decimal
    fx_warnings: list[dict[str, str]]


def _period(start_date: date | None, end_date: date | None) -> tuple[date, date]:
    """Without a start: from the first of January of the last day's year. Without an end: to today."""
    end = end_date or date.today()
    return start_date or date(end.year, 1, 1), end


async def _books(user_id: UUID, until: date, *days: date) -> reporting.Books:
    await book.refresh_rates(user_id, until, *days)
    return await reporting.load(user_id, until)


@router.get("/balance-sheet", response_model=BalanceSheet)
async def balance_sheet(user_id: CurrentUser, as_of_date: date | None = None):
    day = as_of_date or date.today()
    return reporting.balance_sheet(await _books(user_id, day), day)


@router.get("/holdings", response_model=Holdings)
async def holdings(user_id: CurrentUser, as_of_date: date | None = None):
    day = as_of_date or date.today()
    return reporting.holdings(await _books(user_id, day), day)


@router.get("/income-statement", response_model=IncomeStatement)
async def income_statement(user_id: CurrentUser, start_date: date | None = None, end_date: date | None = None):
    start, end = _period(start_date, end_date)
    return reporting.income_statement(await _books(user_id, end), start, end)


@router.get("/cash-flow", response_model=CashFlow)
async def cash_flow(user_id: CurrentUser, start_date: date | None = None, end_date: date | None = None):
    start, end = _period(start_date, end_date)
    return reporting.cash_flow(await _books(user_id, end, start), start, end)
