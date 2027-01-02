"""The one way out to a model. It decides nothing about money."""

from infra2_sdk.llm import DecodingSpec
from pydantic_ai import RunContext, Tool, ToolReturn

from wealth_book.llm.calls import (
    Content,
    Part,
    Role,
    complete,
    file_part,
    image_part,
    load_model_client,
    stream,
    token_meter,
)
from wealth_book.llm.errors import CallSite, ModelCallFailed, ModelFailureKind, bad_reply
from wealth_book.llm.text import clean_user_text, json_objects

__all__ = [
    "CallSite",
    "Content",
    "DecodingSpec",
    "ModelCallFailed",
    "ModelFailureKind",
    "Part",
    "Role",
    "RunContext",
    "Tool",
    "ToolReturn",
    "bad_reply",
    "clean_user_text",
    "complete",
    "file_part",
    "image_part",
    "json_objects",
    "load_model_client",
    "stream",
    "token_meter",
]
