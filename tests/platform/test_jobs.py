"""Focused unit tests for direct `infra2_sdk.jobs` usage via `wealth_book.api.deps`."""

import asyncio
from types import SimpleNamespace

import pytest
from infra2_sdk.jobs import Jobs

from wealth_book.api import deps
from wealth_book.platform.errors import Unavailable


def test_enqueue_job_delegates_and_translates_unavailable(monkeypatch) -> None:
    adapter = Jobs.in_process("wealth-book-test")
    monkeypatch.setattr(deps, "_jobs", lambda: adapter)

    asyncio.run(deps.enqueue_job("extraction.read", {"file_id": "abc"}))
    assert [(kind, payload) for _, kind, payload, _ in adapter._in_process_queue] == [
        ("extraction.read", {"file_id": "abc"})
    ]

    class _Down:
        async def enqueue(self, kind: str, payload: dict[str, str]) -> str:
            raise RuntimeError("job queue unavailable: refused")

    monkeypatch.setattr(deps, "_jobs", lambda: _Down())
    with pytest.raises(Unavailable, match="The job queue is not available"):
        asyncio.run(deps.enqueue_job("extraction.read", {"file_id": "abc"}))


def test_jobs_builder_uses_config_queue_and_url(monkeypatch) -> None:
    monkeypatch.setattr(
        deps,
        "config",
        lambda: SimpleNamespace(jobs_queue="wb-custom", prefect_api_url="http://127.0.0.1:4200/api"),
    )
    built = deps._jobs()
    assert built.queue == "wb-custom"
    assert built.api_url == "http://127.0.0.1:4200/api"
