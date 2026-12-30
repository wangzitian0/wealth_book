"""The model calls against a stand-in provider on this machine, which gets the real requests of the SDK."""

import asyncio
import json
import logging
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from opentelemetry import metrics
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import InMemoryMetricReader

from wealth_book import llm
from wealth_book.platform.config import config

ROOT = Path(__file__).resolve().parents[2]
KEY = "stand-in-key"
DECODING = llm.DecodingSpec(decoding_version="test.v1", thinking=False, timeout=1.0)
SITE = llm.CallSite.BOOK_PAYERS


def _event(choices: list, **more) -> bytes:
    chunk = {"id": "x", "object": "chat.completion.chunk", "created": 1, "model": "m", "choices": choices, **more}
    return f"data: {json.dumps(chunk)}\n\n".encode()


def says(*pieces: str, finish: str = "stop", tokens: int = 0, pause: float = 0, call: tuple | None = None):
    """An answer of the provider, as a stream."""
    events = [_event([{"index": 0, "delta": {"role": "assistant", "content": piece}}]) for piece in pieces]
    if call:
        name, arguments = call
        function = {"name": name, "arguments": json.dumps(arguments)}
        delta = {"tool_calls": [{"index": 0, "id": "call-1", "type": "function", "function": function}]}
        events.append(_event([{"index": 0, "delta": delta}]))
        finish = "tool_calls"
    events.append(_event([{"index": 0, "delta": {}, "finish_reason": finish}]))
    if tokens:
        events.append(_event([], usage={"prompt_tokens": tokens - 1, "completion_tokens": 1, "total_tokens": tokens}))
    return 200, "text/event-stream", [*events, b"data: [DONE]\n\n"], pause


def refuses(status: int, code: str = "", message: str = ""):
    body = json.dumps({"error": {"code": code, "message": message}}).encode()
    return status, "application/json", [body], 0


class Provider:
    """Answers each request with the next reply; the last one stays. It keeps each request body."""

    def __init__(self) -> None:
        self.requests: list[dict] = []
        self.replies: list = [says("hello")]
        provider = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args) -> None:
                pass

            def do_POST(self) -> None:
                body = json.loads(self.rfile.read(int(self.headers["content-length"])))
                provider.requests.append(body)
                reply = provider.replies.pop(0) if len(provider.replies) > 1 else provider.replies[0]
                status, content_type, chunks, pause = reply(body) if callable(reply) else reply
                self.send_response(status)
                self.send_header("content-type", content_type)
                self.send_header("connection", "close")
                self.end_headers()
                try:
                    for chunk in chunks:
                        time.sleep(pause)
                        self.wfile.write(chunk)
                        self.wfile.flush()
                except ConnectionError:
                    pass  # the caller gave up

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}/v1"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


@pytest.fixture
def settings(monkeypatch):
    """Set the app up with `provider`; `settings(LLM_...=...)` changes one variable."""

    def _set(**changes: str) -> None:
        for name, value in changes.items():
            monkeypatch.setenv(name, value)
        config.cache_clear()

    for name in (
        "DATABASE_URL",
        "REDIS_URL",
        "S3_ENDPOINT",
        "S3_BUCKET",
        "S3_ACCESS_KEY",
        "S3_SECRET_KEY",
        "PREFECT_API_URL",
    ):
        monkeypatch.setenv(name, "unused-" * 5)
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    _set(
        ENVIRONMENT="local_test",
        LLM_PROVIDER="zai",
        LLM_BASE_URL="http://127.0.0.1:1/v1",
        LLM_API_KEY=KEY,
        LLM_LARGE_MODEL="glm-5.3",
        LLM_SMALL_MODEL="glm-5.3-flash",
        LLM_MULTIMODAL_MODEL="glm-5.3v",
    )
    yield _set
    config.cache_clear()


@pytest.fixture
def provider(settings):
    stand_in = Provider()
    settings(LLM_BASE_URL=stand_in.url)
    yield stand_in
    stand_in.server.shutdown()
    stand_in.server.server_close()


@pytest.fixture
def waits(monkeypatch) -> list[float]:
    """The long waits that were asked for, without waiting them."""
    asked: list[float] = []
    sleep = asyncio.sleep

    async def record(seconds: float, *args):
        if seconds >= 5:
            asked.append(seconds)
            seconds = 0
        return await sleep(seconds, *args)

    monkeypatch.setattr(asyncio, "sleep", record)
    return asked


def complete(content="hi", **options) -> str:
    options.setdefault("decoding", DECODING)
    return asyncio.run(llm.complete(SITE, "small", content, **options))


async def chat(content="hi", **options):
    options = {"system": None, "history": [], "tools": [], "deps": None, **options}
    async for piece in llm.stream(SITE, "large", content, decoding=DECODING, **options):
        yield piece


def chat_pieces(content="hi", **options) -> list[str]:
    async def read():
        return [piece async for piece in chat(content, **options)]

    return asyncio.run(read())


def test_the_request_carries_the_model_the_cap_the_extra_body_and_the_parts(provider) -> None:
    provider.replies = [says("he", "llo")]
    parts = ["read it", llm.image_part(b"png", "image/png"), llm.file_part(b"%PDF", "application/pdf")]
    cap = llm.DecodingSpec(thinking=False, max_tokens=20, timeout=1.0)
    assert complete(parts, decoding=cap, extra_body={"do_sample": False}) == "hello"
    assert complete(model="glm-4.6") == "hello"

    body, other = provider.requests
    assert (body["model"], other["model"]) == ("glm-5.3-flash", "glm-4.6")
    assert body["max_tokens"] == 20 and "max_completion_tokens" not in body
    assert body["do_sample"] is False
    assert body["messages"][-1]["content"] == [
        {"type": "text", "text": "read it"},
        {"type": "image_url", "image_url": {"url": "data:image/png;base64,cG5n"}},
        {"type": "file", "file": {"file_data": "data:application/pdf;base64,JVBERg==", "filename": "filename.pdf"}},
    ]


@pytest.mark.parametrize(
    ("reply", "kind", "retryable"),
    [
        (refuses(429, "1302"), "rate_limit", True),
        (refuses(429, "1113"), "rate_limit", True),  # the balance is used up: no wait helps
        (refuses(408), "timeout", True),
        ((*says("late")[:3], 1.5), "timeout", True),
        (refuses(500), "unavailable", True),
        (refuses(503), "unavailable", True),
        (refuses(401), "rejected", False),
        (refuses(400, "1210"), "rejected", False),
        (says(""), "bad_reply", False),
        (says("[{", finish="length"), "bad_reply", False),
        (says("", finish="content_filter"), "bad_reply", False),
        ((200, "text/html", [b"<html>maintenance</html>"], 0), "bad_reply", False),
    ],
    ids=["429", "quota", "408", "slow", "500", "503", "401", "400", "empty", "cut", "filtered", "html"],
)
def test_each_failure_of_the_provider_is_one_error_with_its_kind(provider, waits, reply, kind, retryable) -> None:
    provider.replies = [reply]
    with pytest.raises(llm.ModelCallFailed) as failure:
        complete("PROMPT-TEXT", max_attempts=1)
    assert (failure.value.kind, failure.value.retryable) == (kind, retryable)
    assert len(provider.requests) == (6 if reply == refuses(429, "1302") else 1)


@pytest.mark.parametrize("reply", [says(""), says("[{", finish="length")], ids=["empty", "cut"])
def test_an_empty_or_cut_reply_is_not_asked_again(provider, reply) -> None:
    provider.replies = [reply]
    with pytest.raises(llm.ModelCallFailed):
        complete()  # with the default attempts
    assert len(provider.requests) == 1


def test_a_provider_that_cannot_be_reached_is_unavailable(settings) -> None:
    with pytest.raises(llm.ModelCallFailed) as failure:
        complete(max_attempts=1)
    assert failure.value.kind is llm.ModelFailureKind.UNAVAILABLE


def test_a_transient_failure_is_asked_again_by_the_sdk(provider) -> None:
    provider.replies = [refuses(500), says("hello")]
    assert complete(max_attempts=2) == "hello"
    assert len(provider.requests) == 2


def test_a_long_answer_is_not_cut_by_the_timeout_of_a_read(provider) -> None:
    provider.replies = [says("a", "b", "c", "d", pause=0.3)]  # 1.8 s in all, the timeout is 1 s
    assert complete(max_attempts=1) == "abcd"


def test_a_call_waits_its_turn_when_the_provider_is_busy(provider, waits) -> None:
    provider.replies = [refuses(429, "1302"), refuses(429, "1302"), says("hello")]
    assert complete(max_attempts=1) == "hello"
    assert len(waits) == 2 and 5 <= waits[0] <= 10 and 10 <= waits[1] <= 20


def test_rate_limit_retries_only_once_even_with_default_max_attempts(provider, waits) -> None:
    provider.replies = [refuses(429, "1302")]
    with pytest.raises(llm.ModelCallFailed) as failure:
        complete()  # default max_attempts=3 must not multiply 6 waits by 3
    assert failure.value.kind is llm.ModelFailureKind.RATE_LIMIT
    assert len(provider.requests) == 6
    assert len(waits) == 5


def test_a_provider_that_stays_busy_fails_after_the_last_wait(provider, waits) -> None:
    provider.replies = [refuses(429, "1302")]
    with pytest.raises(llm.ModelCallFailed):
        complete(max_attempts=1)
    assert [wait // low for wait, low in zip(waits, (5, 10, 20, 40, 60), strict=True)] == [1] * 5


def test_default_complete_retries_500_three_times(provider) -> None:
    provider.replies = [refuses(500), refuses(500), says("hello")]
    assert complete() == "hello"
    assert len(provider.requests) == 3


def test_the_chat_does_not_wait_for_a_busy_provider(provider, waits) -> None:
    provider.replies = [refuses(429, "1302")]
    with pytest.raises(llm.ModelCallFailed) as failure:
        chat_pieces()
    assert failure.value.kind is llm.ModelFailureKind.RATE_LIMIT
    assert waits == []


def test_the_chat_sends_instructions_and_history_and_runs_a_tool(provider) -> None:
    def balance(context: llm.RunContext, account: str) -> str:
        return f"{account} of {context.deps}: 12.50"

    seen: list[tuple[str, object]] = []
    provider.replies = [says(call=("balance", {"account": "Savings"})), says("It ", "is 12.50")]
    history = [{"role": "user", "content": "q1"}, {"role": "assistant", "content": "a1"}]
    pieces = chat_pieces(
        "q2",
        system="Be brief.",
        history=history,
        tools=[llm.Tool(balance)],
        deps="the household",
        on_tool=lambda name, gave: seen.append((name, gave)),
    )
    assert pieces == ["It ", "is 12.50"]
    assert seen == [("balance", "Savings of the household: 12.50")]

    first, second = provider.requests
    assert first["model"] == "glm-5.3"
    assert [(message["role"], message["content"]) for message in first["messages"]] == [
        ("system", "Be brief."),
        ("user", "q1"),
        ("assistant", "a1"),
        ("user", "q2"),
    ]
    assert second["messages"][-1]["content"] == "Savings of the household: 12.50"


def test_the_chat_runs_a_tool_that_is_called_after_some_words(provider) -> None:
    provider.replies = [says("Let me ", "look.", call=("balance", {})), says("It is 12.50")]
    seen: list[tuple[str, object]] = []

    def balance() -> str:
        return "12.50"

    assert chat_pieces(tools=[llm.Tool(balance)], on_tool=lambda name, gave: seen.append((name, gave))) == [
        "Let me ",
        "look.",
        "\n\nIt is 12.50",
    ]
    assert seen == [("balance", "12.50")]
    assert provider.requests[1]["messages"][-1]["content"] == "12.50"


def test_the_chat_can_be_read_on_by_another_task(provider) -> None:
    """A web server reads the first piece in the task of the request and the rest in another."""
    provider.replies = [says(*"abcde", pause=0.01)]

    async def read() -> list[str]:
        pieces = chat()

        async def rest():
            return [piece async for piece in pieces]

        first = await asyncio.create_task(anext(pieces))
        return [first, *await asyncio.create_task(rest())]

    assert asyncio.run(read()) == list("abcde")


def test_a_failing_tool_is_an_unclassified_error(provider, caplog) -> None:
    def broken() -> str:
        raise RuntimeError("a bug")

    provider.replies = [says(call=("broken", {}))]
    with pytest.raises(llm.ModelCallFailed) as failure:
        chat_pieces(tools=[llm.Tool(broken)])
    assert failure.value.kind is llm.ModelFailureKind.UNCLASSIFIED
    assert [record.levelno for record in caplog.records if record.name.startswith("wealth_book")] == [logging.ERROR]


@pytest.fixture(scope="module")
def counted():
    reader = InMemoryMetricReader()
    metrics.set_meter_provider(MeterProvider(metric_readers=[reader]))

    def points() -> dict[tuple[str, str], int]:
        data = reader.get_metrics_data()
        return {
            (point.attributes["call_site"], point.attributes["kind"]): point.value
            for resource in (data.resource_metrics if data else [])
            for scope in resource.scope_metrics
            for metric in scope.metrics
            if metric.name == "wealth_book.llm.call.failed"
            for point in metric.data.data_points
        }

    return points


def test_a_failure_is_counted_and_logged_once_without_prompt_text(provider, counted, caplog) -> None:
    provider.replies = [refuses(400, "1210", message="you sent PROMPT-TEXT")]
    before = counted().get(("book.payers", "rejected"), 0)
    with pytest.raises(llm.ModelCallFailed) as failure:
        complete("PROMPT-TEXT", max_attempts=1)
    assert counted()[("book.payers", "rejected")] == before + 1
    logged = [record.getMessage() for record in caplog.records if record.name.startswith("wealth_book")]
    assert len(logged) == 1 and "book.payers" in logged[0] and "rejected" in logged[0]
    for text in (str(failure.value), str(failure.value.__cause__), logged[0]):
        assert "PROMPT-TEXT" not in text
    assert "1210" in failure.value.summary


def test_a_caller_refuses_a_reply_with_the_same_error(settings, counted) -> None:
    before = counted().get(("extraction.statement", "bad_reply"), 0)
    error = llm.bad_reply(llm.CallSite.EXTRACTION_STATEMENT, "no row has a date,\nsaid owner@example.com " + "x" * 999)
    assert (error.kind, error.retryable) == (llm.ModelFailureKind.BAD_REPLY, False)
    assert error.summary.startswith("no row has a date, said ") and len(error.summary) == 300
    assert "owner@example.com" not in str(error)
    assert counted()[("extraction.statement", "bad_reply")] == before + 1


def test_the_meter_adds_the_calls_of_parallel_tasks(provider) -> None:
    provider.replies = [says("a", tokens=30), says("b", tokens=12)]

    async def two() -> int:
        with llm.token_meter() as meter:
            await asyncio.gather(*(llm.complete(SITE, "small", "q", decoding=DECODING) for _ in range(2)))
        await llm.complete(SITE, "small", "outside", decoding=DECODING)
        return meter.total_tokens

    assert asyncio.run(two()) == 42


@pytest.mark.parametrize(
    "broken",
    [
        {"LLM_API_KEY": ""},
        {"LLM_API_KEY": "   "},
        {"LLM_PROVIDER": ""},
        {"LLM_PROVIDER": "another"},
        {"LLM_BASE_URL": ""},
        {"LLM_SMALL_MODEL": ""},
        {"LLM_PROVIDER": "openrouter"},  # it wants a model name with a prefix
    ],
    ids=["no-key", "blank-key", "no-provider", "unknown-provider", "no-url", "no-model", "unprefixed-model"],
)
def test_without_usable_settings_ai_is_off(provider, settings, broken, caplog) -> None:
    settings(**broken)
    assert llm.load_model_client() is False
    with pytest.raises(llm.ModelCallFailed) as failure:
        complete()
    assert (failure.value.kind, failure.value.retryable) == (llm.ModelFailureKind.NOT_CONFIGURED, False)
    assert KEY not in f"{failure.value} {failure.value.__cause__} {caplog.text}"
    assert provider.requests == []


# In a process of its own: what the first call imports after the start has loaded the client.
_FIRST_CALL = """
import asyncio, sys
from wealth_book import llm

assert llm.load_model_client() is True
loaded = set(sys.modules)
spec = llm.DecodingSpec(timeout=5.0)
assert asyncio.run(llm.complete(llm.CallSite.BOOK_PAYERS, "small", "hi", decoding=spec)) == "hello"
print(sorted(name for name in set(sys.modules) - loaded if name.split(".")[0] in ("openai", "pydantic_ai")))
"""


def test_after_the_start_the_first_call_imports_no_provider_module(provider) -> None:
    run = subprocess.run([sys.executable, "-c", _FIRST_CALL], cwd=ROOT, capture_output=True, text=True, timeout=60)
    assert run.returncode == 0, run.stderr[-2000:]
    assert run.stdout.strip().splitlines()[-1] == "[]"
