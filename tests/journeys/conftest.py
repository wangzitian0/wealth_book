"""Journeys over HTTP against a running app, on the PostgreSQL, object store and Prefect server of `make up`.

Each test starts its own app, and its own worker where it needs one, on an empty database with a job queue of its
own, so the journeys can run side by side. `DATABASE_URL`, `S3_ENDPOINT`, `S3_ACCESS_KEY`, `S3_SECRET_KEY` and
`PREFECT_API_URL` point the journeys at another stack.
"""

from __future__ import annotations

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

import httpx
import pytest
import yaml
from infra2_sdk.llm import LlmStandIn
from infra2_sdk.storage import S3, Postgres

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


def _of_area(items: list, area: str) -> list:
    """The journeys of one CI job. The matrices of `ci.yml` are the one list of areas and of their files. The area of a
    matrix that names no `files` takes every file that the others of its matrix do not name, so a new file runs there.
    The files of an area run in the order in which it lists them: the one with the longest journey starts first.
    """
    jobs = yaml.safe_load((ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8"))["jobs"]
    for job in jobs.values():
        entries = job.get("strategy", {}).get("matrix", {}).get("include", [])
        files = {entry["area"]: entry.get("files", "").split() for entry in entries}
        if area in files:
            break
    else:
        raise pytest.UsageError(f"ci.yml has no area {area!r}")
    named = [name for of_one in files.values() for name in of_one]
    if len(named) != len(set(named)) or sum(not of_one for of_one in files.values()) != 1:
        raise pytest.UsageError(f"the matrix of {area!r} needs each file once, and one area without `files`")
    if mine := files[area]:
        return sorted((item for item in items if item.path.name in mine), key=lambda item: mine.index(item.path.name))
    return [item for item in items if item.path.name not in named]


def pytest_collection_modifyitems(config, items):
    """Keep the journeys of the area that `JOURNEYS_AREA` names, and put the user cases that one proves into its
    result, where `common.testing.user_cases` reads them.
    """
    if area := os.environ.get("JOURNEYS_AREA"):
        mine = _of_area(items, area)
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
        "REDIS_URL": testkit_env["REDIS_URL"],
        "S3_ENDPOINT": testkit_env["S3_ENDPOINT"],
        "S3_ACCESS_KEY": testkit_env["S3_ACCESS_KEY"],
        "S3_SECRET_KEY": testkit_env["S3_SECRET_KEY"],
        "S3_BUCKET": "journeys",
        "PREFECT_API_URL": testkit_env["PREFECT_API_URL"],
        "FX_URL": "http://127.0.0.1:9",  # no journey asks the real rate provider: nothing listens here
    }
    S3.from_env(values).ensure_bucket()
    return values


def _sql(url: str, statement: str) -> None:
    with Postgres(url=url, statement_timeout=60.0).connect(autocommit=True) as connection:
        connection.execute(statement)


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
    return {**stack, "DATABASE_URL": database, "JOBS_QUEUE": name, "REDIS_KEY_PREFIX": f"wealth_book:{name}:auth:"}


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
        reg = app.post("/auth/register", json={"email": email, "password": PASSWORD, "display_name": "Owner"})
        assert reg.status_code == 201, reg.text
        login = app.post("/auth/bearer/login", data={"username": email, "password": PASSWORD})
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


class _StandIn:
    """A stand-in for the model provider built on `infra2_sdk.llm.LlmStandIn`.

    `says(text_in_the_prompt, reply)` sets what it answers to a prompt that holds the text, with or without pictures.
    A reply that is not a string is the JSON of the reply, and `Breaks` breaks off. A request with pictures for which
    nothing was said is answered by `sees(pictures)`, and the question what payers are by `judges(payers)`, with each
    payer that the question lists. The question which line each uncertain record is, `matches(records)` answers.

    A request that offers tools is one of the chat. The next of `turns` answers it: a string is said, a tuple of strings
    is joined, a list of `(tool, arguments)` is called, and `Breaks` breaks off. `chats` keeps those requests.
    """

    def __init__(self) -> None:
        self.prompts: list[str] = []
        self.replies: list[tuple[str, str | Breaks]] = []
        self.holds = 0  # the number of requests that are left without an answer
        self.released = threading.Event()
        self.pictures: list[list[bytes]] = []  # the pictures of each request that had some
        self.shown: list[tuple[str, int]] = []  # of each of those, the prompt and how many pictures it had
        self.sees = lambda pictures: "I cannot tell."
        self.questions: list[str] = []  # the questions what payers are
        self.judges = lambda payers: "I cannot tell."
        self.label_questions: list[str] = []  # the questions which label each payer has
        self.labels = lambda labels, payers: "I cannot tell."
        self.match_questions: list[str] = []  # the questions which line an uncertain record is
        self.matches = lambda records: "I cannot tell."
        self.chats: list[dict] = []
        self.turns: list[str | tuple | list | Breaks] = []
        self._stand_in = LlmStandIn(api_key="stand-in-key", environ={"ENVIRONMENT": "local_test"})
        self._stand_in.on_request(self._handle)
        self._stand_in.start()
        self.settings = {
            "LLM_PROVIDER": "zai",
            "LLM_BASE_URL": self._stand_in.base_url,
            "LLM_API_KEY": "stand-in-key",
            "LLM_SMALL_MODEL": "glm-5.3-flash",
            "LLM_LARGE_MODEL": "glm-5.3",
            "LLM_MULTIMODAL_MODEL": "glm-5.3v-flash",
        }

    def _to_reply(self, reply: object) -> LlmStandIn.StreamBreak | LlmStandIn.Reply:
        if isinstance(reply, Breaks):
            return LlmStandIn.StreamBreak(text=reply.after, error="the stand-in broke off")
        text = reply if isinstance(reply, str) else json.dumps(reply)
        return LlmStandIn.Reply(text=text)

    def _chat(self, turn: str | tuple | list | Breaks) -> LlmStandIn.StreamBreak | LlmStandIn.Reply:
        if isinstance(turn, Breaks):
            return LlmStandIn.StreamBreak(text=turn.after, error="the stand-in broke off")
        if isinstance(turn, str):
            return LlmStandIn.Reply(text=turn)
        if isinstance(turn, tuple):
            return LlmStandIn.Reply(text="".join(turn))
        calls = [
            {"id": f"call-{len(self.chats)}-{index}", "name": name, "arguments": arguments}
            for index, (name, arguments) in enumerate(turn)
        ]
        return LlmStandIn.Reply(tool_calls=calls)

    def _handle(self, prompt: str, pictures: list[bytes], body: dict) -> LlmStandIn.StreamBreak | LlmStandIn.Reply:
        if body.get("tools"):
            self.chats.append(body)
            return self._chat(self.turns.pop(0) if self.turns else "I cannot tell.")
        if prompt.startswith("These are the payers"):  # asked by the books, not by the reading of a file
            self.questions.append(prompt)
            listed = [json.loads(line) for line in prompt.splitlines() if line.startswith('{"index"')]
            return self._to_reply(self.judges(listed))
        if prompt.startswith("The owner keeps labels"):
            self.label_questions.append(prompt)
            labels = [line.split(". ", 1)[1] for line in prompt.splitlines() if line.split(". ", 1)[0].isdigit()]
            payers = [json.loads(line) for line in prompt.splitlines() if line.startswith('{"index"')]
            return self._to_reply(self.labels(labels, payers))
        # Which line each uncertain record is: of a note, or of a row that another file may list too.
        if prompt.startswith(("These are records that", "These are lines that")):
            self.match_questions.append(prompt)
            records = [json.loads(line) for line in prompt.splitlines() if line.startswith('{"index"')]
            return self._to_reply(self.matches(records))
        self.prompts.append(prompt)
        if self.holds:
            self.holds -= 1
            self.released.wait(60)
        said = next((reply for text, reply in self.replies if text in prompt), None)
        if pictures:
            self.pictures.append(pictures)
            self.shown.append((prompt, len(pictures)))
            said = self.sees(pictures) if said is None else said
        return self._to_reply("I cannot tell." if said is None else said)

    def says(self, text_in_the_prompt: str, reply: object) -> None:
        kept = reply if isinstance(reply, str | Breaks) else json.dumps(reply)
        self.replies.append((text_in_the_prompt, kept))

    def close(self) -> None:
        self.released.set()
        self._stand_in.close()


@pytest.fixture
def model():
    stand_in = _StandIn()
    yield stand_in
    stand_in.close()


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
    """Wait until every file of the user is read or failed. It gives the files by name. It waits as long as one file
    after another gets done, however many there are, and fails when none did for 90 s.
    """

    def _read_files(app: httpx.Client) -> dict[str, dict]:
        most, deadline = 0, time.monotonic() + 90
        while True:
            items = app.get("/files", params={"limit": 500}).json()["items"]
            done = sum(item["stage"] in ("read", "failed") for item in items)
            if done == len(items):
                return {item["name"]: item for item in items}
            if done > most:
                most, deadline = done, time.monotonic() + 90
            assert time.monotonic() < deadline, f"no file got done in 90 s, {done} of {len(items)} are: {items}"
            time.sleep(0.2)

    return _read_files
