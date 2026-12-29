"""Journeys over HTTP against a running app, on the PostgreSQL and object store of `make up`.

Each test starts its own app on an empty database. `DATABASE_URL`, `S3_ENDPOINT`, `S3_ACCESS_KEY` and
`S3_SECRET_KEY` point the journeys at another stack.
"""

from __future__ import annotations

import asyncio
import os
import socket
import subprocess
import sys
import time
import uuid
from pathlib import Path

import asyncpg
import httpx
import pytest
from infra2_sdk.storage import S3

ROOT = Path(__file__).resolve().parents[2]
PASSWORD = "a long enough password"


@pytest.fixture(scope="session")
def stack() -> dict[str, str]:
    """The settings of the app on the stack, with a bucket that exists."""
    values = {
        "ENVIRONMENT": "local_test",
        "DATABASE_URL": os.environ.get("DATABASE_URL", "postgresql://testkit:testkit-postgres@127.0.0.1:25432/testkit"),
        "S3_ENDPOINT": os.environ.get("S3_ENDPOINT", "http://127.0.0.1:29000"),
        "S3_ACCESS_KEY": os.environ.get("S3_ACCESS_KEY", "testkit-s3"),
        "S3_SECRET_KEY": os.environ.get("S3_SECRET_KEY", "testkit-s3-secret"),
        "S3_BUCKET": "journeys",
        "SECRET_KEY": "journeys-only-journeys-only-journeys-only",
    }
    S3.from_env(values).ensure_bucket()
    return values


def _sql(url: str, statement: str) -> None:
    async def run() -> None:
        connection = await asyncpg.connect(url)
        try:
            await connection.execute(statement)
        finally:
            await connection.close()

    asyncio.run(run())


@pytest.fixture
def database(stack):
    """An empty, migrated database. It gives the settings that point at it."""
    name = f"journey_{uuid.uuid4().hex}"
    _sql(stack["DATABASE_URL"], f"CREATE DATABASE {name}")
    env = {**stack, "DATABASE_URL": f"{stack['DATABASE_URL'].rsplit('/', 1)[0]}/{name}"}
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=ROOT, env=env, check=True)
    yield env
    _sql(stack["DATABASE_URL"], f"DROP DATABASE {name} WITH (FORCE)")


@pytest.fixture
def sql(database):
    """Run one statement as the operator of the database would."""
    return lambda statement: _sql(database["DATABASE_URL"], statement)


@pytest.fixture
def start(database, tmp_path):
    """Start an app process, with the settings changed as named, and give an HTTP client of it."""
    started: list[tuple[subprocess.Popen, httpx.Client]] = []

    def _start(**settings: str) -> httpx.Client:
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        log = tmp_path / f"app-{port}.log"
        with log.open("wb") as output:
            process = subprocess.Popen(
                [sys.executable, "-m", "wealth_book.app"],
                cwd=ROOT,
                env={**database, **settings, "PORT": str(port)},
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
