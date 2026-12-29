"""The app, as a server and as a worker.

`python -m wealth_book.app` serves the routers, with the SDK's health, request ids and logs.
`python -m wealth_book.app worker` does the jobs that the server queues. Both start from this module, so the worker
loads everything the server loads.
"""

import asyncio
import logging
import sys
from uuid import UUID

from fastapi import FastAPI
from infra2_sdk.service import init_service, serve
from infra2_sdk.telemetry import Telemetry

from wealth_book import book, extraction, llm
from wealth_book.api import errors, files, routers
from wealth_book.platform import database, jobs
from wealth_book.platform import files as store
from wealth_book.platform.config import config, manifest


def create_app() -> FastAPI:
    # A missing variable stops the start here, and is named. A deployed app shows nobody its API docs.
    docs = {} if config().local else {"docs_url": None, "redoc_url": None, "openapi_url": None}
    # The largest body is an upload: the file, and the boundaries and part headers of its multipart body around it.
    # The bound holds before the body is parsed, so also before anybody is asked who they are.
    app = FastAPI(title="wealth_book", max_body_size=extraction.MAX_FILE_BYTES + 64 * 1024, **docs)
    init_service(
        app,
        "wealth-book",
        checks={"database": database.probe, "s3": store.probe},
        manifest=manifest(),
        log_level=logging.INFO,
    )
    llm.load_model_client()  # here, so that no request waits for the import of the provider client
    errors.install(app)
    for router in routers:
        app.include_router(router)
    return app


def _worker_telemetry() -> Telemetry:
    return Telemetry.init("wealth-book-worker", manifest=manifest(), log_level=logging.INFO)


async def _read_file(payload: dict[str, str]) -> None:
    telemetry = _worker_telemetry()  # a job runs in a process of its own
    try:
        file_id = UUID(payload["file_id"])
        await extraction.read(file_id)
        await book.file_was_read(await extraction.owner_of(file_id), file_id)  # nobody presses anything
    finally:
        await asyncio.to_thread(telemetry.force_flush)  # that process ends without the handlers of an exit


def run_worker() -> None:
    config()
    _worker_telemetry()
    jobs.run({files.READ_JOB: _read_file})


if __name__ == "__main__":
    if sys.argv[1:] == ["worker"]:
        run_worker()
    else:
        # A client can set `X-Forwarded-For` to anything: the address is that of who connected.
        serve(create_app(), proxy_headers=False)
