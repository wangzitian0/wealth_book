"""The app: the routers, and the SDK's health, request ids and logs. Run it with `python -m wealth_book.app`."""

import logging

from fastapi import FastAPI
from infra2_sdk.service import init_service, serve

from wealth_book import llm
from wealth_book.api import errors, routers
from wealth_book.api.body_limit import BodyLimit
from wealth_book.platform import database, files
from wealth_book.platform.config import config, manifest


def create_app() -> FastAPI:
    config()  # a missing variable stops the start here, and is named
    app = FastAPI(title="wealth_book")
    init_service(
        app,
        "wealth-book",
        checks={"database": database.probe, "s3": files.probe},
        manifest=manifest(),
        log_level=logging.INFO,
    )
    llm.load_model_client()  # here, so that no request waits for the import of the provider client
    errors.install(app)
    app.add_middleware(BodyLimit)
    for router in routers:
        app.include_router(router)
    return app


if __name__ == "__main__":
    serve(create_app())
