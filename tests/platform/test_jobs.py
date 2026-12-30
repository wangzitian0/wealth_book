"""Focused unit tests for `wealth_book.platform.jobs` delegation to `infra2_sdk.jobs`."""

import asyncio
from types import SimpleNamespace

import pytest
from infra2_sdk.jobs import Jobs

from wealth_book.platform import jobs
from wealth_book.platform.errors import Unavailable


def test_enqueue_delegates_and_translates_unavailable(monkeypatch) -> None:
    adapter = Jobs.in_process("wealth-book-test")
    monkeypatch.setattr(jobs, "_jobs", lambda: adapter)

    asyncio.run(jobs.enqueue("extraction.read", {"file_id": "abc"}))
    assert [(kind, payload) for _, kind, payload, _ in adapter._in_process_queue] == [
        ("extraction.read", {"file_id": "abc"})
    ]

    class _Down:
        async def enqueue(self, kind: str, payload: dict[str, str]) -> str:
            raise RuntimeError("job queue unavailable: refused")

    monkeypatch.setattr(jobs, "_jobs", lambda: _Down())
    with pytest.raises(Unavailable, match="The job queue is not available"):
        asyncio.run(jobs.enqueue("extraction.read", {"file_id": "abc"}))


def test_probe_delegates(monkeypatch) -> None:
    adapter = Jobs.in_process("wealth-book-test")
    monkeypatch.setattr(jobs, "_jobs", lambda: adapter)

    result = jobs.probe()
    assert result.name == "jobs"
    assert result.ok is True


def test_run_executes_at_start_beside_and_handlers(monkeypatch) -> None:
    events: list[str] = []
    adapter = Jobs.in_process("wealth-book-test")
    monkeypatch.setattr(jobs, "_jobs", lambda: adapter)
    monkeypatch.setattr(jobs, "manifest", lambda: None)

    async def handle(payload: dict[str, str]) -> None:
        events.append(f"job:{payload['id']}")
        await asyncio.sleep(0)

    async def at_start() -> None:
        events.append("at_start")
        await adapter.enqueue("demo.work", {"id": "1"})

    async def beside() -> None:
        events.append("beside")
        await asyncio.sleep(60)

    jobs.run({"demo.work": handle}, at_start=at_start, beside=beside)
    assert events[0] == "at_start"
    assert "job:1" in events
    assert "beside" in events
    assert adapter._in_process_results == [
        {"run_id": adapter._in_process_results[0]["run_id"], "kind": "demo.work", "status": "completed"}
    ]


def test_jobs_builder_uses_config_queue_and_url(monkeypatch) -> None:
    monkeypatch.setattr(
        jobs,
        "config",
        lambda: SimpleNamespace(jobs_queue="wb-custom", prefect_api_url="http://127.0.0.1:4200/api"),
    )
    built = jobs._jobs()
    assert built.queue == "wb-custom"
    assert built.api_url == "http://127.0.0.1:4200/api"
    assert built.queue_deployment_name == "wb-custom-job"
