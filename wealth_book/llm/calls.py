"""The one way out to a model: one provider, from the settings, through an infra2-sdk agent for each call."""

import asyncio
import random
from collections.abc import AsyncIterator, Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Literal

from infra2_sdk.llm import DecodingSpec, LlmSettings, create_llm_agent, stream_text
from pydantic_ai import BinaryContent, Tool
from pydantic_ai.capabilities import Hooks, RetryOnModelErrors
from pydantic_ai.exceptions import (
    ModelConnectionError,
    ModelRateLimitError,
    ModelServerError,
    ModelUnavailableError,
    UserError,
)
from pydantic_ai.messages import (
    FunctionToolResultEvent,
    ModelRequest,
    ModelResponse,
    TextPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.usage import RunUsage

from wealth_book.llm.errors import CallSite, ModelCallFailed, ModelFailureKind, bad_reply, call_failed, failed
from wealth_book.platform.config import config

# A pile of files asks at once and shares the provider's limit: a refused call waits its turn.
# `ModelRateLimitError` is retried only here; other transient errors use `RetryOnModelErrors`.
RATE_LIMIT_WAITS_SECONDS = (5, 10, 20, 40, 60)
_TRANSIENT_NON_RATE_LIMIT = (ModelUnavailableError, ModelServerError, ModelConnectionError)

Role = Literal["large", "small", "multimodal"]
Part = BinaryContent
Content = str | Sequence[str | Part]

_meter: ContextVar[RunUsage | None] = ContextVar("llm_meter", default=None)
_TURNS = {
    "user": lambda text: ModelRequest(parts=[UserPromptPart(content=text)]),
    "assistant": lambda text: ModelResponse(parts=[TextPart(content=text)]),
}


def file_part(data: bytes, media_type: str) -> Part:
    """A file or a picture in the content of a call. The media type decides the shape that the provider gets."""
    return BinaryContent(data=data, media_type=media_type)


image_part = file_part


@contextmanager
def token_meter() -> Iterator[RunUsage]:
    """Count the tokens of the `complete` calls inside the block, also of its tasks: `.total_tokens`."""
    usage = RunUsage()
    reset = _meter.set(usage)
    try:
        yield usage
    finally:
        _meter.reset(reset)


def _agent(
    call_site: CallSite,
    role: Role,
    decoding: DecodingSpec,
    *,
    max_attempts: int = 1,
    capabilities: Sequence[Any] = (),
    **options: Any,
) -> Any:
    settings = config()
    try:
        if not settings.llm_base_url:
            raise ValueError("LLM_BASE_URL is required")
        provider = LlmSettings(
            provider=settings.llm_provider,
            api_key=settings.llm_api_key.get_secret_value(),
            base_url=settings.llm_base_url,
            large_model=settings.llm_large_model,
            small_model=settings.llm_small_model,
            multimodal_model=settings.llm_multimodal_model,
        )
        caps = list(capabilities)
        if max_attempts > 1:
            caps.append(
                RetryOnModelErrors(
                    retry_on=_TRANSIENT_NON_RATE_LIMIT,
                    max_attempts=max_attempts,
                    initial_delay=0.5,
                    max_delay=8.0,
                )
            )
        # `retries=0`: a reply without text is an error of the call, not a reason for a second request.
        # `max_attempts=1` on the SDK keeps `ModelRateLimitError` owned by one retry layer only.
        return create_llm_agent(
            call_site.value,
            role=role,
            settings=provider,
            decoding=decoding,
            retries=0,
            max_attempts=1,
            capabilities=caps,
            **options,
        )
    except (ValueError, UserError) as error:  # the SDK's settings errors name the setting and hide its value
        raise failed(call_site, ModelFailureKind.NOT_CONFIGURED, str(error)) from error


def load_model_client() -> bool:
    """Call at process start: it imports the provider client, which takes seconds. `False`: AI is off."""
    if not config().llm_api_key.get_secret_value().strip():
        return False
    try:
        _agent(CallSite.BOOK_PAYERS, "small", DecodingSpec())
    except ModelCallFailed:
        return False
    return True


async def complete(
    call_site: CallSite,
    role: Role,
    content: Content,
    *,
    decoding: DecodingSpec,
    model: str | None = None,
    extra_body: Mapping[str, Any] | None = None,
    max_attempts: int = 3,
) -> str:
    """Send one message and give the whole reply. `decoding.timeout` bounds each read, not the whole answer."""
    agent = _agent(
        call_site,
        role,
        decoding,
        model=model,
        max_attempts=max_attempts,
        model_settings={"extra_body": dict(extra_body)} if extra_body else None,
    )
    waits = iter(RATE_LIMIT_WAITS_SECONDS)
    while True:
        try:
            async with agent, agent.run_stream(content) as result:
                reply = await result.get_output()
                usage, finish = result.usage, result.response.finish_reason
            break
        except Exception as error:
            wait = next(waits, None) if isinstance(error, ModelRateLimitError) else None
            if wait is None:
                raise call_failed(call_site, error) from error
        # The random part keeps calls that were refused together from asking again at the same instant.
        await asyncio.sleep(wait * random.uniform(1, 2))
    if (meter := _meter.get()) is not None:
        meter.incr(usage)
    if finish in ("length", "content_filter"):
        raise bad_reply(call_site, f"the reply is cut: {finish}")
    return reply


async def stream(
    call_site: CallSite,
    role: Role,
    content: Content,
    *,
    decoding: DecodingSpec,
    system: str | None,
    history: Sequence[Mapping[str, str]],
    tools: Sequence[Tool],
    deps: Any,
    on_tool: Callable[[str, Any], None] = lambda name, gave: None,
) -> AsyncIterator[str]:
    """Chat: give the reply as it arrives. `history` is `{"role": "user" | "assistant", "content": text}` turns.

    Every tool that the model calls is run, also after it has written some words: what it writes after a tool is a
    paragraph of its own. `on_tool` gets the name of each tool that gave something back, and what it gave, or what the
    tool says apart for the app (`ToolReturn.metadata`). A person is
    watching, so a busy provider is not waited for.
    """
    hooks = Hooks()

    @hooks.on.event(FunctionToolResultEvent)
    def _on_tool_result(_ctx: Any, event: FunctionToolResultEvent) -> None:
        # A tool gives text. Of a call whose arguments do not fit, the part holds the errors, not what a tool gave.
        if isinstance(event.part, ToolReturnPart) and isinstance(event.part.content, str):
            on_tool(event.part.tool_name, event.part.metadata or event.part.content)

    agent = _agent(call_site, role, decoding, instructions=system, tools=tools, capabilities=[hooks], max_attempts=3)
    earlier = [_TURNS[turn["role"]](turn["content"]) for turn in history]
    try:
        async with agent:
            async for piece in stream_text(
                agent,
                content,
                message_history=earlier or None,
                deps=deps,
                part_separator="\n\n",
            ):
                yield piece
    except Exception as error:
        raise call_failed(call_site, error) from error
