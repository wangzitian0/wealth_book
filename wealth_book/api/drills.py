"""From one figure of a report to what it is made of. The parts of each answer add up exactly to the figure: the groups
to net assets, the steps to a line of the balance sheet, the cards, the entries and the sources to a line of the income
statement. Money is as everywhere worked out by the server: `amount` is in the currency of the response,
`native_amount` in `source_currency`. `currency` reads each in another currency than the base one.
"""

from datetime import date
from decimal import Decimal
from typing import Literal
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel

from wealth_book import book, extraction, reporting
from wealth_book.api.deps import CurrentUser, Name, period
from wealth_book.api.reports import ViewCurrency
from wealth_book.reporting.account_steps import account_statement as account_steps
from wealth_book.reporting.category import category_statement as category_entries
from wealth_book.reporting.exchange import exchange_sources as sources_of_exchange
from wealth_book.reporting.gaps import gaps as gap_cards
from wealth_book.reporting.position import position as position_of

router = APIRouter(prefix="/reports", tags=["reports"])


class PositionGroup(BaseModel):
    key: Literal["property", "investments", "cash", "debts", "other", "in_transit"]
    amount: Decimal  # of debts: what is owed, above zero
    change: Decimal | None  # since `compare_to`; None: the books had nothing then
    carried_from: date | None  # the oldest day of a balance that is carried into the amount


class Position(BaseModel):
    as_of_date: date
    compare_to: date
    currency: str
    groups: list[PositionGroup]  # all six, their debts off and the others on come to `net_assets`
    net_assets: Decimal
    change: Decimal | None


@router.get("/position", response_model=Position)
async def position(user_id: CurrentUser, as_of_date: date, compare_to: date, view: ViewCurrency = None):
    """What is held and owed in the few groups that the home screen shows, and how each moved."""
    period(compare_to, as_of_date)
    books = await reporting.books_for(user_id, as_of_date, compare_to, view=view)
    return position_of(books, as_of_date, compare_to, await book.coverage(user_id, as_of_date))


class AccountStep(BaseModel):
    # opening: before the period, or what a file states first; carried: before it, where no file of the period holds the
    # account; unexplained: of days that no file covers; statement_gap: of a statement whose rows do not reach its printed balance.
    kind: Literal["opening", "carried", "movement", "unexplained", "statement_gap", "revaluation", "rates"]
    account_id: UUID  # of the part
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
    total: Decimal  # of its lines of the balance sheet at the end, what it holds in securities included
    parts: list[AccountPart]  # the balances of the number, or the accounts that a person put under it
    steps: list[AccountStep]  # their `amount`s add up to `total`


@router.get("/account", response_model=AccountStatement)
async def account_statement(
    user_id: CurrentUser, account_id: UUID, start_date: date, end_date: date, view: ViewCurrency = None
):
    """How a line of the balance sheet comes to be: from the opening balance to the total, step by step. It takes the
    place of `/reports/balance-sheet/entries` for the line of an account. `account_id` is that of an account of the
    sheet, or the `holder_id` of an account number."""
    period(start_date, end_date)
    books = await reporting.books_for(user_id, end_date, start_date, view=view)
    balances = await book.balances(user_id)
    found = account_steps(books, user_id, account_id, start_date, end_date, balances)
    sources = await extraction.sources(user_id, {of["source"] for of in found["steps"] if of["source"]})
    for step in found["steps"]:
        source = step.pop("source")
        step["file_id"] = sources[source].file_id if source in sources else None
    members = found.pop("members")
    covered = [of for of in await book.coverage(user_id, end_date) if of.account_id in members]
    return found | {
        "institution": next((of.institution for of in covered if of.institution), None),
        "number_ending": next((of.number_ending for of in covered if of.number_ending), None),
    }


class Gap(BaseModel):
    account_id: UUID
    name: str
    source_currency: str
    balance_before: Decimal | None  # None: no file says anything of the account before these months
    balance_after: Decimal | None  # None: no file says anything of it after them
    native_amount: Decimal | None  # what no record says of the months in between; None without both balances
    amount: Decimal | None  # the same in the currency of the response, at the rate of the end of the period


class GapCard(BaseModel):
    name: str
    institution: str | None
    number_ending: str | None
    months: list[str]  # "2026-05": that no file holds, a stretch of them
    parts: list[Gap]
    amount: Decimal | None


class GapList(BaseModel):
    currency: str
    total: Decimal  # of the sizes of the amounts
    # The largest first. Their amounts add up to the unexplained of days that no file covers of the income statement.
    items: list[GapCard]


@router.get("/gaps", response_model=GapList)
async def gaps(user_id: CurrentUser, start_date: date, end_date: date, view: ViewCurrency = None):
    """The missing statements, with what each one would explain."""
    period(start_date, end_date)
    books = await reporting.books_for(user_id, end_date, start_date, view=view)
    holders = {key: of.holder_id for key, of in (await book.balances(user_id)).items()}
    today = date.today()
    covered = await book.coverage(user_id, today)
    return gap_cards(books, user_id, start_date, end_date, today, covered, holders)


class CategoryEntry(BaseModel):
    transaction_id: UUID | None
    day: date
    memo: str
    account_id: UUID
    source_currency: str
    native_amount: Decimal  # above zero: it adds to what was earned, or to what was spent
    rate: Decimal | None
    amount: Decimal


class UnexplainedOf(BaseModel):
    account_id: UUID
    name: str
    months: list[str]
    source_currency: str
    native_amount: Decimal  # above zero: money came in; below: it went
    amount: Decimal


class CategoryStatement(BaseModel):
    category: str
    currency: str
    total: Decimal  # of `items` and `unexplained`
    items: list[CategoryEntry]  # of every account and currency, the latest first
    unexplained: list[UnexplainedOf]  # only of the two categories of what no record says


@router.get("/income-statement/category", response_model=CategoryStatement)
async def category_statement(
    user_id: CurrentUser, category: Name, start_date: date, end_date: date, view: ViewCurrency = None
):
    """All that one category came to. `category` is a node of the statement (`nodes`) or the category of a line;
    `UNEXPLAINED` is what no record says of days that no file covers, `UNEXPLAINED_ON_STATEMENTS` what a statement
    does not add up by. `/reports/income-statement/entries` answers for one account and currency."""
    period(start_date, end_date)
    books = await reporting.books_for(user_id, end_date, view=view)
    return category_entries(books, user_id, category, start_date, end_date)


class ExchangeSource(BaseModel):
    # account: a balance of money or debt; asset: a typed one; conversion: an exchange against the rate of its day.
    kind: Literal["account", "asset", "conversion", "other"]
    name: str
    account_id: UUID | None
    transaction_id: UUID | None  # of a conversion
    source_currency: str
    amount: Decimal


class ExchangeSources(BaseModel):
    currency: str
    total: Decimal  # `exchange_gain` of the income statement
    items: list[ExchangeSource]  # they add up to `total`


@router.get("/income-statement/exchange", response_model=ExchangeSources)
async def exchange_sources(user_id: CurrentUser, start_date: date, end_date: date, view: ViewCurrency = None):
    """What the exchange gain is made of."""
    period(start_date, end_date)
    books = await reporting.books_for(user_id, end_date, start_date, view=view)
    return sources_of_exchange(books, start_date, end_date)
