"""`/chat`: ask about the books of the user, and read and delete the conversations."""

from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Path, Query
from fastapi.responses import StreamingResponse
from infra2_sdk.service import sse_response
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from wealth_book import assistant, llm
from wealth_book.api.deps import CurrentUser, Offset

router = APIRouter(prefix="/chat", tags=["chat"])

_NOT_SET_UP = "No AI model is set up, so the assistant cannot answer."
_NO_ANSWER = "The assistant could not answer. Your question is not lost: ask it again in a moment."


class Question(BaseModel):
    # The database holds no zero byte in a text.
    message: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000, pattern=r"^[^\x00]*$")
    ]
    session_id: UUID | None = None  # of the conversation that it goes on; without one, a new conversation


class ConversationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    last_message_at: datetime


class ConversationList(BaseModel):
    items: list[ConversationOut]


class AnswerLink(BaseModel):
    label: str
    href: str  # of a page of the app


class ProposedShare(BaseModel):
    category: str
    amount: str


class Proposal(BaseModel):
    """A change of one transaction that the model proposes. Nothing is changed until a person confirms it: the page
    sends it to the transaction then, as it sends a change that the person made there."""

    transaction_id: UUID
    row_id: UUID | None = None
    aspect: Literal["category", "remark", "split", "merge", "void", "undo"]
    category: str | None = None  # of a change of category
    text: str | None = None  # of a remark
    shares: list[ProposedShare] | None = None  # of a split
    other_id: UUID | None = None  # of a merge: the transaction that is put into this one
    act: UUID | None = None  # of an undo: the change that is taken back
    about: str  # which movement it is: its day, its amount and its words
    answer: Literal["done", "left"] | None = None  # what the person answered, so that it is not asked again


class MetricCard(BaseModel):
    """One figure of a report or of a search, and the page that it comes from."""

    kind: Literal["metric"]
    figure: Literal["net_worth", "net_income", "net_cash_flow", "holdings", "total_in", "total_out"]
    amount: str
    currency: str
    start: date | None = None
    end: date | None = None
    count: int | None = None  # of a search: the payments that the figure adds up
    href: str


class ChartPoint(BaseModel):
    label: str  # a month as "2026-01", or the name of a holding
    values: list[str]  # income and spending of the month; or what the holding is worth


class ChartCard(BaseModel):
    kind: Literal["chart"]
    figure: Literal["income_spending", "holdings"]
    currency: str
    points: list[ChartPoint]
    start: date | None = None
    end: date
    href: str


class CardLine(BaseModel):
    day: date
    text: str
    amount: str
    currency: str
    money_in: bool
    file: str | None = None


class TransactionCard(BaseModel):
    """One transaction and its lines."""

    kind: Literal["transaction"]
    transaction_id: UUID
    day: date
    memo: str
    lines: list[CardLine]


class MissingCard(BaseModel):
    """What is missing, and the page where it is dealt with."""

    kind: Literal["missing"]
    what: Literal["no_records", "failed_files", "open_points"]
    count: int = 0
    name: str | None = None  # the first of what is missing
    start: date | None = None
    end: date | None = None
    href: str


Card = Annotated[MetricCard | ChartCard | TransactionCard | MissingCard, Field(discriminator="kind")]


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    role: Literal["user", "assistant"]
    content: str
    created_at: datetime
    links: list[AnswerLink]  # under an answer: the pages that show what it was made from
    proposals: list[Proposal]  # under an answer: what a person can confirm
    cards: list[Card]  # under an answer: its figures, as data


class Messages(BaseModel):
    items: list[MessageOut]


class ProposalAnswer(BaseModel):
    answer: Literal["done", "left"]


def _on_error(error: BaseException) -> tuple[int, str, str]:
    if isinstance(error, llm.ModelCallFailed) and error.kind is llm.ModelFailureKind.NOT_CONFIGURED:
        return (503, "not_configured", _NOT_SET_UP)
    return (503, "no_answer", _NO_ANSWER)


@router.post(
    "",
    response_class=StreamingResponse,
    responses={200: {"description": "Server-sent events", "content": {"text/event-stream": {}}}},
)
async def ask(body: Question, user_id: CurrentUser):
    """The reply as it is written: `delta` events with its `text`, then `done` with the `session_id` under which the
    question and the answer are kept. A reply that fails ends with `error` and its `detail`, and nothing is kept."""
    session_id, pieces = await assistant.ask(user_id, body.session_id, body.message)
    return await sse_response(pieces, done={"session_id": str(session_id)}, on_error=_on_error)


@router.get("/sessions", response_model=ConversationList)
async def list_conversations(
    user_id: CurrentUser,
    limit: Annotated[int, Query(ge=1, le=500)] = 50,
    offset: Offset = 0,
):
    return {"items": await assistant.conversations(user_id, limit=limit, offset=offset)}


@router.get("/sessions/{session_id}", response_model=Messages)
async def read(session_id: UUID, user_id: CurrentUser):
    return {"items": await assistant.turns(user_id, session_id)}


@router.post("/messages/{message_id}/proposals/{number}", status_code=204)
async def answer_proposal(
    message_id: UUID, number: Annotated[int, Path(ge=0)], body: ProposalAnswer, user_id: CurrentUser
) -> None:
    """Keep that a person confirmed or left a proposal. The change itself is made on the transaction."""
    await assistant.answered(user_id, message_id, number, body.answer)


@router.delete("/sessions/{session_id}", status_code=204)
async def delete(session_id: UUID, user_id: CurrentUser) -> None:
    await assistant.delete(user_id, session_id)
