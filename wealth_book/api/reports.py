"""`/reports`: the three statements and the holdings in the base currency of the user, the statements side by side for
one period, and what each line of them is made of."""

from collections.abc import Callable
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import BaseModel, ConfigDict

from wealth_book import book, ledger, pricing, reporting
from wealth_book.api.deps import CurrentUser, period
from wealth_book.api.rows import SourceRowOut
from wealth_book.platform.errors import NotFound

router = APIRouter(prefix="/reports", tags=["reports"])

# The currency that a report is read in, by its ISO 4217 code. None: the base currency.
ViewCurrency = Annotated[str | None, Query(alias="currency")]
# The filters of the income statement: one of its sides, and the categories of its lines.
OneSide = Annotated[Literal["income", "expense"] | None, Query()]
Tags = Annotated[list[str] | None, Query()]


class ReportLine(BaseModel):
    account_id: UUID
    parent_id: UUID | None = None  # the account that this one is part of
    name: str
    type: ledger.AccountType
    nature: ledger.Nature | None
    confirmed: bool
    amount: Decimal
    source_currency: str
    native_amount: Decimal
    holdings: bool = False  # True: the line of what an account holds, beside that of its money
    liquidity: pricing.Liquidity | None = None  # of what is typed, or of an account that cannot be had at any time
    kind: pricing.Kind | None = None  # of such a thing
    # Of `amount`: what no record says, in the currency of the report. It is in the profit.
    unexplained: Decimal = Decimal(0)
    node: str | None = None  # of the statement's tree that the line stands on; None: it stands by itself
    # Of the balance sheet, a line in another currency: one unit of it in the currency of the report, and the day that it
    # closed on, which is before that of the sheet. None without a rate.
    rate: Decimal | None = None
    rate_day: date | None = None
    # Of the balance sheet: the last statement of the account number leaves this balance out and nobody has said yet what
    # became of it, so it is the balance of the statement that ends this day.
    carried_from: date | None = None
    # Of the balance sheet: no file and no person ever stated a balance of the account, and what the books add up to is
    # below zero. It counts as nothing until a statement or a typed balance says what it holds.
    balance_unknown: bool = False


class UnexplainedLine(BaseModel):
    """What of one account and currency no record says. Above zero: money came in; below: it went."""

    account_id: UUID
    name: str
    amount: Decimal
    source_currency: str
    native_amount: Decimal
    months: list[str]  # that it is of


class IncomeLine(ReportLine):
    category: str | None
    own: bool = False  # True: it is its node's own money, not that of an account with a name of its own


class TreeNode(BaseModel):
    """A node of the tree that the lines of a statement stand in."""

    key: str
    parent: str | None
    kind: Literal["side", "upper", "category", "own"]
    label: str  # an upper node: what the standard calls it; a category: its code; the person's own: its name


class ValueLine(BaseModel):
    """What one thing changed in value by."""

    key: str
    name: str
    kind: pricing.Kind | None  # None: the securities that are held
    amount: Decimal


class ExcludedHolding(BaseModel):
    """What one class of things that is left out is worth; a debt counts in the class of what it paid for."""

    asset_class: str
    total_assets: Decimal | None  # None: a currency of the class has no rate
    total_liabilities: Decimal | None
    net_worth: Decimal | None
    without_rate: list[str] = []  # the currencies without one


class BalanceSheet(BaseModel):
    as_of_date: date
    currency: str
    include_restricted: bool = True  # False: what cannot be had, and what is owed on it, is on no line
    nodes: list[TreeNode] = []  # the levels of assets and liabilities of the category tree that have a line
    excluded_holdings: list[ExcludedHolding] = []  # what is left out, by class
    assets: list[ReportLine]
    liabilities: list[ReportLine]
    equity: list[ReportLine]
    total_assets: Decimal
    total_liabilities: Decimal
    total_equity: Decimal
    net_assets: Decimal
    restricted_assets: Decimal  # of the total assets: what is restricted or illiquid, so cannot be had
    net_assets_without_restricted: Decimal  # net assets without those, and without what is owed on them
    net_income: Decimal
    statement_difference: Decimal = Decimal(0)  # what statements do not add up to, up to the day: no income
    unrealized_fx_gain_loss: Decimal
    cta_adjustment: Decimal
    investment_gain_loss: Decimal
    valuation_adjustment: Decimal  # what the typed values add to net assets
    trades_to_reconcile: int = 0  # trades of up to the day that no payment has matched yet
    fx_warnings: list[dict[str, str]]
    equation_delta: Decimal
    is_balanced: bool


class Trend(BaseModel):
    period_start: date
    period_end: date
    total_income: Decimal
    total_expenses: Decimal
    unexplained: Decimal = Decimal(0)
    net_income: Decimal  # income less expenses, with what is unexplained: the operating profit
    unexplained_months: list[str] = []  # of a total of several months, which is in the last one


class IncomeStatement(BaseModel):
    start_date: date
    end_date: date
    currency: str
    income: list[IncomeLine]
    expenses: list[IncomeLine]
    total_income: Decimal
    total_expenses: Decimal
    unexplained: Decimal = Decimal(0)
    unexplained_of: list[UnexplainedLine] = []
    realized_gain: Decimal = Decimal(0)  # of the income: what sales and redemptions gained over cost, a loss below zero
    # What statements do not add up to: in no income, spending or profit, and net worth moved by it.
    statement_difference: Decimal = Decimal(0)
    statement_difference_of: list[UnexplainedLine] = []
    net_income: Decimal  # the operating profit: income less expenses, with what is unexplained
    fair_value_change: Decimal = Decimal(0)
    fair_value_lines: list[ValueLine] = []
    exchange_gain: Decimal = Decimal(0)  # what the rates did, and the exchange differences that are booked
    exchange_lines: list[IncomeLine] = []  # the booked ones
    net_profit: Decimal  # the operating profit, the fair value change and the exchange gain
    other_comprehensive_income: Decimal = Decimal(0)
    comprehensive_lines: list[ValueLine] = []
    nodes: list[TreeNode] = []
    fx_warnings: list[dict[str, str]]
    trends: list[Trend]
    categories: list[str] = []  # that the period has, filtered or not


class CashFlowLine(BaseModel):
    line_id: str
    tag_id: UUID | None  # None: nothing files it
    path: list[str]  # the names of the label and those above it, below the group
    direction: Literal["in", "out"]
    description: str
    confirmed: bool
    amount: Decimal
    source_currency: str
    native_amount: Decimal


class CashFlowLabel(BaseModel):
    tag_id: UUID | None  # None: what nothing files
    parent_id: UUID | None  # None: a label of the group itself
    name: str
    total: Decimal  # with what is under it
    own: Decimal  # by itself


class CashFlowSummary(BaseModel):
    net_cash_flow: Decimal
    beginning_cash: Decimal
    ending_cash: Decimal


class CashBridge(BaseModel):
    classified_activity: Decimal
    fx_effect: Decimal
    unexplained: Decimal = Decimal(0)  # what moved and no record says
    statement_difference: Decimal = Decimal(0)  # what moved and a statement does not add up to
    opening_stock_adjustment: Decimal  # the first balances of the accounts that start inside the period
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
    group_id: UUID  # the group of labels that the movements are filed by
    lines: list[CashFlowLine]  # the largest first
    by_label: list[CashFlowLabel] = []  # a label before those under it
    unexplained_of: list[UnexplainedLine] = []
    statement_difference_of: list[UnexplainedLine] = []
    summary: CashFlowSummary
    cash_bridge: CashBridge
    unconverted_cash: list[UnconvertedCash]
    proof_state: str
    proof_reasons: list[str]
    late_accounts: list[str] = []  # their first balance is inside the period; a package of an earlier version has none
    fx_warnings: list[dict[str, str]]


class TagEntry(BaseModel):
    transaction_id: UUID
    day: date  # of the transaction
    paid_on: date | None  # when cash moved; None: still owed
    memo: str
    amount: Decimal  # above zero: money to come in
    tag_id: UUID  # the label of it: the asked one or one under it


class TagFlow(BaseModel):
    money_in: Decimal
    money_out: Decimal
    net: Decimal
    items: list[TagEntry]  # the latest first


class TagChild(BaseModel):
    tag_id: UUID
    name: str
    money_in: Decimal
    money_out: Decimal
    net: Decimal


class TagStatement(BaseModel):
    tag_id: UUID
    path: list[str]
    start_date: date
    end_date: date
    currency: str
    paid: TagFlow  # cash that moved in the period
    incurred: TagFlow  # dated in the period
    owed: TagFlow  # on a card and not paid at its end
    children: list[TagChild]  # of the cash that moved
    fx_warnings: list[dict[str, str]]


class Holding(BaseModel):
    account_id: UUID
    account: str
    symbol: str | None
    name: str | None
    units: Decimal | None
    price: Decimal | None
    price_date: date
    price_source: Literal["list", "typed", "fetched"]
    stale: bool  # True: the price is older than the close that prices the day of the report: that of the day before
    currency: str
    value: Decimal | None
    amount: Decimal | None  # in the base currency; None without a value or a rate
    cost: Decimal | None  # what was paid, in the currency of the list
    cost_amount: Decimal | None  # in the base currency at the rate of the day of the list
    gain: Decimal | None  # unrealized: `amount` less `cost_amount`
    gain_percent: Decimal | None  # of the cost; None where it cost nothing
    statement_date: date  # of the list; without one, of the newest purchase
    file_id: UUID | None  # None: no list shows it, the typed trades say it
    confirmed: bool
    sector: str | None = None  # as the list says it
    geography: str | None = None


class Share(BaseModel):
    name: str | None  # None: no list says it
    amount: Decimal  # in the base currency
    percent: Decimal | None  # of all of them; None where they add up to nothing
    count: int  # holdings


class Disposed(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    account: str | None  # None: only trades speak of it, and name no account
    symbol: str
    currency: str
    units: Decimal  # that were held last, or all that were sold
    cost: Decimal | None  # of those units
    acquired: date
    disposed: date


class Holdings(BaseModel):
    as_of_date: date
    currency: str
    holdings: list[Holding]
    total: Decimal
    by_sector: list[Share] = []
    by_geography: list[Share] = []
    total_cost: Decimal | None  # None where the cost or the value of one holding is not known
    total_gain: Decimal | None
    total_gain_percent: Decimal | None
    without_cost: int  # holdings that have no gain to show
    fx_warnings: list[dict[str, str]]
    disposed: list[Disposed] = []  # held before and not on this day; only when they are asked for


class AllocationLine(BaseModel):
    name: str
    value: Decimal  # below zero: owed
    account_id: UUID  # with the currency of its row and `holdings`: the line of the balance sheet, to ask for entries
    holdings: bool = False


class AllocationRow(BaseModel):
    asset_class: str
    liquidity: pricing.Liquidity
    source_currency: str
    value: Decimal  # in the base currency, below zero for what is owed
    percent: Decimal | None  # of net worth; None where net worth is zero
    lines: list[AllocationLine]


class Allocation(BaseModel):
    as_of_date: date
    currency: str
    include_restricted: bool
    excluded_holdings: list[ExcludedHolding] = []  # what is left out, by class
    total_assets: Decimal
    total_liabilities: Decimal
    net_worth: Decimal
    rows: list[AllocationRow]
    fx_warnings: list[dict[str, str]]


class NetWorthPoint(BaseModel):
    as_of_date: date
    total_assets: Decimal
    total_liabilities: Decimal
    net_assets: Decimal
    net_assets_without_restricted: Decimal


class NetWorth(BaseModel):
    start_date: date
    end_date: date
    currency: str
    points: list[NetWorthPoint]
    fx_warnings: list[dict[str, str]]


class SeriesPoint(BaseModel):
    start_date: date
    end_date: date
    begun: bool  # False: the books have nothing by the last of these days
    no_statement: bool  # True: a statement is expected of these days, none is in, and nothing was typed of them
    typed_value: bool  # True: a person typed what a thing is worth on one of these days
    income: Decimal  # with what no record says, where that is money got
    expenses: Decimal
    net_income: Decimal  # the operating profit of these days
    money_in: Decimal
    money_out: Decimal
    net_cash: Decimal


class SeriesTotals(BaseModel):
    money_in: Decimal
    money_out: Decimal
    net_cash: Decimal  # the net cash flow of the statement, with what the rates did


class Series(BaseModel):
    start_date: date
    end_date: date
    currency: str
    points: list[SeriesPoint]
    totals: SeriesTotals
    fx_warnings: list[dict[str, str]]


class FigureSource(BaseModel):
    figure: Literal["value_at_start", "value", "bought_and_sold", "dividends", "dividend_income", "realized_gain"]
    label: str
    file_id: UUID | None  # the file that says it; None: a person typed it, or it was fetched
    file_name: str | None


class Performance(BaseModel):
    start_date: date
    end_date: date
    currency: str
    value_at_start: Decimal | None  # of the holdings, at the end of start_date
    value: Decimal | None  # at the end of end_date
    bought: Decimal | None  # after start_date
    sold: Decimal | None
    dividends: Decimal | None
    realized_gain: Decimal | None  # by the sales from 1 January of the year of end_date to end_date
    dividend_income: Decimal | None  # gross, over the same days
    xirr: Decimal | None  # money-weighted: a year, in percent, of every trade and dividend up to end_date
    time_weighted_return: Decimal | None  # from start_date to end_date, in percent
    dividend_yield: Decimal | None  # the dividends of the 365 days up to end_date of the value then, in percent
    notes: list[str]  # why a figure is not there
    sources: list[FigureSource]  # what each figure is from


class ChangeParts(BaseModel):
    """What net assets changed by, by what made it. All but `unexplained` add up to the change."""

    profit: Decimal
    unexplained: Decimal  # of the profit, what no record says
    valuation: Decimal  # what is held is worth more or less, or a typed value moved
    added: Decimal  # owned before and recorded now: no income
    reconcile: Decimal  # the worth of trades that no payment has matched
    unstated: Decimal = Decimal(0)  # from or to accounts whose balance is not known
    statement_difference: Decimal = Decimal(0)  # what statements do not add up to
    fx: Decimal


class Overview(BaseModel):
    balance_sheet: BalanceSheet  # at the end of the period
    income_statement: IncomeStatement
    cash_flow: CashFlow
    change_since: date | None  # None where the books hold nothing up to the end of the period
    change_in_net_assets: Decimal | None
    change_parts: ChangeParts | None = None
    savings_rate: Decimal | None  # net income in percent of income; None without income


class QualityPart(BaseModel):
    part: Literal["equation", "balances", "categories", "files"]
    points: int
    of: int
    open: int  # how many entries, months, movements or files are not as they should be
    summary: str


class Quality(BaseModel):
    as_of_date: date
    score: int  # of 100
    grade: Literal["A", "B", "C", "D"]
    parts: list[QualityPart]


class Currencies(BaseModel):
    items: list[str]


class Coverage(BaseModel):
    first_day: date | None  # of the books; None where they hold nothing up to the day asked for


class Source(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    file_id: UUID  # its bytes are at `GET /files/{file_id}/content`
    file_name: str
    row: SourceRowOut | None  # None: the file prints a balance, or lists what is held


class PaidFor(BaseModel):
    transaction_id: UUID | None  # None: owed before the first file, or paid before it was owed
    day: date | None
    memo: str
    amount: Decimal  # its part of the entry's amount


class EntryBehind(BaseModel):
    entry_id: UUID | None  # None: a security that a list says is held
    typed: bool  # True: a person typed it
    day: date
    memo: str
    amount: Decimal  # what it adds to the line, in the currency of the line
    sources: list[Source]
    paid_for: list[PaidFor] = []  # of a payment of a card: the purchases of this line that it paid


class Behind(BaseModel):
    currency: str
    total: Decimal  # the `native_amount` of the line: the amounts of the entries add up to it
    items: list[EntryBehind]


async def _traced(user_id: UUID, line: dict) -> dict:
    items = await reporting.behind(user_id, line)
    return {"currency": line["source_currency"], "total": line["native_amount"], "items": items}


async def _behind(user_id: UUID, lines: list[dict], matches: Callable[[dict], bool]) -> dict:
    line = next((of for of in lines if matches(of)), None)
    if line is None:  # no such line in the report of these days: also every line of another user
        raise NotFound("Line not found")
    return await _traced(user_id, line)


def _of_account(account_id: UUID, currency: str, holdings: bool = False) -> Callable[[dict], bool]:
    wanted = (account_id, currency, holdings)
    return lambda line: (line["account_id"], line["source_currency"], line.get("holdings", False)) == wanted


PeriodState = Literal["full", "part", "none"]


class MonthState(BaseModel):
    month: str  # "2026-01"
    state: PeriodState
    held: int  # the accounts that hold it
    expected: int  # those that are to hold it


class QuarterState(BaseModel):
    quarter: int
    state: PeriodState


class Periods(BaseModel):
    year: int
    state: PeriodState
    accounts: int  # that files are of
    quarters: list[QuarterState]
    months: list[MonthState]


@router.get("/coverage", response_model=Coverage)
async def coverage(user_id: CurrentUser, as_of_date: date | None = None):
    day = as_of_date or date.today()
    return {"first_day": reporting.first_day(await reporting.load(user_id, day), day)}


@router.get("/periods", response_model=Periods)
async def periods(user_id: CurrentUser, year: Annotated[int, Query(ge=1900, le=9999)]):
    """Of each month, quarter and the whole of a year: how much of it the files hold. `full`: every account that is
    expected holds every month of it. `part`: one of them holds one. `none`: none does. An account is expected until the
    month in which it was closed or came to zero."""
    found = await book.coverage(user_id, date.today())
    held = {
        f"{year}-{number:02d}": {of.account_id for of in found if f"{year}-{number:02d}" in of.months}
        for number in range(1, 13)
    }
    expected = {
        month: {of.account_id for of in found if not of.ended or month <= f"{of.ended:%Y-%m}"} for month in held
    }

    def state(months: list[str]) -> str:
        if all(expected[month] and expected[month] <= held[month] for month in months):
            return "full"
        return "part" if any(held[month] for month in months) else "none"

    months = list(held)
    return {
        "year": year,
        "state": state(months),
        "accounts": len(found),
        "quarters": [
            {"quarter": number + 1, "state": state(months[number * 3 : number * 3 + 3])} for number in range(4)
        ],
        "months": [
            {"month": month, "state": state([month]), "held": len(held[month]), "expected": len(expected[month])}
            for month in months
        ],
    }


@router.get("/currencies", response_model=Currencies)
async def currencies(user_id: CurrentUser):
    return {"items": await reporting.view_currencies(user_id)}


@router.get("/overview", response_model=Overview)
async def overview(
    user_id: CurrentUser,
    start_date: date | None = None,
    end_date: date | None = None,
    view: ViewCurrency = None,
    include_restricted: bool = True,
):
    start, end = period(start_date, end_date)
    books = await reporting.books_for(user_id, end, start, view=view)
    return reporting.overview(books, start, end, include_restricted)


@router.get("/net-worth", response_model=NetWorth)
async def net_worth(
    user_id: CurrentUser,
    start_date: date | None = None,
    end_date: date | None = None,
    view: ViewCurrency = None,
    include_restricted: bool = True,
    by: reporting.By | None = None,
):
    start, end = reporting.period_of(start_date, end_date)
    books = await reporting.books_for(user_id, end, *reporting.points_of(start, end, by), view=view)
    return reporting.net_worth(books, start, end, include_restricted, by)


@router.get("/series", response_model=Series)
async def series(
    user_id: CurrentUser,
    by: reporting.By,
    start_date: date | None = None,
    end_date: date | None = None,
    view: ViewCurrency = None,
):
    start, end = period(start_date, end_date)
    ends = [last for _, last in reporting.buckets(start, end, by)]
    books = await reporting.books_for(user_id, end, start, *ends, view=view)
    return reporting.series(books, await book.coverage(user_id, date.today()), start, end, by)


@router.get("/quality", response_model=Quality)
async def quality(user_id: CurrentUser, as_of_date: date | None = None):
    day = as_of_date or date.today()
    return await reporting.quality(user_id, await reporting.books_for(user_id, day), day)


@router.get("/balance-sheet", response_model=BalanceSheet)
async def balance_sheet(
    user_id: CurrentUser, as_of_date: date | None = None, view: ViewCurrency = None, include_restricted: bool = True
):
    day = as_of_date or date.today()
    return reporting.balance_sheet(await reporting.books_for(user_id, day, view=view), day, include_restricted)


@router.get("/allocation", response_model=Allocation)
async def allocation(user_id: CurrentUser, as_of_date: date | None = None, include_restricted: bool = True):
    """Without the restricted: without what is restricted or illiquid, and what is owed on it."""
    day = as_of_date or date.today()
    return reporting.allocation(await reporting.books_for(user_id, day), day, include_restricted)


@router.get("/performance", response_model=Performance)
async def performance(user_id: CurrentUser, start_date: date | None = None, end_date: date | None = None):
    start, end = period(start_date, end_date)
    return await reporting.performance(user_id, await reporting.books_for(user_id, end, start), start, end)


@router.get("/holdings", response_model=Holdings)
async def holdings(
    user_id: CurrentUser, as_of_date: date | None = None, view: ViewCurrency = None, include_disposed: bool = False
):
    day = as_of_date or date.today()
    return reporting.holdings(await reporting.books_for(user_id, day, view=view), day, include_disposed)


@router.get("/holdings/entries", response_model=Behind)
async def holdings_entries(
    user_id: CurrentUser, account_id: UUID, currency: str, security: str, as_of_date: date | None = None
):
    """What one line of the holdings is from: `security` is its symbol, or its name where it has none."""
    day = as_of_date or date.today()
    books = await reporting.books_for(user_id, day)
    lines = reporting.security_lines(books, day, account_id, currency, security)
    return await _behind(user_id, lines, lambda line: True)


@router.get("/balance-sheet/entries", response_model=Behind)
async def balance_sheet_entries(
    user_id: CurrentUser, account_id: UUID, currency: str, holdings: bool = False, as_of_date: date | None = None
):
    day = as_of_date or date.today()
    sheet = reporting.balance_sheet(await reporting.books_for(user_id, day), day)
    lines = [*sheet["assets"], *sheet["liabilities"], *sheet["equity"]]
    return await _behind(user_id, lines, _of_account(account_id, currency, holdings))


@router.get("/balance-sheet/causes", response_model=Behind)
async def balance_sheet_causes(user_id: CurrentUser, as_of_date: date | None = None):
    day = as_of_date or date.today()
    off = reporting.unbalanced(await reporting.books_for(user_id, day), day)
    return await _traced(user_id, off)


@router.get("/income-statement", response_model=IncomeStatement)
async def income_statement(
    user_id: CurrentUser,
    start_date: date | None = None,
    end_date: date | None = None,
    view: ViewCurrency = None,
    account_type: OneSide = None,
    tags: Tags = None,
):
    start, end = period(start_date, end_date)
    books = await reporting.books_for(user_id, end, view=view)
    return reporting.income_statement(books, start, end, account_type, tags or ())


@router.get("/income-statement/entries", response_model=Behind)
async def income_statement_entries(
    user_id: CurrentUser,
    account_id: UUID,
    currency: str,
    start_date: date | None = None,
    end_date: date | None = None,
):
    start, end = period(start_date, end_date)
    found = reporting.income_statement(await reporting.books_for(user_id, end), start, end)
    lines = [*found["income"], *found["expenses"], *found["exchange_lines"]]
    return await _behind(user_id, lines, _of_account(account_id, currency))


@router.get("/cash-flow", response_model=CashFlow)
async def cash_flow(
    user_id: CurrentUser,
    start_date: date | None = None,
    end_date: date | None = None,
    view: ViewCurrency = None,
    group_id: UUID | None = None,
):
    start, end = period(start_date, end_date)
    return reporting.cash_flow(await reporting.books_for(user_id, end, start, view=view), start, end, group_id)


@router.get("/tag", response_model=TagStatement)
async def tag_statement(
    user_id: CurrentUser,
    tag_id: UUID,
    start_date: date,
    end_date: date,
    view: ViewCurrency = None,
    untagged: bool = False,
):
    """One label of the cash flow statement, seen three ways; with `untagged`, what has no label of the group `tag_id`."""
    start, end = period(start_date, end_date)
    books = await reporting.books_for(user_id, end, start, view=view)
    return reporting.tag_statement(books, tag_id, start, end, untagged)


@router.get("/cash-flow/entries", response_model=Behind)
async def cash_flow_entries(
    user_id: CurrentUser,
    line_id: str,
    start_date: date | None = None,
    end_date: date | None = None,
    group_id: UUID | None = None,
):
    start, end = period(start_date, end_date)
    flow = reporting.cash_flow(await reporting.books_for(user_id, end, start), start, end, group_id)
    apart = [("unexplained", "unexplained_behind"), ("statement_difference", "statement_difference_behind")]
    lines = [*flow["lines"], *({"line_id": line_id, **flow[name]} for line_id, name in apart)]
    return await _behind(user_id, lines, lambda line: line["line_id"] == line_id)
