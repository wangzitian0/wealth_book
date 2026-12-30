"""Journeys over HTTP against a running app, on the PostgreSQL, object store and Prefect server of `make up`.

Each test starts its own app, and its own worker where it needs one, on an empty database with a job queue of its
own, so the journeys can run side by side. `DATABASE_URL`, `S3_ENDPOINT`, `S3_ACCESS_KEY`, `S3_SECRET_KEY` and
`PREFECT_API_URL` point the journeys at another stack.
"""

from __future__ import annotations

import asyncio
import base64
import contextlib
import itertools
import json
import os
import random
import signal
import socket
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import asyncpg
import httpx
import pytest
from infra2_sdk.storage import S3

ROOT = Path(__file__).resolve().parents[2]
PASSWORD = "a long enough password"


# The apps of one pytest process take their ports from a range of its own, below those that the kernel hands out by
# itself. A port that is picked with bind(0) and let go can go to a second journey before the app binds it, and then
# both talk to one app: one finds the other's user (409), and loses the app when the other ends. The random start keeps
# two runs on one machine apart.
_PORTS = itertools.count(
    20000 + 2000 * int(os.environ.get("PYTEST_XDIST_WORKER", "gw0").removeprefix("gw")) + random.randrange(1000)
)


def _own_port() -> int:
    """The next port of this process's range that nothing holds."""
    for port in _PORTS:
        with socket.socket() as probe, contextlib.suppress(OSError):
            probe.bind(("127.0.0.1", port))
            return port


def pytest_collection_modifyitems(config, items):
    """Keep this job's share of the journeys, and put the user cases that one proves into its result, where
    `common.testing.user_cases` reads them.
    """
    if shard := os.environ.get("JOURNEYS_SHARD"):  # "1/2": the first of two CI jobs that share the journeys
        number, of = map(int, shard.split("/"))
        mine = sorted(items, key=lambda item: item.nodeid)[number - 1 :: of]
        config.hook.pytest_deselected(items=[item for item in items if item not in mine])
        items[:] = mine
    for item in items:
        item.user_properties.extend(("uc", case) for mark in item.iter_markers("uc") for case in mark.args)


def pytest_report_teststatus(report):
    """The line of a journey that ends says how long it ran, so that the log of a run shows the trend."""
    if report.when == "call" and not report.skipped:
        word = "PASSED" if report.passed else "FAILED"
        return report.outcome, "." if report.passed else "F", f"{word} in {report.duration:.1f} s"


@pytest.fixture(scope="session")
def stack(testkit_env: dict[str, str]) -> dict[str, str]:
    """The settings of the app on the stack, with a bucket that exists."""
    values = {
        "ENVIRONMENT": testkit_env["ENVIRONMENT"],
        "DATABASE_URL": testkit_env["DATABASE_URL"],
        "S3_ENDPOINT": testkit_env["S3_ENDPOINT"],
        "S3_ACCESS_KEY": testkit_env["S3_ACCESS_KEY"],
        "S3_SECRET_KEY": testkit_env["S3_SECRET_KEY"],
        "S3_BUCKET": "journeys",
        "SECRET_KEY": "journeys-only-journeys-only-journeys-only",
        "PREFECT_API_URL": testkit_env["PREFECT_API_URL"],
        "FX_URL": "http://127.0.0.1:9",  # no journey asks the real rate provider: nothing listens here
    }
    S3.from_env(values).ensure_bucket()
    return values


def _sql(url: str, statement: str) -> None:
    async def run() -> None:
        connection = await asyncpg.connect(url, command_timeout=60)  # without one, a statement can wait for ever
        try:
            await connection.execute(statement)
        finally:
            await connection.close()

    asyncio.run(run())


@pytest.fixture(scope="session")
def testkit_migration_command(stack: dict[str, str]):
    """Run `alembic upgrade head` once per pytest process with the stack settings."""

    def _migrate(database_url: str) -> None:
        env = {**stack, "DATABASE_URL": database_url}
        subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=ROOT, env=env, check=True, timeout=120)

    return _migrate


@pytest.fixture
def database(stack: dict[str, str], database: str) -> dict[str, str]:
    """An empty, migrated database. It gives the settings that point at it."""
    name = urlsplit(database).path.lstrip("/")
    return {**stack, "DATABASE_URL": database, "JOBS_QUEUE": name}


@pytest.fixture
def sql(database):
    """Run one statement as the operator of the database would."""
    return lambda statement: _sql(database["DATABASE_URL"], statement)


@pytest.fixture
def start(database, tmp_path):
    """Start an app process, with the settings changed as named, and give an HTTP client of it."""
    started: list[tuple[subprocess.Popen, httpx.Client]] = []

    def _start(**settings: str) -> httpx.Client:
        port = _own_port()
        log = tmp_path / f"app-{port}.log"
        with log.open("wb") as output:
            process = subprocess.Popen(
                [sys.executable, "-m", "wealth_book.app"],
                cwd=ROOT,
                env={**database, "PREFECT_HOME": str(tmp_path / "prefect"), **settings, "PORT": str(port)},
                stdout=output,
                stderr=subprocess.STDOUT,
            )
        client = httpx.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=30)
        started.append((process, client))
        deadline = time.monotonic() + 30
        while process.poll() is None and time.monotonic() < deadline:
            try:
                client.get("/health")
                return client
            except httpx.TransportError:
                time.sleep(0.1)
        raise AssertionError(f"the app did not start:\n{log.read_text()}")

    yield _start
    for process, client in started:
        client.close()
        process.terminate()
        process.wait(timeout=10)


@pytest.fixture
def sign_in():
    """Register, log in, and send the token with every request from then on."""

    def _sign_in(app: httpx.Client, email: str = "owner@example.com") -> httpx.Client:
        assert app.post("/auth/register", json={"email": email, "password": PASSWORD}).status_code == 201
        login = app.post("/auth/login", json={"email": email, "password": PASSWORD})
        assert login.status_code == 200, login.text
        app.cookies.clear()
        app.headers["Authorization"] = f"Bearer {login.json()['access_token']}"
        return app

    return _sign_in


@pytest.fixture
def work(database, tmp_path):
    """Start a worker process, with the settings changed as named. `stop` ends one as a deploy would."""
    started: list[subprocess.Popen] = []

    def stop(process: subprocess.Popen) -> None:
        process.terminate()
        try:
            process.wait(timeout=60)  # a job in flight is given 30 s by the runner before it is killed
        except subprocess.TimeoutExpired:
            said = "".join(log.read_text(errors="replace")[-4000:] for log in sorted(tmp_path.glob("worker-*.log")))
            raise AssertionError(f"the worker did not stop:\n{said}") from None
        finally:
            try:
                os.killpg(process.pid, signal.SIGKILL)  # the processes of its jobs
            except ProcessLookupError:
                pass

    def _work(**settings: str) -> subprocess.Popen:
        with (tmp_path / f"worker-{len(started)}.log").open("wb") as output:
            process = subprocess.Popen(
                [sys.executable, "-m", "wealth_book.app", "worker"],
                cwd=ROOT,
                env={**database, "PREFECT_HOME": str(tmp_path / "prefect"), **settings},
                stdout=output,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
        started.append(process)
        return process

    _work.stop = stop
    yield _work
    for process in started:
        if process.poll() is None:
            stop(process)


@dataclass(frozen=True)
class Breaks:
    """A reply of the stand-in model that breaks off after these words."""

    after: str


class Model:
    """A stand-in for the model provider: it answers a chat request as a stream, as the provider does.

    `says(text_in_the_prompt, reply)` sets what it answers to a prompt that holds the text, with or without pictures.
    A reply that is not a string is the JSON of the reply, and `Breaks` breaks off. A request with pictures for which
    nothing was said is answered by `sees(pictures)`, and the question what payers are by `judges(payers)`, with each
    payer that the question lists.

    A request that offers tools is one of the chat. The next of `turns` answers it: a string is said, a tuple of strings
    is said in so many pieces, a list of `(tool, arguments)` is called, and `Breaks` breaks off. `chats` keeps those
    requests.
    """

    def __init__(self) -> None:
        self.prompts: list[str] = []
        self.replies: list[tuple[str, str]] = []
        self.holds = 0  # the number of requests that are left without an answer
        self.released = threading.Event()
        self.pictures: list[list[bytes]] = []  # the pictures of each request that had some
        self.shown: list[tuple[str, int]] = []  # of each of those, the prompt and how many pictures it had
        self.sees = lambda pictures: "I cannot tell."
        self.questions: list[str] = []  # the questions what payers are
        self.judges = lambda payers: "I cannot tell."
        self.chats: list[dict] = []
        self.turns: list[str | tuple | list | Breaks] = []
        model = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args) -> None:
                pass

            def do_POST(self) -> None:
                body = json.loads(self.rfile.read(int(self.headers["content-length"])))
                if body.get("tools"):
                    model.chats.append(body)
                    self._chat(model.turns.pop(0) if model.turns else "I cannot tell.")
                    return
                content = body["messages"][-1]["content"]
                prompt = content if isinstance(content, str) else "".join(part.get("text", "") for part in content)
                if prompt.startswith("These are the payers"):  # asked by the books, not by the reading of a file
                    model.questions.append(prompt)
                    listed = [json.loads(line) for line in prompt.splitlines() if line.startswith('{"index"')]
                    self._answer(model.judges(listed))
                    return
                model.prompts.append(prompt)
                if model.holds:
                    model.holds -= 1
                    model.released.wait(60)
                    return
                pictures = [
                    base64.b64decode(part["image_url"]["url"].split(",", 1)[1])
                    for part in ([] if isinstance(content, str) else content)
                    if part.get("type") == "image_url"
                ]
                said = next((reply for text, reply in model.replies if text in prompt), None)
                if pictures:
                    model.pictures.append(pictures)
                    model.shown.append((prompt, len(pictures)))
                    said = model.sees(pictures) if said is None else said
                self._answer("I cannot tell." if said is None else said)

            def _answer(self, reply: object) -> None:
                if isinstance(reply, Breaks):
                    self._chat(reply)
                    return
                reply = reply if isinstance(reply, str) else json.dumps(reply)
                self._stream(({"role": "assistant", "content": reply}, None), ({}, "stop"))

            def _chat(self, turn: str | tuple | list | Breaks) -> None:
                if isinstance(turn, Breaks):
                    self._stream(({"role": "assistant", "content": turn.after}, None), broken=True)
                elif isinstance(turn, str):
                    self._answer(turn)
                elif isinstance(turn, tuple):
                    deltas = [({"role": "assistant", "content": piece}, None) for piece in turn]
                    self._stream(*deltas, ({}, "stop"))
                else:
                    calls = [
                        {
                            "index": index,
                            "id": f"call-{len(model.chats)}-{index}",
                            "type": "function",
                            "function": {"name": name, "arguments": json.dumps(arguments)},
                        }
                        for index, (name, arguments) in enumerate(turn)
                    ]
                    self._stream(({"role": "assistant", "tool_calls": calls}, None), ({}, "tool_calls"))

            def _stream(self, *deltas: tuple[dict, str | None], broken: bool = False) -> None:
                self.send_response(200)
                self.send_header("content-type", "text/event-stream")
                self.send_header("connection", "close")
                self.end_headers()
                for delta, finish in deltas:
                    choice = {"index": 0, "delta": delta, "finish_reason": finish}
                    chunk = {"id": "x", "object": "chat.completion.chunk", "created": 1, "model": "m"}
                    if finish:  # the last chunk says what the call cost, as a provider does
                        chunk["usage"] = {"prompt_tokens": 900, "completion_tokens": 100, "total_tokens": 1000}
                    self.wfile.write(f"data: {json.dumps({**chunk, 'choices': [choice]})}\n\n".encode())
                if broken:
                    self.wfile.write(b'data: {"error": {"message": "the stand-in broke off"}}\n\n')
                else:
                    self.wfile.write(b"data: [DONE]\n\n")

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.settings = {
            "LLM_PROVIDER": "zai",
            "LLM_BASE_URL": f"http://127.0.0.1:{self.server.server_address[1]}/v1",
            "LLM_API_KEY": "stand-in-key",
            "LLM_SMALL_MODEL": "glm-5.3-flash",
            "LLM_LARGE_MODEL": "glm-5.3",
            "LLM_MULTIMODAL_MODEL": "glm-5.3v-flash",
        }
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def says(self, text_in_the_prompt: str, reply: object) -> None:
        reply = reply if isinstance(reply, str | Breaks) else json.dumps(reply)
        self.replies.append((text_in_the_prompt, reply))


@pytest.fixture
def model():
    stand_in = Model()
    yield stand_in
    stand_in.released.set()
    stand_in.server.shutdown()
    stand_in.server.server_close()


class Rates:
    """A stand-in for the rate provider: Yahoo Finance's daily chart of a currency pair, or of a security.

    `closes[pair]` is what one unit closed at: a string holds for every day, a dict says which days traded.
    A pair that it does not know is not found. `currencies[ticker]` is what a security is quoted in.
    """

    def __init__(self) -> None:
        self.closes: dict[str, str | dict[str, str]] = {}
        self.asked: list[str] = []
        self.currencies: dict[str, str] = {}
        self.page: bytes | None = None  # set: every question is answered 200 with this web page
        rates = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args) -> None:
                pass

            def do_GET(self) -> None:
                url = urlsplit(self.path)
                pair = url.path.rsplit("/", 1)[1].removesuffix("=X")
                rates.asked.append(pair)
                if rates.page is not None:
                    self.send_response(200)
                    self.send_header("content-type", "text/html")
                    self.send_header("content-length", str(len(rates.page)))
                    self.end_headers()
                    self.wfile.write(rates.page)
                    return
                closes = rates.closes.get(pair)
                if closes is None:
                    self.send_error(404)
                    return
                query = parse_qs(url.query)
                first, end = (
                    datetime.fromtimestamp(int(query[name][0]), UTC).date() for name in ("period1", "period2")
                )
                days = [first + timedelta(days=n) for n in range((end - first).days)]
                if isinstance(closes, dict):
                    days = [day for day in days if day.isoformat() in closes]
                stamps = [int(datetime(day.year, day.month, day.day, tzinfo=UTC).timestamp()) for day in days]
                prices = [float(closes[day.isoformat()] if isinstance(closes, dict) else closes) for day in days]
                meta = {"currency": rates.currencies.get(pair)}
                chart = {"result": [{"meta": meta, "timestamp": stamps, "indicators": {"quote": [{"close": prices}]}}]}
                body = json.dumps({"chart": chart}).encode()
                self.send_response(200)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.settings = {"FX_URL": f"http://127.0.0.1:{self.server.server_address[1]}/chart"}
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


@pytest.fixture
def rates():
    stand_in = Rates()
    yield stand_in
    stand_in.server.shutdown()
    stand_in.server.server_close()


@pytest.fixture
def read_files():
    """Wait until every file of the user is read or failed. It gives the files by name."""

    def _read_files(app: httpx.Client, timeout: float = 90) -> dict[str, dict]:
        deadline = time.monotonic() + timeout
        while True:
            items = app.get("/files", params={"limit": 500}).json()["items"]
            if all(item["stage"] in ("read", "failed") for item in items):
                return {item["name"]: item for item in items}
            assert time.monotonic() < deadline, f"not read in {timeout} s: {items}"
            time.sleep(0.2)

    return _read_files
