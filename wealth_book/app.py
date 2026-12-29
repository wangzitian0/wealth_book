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

from wealth_book import extraction, llm
from wealth_book.api import errors, files, routers
from wealth_book.api.body_limit import BodyLimit
from wealth_book.platform import database, jobs
from wealth_book.platform import files as store
from wealth_book.platform.config import config, manifest


def create_app() -> FastAPI:
    config()  # a missing variable stops the start here, and is named
    app = FastAPI(title="wealth_book")
    init_service(
        app,
        "wealth-book",
        checks={"database": database.probe, "s3": store.probe},
        manifest=manifest(),
        log_level=logging.INFO,
    )
    llm.load_model_client()  # here, so that no request waits for the import of the provider client
    errors.install(app)
    app.add_middleware(BodyLimit)
    for router in routers:
        app.include_router(router)
    return app


def _worker_telemetry() -> Telemetry:
    return Telemetry.init("wealth-book-worker", manifest=manifest(), log_level=logging.INFO)


async def _read_file(payload: dict[str, str]) -> None:
    telemetry = _worker_telemetry()  # a job runs in a process of its own
    try:
        await extraction.read(UUID(payload["file_id"]))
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
        serve(create_app())
