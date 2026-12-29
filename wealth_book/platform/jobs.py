"""Background jobs. Prefect is behind this module, and no other one imports it.

A job is a flow run of one deployment on the Prefect server. The server keeps it until a worker takes it, also
when no worker runs yet. A worker runs each job in a process of its own.
"""

import asyncio
import logging
import os
from collections.abc import Awaitable, Callable, Mapping

import httpx

from wealth_book.platform.config import config
from wealth_book.platform.errors import Unavailable

os.environ.setdefault("DO_NOT_TRACK", "1")  # before Prefect is imported: it sends no usage data

from prefect import flow  # noqa: E402
from prefect.client.orchestration import get_client  # noqa: E402
from prefect.runner import Runner  # noqa: E402

logger = logging.getLogger(__name__)

Handler = Callable[[dict[str, str]], Awaitable[None]]
_FLOW = "job"


async def enqueue(kind: str, payload: dict[str, str]) -> None:
    """Give a job to the workers of this app. Call it after the commit: the job may start at once."""
    try:
        async with get_client() as client:
            flow_id = await client.create_flow_from_name(_FLOW)
            deployment_id = await client.create_deployment(flow_id, name=config().jobs_queue)
            await client.create_flow_run_from_deployment(
                deployment_id, name=kind, parameters={"kind": kind, "payload": payload}
            )
    except httpx.HTTPError as error:
        logger.warning("job not queued: kind=%s error=%s", kind, type(error).__name__)
        raise Unavailable("The job queue is not available") from error


def run(
    handlers: Mapping[str, Handler],
    at_start: Callable[[], Awaitable[None]],
    beside: Callable[[], Awaitable[None]],
) -> None:
    """Be a worker: do `at_start`, then each job as `handlers[kind](payload)`, until the process is told to stop.
    `beside` runs next to the jobs, from the start on.

    Prefect does not run a job again that a stopped or killed worker left: `at_start` queues what is still to do.
    """

    async def job(kind: str, payload: dict[str, str]) -> None:
        await handlers[kind](payload)

    async def serve() -> None:
        runner = Runner(query_seconds=1, pause_on_shutdown=False)
        await runner.aadd_flow(flow(job, name=_FLOW), name=config().jobs_queue)
        await at_start()
        other = asyncio.create_task(beside())
        try:
            await runner.start()
        finally:
            other.cancel()

    asyncio.run(serve())
