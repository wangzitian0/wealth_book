"""Routes whose shape is agreed and whose answer is not worked out yet: each takes its input, checks it, and answers
501. A route moves to the module of its subject when it is built. Money here is, as everywhere, worked out by the
server: `amount` is in the currency of the response, `native_amount` in `source_currency`.
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import BaseModel

from wealth_book.api.deps import CurrentUser, Name, period
from wealth_book.api.portfolio import NewAsset, TradeIn
from wealth_book.platform import errors

router = APIRouter(tags=["not built yet"], responses={501: {"description": "Not built yet"}})


def _not_built() -> None:
    raise errors.NotBuilt("Not built yet: the shape of this answer is agreed, what works it out is not written.")


# Home and balance sheet


class PositionGroup(BaseModel):
    key: Literal["property", "investments", "cash", "debts", "other", "in_transit"]
    amount: Decimal
    change: Decimal | None  # since `compare_to`; None: the books had nothing then
    carried_from: date | None  # the oldest day of a balance that is carried into the amount


class Position(BaseModel):
    as_of_date: date
    compare_to: date
    currency: str
    groups: list[PositionGroup]
    net_assets: Decimal
    change: Decimal | None


@router.get("/reports/position", response_model=Position)
async def position(user_id: CurrentUser, as_of_date: date, compare_to: date):
    """What is held and owed in the few groups that the home screen shows, and how each moved."""
    _not_built()


class AccountStep(BaseModel):
    kind: Literal["opening", "carried", "movement", "implied", "unexplained", "revaluation", "rates"]
    day: date
    memo: str
    source_currency: str
    native_amount: Decimal
    amount: Decimal
    rate: Decimal | None
    rate_day: date | None
    transaction_id: UUID | None
    file_id: UUID | None  # of the statement that prints the balance or lists the movement


class AccountPart(BaseModel):
    account_id: UUID
    name: str
    source_currency: str
    native_amount: Decimal
    amount: Decimal
    written_as: list[str]  # the names that the statements write for it


class AccountStatement(BaseModel):
    account_id: UUID
    name: str
    institution: str | None
    number_ending: str | None
    currency: str
    start_date: date
    end_date: date
    total: Decimal
    parts: list[AccountPart]  # the balances of the number, or the accounts that a person put under it
    steps: list[AccountStep]  # their `amount`s add up to `total`


@router.get("/reports/account", response_model=AccountStatement)
async def account_statement(user_id: CurrentUser, account_id: UUID, start_date: date, end_date: date):
    """How a line of the balance sheet comes to be: from the opening balance to the total, step by step. It takes the
    place of `/reports/balance-sheet/entries` for the line of an account."""
    period(start_date, end_date)
    _not_built()


class Gap(BaseModel):
    account_id: UUID
    source_currency: str
    balance_before: Decimal
    balance_after: Decimal
    native_amount: Decimal  # what no record says of the months in between


class GapCard(BaseModel):
    name: str
    institution: str | None
    number_ending: str | None
    months: list[str]  # "2026-05": that no file holds
    parts: list[Gap]
    amount: Decimal


class GapList(BaseModel):
    currency: str
    total: Decimal  # of the sizes of the amounts
    items: list[GapCard]  # the largest first


@router.get("/reports/gaps", response_model=GapList)
async def gaps(user_id: CurrentUser, start_date: date, end_date: date):
    """The missing statements, with what each one would explain."""
    period(start_date, end_date)
    _not_built()


# Income statement and cash flow


class CategoryEntry(BaseModel):
    transaction_id: UUID | None
    day: date
    memo: str
    account_id: UUID
    source_currency: str
    native_amount: Decimal
    rate: Decimal | None
    amount: Decimal


class UnexplainedOf(BaseModel):
    account_id: UUID
    name: str
    months: list[str]
    amount: Decimal


class CategoryStatement(BaseModel):
    category: str
    currency: str
    total: Decimal
    items: list[CategoryEntry]  # of every account and currency
    unexplained: list[UnexplainedOf]


@router.get("/reports/income-statement/category", response_model=CategoryStatement)
async def category_statement(user_id: CurrentUser, category: Name, start_date: date, end_date: date):
    """All that one category came to. `/reports/income-statement/entries` answers for one account and currency."""
    period(start_date, end_date)
    _not_built()


class ExchangeSource(BaseModel):
    kind: Literal["account", "asset", "conversion"]
    name: str
    account_id: UUID | None
    transaction_id: UUID | None  # of a conversion
    source_currency: str
    amount: Decimal


class ExchangeSources(BaseModel):
    currency: str
    total: Decimal  # `exchange_gain` of the income statement
    items: list[ExchangeSource]


@router.get("/reports/income-statement/exchange", response_model=ExchangeSources)
async def exchange_sources(user_id: CurrentUser, start_date: date, end_date: date):
    """What the exchange gain is made of."""
    period(start_date, end_date)
    _not_built()


class BridgeStep(BaseModel):
    key: Literal[
        "non_cash_value",
        "card_debt",
        "fund_trades",
        "asset_purchases",
        "loan_principal",
        "in_transit",
        "unexplained_not_in_bank",
        "rates",
    ]
    amount: Decimal


class CashBucket(BaseModel):
    """Money that no label of the group takes."""

    key: Literal["no_label", "card_without_rows", "in_transit", "unexplained"]
    money_in: Decimal
    money_out: Decimal
    net: Decimal


class CashBridge(BaseModel):
    currency: str
    operating_profit: Decimal
    steps: list[BridgeStep]  # with the operating profit they add up to the net cash flow
    net_cash_flow: Decimal
    opening_cash: Decimal
    closing_cash: Decimal
    buckets: list[CashBucket]


@router.get("/reports/cash-flow/bridge", response_model=CashBridge)
async def cash_bridge(user_id: CurrentUser, start_date: date, end_date: date, group_id: UUID | None = None):
    """From profit to cash."""
    period(start_date, end_date)
    _not_built()


class TagEntry(BaseModel):
    transaction_id: UUID
    day: date  # of the transaction
    paid_on: date | None  # when cash moved; None: still owed
    memo: str
    amount: Decimal


class TagFlow(BaseModel):
    money_in: Decimal
    money_out: Decimal
    net: Decimal
    items: list[TagEntry]


class TagChild(BaseModel):
    tag_id: UUID
    name: str
    money_in: Decimal
    money_out: Decimal
    net: Decimal


class TagStatement(BaseModel):
    tag_id: UUID
    path: list[str]
    currency: str
    paid: TagFlow  # cash that moved in the period
    incurred: TagFlow  # dated in the period
    owed: TagFlow  # not paid at its end
    children: list[TagChild]


@router.get("/reports/tag", response_model=TagStatement)
async def tag_statement(user_id: CurrentUser, tag_id: UUID, start_date: date, end_date: date):
    """One label of the cash flow statement, seen three ways."""
    period(start_date, end_date)
    _not_built()


# Assets that are not money in a bank


class AssetRow(BaseModel):
    kind: str  # of `POST /assets`
    symbol: str | None
    name: str
    group: Literal["property", "funds", "stocks", "other"]
    units: Decimal | None
    price: Decimal | None
    price_day: date | None
    price_source: str | None
    source_currency: str
    native_amount: Decimal
    rate: Decimal | None
    amount: Decimal


class AssetList(BaseModel):
    currency: str
    total: Decimal
    items: list[AssetRow]


@router.get("/assets", response_model=AssetList)
async def assets(user_id: CurrentUser, as_of_date: date | None = None):
    """Each thing that is held, from the statements and from what was typed."""
    _not_built()


class AssetPoint(BaseModel):
    day: date
    units: Decimal | None
    price: Decimal | None
    native_amount: Decimal


class AssetRecord(BaseModel):
    day: date
    origin: Literal["statement", "derived", "matched", "opening", "before_books", "to_match"]
    side: Literal["BUY", "SELL"] | None
    units: Decimal | None
    price: Decimal | None
    native_amount: Decimal | None
    trade_id: UUID | None  # a typed trade: `PUT` and `DELETE /trades/{trade_id}`
    transaction_id: UUID | None
    file_id: UUID | None


class AssetPrice(BaseModel):
    day: date
    price: Decimal
    currency: str
    source: Literal["statement", "typed", "fetched", "trade"]


class Asset(AssetRow):
    series: list[AssetPoint]  # the oldest first
    records: list[AssetRecord]
    prices: list[AssetPrice]


@router.get("/assets/item", response_model=Asset)
async def asset(
    user_id: CurrentUser,
    symbol: Annotated[str | None, Query(max_length=200)] = None,
    kind: Annotated[str | None, Query(max_length=200)] = None,
    name: Annotated[str | None, Query(max_length=200)] = None,
):
    """One security by `symbol`, or one typed thing by `kind` and `name`."""
    _not_built()


class PaymentLine(BaseModel):
    transaction_id: UUID
    day: date
    memo: str
    amount: Decimal
    currency: str


class AssetPreview(BaseModel):
    # "match": a line of a statement paid it; "taken": that line pays something else already; "settled": it is already
    # filed as something else; "waits": no statement of that day is in yet; "no_payment": none was asked for.
    outcome: Literal["match", "taken", "settled", "waits", "no_payment"]
    line: PaymentLine | None


@router.post("/assets/preview", response_model=AssetPreview)
async def preview_asset(body: NewAsset, user_id: CurrentUser):
    """What `POST /assets` would do with the payment. Nothing is written."""
    _not_built()


@router.put("/trades/{trade_id}", status_code=204)
async def change_trade(trade_id: UUID, body: TradeIn, user_id: CurrentUser) -> None:
    """Change a typed trade."""
    _not_built()


# Rates, one transaction, and the records


@router.delete("/exchange-rates", status_code=204)
async def remove_rate(user_id: CurrentUser, currency: Annotated[str, Query(min_length=3, max_length=3)], day: date):
    """Take back a rate that a person set: the fetched one of the day, if any, counts again."""
    _not_built()


class MoneyOf(BaseModel):
    currency: str
    amount: Decimal


class ExchangeCard(BaseModel):
    currency: str  # of `difference`
    sold: MoneyOf
    bought: MoneyOf
    deal_rate: Decimal
    day_rate: Decimal | None
    rate_day: date | None
    difference: Decimal | None  # what the deal got over the rate of the day; None without that rate


@router.get("/transactions/{transaction_id}/exchange", response_model=ExchangeCard)
async def transaction_exchange(transaction_id: UUID, user_id: CurrentUser):
    """Of an exchange of currencies: both sides, the rate of the deal and that of the day. 404 for anything else."""
    _not_built()


class Record(BaseModel):
    kind: Literal["file", "note", "price", "asset", "trade"]
    id: UUID
    title: str
    accounts: list[str]
    first_day: date | None
    last_day: date | None
    added_at: datetime
    state: Literal["working", "to_do", "done"]
    reason: str
    rows: int


class RecordList(BaseModel):
    items: list[Record]


@router.get("/records", response_model=RecordList)
async def records(
    user_id: CurrentUser,
    order: Literal["period", "added"] = "period",
    state: Literal["working", "to_do", "done"] | None = None,
):
    """Everything that was put in: the files, and what was typed."""
    _not_built()


# Kinds of assets of one's own


class NewAssetKind(BaseModel):
    name: Name
    unit: Name  # what one of them is called
    price_source: Literal["typed", "statement", "market"]


class AssetKindOut(NewAssetKind):
    id: UUID


class AssetKindList(BaseModel):
    items: list[AssetKindOut]  # of one's own; the built-in kinds are the values of `kind` of `POST /assets`


@router.get("/asset-kinds", response_model=AssetKindList)
async def asset_kinds(user_id: CurrentUser):
    _not_built()


@router.post("/asset-kinds", response_model=AssetKindOut, status_code=201)
async def add_asset_kind(body: NewAssetKind, user_id: CurrentUser):
    _not_built()


@router.delete("/asset-kinds/{kind_id}", status_code=204)
async def remove_asset_kind(kind_id: UUID, user_id: CurrentUser) -> None:
    _not_built()


# Refunds


class RefundSide(BaseModel):
    transaction_id: UUID
    day: date
    memo: str
    amount: Decimal
    currency: str


class Refunds(BaseModel):
    refund_of: RefundSide | None  # of a refund: the purchase that it gives back
    refunded_by: list[RefundSide]  # of a purchase


class RefundOf(BaseModel):
    purchase_id: UUID | None  # None: it is the refund of no known purchase


@router.get("/transactions/{transaction_id}/refunds", response_model=Refunds)
async def refunds(transaction_id: UUID, user_id: CurrentUser):
    """A refund is a transaction of its own, on its own day, linked to the purchase."""
    _not_built()


@router.put("/transactions/{transaction_id}/refunds", status_code=204)
async def link_refund(transaction_id: UUID, body: RefundOf, user_id: CurrentUser) -> None:
    _not_built()
