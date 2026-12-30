"""Verify SDK store 503 mapping preserves wealth_book's `{error_id, detail, request_id}` envelope."""

import psycopg
import sqlalchemy.exc
from fastapi.testclient import TestClient

from wealth_book.app import create_app


def test_store_outage_uses_error_envelope_not_catchall(monkeypatch) -> None:
    for key, value in {
        "ENVIRONMENT": "local_dev",
        "DATABASE_URL": "postgresql://testkit:testkit-postgres@127.0.0.1:25432/testkit",
        "REDIS_URL": "redis://:testkit-redis@127.0.0.1:26379/0",
        "S3_ENDPOINT": "http://127.0.0.1:29000",
        "S3_BUCKET": "wealth-book",
        "S3_ACCESS_KEY": "testkit-s3",
        "S3_SECRET_KEY": "testkit-s3-secret",
        "PREFECT_API_URL": "http://127.0.0.1:24200/api",
        "LLM_API_KEY": "",
    }.items():
        monkeypatch.setenv(key, value)

    from wealth_book.platform.config import config

    config.cache_clear()
    try:
        app = create_app()

        @app.get("/_test/pg-down")
        def _pg_down() -> None:
            raise psycopg.OperationalError("connection refused")

        @app.get("/_test/sa-down")
        def _sa_down() -> None:
            raise sqlalchemy.exc.OperationalError("SELECT 1", {}, psycopg.OperationalError("connection refused"))

        @app.get("/_test/pg-bug")
        def _pg_bug() -> None:
            raise psycopg.errors.UndefinedColumn("missing")

        client = TestClient(app, raise_server_exceptions=False)
        for path in ("/_test/pg-down", "/_test/sa-down"):
            resp = client.get(path, headers={"X-Request-ID": "rid-wb-outage"})
            assert resp.status_code == 503, f"{path}: {resp.status_code} {resp.text}"
            assert resp.json() == {
                "error_id": "service_unavailable",
                "detail": "postgres_unavailable",
                "request_id": "rid-wb-outage",
            }
        bug = client.get("/_test/pg-bug", headers={"X-Request-ID": "rid-wb-bug"})
        assert bug.status_code == 500
        assert bug.json() == {
            "error_id": "internal_error",
            "detail": "An internal server error occurred.",
            "request_id": "rid-wb-bug",
        }
    finally:
        config.cache_clear()
