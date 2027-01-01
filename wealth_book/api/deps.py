"""The login check of a route, and what a request may hold."""

import os
from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Query, Request
from infra2_sdk.auth import Auth, AuthUser
from infra2_sdk.jobs import Jobs
from pydantic import StringConstraints

from wealth_book import book, reporting
from wealth_book.platform import database
from wealth_book.platform.config import config
from wealth_book.platform.errors import Invalid, Unavailable


def _registration_open() -> bool:
    return os.environ.get("REGISTRATION_OPEN", "").strip().lower() in {"1", "true", "yes", "on"}


def client_address(request: Request) -> str:
    """The CDN's header only when the proxy is trusted: a client can set it to anything."""
    if config().trust_proxy and (connecting := request.headers.get("CF-Connecting-IP", "").strip()):
        return connecting
    return request.client.host if request.client else ""


auth = Auth(
    postgres=database.postgres,
    redis_url=lambda: config().redis_url.get_secret_value(),
    key_prefix=lambda: config().redis_key_prefix,
    cookie_name="wealth_book_token",
    registration="open" if _registration_open() else "first",
    login_limit="5/minute",
    register_limit="10/10minutes",
    client_address=client_address,
)


def _current_user_id(user: Annotated[AuthUser, Depends(auth.current_user)]) -> UUID:
    return user.id


CurrentUser = Annotated[UUID, Depends(_current_user_id)]
# The database holds no zero byte in a text, and its offsets are 64 bits.
Text = Annotated[str, StringConstraints(pattern=r"^[^\x00]*$")]
# What a person calls a thing of theirs.
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200, pattern=r"^[^\x00]*$")]
Offset = Annotated[int, Query(ge=0, le=2**63 - 1)]


def _jobs() -> Jobs:
    settings = config()
    return Jobs(queue=settings.jobs_queue, api_url=settings.prefect_api_url)


def load_job_client() -> None:
    """Call at server start: it imports the Prefect client, which takes seconds, in which no request is served."""
    _jobs().client()


async def enqueue_job(kind: str, payload: dict[str, str]) -> None:
    """Give a job to the workers of this app. Call it after the commit: the job may start at once."""
    try:
        await _jobs().enqueue(kind, payload)
    except RuntimeError as error:
        raise Unavailable("The job queue is not available") from error


async def enqueue_matching(user_id: UUID) -> None:
    """After a person noted something: the model judges what the rules leave uncertain of it. Call it after the commit."""
    try:
        await enqueue_job(book.MATCH_JOB, {"user_id": str(user_id)})
    except Unavailable:  # what was noted is kept; the next file that is read asks about it
        pass


def period(start_date: date | None, end_date: date | None) -> tuple[date, date]:
    """The days that a report of a period is of. A period that starts after it ends is none."""
    start, end = reporting.period_of(start_date, end_date)
    if start > end:
        raise Invalid("The period starts after it ends")
    return start, end
