"""What was asked and answered. A question is kept with its answer, once the answer is complete: a question that got
none leaves no trace, so asking it again does not say it twice."""

import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import DateTime, Text, func, select
from sqlalchemy import delete as remove
from sqlalchemy.dialects.postgresql import JSONB, aggregate_order_by
from sqlalchemy.orm import Mapped, mapped_column

from wealth_book.platform.database import Base, IdMixin, OwnedMixin, now, session
from wealth_book.platform.errors import NotFound

_TITLE_LENGTH = 60


class ChatMessage(IdMixin, OwnedMixin, Base):
    __tablename__ = "chat_messages"

    session_id: Mapped[UUID] = mapped_column(index=True)  # of one conversation
    role: Mapped[str]  # "user" or "assistant"
    content: Mapped[str] = mapped_column(Text)
    links: Mapped[list[dict[str, str]]] = mapped_column(JSONB, default=list)  # the pages behind an answer
    proposals: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)  # changes that a person can confirm
    cards: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)  # the figures of an answer, as data
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


@dataclass(frozen=True)
class Turn:
    id: UUID
    role: str
    content: str
    created_at: datetime
    links: list[dict[str, str]]
    proposals: list[dict[str, Any]]
    cards: list[dict[str, Any]]


@dataclass(frozen=True)
class Conversation:
    id: UUID
    title: str  # how its first question begins
    last_message_at: datetime


async def turns(user_id: UUID, session_id: UUID, *, last: int | None = None) -> list[Turn]:
    """The messages of one conversation of the user, the oldest first; with `last`, only the newest so many."""
    query = (
        select(ChatMessage)
        .where(ChatMessage.user_id == user_id, ChatMessage.session_id == session_id)
        .order_by(ChatMessage.created_at.desc(), ChatMessage.id)
        .limit(last)
    )
    async with session() as db:
        found = [
            Turn(of.id, of.role, of.content, of.created_at, of.links, of.proposals, of.cards)
            for of in await db.scalars(query)
        ]
    if not found:
        raise NotFound("Conversation not found")
    return found[::-1]


async def forget(user_id: UUID, mentions: Callable[[str], bool]) -> None:
    """Remove whole each conversation in which something `mentions` what a purge takes away."""
    async with session() as db:
        found = await db.scalars(select(ChatMessage).where(ChatMessage.user_id == user_id))
        said = {
            of.session_id
            for of in found
            if mentions(json.dumps([of.content, of.links, of.proposals, of.cards], ensure_ascii=False))
        }
        await db.execute(remove(ChatMessage).where(ChatMessage.user_id == user_id, ChatMessage.session_id.in_(said)))


async def answered(user_id: UUID, message_id: UUID, number: int, answer: str) -> None:
    """Keep what the person answered to a proposal under an answer of the chat."""
    async with session() as db:
        of = await db.get(ChatMessage, message_id)
        if of is None or of.user_id != user_id or number >= len(of.proposals):
            raise NotFound("There is no such proposal")
        of.proposals = [said | {"answer": answer} if at == number else said for at, said in enumerate(of.proposals)]


async def keep(
    user_id: UUID,
    session_id: UUID,
    question: str,
    asked_at: datetime,
    answer: str,
    links: list[dict[str, str]],
    proposals: list[dict[str, Any]],
    cards: list[dict[str, Any]],
) -> None:
    said = {"user_id": user_id, "session_id": session_id}
    async with session() as db:
        db.add(ChatMessage(**said, role="user", content=question, created_at=asked_at))
        reply = ChatMessage(**said, role="assistant", content=answer, links=links, proposals=proposals, cards=cards)
        reply.created_at = now()
        db.add(reply)


async def conversations(user_id: UUID, *, limit: int, offset: int) -> list[Conversation]:
    """The conversations of the user, the one with the newest message first."""
    first = func.array_agg(aggregate_order_by(ChatMessage.content, ChatMessage.created_at))[1]
    last_at = func.max(ChatMessage.created_at)
    query = (
        select(ChatMessage.session_id, first, last_at)
        .where(ChatMessage.user_id == user_id)
        .group_by(ChatMessage.session_id)
        .order_by(last_at.desc(), ChatMessage.session_id)
        .limit(limit)
        .offset(offset)
    )
    async with session() as db:
        return [Conversation(key, text[:_TITLE_LENGTH], at) for key, text, at in await db.execute(query)]


async def delete(user_id: UUID, session_id: UUID) -> None:
    query = remove(ChatMessage).where(ChatMessage.user_id == user_id, ChatMessage.session_id == session_id)
    async with session() as db:
        if not (await db.execute(query)).rowcount:
            raise NotFound("Conversation not found")
