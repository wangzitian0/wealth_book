"""The app, as a server and as a worker.

`python -m wealth_book.app` serves the routers, with the SDK's health, request ids and logs.
`python -m wealth_book.app worker` does the jobs that the server queues. Both start from this module, so the worker
loads everything the server loads.
"""

import asyncio
import logging
import sys
from datetime import date
from uuid import UUID

from fastapi import FastAPI
from infra2_sdk.jobs import Jobs
from infra2_sdk.service import ProbeResult, init_service, serve
from infra2_sdk.storage import Redis
from infra2_sdk.telemetry import Telemetry
from sqlalchemy.exc import SQLAlchemyError

from wealth_book import book, extraction, llm, portfolio
from wealth_book.api import books, deps, errors, files, routers, tags
from wealth_book.platform import database, users
from wealth_book.platform import files as store
from wealth_book.platform.config import config, manifest

BOOK_JOB = "book.take"  # takes a file that was read into the books
logger = logging.getLogger(__name__)


def _redis_probe() -> ProbeResult:
    """For `/health`: check Redis on an unpooled connection with bounded timeouts."""
    client = Redis(url=config().redis_url.get_secret_value(), connect_timeout=1.0, socket_timeout=1.0)
    try:
        return client.probe(name="redis", pooled=False)
    finally:
        client.close()


def create_app() -> FastAPI:
    # A missing variable stops the start here, and is named. A deployed app shows nobody its API docs.
    docs = {} if config().local else {"docs_url": None, "redoc_url": None, "openapi_url": None}
    # The largest body is an upload: the file, and the boundaries and part headers of its multipart body around it.
    # The bound holds before the body is parsed, so also before anybody is asked who they are.
    app = FastAPI(title="wealth_book", max_body_size=extraction.MAX_FILE_BYTES + 64 * 1024, **docs)
    init_service(
        app,
        "wealth-book",
        checks={"database": database.probe, "redis": _redis_probe, "s3": store.probe},
        manifest=manifest(),
        log_level=logging.INFO,
    )
    llm.load_model_client()  # here, so that no request waits for the import of the provider client
    deps.load_job_client()  # and none for that of the job queue's
    errors.install(app)
    app.include_router(deps.auth.router, prefix="/auth", tags=["auth"])
    for router in routers:
        app.include_router(router)

    def _openapi() -> dict:
        if app.openapi_schema is None:
            schema = FastAPI.openapi(app)
            bearer = schema.get("paths", {}).get("/auth/bearer/login", {}).get("post", {})
            content = bearer.get("responses", {}).get("200", {}).get("content", {}).get("application/json", {})
            if isinstance(example := content.get("example"), dict) and "access_token" in example:
                example["access_token"] = "<session-token>"
            app.openapi_schema = schema
        return app.openapi_schema

    app.openapi = _openapi
    return app


def _worker_telemetry() -> Telemetry:
    return Telemetry.init("wealth-book-worker", manifest=manifest(), log_level=logging.INFO)


async def _match(user_id: UUID) -> None:
    """What the rules leave uncertain, the model judges."""
    if not await extraction.is_reading(user_id):  # a file that is still read can bring the line
        await book.judge_matches(user_id)
        await portfolio.judge_trades(user_id)


async def _book(file_id: UUID) -> None:
    user_id = await extraction.owner_of(file_id)
    await book.file_was_read(user_id, file_id)  # nobody presses anything
    await _match(user_id)


async def _read_file(payload: dict[str, str]) -> None:
    telemetry = _worker_telemetry()  # a job runs in a process of its own
    try:
        file_id = UUID(payload["file_id"])
        if await extraction.read(file_id):
            await _book(file_id)
    finally:
        await asyncio.to_thread(telemetry.force_flush)  # that process ends without the handlers of an exit


async def _book_file(payload: dict[str, str]) -> None:
    telemetry = _worker_telemetry()
    try:
        await _book(UUID(payload["file_id"]))
    finally:
        await asyncio.to_thread(telemetry.force_flush)


async def _judge_again(payload: dict[str, str]) -> None:
    telemetry = _worker_telemetry()
    try:
        await book.judge_again(UUID(payload["user_id"]))
    finally:
        await asyncio.to_thread(telemetry.force_flush)


async def _match_job(payload: dict[str, str]) -> None:
    telemetry = _worker_telemetry()
    try:
        await _match(UUID(payload["user_id"]))
    finally:
        await asyncio.to_thread(telemetry.force_flush)


async def _judge_labels(payload: dict[str, str]) -> None:
    telemetry = _worker_telemetry()
    try:
        await book.judge_labels(UUID(payload["user_id"]), UUID(payload["run_id"]))
    finally:
        await asyncio.to_thread(telemetry.force_flush)


async def _take_up_what_was_left() -> None:
    """Queue each file that a stopped or killed worker left unread, or read and not in the books.

    It waits for the database: the server makes the tables, and a worker may start before it has.
    """
    while True:
        try:
            waiting, done = await extraction.take_back()
            unbooked = await book.not_booked(done)
            break
        except (SQLAlchemyError, OSError) as error:
            logger.warning("the database is not ready: %s", type(error).__name__)
            await asyncio.sleep(2)
    settings = config()
    worker_jobs = Jobs(queue=settings.jobs_queue, api_url=settings.prefect_api_url)
    for kind, file_ids in ((files.READ_JOB, waiting), (BOOK_JOB, unbooked)):
        for file_id in file_ids:
            await worker_jobs.enqueue(kind, {"file_id": str(file_id)})


async def _price_each_day() -> None:
    """Ask the market, when the worker starts and then once a day, for the price of what each user holds. What fails
    for one user, whatever it is, stops neither the others nor the next day: the answers are the provider's."""
    while True:
        try:
            async with database.session() as db:
                everyone = await users.every_id(db)
            for user_id in everyone:
                try:
                    async with database.session() as db:
                        asks = (await users.settings_of(db, user_id)).fetch_prices
                    if asks:
                        await portfolio.fetch_prices(user_id, date.today())
                except Exception:  # an answer that no one thought of: see above
                    logger.exception("no prices today for one user")
        except (SQLAlchemyError, OSError) as error:  # as above: the database restarts when the app is deployed
            logger.warning("no prices today: %s", type(error).__name__)
        await asyncio.sleep(24 * 60 * 60)


def run_worker() -> None:
    settings = config()
    _worker_telemetry()
    tasks: list[asyncio.Task[None]] = []

    async def _at_start() -> None:
        await _take_up_what_was_left()
        tasks.append(asyncio.create_task(_price_each_day()))

    handlers = {
        files.READ_JOB: _read_file,
        BOOK_JOB: _book_file,
        books.JUDGE_JOB: _judge_again,
        tags.TAG_JOB: _judge_labels,
        book.MATCH_JOB: _match_job,
    }
    Jobs(queue=settings.jobs_queue, api_url=settings.prefect_api_url).run(
        handlers,
        at_start=_at_start,
        service_name="wealth-book-worker",
        manifest=manifest(),
    )


if __name__ == "__main__":
    if sys.argv[1:] == ["worker"]:
        run_worker()
    else:
        # A client can set `X-Forwarded-For` to anything: the address is that of who connected.
        serve(create_app(), proxy_headers=False)
