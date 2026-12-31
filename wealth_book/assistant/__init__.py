"""The chat: a person asks about their own books, and a model answers from what its tools read. It writes no record of
the books."""

from wealth_book.assistant.chat import ask
from wealth_book.assistant.conversations import Conversation, Turn, answered, conversations, delete, forget, turns

__all__ = ["Conversation", "Turn", "answered", "ask", "conversations", "delete", "forget", "turns"]
