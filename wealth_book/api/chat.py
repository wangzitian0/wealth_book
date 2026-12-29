"""`/chat`: ask about the books of the user, and read and delete the conversations."""

import json
from collections.abc import AsyncIterator
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, StringConstraints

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


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    role: Literal["user", "assistant"]
    content: str
    created_at: datetime
    links: list[AnswerLink]  # under an answer: the pages that show what it was made from


class Messages(BaseModel):
    items: list[MessageOut]


def _event(name: str, data: dict) -> str:
    return f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.post(
    "",
    response_class=StreamingResponse,
    responses={200: {"description": "Server-sent events", "content": {"text/event-stream": {}}}},
)
async def ask(body: Question, user_id: CurrentUser) -> StreamingResponse:
    """The reply as it is written: `delta` events with its `text`, then `done` with the `session_id` under which the
    question and the answer are kept. A reply that fails ends with `error` and its `detail`, and nothing is kept."""
    session_id, pieces = await assistant.ask(user_id, body.session_id, body.message)

    async def events() -> AsyncIterator[str]:
        try:
            async for piece in pieces:
                yield _event("delta", {"text": piece})
        except llm.ModelCallFailed as error:
            detail = _NOT_SET_UP if error.kind is llm.ModelFailureKind.NOT_CONFIGURED else _NO_ANSWER
            yield _event("error", {"detail": detail})
        else:
            yield _event("done", {"session_id": str(session_id)})

    headers = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    return StreamingResponse(events(), media_type="text/event-stream", headers=headers)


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


@router.delete("/sessions/{session_id}", status_code=204)
async def delete(session_id: UUID, user_id: CurrentUser) -> None:
    await assistant.delete(user_id, session_id)
