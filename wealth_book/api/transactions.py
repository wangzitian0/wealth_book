"""`/transactions`: each movement of money once, what decided what it is, and what a person says back to it."""

from collections import defaultdict
from dataclasses import asdict
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Form, Query, Response, UploadFile
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from wealth_book import book, extraction, ledger, reporting
from wealth_book.api.books import AccountName, Amount, LineOut, line_out
from wealth_book.api.deps import CurrentUser, Offset
from wealth_book.api.tags import judge_labels_again
from wealth_book.platform import users
from wealth_book.platform.database import session
from wealth_book.platform.errors import NotFound

router = APIRouter(tags=["transactions"])

How = Literal["typed", "person", "payer", "transfer", "model", "balance", ""]


class FiledOut(BaseModel):
    group_id: UUID
    tag_ids: list[UUID]  # of a group that takes one: none, one, or one for each posting of a split
    by: Literal["person", "model", "category", ""]  # "": nothing files it
    own: bool = False  # a person said it of this very transaction or posting, and can take that back


class TransactionLineOut(LineOut):
    day: date  # only the second side of a transfer has another day than the first line
    posting: str | None  # of a split: what labels of this line alone are said of; None: it has those of the transaction
    tags: list[FiledOut]  # of such a line: its labels, one for each group


class MovedOut(BaseModel):
    currency: str
    amount: Decimal  # what the own accounts gained (+) or lost (-); of a transfer, what moved


class Standing(BaseModel):
    """What a person needs to know before looking: who decided what it is, and whether it wants a look."""

    id: UUID
    day: date
    memo: str
    lines: list[TransactionLineOut]  # none when its rows were struck out, or the books have it no more
    moved: list[MovedOut]
    paid_from: list[UUID]  # the own accounts that the money left
    paid_to: list[UUID]  # and those that it reached
    transfer: bool  # between own accounts: neither income nor spending
    how: How  # "": nobody has said what it is
    reviewed: bool  # the person has looked at it as it is now
    changed: bool  # a person has said something of its rows that holds
    needs_look: bool
    judged: str  # why the model attached a line to the record of it; "": it did not
    month_only: bool  # the person knows its month alone: `day` is the last of it
    counterparty: (
        str | None
    )  # who is on the other side; None: nothing says it, or it is a transfer between own accounts
    # A note or receipt that is in no report: a statement says all the money of its day, a line may be it, or a receipt
    # has no account yet.
    waiting: Literal["", "covered", "alike", "several", "elsewhere", "account"]
    noted: MovedOut | None  # of one that waits: what it says moved; no account moved by it
    listed_twice: bool  # two statements, or a statement and a note, record one movement of it: it counts once
    tags: list[FiledOut]  # one for each group of labels


class SettlesOut(BaseModel):
    """Of a payment of a card from a bank account: the badge of the list."""

    purchases: int  # that it paid
    without_record: bool  # a part of it paid what no record says was bought


class TransactionSummary(Standing):
    rows: int  # the rows of files that it rests on
    settles: SettlesOut | None = None  # None: it pays no card


class GroupOut(BaseModel):
    key: str | None  # "2026-01", a category, or a label; None: nothing files it
    count: int  # transactions
    ids: list[UUID]  # which of them, the latest first: a page lists them under the group
    amount: Decimal  # income above zero, spending below, in the base currency


class TransactionList(BaseModel):
    items: list[TransactionSummary]  # the latest day first
    total: int  # of the days asked for
    to_look: int  # those of them that want a look
    currency: str  # of the sums
    amount: Decimal  # what all of them earned and spent: income above zero, spending below
    groups: list[GroupOut]  # with `group_by`: the largest first, of all of them and not of this page alone


class EvidenceOut(BaseModel):
    kind: str  # "row", "cash" of a withdrawal that a note is of, or what a printed balance makes
    file_id: UUID
    file_name: str | None
    row_id: UUID | None
    row_number: int | None  # the place of the row in its file, the first is 1
    text: str
    day: date
    money_in: bool
    amount: Decimal
    currency: str
    read_day: date | None  # what the file says, where a person put another day or amount
    read_amount: Decimal | None
    counted: bool  # False: it lists money that something else counts, or a person struck it out
    struck: bool  # a person said that the row is not real


class RemarkOut(BaseModel):
    """What a person added to a line: it counts no money."""

    model_config = ConfigDict(from_attributes=True)

    row_id: UUID | None  # None: it is of a note
    kind: str  # "receipt", "remark" or "photo"
    text: str
    amount: Decimal | None
    at: datetime
    photo_id: UUID | None  # of a photo: its picture is at `photos/{photo_id}`


class VersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    number: int
    at: datetime
    cause: str
    gone: bool  # the books had it no more from then on
    lines: list[LineOut]  # as they stood from then: with those of the version before, what changed


class ActOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    at: datetime
    aspect: book.Aspect
    value: Any  # None: it took a word back
    before: Any  # what held until then; None: nobody had said it
    undone: bool


class SettledOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    transaction_id: UUID | None  # None: no purchase is known
    day: date | None
    memo: str
    amount: Decimal
    currency: str


class TransactionOut(Standing):
    model_reason: str  # where the model's word decides what it is: why it said so, in its own few words
    several: bool  # several movements or notes that a person put together: a split says which row
    settles: list[SettledOut]  # of a repayment of a card: what it paid, oldest debt first
    settled_by: list[SettledOut]  # of a purchase on a card: the repayments that paid it
    evidence: list[EvidenceOut]
    remarks: list[RemarkOut]  # what a person added, the first first
    history: list[VersionOut]
    changes: list[ActOut]  # what a person did on it, the first first
    successor_id: UUID | None  # the transaction that what it rested on went to


class _Change(BaseModel):
    model_config = ConfigDict(extra="forbid")

    row_id: UUID | None = None  # the row that it is about; None: all rows of the transaction


class CategoryChange(_Change):
    aspect: Literal["category"]
    category: book.Category
    account: AccountName | None = None  # an account of the category; one that is not there yet is made
    for_payer: bool = False  # True: it holds for every movement of the payer


class ShareIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: book.Category
    amount: Amount
    account: AccountName | None = None


class SplitChange(_Change):
    aspect: Literal["split"]
    shares: list[ShareIn] = Field(min_length=1, max_length=50)  # what they leave of the money is to confirm


class VoidChange(_Change):
    aspect: Literal["void"]
    restore: bool = False  # True: the row is real after all


class AloneChange(_Change):
    aspect: Literal["alone"]


class MergeChange(BaseModel):
    """Put another transaction into this one. Moving one movement out again is "alone"."""

    model_config = ConfigDict(extra="forbid")

    aspect: Literal["merge"]
    other_id: UUID


class RemarkChange(BaseModel):
    """Add to a line what a receipt said, or a few words. Taking it back is undoing the change."""

    model_config = ConfigDict(extra="forbid")

    aspect: Literal["remark"]
    kind: Literal["receipt", "remark"] = "remark"
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
    amount: Amount | None = None
    row_id: UUID | None = None


class PairChange(BaseModel):
    """Of a note: whether it is the line of this row. Of rows of files: whether this row of another file is the same
    payment."""

    model_config = ConfigDict(extra="forbid")

    aspect: Literal["pair"]
    row_id: UUID
    same: bool


class AmountChange(_Change):
    aspect: Literal["amount"]
    amount: Amount


class DayChange(_Change):
    aspect: Literal["day"]
    day: date


class CashChange(_Change):
    """The money of a line went to a cash account of the person, as that of a withdrawal does."""

    aspect: Literal["cash"]
    account_id: UUID


class AccountChange(BaseModel):
    """Of a note or a thing that waits: the money is of another account."""

    model_config = ConfigDict(extra="forbid")

    aspect: Literal["account"]
    account_id: UUID


class ReviewedChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    aspect: Literal["reviewed"]


class TagChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    aspect: Literal["tag"]
    group_id: UUID
    tag_ids: list[UUID] = Field(default_factory=list, max_length=50)  # none: no label of this group
    posting: str | None = None  # of a split: the line that it is said of; None: the transaction
    reset: bool = False  # True: take the person's word back


Change = Annotated[
    CategoryChange
    | SplitChange
    | VoidChange
    | AloneChange
    | PairChange
    | MergeChange
    | RemarkChange
    | AmountChange
    | DayChange
    | ReviewedChange
    | AccountChange
    | CashChange
    | TagChange,
    Field(discriminator="aspect"),
]


class Undo(BaseModel):
    act: UUID
    with_later: bool = False  # True: undo also where later changes lose what they were done on


def _standing(
    number: int,
    parts: list[ledger.Entry],
    accounts: dict[UUID, ledger.Account],
    typed: bool,
    rows: int,
    state: book.State | None,
    tagging: book.Tagging,
    transaction_id: UUID,
    month_only: bool,
    counterparty: str | None,
) -> dict:
    lines = _lines(parts, tagging, transaction_id)
    moved = ledger.moved([line for part in parts for line in part.lines], accounts)
    how = state.how if state and state.how else "typed" if typed else "" if rows else "balance"
    waiting = state.waiting if state else ""
    judged = state.judged if state else ""
    reviewed = bool(state) and state.seen == number
    pending = any(line.category == book.Category.TO_CONFIRM for line in lines)
    moved_since = bool(state) and state.seen not in (None, number)
    return {
        "lines": lines,
        "moved": [MovedOut(currency=currency, amount=amount) for currency, amount in moved.amounts.items()],
        "paid_from": list(moved.paid_from),
        "paid_to": list(moved.paid_to),
        "transfer": moved.transfer,
        "how": how,
        "reviewed": reviewed,
        "changed": bool(state and state.changed),
        "needs_look": bool(waiting) or not reviewed and (pending or how == "model" or bool(judged) or moved_since),
        "judged": judged,
        "month_only": month_only,
        "counterparty": counterparty if typed or not moved.transfer else None,
        "waiting": waiting,
        "noted": MovedOut(currency=state.noted[0], amount=state.noted[1]) if state and state.noted else None,
        "listed_twice": bool(state and state.listed_twice),
        "tags": [
            _filed(group.id, tagging.filed(transaction_id, group.id, book.labelled(_booked(parts))))
            for group in tagging.tree.groups()
        ],
    }


def _booked(parts: list[ledger.Entry]) -> list[ledger.Line]:
    return [line for part in parts for line in part.lines]


def _filed(group_id: UUID, filed: book.Filed) -> FiledOut:
    return FiledOut(group_id=group_id, tag_ids=list(filed.tag_ids), by=filed.by, own=filed.own)


def _lines(parts: list[ledger.Entry], tagging: book.Tagging, transaction_id: UUID) -> list[TransactionLineOut]:
    keys = iter(book.postings(_booked(parts)))
    return [
        TransactionLineOut(
            day=line.day,
            posting=(key := next(keys)),
            tags=[
                _filed(group.id, tagging.of(transaction_id, group.id, line.category, key))
                for group in tagging.tree.groups()
                if key
            ],
            **line_out(line, part.base_currency).model_dump(),
        )
        for part in parts
        for line in part.lines
    ]


@router.get("/transactions", response_model=TransactionList)
async def transactions(
    user_id: CurrentUser,
    start: date | None = None,
    end: date | None = None,
    limit: Annotated[int, Query(ge=1, le=5000)] = 500,
    offset: Offset = 0,
    status: Literal["to_look", "changed", "listed_twice", "paired"] | None = None,
    tag_id: Annotated[list[UUID] | None, Query()] = None,
    node: Annotated[list[str] | None, Query()] = None,
    group_by: Literal["month", "category", "label"] | None = None,
    group_id: UUID | None = None,
):
    """`node` (a `ref` of the category tree of `GET /categories`, once for each) keeps what has a posting on one of
    them or under it. `group_by` sums what is left by month, by category, or by the labels of the group `group_id`.

    `status` and `tag_id` narrow the list, and `total` and `to_look` are of what is left. A transaction stays if, in
    each group of labels that is asked about, it has one of the labels asked for, or one under it.

    The transactions of these days, the latest first: those of rows of files and those that a person typed. What
    only a printed balance makes is no movement to look at."""
    states = await book.states(user_id)
    accounts = {of.id: of for of in await ledger.accounts(user_id)}
    tagging = await book.tagging(user_id)
    months = await book.month_notes(user_id)
    held = await ledger.held(user_id)
    named = await book.counterparties(user_id, [entry for _, entry in held])
    found = []
    for number, entry in held:
        rows = sum(1 for of in entry.evidence if of.row_id)
        if (rows or entry.typed) and (start is None or entry.day >= start) and (end is None or entry.day <= end):
            state, month_only = states.get(entry.id), not rows and months.get(entry.id) == entry.day
            said = _standing(
                number, [entry], accounts, entry.typed, rows, state, tagging, entry.id, month_only, named.get(entry.id)
            )
            found.append(TransactionSummary(id=entry.id, day=entry.day, memo=entry.memo, rows=rows, **said))
    if status == "paired":  # two rows of one movement, or a transfer between own accounts
        found = [of for of in found if of.rows > 1 or of.transfer]
    elif status:
        flag = {"to_look": "needs_look", "changed": "changed", "listed_twice": "listed_twice"}[status]
        found = [of for of in found if getattr(of, flag)]
    wanted: defaultdict[UUID, set[UUID]] = defaultdict(set)  # by group, with what is under each label asked for
    for tag in tag_id or ():
        if tag not in tagging.tree.tags:
            raise NotFound("There is no such label")
        group = tag
        while tagging.tree.tags[group].parent_id:
            group = tagging.tree.tags[group].parent_id
        wanted[group] |= {tag, *tagging.tree.below(tag)}
    for group, labels in wanted.items():
        found = [of for of in found if any(f.group_id == group and labels & set(f.tag_ids) for f in of.tags)]
    if node:
        sides, on_nodes = await _on_nodes(user_id, node)
        found = [of for of in found if any(_stands_on(line, accounts, sides, on_nodes) for line in of.lines)]
    if group_by == "label" and (group_id is None or group_id not in tagging.tree.tags):
        raise NotFound("There is no such group of labels")
    found.sort(key=lambda of: (of.day, str(of.id)), reverse=True)
    badges = await reporting.repayments(user_id)
    for of in found[offset : offset + limit]:
        if of.id in badges:
            of.settles = SettlesOut(purchases=badges[of.id][0], without_record=badges[of.id][1])
    async with session() as db:
        base = (await users.settings_of(db, user_id)).base_currency
    total, sums, members = Decimal(0), defaultdict(Decimal), defaultdict(dict)
    for of in found:
        for line in of.lines:
            account = accounts[line.account_id]
            if account.type not in (ledger.AccountType.INCOME, ledger.AccountType.EXPENSE):
                continue
            value = line.base_amount or Decimal(0)
            value = value if line.direction is ledger.Direction.CREDIT else -value
            total += value
            if group_by == "month":
                key = f"{of.day:%Y-%m}"
            elif group_by == "category":
                key = line.category
            elif group_by == "label":
                filed = next(f.tag_ids for f in (line.tags or of.tags) if f.group_id == group_id)
                key = str(filed[0]) if filed else None
            else:
                continue
            sums[key] += value
            members[key][of.id] = None
    groups = [
        GroupOut(key=key, count=len(members[key]), ids=list(members[key]), amount=value) for key, value in sums.items()
    ]
    return {
        "items": found[offset : offset + limit],
        "total": len(found),
        "to_look": sum(1 for of in found if of.needs_look),
        "currency": base,
        "amount": total,
        "groups": sorted(groups, key=lambda of: (-abs(of.amount), of.key or "")),
    }


async def _on_nodes(user_id: UUID, refs: list[str]) -> tuple[set[str], list[tuple[str, str | None]]]:
    """The sides asked for, and the category and the account of each node asked for and of each under it; no account:
    any of the category. A side takes every posting on it, also one that no category names: what is to confirm."""
    async with session() as db:
        standard = (await users.settings_of(db, user_id)).accounting_standard
    tree = book.category_nodes(book.Standard(standard), await book.own_nodes(user_id))
    nodes = {of["ref"]: of for of in tree}
    if missing := [ref for ref in refs if ref not in nodes]:
        raise NotFound(f"There is no such category: {missing[0]}")
    wanted = set(refs)
    for of in tree:  # a parent stands before its children
        if of["parent"] in wanted:
            wanted.add(of["ref"])
    return {ref for ref in refs if nodes[ref]["kind"] == "side"}, [
        (of["category"], of["account"] if of["kind"] != "category" else None)
        for of in tree
        if of["ref"] in wanted and of["category"]
    ]


def _stands_on(line: TransactionLineOut, accounts: dict, sides: set[str], nodes: list[tuple[str, str | None]]) -> bool:
    of = accounts[line.account_id]
    return of.type in sides or any(
        line.category == category and account in (None, of.name) for category, account in nodes
    )


async def _evidence(user_id: UUID, rests_on: list[ledger.Evidence]) -> list[EvidenceOut]:
    sources = await extraction.sources(user_id, {of.row_id or of.file_id for of in rests_on})
    struck = await book.struck(user_id)
    found = []
    for of in rests_on:
        source = sources.get(of.row_id or of.file_id)
        row = source.row if source else None
        found.append(
            EvidenceOut(
                kind=of.kind,
                file_id=of.file_id,
                file_name=source.file_name if source else None,
                row_id=of.row_id,
                row_number=row.position + 1 if row else None,
                text=of.text,
                day=of.day,
                money_in=of.money_in,
                amount=of.amount,
                currency=of.currency,
                read_day=row.date if row and row.date != of.day else None,
                read_amount=row.amount if row and row.amount != of.amount else None,
                counted=of.counted,
                struck=of.row_id in struck,
            )
        )
    return found


@router.get("/transactions/{transaction_id}", response_model=TransactionOut)
async def transaction(transaction_id: UUID, user_id: CurrentUser):
    """One transaction: its lines, what it rests on, what was done to it, and each state that it had."""
    found = await ledger.transaction(user_id, transaction_id)
    accounts = {of.id: of for of in await ledger.accounts(user_id)}
    rows = [of.row_id for of in found.evidence if of.row_id]
    state = (await book.states(user_id)).get(transaction_id)
    number = found.history[-1].number
    tagging = await book.tagging(user_id)
    month_only = not rows and (await book.month_notes(user_id)).get(found.id) == found.day
    name = (await book.counterparties(user_id, list(found.parts))).get(found.id)
    said = _standing(
        number, list(found.parts), accounts, found.typed, len(rows), state, tagging, found.id, month_only, name
    )
    settles, settled_by = await reporting.of_transaction(user_id, transaction_id)
    return TransactionOut(
        model_reason=await book.model_reason(user_id, rows) if said["how"] == "model" else "",
        settles=[SettledOut.model_validate(of) for of in settles],
        settled_by=[SettledOut.model_validate(of) for of in settled_by],
        id=found.id,
        day=found.day,
        memo=found.memo,
        several=await book.put_together(user_id, transaction_id),
        evidence=await _evidence(user_id, list(found.evidence)),
        remarks=[RemarkOut.model_validate(of) for of in await book.remarks(user_id, transaction_id)],
        history=[
            VersionOut(
                number=of.number,
                at=of.at,
                cause=of.cause,
                gone=of.gone,
                lines=[line_out(line, of.base_currency) for line in of.lines],
            )
            for of in found.history
        ],
        changes=[ActOut.model_validate(of) for of in await book.acts(user_id, transaction_id)],
        successor_id=found.successor_id,
        **said,
    )


class MoneyOf(BaseModel):
    currency: str
    amount: Decimal


class ExchangeCard(BaseModel):
    currency: str  # the base currency, of `difference`
    sold: MoneyOf
    bought: MoneyOf
    rate_of: str  # one unit of this currency
    rate_in: str  # is `deal_rate` of this one, and was `day_rate` of it on the day
    deal_rate: Decimal
    day_rate: Decimal | None
    rate_day: date | None
    difference: Decimal | None  # what the deal got over the rate of the day; None without that rate


@router.get("/transactions/{transaction_id}/exchange", response_model=ExchangeCard)
async def transaction_exchange(transaction_id: UUID, user_id: CurrentUser):
    """Of an exchange of currencies: both sides, the rate of the deal and that of the day. 404 for anything else."""
    found = asdict(await book.exchange(user_id, transaction_id))
    for side in ("sold", "bought"):
        found[side] = MoneyOf(currency=found[side][0], amount=found[side][1])
    return found


class RefundSideOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    transaction_id: UUID
    day: date
    memo: str
    amount: Decimal
    currency: str


class RefundsOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    refund_of: RefundSideOut | None  # of a refund: the purchase that it gives back
    refunded_by: list[RefundSideOut]  # of a purchase


class RefundOf(BaseModel):
    model_config = ConfigDict(extra="forbid")

    purchase_id: UUID | None  # None: it is the refund of no known purchase


@router.get("/transactions/{transaction_id}/refunds", response_model=RefundsOut)
async def refunds(transaction_id: UUID, user_id: CurrentUser):
    """A refund is a transaction of its own, on its own day, linked to the purchase."""
    return await book.refunds(user_id, transaction_id)


@router.put("/transactions/{transaction_id}/refunds", status_code=204)
async def link_refund(transaction_id: UUID, body: RefundOf, user_id: CurrentUser) -> None:
    """Of a refund: the purchase that it gives back. It is a person's word, and `undo` takes it back."""
    await book.link_refund(user_id, transaction_id, body.purchase_id)
    await judge_labels_again(user_id)


@router.post("/transactions/{transaction_id}/words", status_code=204)
async def say_of(transaction_id: UUID, body: Change, user_id: CurrentUser) -> None:
    """Say one thing of a transaction. It is kept with when it was said, and can be taken back."""
    await _say(user_id, transaction_id, body)
    if isinstance(body, CategoryChange | SplitChange):
        await judge_labels_again(user_id)


async def _say(user_id: UUID, transaction_id: UUID, body: Change) -> None:
    match body:
        case CategoryChange():
            await book.categorize(
                user_id,
                transaction_id,
                body.category,
                account=body.account,
                for_payer=body.for_payer,
                row_id=body.row_id,
            )
        case SplitChange():
            shares = [book.Share(of.category, str(of.amount), of.account) for of in body.shares]
            await book.split(user_id, transaction_id, shares, row_id=body.row_id)
        case VoidChange():
            await book.strike(user_id, transaction_id, row_id=body.row_id, restore=body.restore)
        case AloneChange():
            await book.keep_apart(user_id, transaction_id, row_id=body.row_id)
        case PairChange():
            await book.pair(user_id, transaction_id, body.row_id, body.same)
        case MergeChange():
            await book.merge(user_id, transaction_id, body.other_id)
        case RemarkChange():
            await book.add_remark(user_id, transaction_id, body.kind, body.text, amount=body.amount, row_id=body.row_id)
        case AmountChange():
            await book.correct(user_id, transaction_id, amount=str(body.amount), row_id=body.row_id)
        case DayChange():
            await book.correct(user_id, transaction_id, day=body.day, row_id=body.row_id)
        case CashChange():
            await book.to_cash(user_id, transaction_id, body.account_id, row_id=body.row_id)
        case AccountChange():
            await book.move_account(user_id, transaction_id, body.account_id)
        case ReviewedChange():
            await book.looked_at(user_id, transaction_id)
        case TagChange():
            await book.file_under(
                user_id, transaction_id, body.group_id, body.tag_ids, posting=body.posting, reset=body.reset
            )


@router.post("/transactions/{transaction_id}/photos", status_code=204)
async def add_photo(
    transaction_id: UUID,
    file: UploadFile,
    user_id: CurrentUser,
    text: Annotated[str, Form(max_length=500)] = "",
    row_id: Annotated[UUID | None, Form()] = None,
) -> None:
    """Add a photo to a transaction, as of a receipt or of the thing bought. No money changes. Taking it back is undoing
    the change."""
    # One byte past the bound is enough to tell that a picture is over it.
    content = await file.read(extraction.MAX_FILE_BYTES + 1)
    await book.add_photo(user_id, transaction_id, content, text.strip(), row_id=row_id)


@router.get("/transactions/{transaction_id}/photos/{photo_id}", response_class=Response)
async def photo(transaction_id: UUID, photo_id: UUID, user_id: CurrentUser) -> Response:
    content, content_type = await book.photo(user_id, transaction_id, photo_id)
    return Response(content, headers={"Content-Type": content_type, "X-Content-Type-Options": "nosniff"})


@router.post("/transactions/{transaction_id}/undo", status_code=204)
async def undo(transaction_id: UUID, body: Undo, user_id: CurrentUser) -> None:
    """Take back one thing that was done to the transaction."""
    await book.undo(user_id, transaction_id, body.act, with_later=body.with_later)
    await judge_labels_again(user_id)  # what was taken back may have been a category
