"""`/accounts`, `/journal-entries`, `/resolutions`, `/book-rows`, `/categories`, `/payers`, `/payee-rules`,
`/to-confirm`, `/exchange-rates`, and what a person says back to the books and to the prices."""

from collections import defaultdict
from dataclasses import asdict
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from wealth_book import book, extraction, ledger, llm, pricing, reporting
from wealth_book.api.deps import CurrentUser, Name, Offset, enqueue_job, enqueue_matching
from wealth_book.api.tags import judge_labels_again
from wealth_book.platform import errors, users
from wealth_book.platform.database import session

router = APIRouter(tags=["books"])
JUDGE_JOB = "book.judge"  # judges the payers of a user again


class BalanceOut(BaseModel):
    currency: str
    amount: Decimal
    base_amount: Decimal | None


class OnStatementOut(BaseModel):
    """What one statement called a balance of an account number, and on what basis it was filed there."""

    model_config = ConfigDict(from_attributes=True)

    file_id: UUID
    name: str  # as written; empty where the statement names none
    how: str  # "name", "only", "continues", "new", "opens", or what a person said: "same" or "apart"
    end: date | None


class LeftOutOut(BaseModel):
    """A later statement of the number does not list the balance."""

    model_config = ConfigDict(from_attributes=True)

    balance: Decimal
    listed_until: date
    statement_end: date
    file_id: UUID
    state: Literal["ask", "still", "closed"]  # "ask": carried until a person says
    by_total: bool  # the total that the statement prints says so


class AccountOut(BaseModel):
    id: UUID
    type: ledger.AccountType
    nature: ledger.Nature | None
    kind_guessed: bool  # True: only the model has said what kind of account it is
    name: str
    currency: str
    confirmed: bool
    category: str | None
    parent_id: UUID | None  # the account that this one is part of
    made: bool  # True: a person made it, and can delete it while nothing is on it
    code: str | None
    description: str | None
    active: bool  # False: deactivated by the person, and not offered for anything new
    file_ids: list[UUID]
    merged_ids: list[UUID]  # the accounts that a person merged into it, each of which can be taken out again
    balances: list[BalanceOut]
    holder_id: UUID | None  # the same for the balances of one account number; None where no file is of the account
    statements: list[OnStatementOut]  # the latest first
    left_out: LeftOutOut | None
    # Nothing ever stated a balance of it and the books add up to less than nothing: what it holds is not known.
    balance_unknown: bool = False


class AccountList(BaseModel):
    items: list[AccountOut]


class SpanOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    start: date
    end: date


class CoverageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    account_id: UUID
    name: str
    currency: str
    months: list[str]  # "2026-01": those of which a file holds a day
    missing: list[str]  # those of which none does, between the first and the last one held
    gaps: list[SpanOut]
    overlaps: list[SpanOut]
    latest: date
    days_old: int
    stale: bool
    balance: Decimal | None  # what the latest file says the account ends with
    institution: str | None
    number_ending: str | None  # the last four of its number
    ended: date | None  # of a balance at zero or closed: no statement is expected after it


class CoverageList(BaseModel):
    as_of_date: date
    stale_after_days: int
    items: list[CoverageOut]


class LineOut(BaseModel):
    account_id: UUID
    direction: ledger.Direction
    amount: Decimal
    currency: str
    rate: Decimal | None
    base_amount: Decimal | None
    category: str | None


class FileRef(BaseModel):
    id: UUID
    name: str


class EntryOut(BaseModel):
    id: UUID
    day: date
    memo: str
    source_id: UUID
    base_currency: str
    lines: list[LineOut]
    gap_from: date | None
    gap_to: date | None
    typed: bool  # True: a person typed it
    month_only: bool  # the person knows its month alone: `day` is the last of it
    draft: bool  # True: it is in no report until it is posted
    void_reason: str | None
    files: list[FileRef]  # those that the entry is from; a typed one, those of the rows that it stands for


class EntryList(BaseModel):
    items: list[EntryOut]


class ResolutionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    row_id: UUID
    account_id: UUID
    event_id: UUID
    other_event_id: UUID | None
    reason: str
    typed_id: UUID | None  # the entry that a person typed and that stands for this row
    transaction_id: UUID  # the transaction of the books that the row is booked in


class ResolutionList(BaseModel):
    items: list[ResolutionOut]


# The database holds no zero byte in a text.
AccountName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, pattern=r"^[^\x00]*$")]
AccountCode = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50, pattern=r"^[^\x00]*$")
]
Description = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500, pattern=r"^[^\x00]*$")
]


# What a person can say an account is.
Kind = Literal[tuple(book.KINDS)]


class NewAccount(BaseModel):
    name: AccountName
    type: ledger.AccountType
    currency: str
    kind: Kind | None = None
    parent_id: UUID | None = None
    code: AccountCode | None = None
    description: Description | None = None


class MergedInto(BaseModel):
    model_config = ConfigDict(extra="forbid")

    into_id: UUID


class OmittedAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    answer: Literal["still", "closed"] | None  # None takes it back


class FilingAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Annotated[str, Field(min_length=1, max_length=200)]  # as a statement writes it
    answer: Literal["same", "apart"] | None  # None takes it back


class AccountChanges(BaseModel):
    """What is left out stays. None takes back what the person said."""

    name: AccountName | None = None
    kind: Kind | None = None
    parent_id: UUID | None = None
    code: AccountCode | None = None
    description: Description | None = None
    active: bool | None = None  # False deactivates the account, True takes it into use again


class MovementOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    row_id: UUID
    file_id: UUID
    day: date
    text: str
    amount: Decimal
    by_person: bool
    picture: str  # what a picture in the file says of it; empty without one


class PointOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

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
    name: str
    file_id: UUID | None
    account_id: UUID | None
    reason: str | None
    money_in: bool | None
    currency: str | None
    amount: Decimal | None
    base_amount: Decimal | None
    day: date | None
    gap_from: date | None
    gap_to: date | None
    row_id: UUID | None
    category: book.Category | None
    account: str | None
    by_person: bool
    transfer: bool
    movements: list[MovementOut]
    transaction_id: UUID | None  # of a "note": the transaction that waits; of a "same": the one that is asked about
    receipt: bool  # of a "note": it is a receipt, not something that a person typed
    balance_name: str | None  # of a "filing": the name that the statement writes
    payer: str | None  # of a "payer": who it is; it stays when a newer row changes `name` and `row_id`


class PointList(BaseModel):
    items: list[PointOut]


Memo = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500, pattern=r"^[^\x00]*$")]
Amount = Annotated[Decimal, Field(gt=0, max_digits=19, decimal_places=4)]
RateOfOne = Annotated[Decimal, Field(gt=0, max_digits=19, decimal_places=6)]  # of one unit in the base currency


class TypedLine(BaseModel):
    account_id: UUID | None = None  # None: what the money was for is not said, and is to confirm
    direction: ledger.Direction
    amount: Amount
    rate: RateOfOne | None = None  # of the account's currency; left out, it is looked up


class TypedEntry(BaseModel):
    day: date
    memo: Memo
    lines: list[TypedLine] = Field(min_length=2, max_length=100)
    draft: bool = False  # True: kept, and in the books only once it is posted
    month_only: bool = False  # True: only the month of `day` is known; it is kept as the last day of the month
    counterparty: Name | None = None  # who is on the other side


class TriedEntry(BaseModel):
    """A note that is not kept yet: what of a `TypedEntry` decides where it goes."""

    day: date
    lines: list[TypedLine] = Field(min_length=2, max_length=100)
    month_only: bool = False


class LineOfFile(BaseModel):
    file_id: UUID
    file_name: str
    day: date
    money_in: bool
    amount: Decimal
    currency: str
    text: str


class Foreseen(BaseModel):
    """What the books would make of a note that is not kept yet. `line`: it is a line of a file, and only says what
    that money was for. `waits`: it is counted nowhere until the person answers. `counted`: it counts as typed."""

    outcome: Literal["line", "waits", "counted"]
    why: Literal["", "covered", "alike", "fills"]  # `fills`: counted, and exactly what a gap lacked
    line: LineOfFile | None  # the line that it is, or that it looks like


Month = Annotated[str, StringConstraints(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")]


class NewTotal(BaseModel):
    account_id: UUID
    first_month: Month
    last_month: Month | None = None  # None: one month
    # Of what the account held, or of what was owed on it; negative: it went down.
    change: Annotated[Decimal, Field(max_digits=19, decimal_places=4)]


class TotalOut(BaseModel):
    id: UUID
    account_id: UUID
    first_month: str  # "2025-11"
    last_month: str
    change: Decimal
    currency: str
    used: bool  # False: statements say these months, so the total is not looked at
    unexplained: Decimal  # of `change`, what no record says


class TotalList(BaseModel):
    items: list[TotalOut]


class KindSuggestions(BaseModel):
    asked: int  # the accounts whose kind nobody knew
    suggested: int  # those of them that the model gave one


class OpeningBalances(BaseModel):
    day: date
    # By account: what it held, or what was owed on it, at the start of that day.
    balances: dict[UUID, Amount] = Field(min_length=1, max_length=500)
    memo: Memo = "Opening balance"


class Created(BaseModel):
    id: UUID


class Voiding(BaseModel):
    reason: Memo


class CategoryOut(BaseModel):
    code: book.Category
    label: str
    side: Literal["in", "out", "either"]  # income, spending, or neither earned nor spent
    meaning: str
    takes_account: bool  # a person can name an account of their own under it
    accounts: list[str]  # those that they have named, their own nodes among them


class CategoryNode(BaseModel):
    """A node of the category tree. A posting on it is one of `category`, on the account `account`."""

    ref: str
    parent: str | None
    kind: Literal["side", "upper", "category", "own"]
    label: str  # an upper node: what the standard calls it; a category: its code; one's own: its name
    category: book.Category | None
    account: str | None


class CategoryList(BaseModel):
    items: list[CategoryOut]
    nodes: list[CategoryNode]  # the tree, its upper levels as the chosen standard has them


class NewCategoryNode(BaseModel):
    parent: Name  # the `ref` of the node that it is under
    name: Name


class Word(BaseModel):
    row_id: UUID
    category: book.Category | None  # None takes the word back
    for_payer: bool = False  # True: it holds for every movement of the payer of this row
    account: AccountName | None = None  # an account of the category; one that is not there yet is made


class Words(BaseModel):
    items: list[Word]


class PayeeRuleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    payee: str
    money_in: bool
    category: book.Category
    account: str | None


class PayeeRuleList(BaseModel):
    items: list[PayeeRuleOut]  # the latest said first


class OtherSideOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    file_id: UUID
    account: str
    day: date


class BookRowOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    row_id: UUID
    category: book.Category
    account: str | None  # the account of the category that a person named
    by_person: bool
    single: bool  # True: a person said it of this movement alone
    transfer: OtherSideOut | None  # where the same money is on another own account
    typed: bool  # True: an entry that a person typed stands for it
    transaction_id: UUID  # the transaction that it is booked in, or struck out of
    file_id: UUID
    own_account: str  # the account of the person that the row is of
    counterparty: str  # who is on the other side, as far as the row says
    # "duplicate": another file lists the same money; "evidence": a receipt of a line of a statement; "struck": a person
    # struck it out; "read_wrong": the person typed what it moved in truth.
    state: Literal["counted", "duplicate", "evidence", "struck", "read_wrong"]
    day: date
    money_in: bool
    amount: Decimal
    currency: str
    base_amount: Decimal | None  # in the base currency, at the rate of its day
    text: str  # as the file prints it


class BookRowList(BaseModel):
    items: list[BookRowOut]


class Rate(BaseModel):
    currency: str
    day: date
    rate: Decimal = Field(gt=0, max_digits=19, decimal_places=6)  # one unit of it in the base currency


class StoredPrice(BaseModel):
    day: date
    currency: str
    price: Decimal  # of one unit
    stated: bool  # True: a person said it; False: the close of the market


class StoredPriceList(BaseModel):
    items: list[StoredPrice]


class Price(BaseModel):
    symbol: str = Field(min_length=1, max_length=200)  # or the name of a security that has no symbol
    day: date
    currency: str
    price: Decimal = Field(gt=0, max_digits=19, decimal_places=8)  # of one unit


@router.get("/accounts", response_model=AccountList)
async def accounts(user_id: CurrentUser, as_of: date | None = None):
    files = await book.files_of_accounts(user_id)
    merged: defaultdict[UUID, list[UUID]] = defaultdict(list)
    for old, into in (await book.merged_accounts(user_id)).items():
        merged[into].append(old)
    made = await book.made_accounts(user_id)
    guessed = await book.guessed_kinds(user_id)
    # As the reports have them: a sale takes out of its account what was put in, not what it brought.
    books = await reporting.load(user_id, as_of or date.max)
    of_number = await book.balances(user_id)
    unrated = {
        (line.account_id, line.currency)
        for entry in books.entries
        for line in entry.lines
        if ledger.base_amount(line, books.base) is None
    }
    balances: defaultdict[UUID, list] = defaultdict(list)
    for key, of in sorted(reporting.sums(books, books.entries).items()):
        base_amount = None if key in unrated else of.booked
        balances[key[0]].append(BalanceOut(currency=key[1], amount=of.native, base_amount=base_amount))
    return {
        "items": [
            AccountOut(
                id=account.id,
                type=account.type,
                nature=account.nature,
                kind_guessed=account.id in guessed,
                name=account.name,
                currency=account.currency,
                confirmed=account.confirmed,
                category=account.category,
                parent_id=account.parent_id,
                made=account.id in made,
                code=account.code,
                description=account.description,
                active=account.active,
                file_ids=files.get(account.id, []),
                merged_ids=merged.get(account.id, []),
                balances=balances.get(account.id, []),
                holder_id=filed.holder_id if (filed := of_number.get(account.id)) else None,
                statements=filed.statements if filed else [],
                left_out=filed.left_out if filed else None,
                balance_unknown=reporting.is_unknown(books, account.id, as_of or date.max),
            )
            for account in await ledger.accounts(user_id)
        ]
    }


async def _files_of(user_id: UUID, entries: list[ledger.Entry]) -> dict[UUID, list[FileRef]]:
    """The files that each entry is from: that of its source, and each other one that lists the same movement."""
    listed = await book.rows_of_transactions(user_id, [entry.id for entry in entries])
    of_entry = {entry.id: [entry.source_id, *listed.get(entry.id, [])] for entry in entries}
    sources = await extraction.sources(user_id, {one for of in of_entry.values() for one in of})
    found = {}
    for entry_id, ids in of_entry.items():
        files = {sources[one].file_id: sources[one].file_name for one in ids if one in sources}
        found[entry_id] = [FileRef(id=key, name=name) for key, name in files.items()]
    return found


def line_out(line: ledger.Line, base: str) -> LineOut:
    return LineOut(
        account_id=line.account_id,
        direction=line.direction,
        amount=line.amount,
        currency=line.currency,
        rate=line.rate,
        base_amount=ledger.base_amount(line, base),
        category=line.category,
    )


def _entry_out(
    entry: ledger.Entry, files: list[FileRef], month_only: bool, void_reason: str | None = None, draft: bool = False
) -> EntryOut:
    return EntryOut(
        id=entry.id,
        day=entry.day,
        memo=entry.memo,
        source_id=entry.source_id,
        base_currency=entry.base_currency,
        lines=[line_out(line, entry.base_currency) for line in entry.lines],
        gap_from=entry.gap_from,
        gap_to=entry.gap_to,
        typed=entry.typed,
        month_only=month_only,
        draft=draft,
        void_reason=void_reason,
        files=files,
    )


@router.get("/accounts/coverage", response_model=CoverageList)
async def coverage(user_id: CurrentUser, as_of_date: date | None = None):
    """What the files cover of each account that they are of, and how old the latest one is on `as_of_date`."""
    day = as_of_date or date.today()
    return {"as_of_date": day, "stale_after_days": book.STALE_AFTER_DAYS, "items": await book.coverage(user_id, day)}


@router.post("/accounts", response_model=Created, status_code=201)
async def create_account(body: NewAccount, user_id: CurrentUser):
    said = (body.kind, body.parent_id, body.code, body.description)
    return {"id": await book.create_account(user_id, body.name, body.type, body.currency, *said)}


@router.post("/accounts/kind-suggestions", response_model=KindSuggestions)
async def suggest_kinds(user_id: CurrentUser):
    """Ask the model what kind the accounts are that nobody knows the kind of."""
    try:
        asked, suggested = await book.suggest_kinds(user_id)
    except llm.ModelCallFailed as error:
        if error.kind is llm.ModelFailureKind.NOT_CONFIGURED:
            raise errors.Unavailable("No AI model is set up, so it cannot be asked.") from error
        raise errors.Unavailable("The AI could not be asked. Try again in a moment.") from error
    return {"asked": asked, "suggested": suggested}


@router.put("/accounts/opening-balances", status_code=204)
async def set_opening_balances(body: OpeningBalances, user_id: CurrentUser) -> None:
    await book.set_opening_balances(user_id, body.day, body.balances, body.memo)


@router.patch("/accounts/{account_id}", status_code=204)
async def change_account(account_id: UUID, body: AccountChanges, user_id: CurrentUser) -> None:
    await book.change_account(user_id, account_id, {name: getattr(body, name) for name in body.model_fields_set})


@router.post("/accounts/{account_id}/merge", status_code=204)
async def merge_account(account_id: UUID, body: MergedInto, user_id: CurrentUser) -> None:
    """Say that the account is the same as another one: the files of both are of the other one then."""
    await book.merge_account(user_id, account_id, body.into_id)


@router.post("/accounts/{account_id}/unmerge", status_code=204)
async def unmerge_account(account_id: UUID, user_id: CurrentUser) -> None:
    """Take back that the account, which is in another one now, is the same as it."""
    await book.unmerge_account(user_id, account_id)


@router.post("/accounts/{account_id}/omitted", status_code=204)
async def answer_omitted(account_id: UUID, body: OmittedAnswer, user_id: CurrentUser) -> None:
    """Say of a balance that a later statement leaves out whether it is still there or closed."""
    await book.answer_omitted(user_id, account_id, body.answer)


@router.post("/accounts/{account_id}/filing", status_code=204)
async def answer_filing(account_id: UUID, body: FilingAnswer, user_id: CurrentUser) -> None:
    """Say whether a name that statements give a balance is of this one, or of one of its own."""
    await book.answer_filing(user_id, account_id, body.name, body.answer)


@router.delete("/accounts/{account_id}", status_code=204)
async def delete_account(account_id: UUID, user_id: CurrentUser) -> None:
    await book.delete_account(user_id, account_id)


@router.get("/journal-entries", response_model=EntryList)
async def journal_entries(
    user_id: CurrentUser,
    limit: Annotated[int, Query(ge=1, le=5000)] = 500,
    offset: Offset = 0,
    status: Literal["posted", "void", "draft"] = "posted",
    newest_first: bool = False,
    typed: bool | None = None,
    account_id: UUID | None = None,
):
    """The entries of the books, or those of a person that are voided or still drafts. With `account_id`: those of
    one account."""
    if status != "posted":
        if status == "void":
            apart = await book.voided(user_id)
        else:
            apart = [(entry, None) for entry in await book.drafts(user_id)]
        of_account = [
            (entry, reason)
            for entry, reason in apart
            if account_id is None or any(line.account_id == account_id for line in entry.lines)
        ]
        page = of_account[offset : offset + limit]
        months = await book.month_notes(user_id)
        draft = status == "draft"
        return {"items": [_entry_out(of, [], of.id in months, reason, draft) for of, reason in page]}
    if account_id and account_id not in {of.id for of in await ledger.accounts(user_id)}:
        raise errors.NotFound("There is no such account of yours")
    found = await ledger.entries(
        user_id, limit=limit, offset=offset, newest_first=newest_first, typed=typed, account_id=account_id
    )
    files = await _files_of(user_id, found)
    months = await book.month_notes(user_id)
    return {"items": [_entry_out(of, files[of.id], months.get(of.id) == of.day) for of in found]}


@router.post("/journal-entries", response_model=Created, status_code=201)
async def type_entry(body: TypedEntry, user_id: CurrentUser):
    lines = [book.NewLine(of.account_id, of.direction, of.amount, of.rate) for of in body.lines]
    entry_id = await book.type_entry(
        user_id, body.day, body.memo, lines, body.draft, body.month_only, body.counterparty
    )
    if not body.draft:
        await enqueue_matching(user_id)
    return {"id": entry_id}


@router.post("/journal-entries/preview", response_model=Foreseen)
async def preview_entry(body: TriedEntry, user_id: CurrentUser):
    """What would happen if this note were kept. Nothing is written."""
    lines = [book.NewLine(of.account_id, of.direction, of.amount, of.rate) for of in body.lines]
    found = await book.foresee(user_id, body.day, lines, body.month_only)
    line = None
    if row := found.row:
        name = (await extraction.get_file(user_id, row.file_id)).name
        line = LineOfFile(
            file_id=row.file_id,
            file_name=name,
            day=row.on,
            money_in=row.money_in,
            amount=row.amount,
            currency=row.currency,
            text=row.text,
        )
    return Foreseen(outcome=found.outcome, why=found.why, line=line)


def _month(month: str) -> date:
    return date.fromisoformat(f"{month}-01")


@router.get("/noted-totals", response_model=TotalList)
async def noted_totals(user_id: CurrentUser):
    """What the person noted that accounts changed by over months, the latest month first."""
    found = [
        TotalOut(
            id=of.id,
            account_id=of.account_id,
            first_month=f"{of.first_day:%Y-%m}",
            last_month=f"{of.last_day:%Y-%m}",
            change=of.change,
            currency=of.currency,
            used=of.used,
            unexplained=of.unexplained,
        )
        for of in await book.noted_totals(user_id)
    ]
    return {"items": found}


@router.post("/noted-totals", response_model=Created, status_code=201)
async def note_total(body: NewTotal, user_id: CurrentUser):
    """Note what an account changed by over a month or months. It counts where no statement says those months."""
    first, last = _month(body.first_month), _month(body.last_month or body.first_month)
    return {"id": await book.note_total(user_id, body.account_id, first, last, body.change)}


@router.delete("/noted-totals/{total_id}", status_code=204)
async def void_total(total_id: UUID, user_id: CurrentUser) -> None:
    await book.void_total(user_id, total_id)


@router.post("/journal-entries/{entry_id}/post", status_code=204)
async def post_entry(entry_id: UUID, user_id: CurrentUser) -> None:
    await book.post_entry(user_id, entry_id)
    await enqueue_matching(user_id)


@router.delete("/journal-entries/{entry_id}", status_code=204)
async def delete_draft(entry_id: UUID, user_id: CurrentUser) -> None:
    await book.delete_draft(user_id, entry_id)


@router.post("/journal-entries/{entry_id}/void", status_code=204)
async def void_entry(entry_id: UUID, body: Voiding, user_id: CurrentUser) -> None:
    await book.void_entry(user_id, entry_id, body.reason)


@router.post("/journal-entries/{entry_id}/restore", status_code=204)
async def restore_entry(entry_id: UUID, user_id: CurrentUser) -> None:
    """Take a voided entry into the books again."""
    await book.restore_entry(user_id, entry_id)


@router.get("/resolutions", response_model=ResolutionList)
async def resolutions(
    user_id: CurrentUser,
    limit: Annotated[int, Query(ge=1, le=5000)] = 500,
    offset: Offset = 0,
):
    return {"items": await book.resolutions(user_id, limit=limit, offset=offset)}


_SIDES = {ledger.AccountType.INCOME: "in", ledger.AccountType.EXPENSE: "out"}


@router.get("/book-rows", response_model=BookRowList)
async def book_rows(user_id: CurrentUser, file_id: UUID | None = None):
    """What the books say of each row of a file, or of every file without `file_id`. A row that they have not taken in
    is not in the list."""
    if file_id is not None:
        await extraction.get_file(user_id, file_id)
    return {"items": await book.file_rows(user_id, file_id)}


@router.get("/categories", response_model=CategoryList)
async def categories(user_id: CurrentUser):
    """The categories that a person can choose, and the tree that they stand in with the person's own nodes."""
    named = await book.named_accounts(user_id)
    own = await book.own_nodes(user_id)
    for node in own:
        named[node.category] = sorted({*named.get(node.category, []), node.name})
    async with session() as db:
        standard = (await users.settings_of(db, user_id)).accounting_standard
    return {
        "items": [
            CategoryOut(
                code=code,
                label=code.value.replace("_", " ").capitalize(),
                side=_SIDES.get(of.type, "either"),
                meaning=of.meaning,
                takes_account=of.type is not None,
                accounts=named.get(code, []),
            )
            for code, of in book.CATEGORIES.items()
            if code is not book.Category.TO_CONFIRM
        ],
        "nodes": book.category_nodes(book.Standard(standard), own),
    }


@router.post("/category-nodes", response_model=CategoryNode, status_code=201)
async def add_category_node(body: NewCategoryNode, user_id: CurrentUser):
    """A node of one's own, under an upper node, a category or another of one's own."""
    node = await book.add_node(user_id, body.parent, body.name)
    return CategoryNode(
        ref=node.ref, parent=node.parent, kind="own", label=node.name, category=node.category, account=node.name
    )


@router.delete("/category-nodes/{node_id}", status_code=204)
async def remove_category_node(node_id: UUID, user_id: CurrentUser) -> None:
    """With what is under it. What was posted there stays in its category."""
    await book.remove_node(user_id, str(node_id))


@router.get("/payers", response_model=PointList)
async def payers(user_id: CurrentUser):
    return {"items": await book.payer_list(user_id)}


class JudgingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    running: bool
    judged: int | None  # how many payers the last one judged; null: none ran, or it has not ended


@router.get("/payers/judging", response_model=JudgingOut)
async def judging(user_id: CurrentUser):
    return await book.judging(user_id)


@router.post("/payers/judging", status_code=202, response_model=JudgingOut)
async def judge_again(user_id: CurrentUser):
    """Have the model judge every payer that no person said, once more."""
    await book.judging_asked(user_id)
    try:
        await enqueue_job(JUDGE_JOB, {"user_id": str(user_id)})
    except errors.Unavailable:
        await book.judging_not_queued(user_id)
        raise
    return await book.judging(user_id)


@router.get("/to-confirm", response_model=PointList)
async def to_confirm(user_id: CurrentUser):
    return {"items": await reporting.open_points(user_id)}


@router.put("/judgements", status_code=204)
async def say(body: Words, user_id: CurrentUser) -> None:
    answers = [book.Answer(of.row_id, of.category, of.for_payer, of.account) for of in body.items]
    await book.say(user_id, answers)
    await judge_labels_again(user_id)


@router.get("/payee-rules", response_model=PayeeRuleList)
async def payee_rules(user_id: CurrentUser):
    """What the person said every movement of a payee is."""
    return {"items": await book.payee_rules(user_id)}


@router.delete("/payee-rules/{rule_id}", status_code=204)
async def forget_rule(rule_id: UUID, user_id: CurrentUser) -> None:
    await book.forget_rule(user_id, rule_id)
    await judge_labels_again(user_id)


class DayRate(BaseModel):
    day: date
    rate: Decimal
    stated: bool  # True: a person set it


class CurrencyRates(BaseModel):
    currency: str
    used_by: list[str]  # the accounts and things of the balance sheet of today that are in it
    current: DayRate | None  # the close that prices today: the last one before it
    closes: list[DayRate]  # the newest first: those a person set, the last of each month, and the last few


class ExchangeRates(BaseModel):
    currency: str  # the base: one unit of a currency of `items` is `rate` of it
    as_of_date: date
    items: list[CurrencyRates]


class DoneItem(BaseModel):
    """A question of the to-do list that a person has answered, and can take back."""

    kind: Literal["omitted", "filing"]  # `POST /accounts/{id}/omitted` or `filing` with `answer` null takes it back
    account_id: UUID
    name: str  # of the account; of a "filing", the name that the statement writes
    answer: str  # "still" or "closed"; "same" or "apart"


class DoneList(BaseModel):
    items: list[DoneItem]


@router.get("/to-confirm/done", response_model=DoneList)
async def answered(user_id: CurrentUser):
    """What was answered about the balances of account numbers. What was answered of a payee is in `/payee-rules`."""
    names = {of.id: of.name for of in await ledger.accounts(user_id)}
    items = {}
    for account_id, of in (await book.balances(user_id)).items():
        if account_id not in names:
            continue
        if of.left_out and not of.left_out.by_total and of.left_out.state != "ask":
            items["omitted", account_id, ""] = DoneItem(
                kind="omitted", account_id=account_id, name=names[account_id], answer=of.left_out.state
            )
        for said in of.statements:
            if said.how in ("same", "apart"):
                items["filing", account_id, said.name] = DoneItem(
                    kind="filing", account_id=account_id, name=said.name, answer=said.how
                )
    return {"items": sorted(items.values(), key=lambda of: (of.name.lower(), of.kind))}


@router.get("/exchange-rates", response_model=ExchangeRates)
async def exchange_rates(user_id: CurrentUser):
    today = date.today()
    return await reporting.exchange_rates(user_id, await reporting.books_for(user_id, today), today)


@router.put("/exchange-rates", status_code=204)
async def put_rate(body: Rate, user_id: CurrentUser) -> None:
    async with session() as db:
        base = (await users.settings_of(db, user_id)).base_currency
    await pricing.put_rate(user_id, body.currency, base, body.day, body.rate)
    await book.rebuild(user_id, "rate")


@router.delete("/exchange-rates", status_code=204)
async def remove_rate(
    user_id: CurrentUser, currency: Annotated[str, Query(min_length=3, max_length=3)], day: date
) -> None:
    """Take back a rate that a person set: the fetched one of the day, if any, counts again."""
    async with session() as db:
        base = (await users.settings_of(db, user_id)).base_currency
    await pricing.remove_rate(user_id, currency, base, day)
    await book.rebuild(user_id, "rate")


@router.get("/prices", response_model=StoredPriceList)
async def prices(user_id: CurrentUser, symbol: Annotated[str, Query(min_length=1, max_length=200)]):
    """Every price of one security that was stated or fetched, the newest day first. What a file prints is in
    `/file-headers`."""
    async with session() as db:
        found = await pricing.stored_prices(db, user_id)
    return {"items": [asdict(of) for of in reversed(found) if of.symbol == symbol.strip().upper()]}


@router.put("/prices", status_code=204)
async def put_price(body: Price, user_id: CurrentUser) -> None:
    await pricing.put_price(user_id, body.symbol, body.day, body.currency, body.price)
