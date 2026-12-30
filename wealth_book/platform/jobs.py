"""Background jobs delegated to `infra2_sdk.jobs`.

A job is a flow run of the `<queue>-job` deployment on the Prefect server. The server keeps it until a worker takes
it, also when no worker runs yet. A worker runs each job in a process of its own.
"""

import asyncio
from collections.abc import Awaitable, Callable, Mapping

from infra2_sdk.jobs import Jobs
from infra2_sdk.service import ProbeResult

from wealth_book.platform.config import config, manifest
from wealth_book.platform.errors import Unavailable

Handler = Callable[[dict[str, str]], Awaitable[None]]


def _jobs() -> Jobs:
    settings = config()
    return Jobs(queue=settings.jobs_queue, api_url=settings.prefect_api_url)


async def enqueue(kind: str, payload: dict[str, str]) -> None:
    """Give a job to the workers of this app. Call it after the commit: the job may start at once."""
    try:
        await _jobs().enqueue(kind, payload)
    except RuntimeError as error:
        raise Unavailable("The job queue is not available") from error


def probe() -> ProbeResult:
    """Check Prefect `/api/health` without raising."""
    return _jobs().probe()


def run(
    handlers: Mapping[str, Handler],
    at_start: Callable[[], Awaitable[None]],
    beside: Callable[[], Awaitable[None]],
) -> None:
    """Be a worker: do `at_start`, then each job as `handlers[kind](payload)`, until the process is told to stop.
    `beside` runs next to the jobs, from the start on.

    Prefect does not run a job again that a stopped or killed worker left: `at_start` queues what is still to do.
    """
    tasks: list[asyncio.Task[None]] = []

    async def _start() -> None:
        await at_start()
        tasks.append(asyncio.create_task(beside()))

    _jobs().run(
        handlers,
        at_start=_start,
        service_name="wealth-book-worker",
        manifest=manifest(),
    )
