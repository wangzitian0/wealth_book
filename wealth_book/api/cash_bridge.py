"""`/reports/cash-flow/bridge`: why the cash of a period moved by another amount than its profit."""

from datetime import date
from decimal import Decimal
from typing import Literal
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel

from wealth_book import reporting
from wealth_book.api.deps import CurrentUser, period
from wealth_book.api.reports import ViewCurrency

router = APIRouter(prefix="/reports", tags=["reports"])


class BridgeStep(BaseModel):
    key: Literal[
        "realized_gain",
        "non_cash_value",
        "card_debt",
        "fund_trades",
        "asset_purchases",
        "loan_principal",
        "in_transit",
        "unexplained_not_in_bank",
        "statement_difference",
        "rates",
    ]
    amount: Decimal


class CashBucket(BaseModel):
    """Money that no label of the group takes."""

    key: Literal["no_label", "card_without_rows", "in_transit", "unexplained"]
    money_in: Decimal  # both are sizes: `net` is the one less the other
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


@router.get("/cash-flow/bridge", response_model=CashBridge)
async def cash_bridge(
    user_id: CurrentUser,
    start_date: date,
    end_date: date,
    group_id: UUID | None = None,
    view: ViewCurrency = None,
):
    """From profit to cash."""
    start, end = period(start_date, end_date)
    books = await reporting.books_for(user_id, end, start, view=view)
    return reporting.cash_bridge(books, start, end, group_id)
