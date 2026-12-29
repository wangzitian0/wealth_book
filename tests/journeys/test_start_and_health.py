"""A deployed app does not start without its secrets, and says when a service is down."""

import subprocess
import sys

import pytest
from conftest import ROOT


@pytest.mark.parametrize("name", ["DATABASE_URL", "S3_ACCESS_KEY", "S3_SECRET_KEY", "SECRET_KEY"])
@pytest.mark.parametrize("value", [None, ""], ids=["unset", "empty"])
def test_a_deployed_app_without_a_secret_does_not_start(stack, name, value):
    env = {**stack, "ENVIRONMENT": "production", name: value}
    env = {key: text for key, text in env.items() if text is not None}
    run = subprocess.run(
        [sys.executable, "-m", "wealth_book.app"], cwd=ROOT, env=env, capture_output=True, text=True, timeout=30
    )
    assert run.returncode != 0
    assert f"missing 1 variable(s): {name}" in run.stderr


def test_an_app_with_a_short_secret_key_does_not_start(stack):
    short = "short-sentinel-" + "k" * 16  # 31 characters
    env = {**stack, "SECRET_KEY": short}
    run = subprocess.run(
        [sys.executable, "-m", "wealth_book.app"], cwd=ROOT, env=env, capture_output=True, text=True, timeout=30
    )
    assert run.returncode != 0
    assert "secret_key" in run.stderr and "at least 32" in run.stderr
    assert "short-sentinel" not in run.stdout + run.stderr


def test_a_secret_key_of_32_characters_is_enough(start):
    assert start(SECRET_KEY="k" * 32).get("/health").status_code == 200


def test_health_is_healthy_with_the_database_and_the_store_up(start):
    app = start()
    for path in ("/health", "/api/health"):
        body = app.get(path).json()
        assert body["status"] == "healthy", body
        assert {name: check["ok"] for name, check in body["checks"].items()} == {"database": True, "s3": True}


@pytest.mark.parametrize(
    ("broken", "settings"),
    [
        ("database", {"DATABASE_URL": "postgresql://testkit:testkit-postgres@127.0.0.1:1/testkit"}),
        ("s3", {"S3_ENDPOINT": "http://127.0.0.1:1"}),
    ],
)
def test_health_is_degraded_when_a_service_is_down(start, broken, settings):
    body = start(**settings).get("/health").json()
    assert body["status"] == "degraded", body
    assert {name: check["ok"] for name, check in body["checks"].items()} == {
        "database": broken != "database",
        "s3": broken != "s3",
    }


def test_an_upload_with_the_store_down_records_nothing(start, sign_in):
    app = sign_in(start(S3_ENDPOINT="http://127.0.0.1:1"))
    refused = app.post("/files", files={"file": ("statement.csv", b"date,amount\n")})
    assert (refused.status_code, refused.json()["error_id"]) == (503, "service_unavailable")
    assert app.get("/files").json() == {"items": []}


# No model answers on port 1: the start loads the client and calls nothing.
_PROVIDER = {"LLM_PROVIDER": "zai", "LLM_BASE_URL": "http://127.0.0.1:1/v1", "LLM_SMALL_MODEL": "glm-5.3-flash"}


@pytest.mark.parametrize(
    "settings",
    [{}, {"LLM_API_KEY": "   "}, {"LLM_API_KEY": "not-a-key"}, {**_PROVIDER, "LLM_API_KEY": "not-a-key"}],
    ids=["no-key", "blank-key", "no-provider", "all-set"],
)
def test_the_app_starts_and_keeps_an_upload_with_or_without_a_model(start, sign_in, settings):
    app = sign_in(start(**settings))
    assert app.post("/files", files={"file": ("statement.csv", b"date,amount\n")}).status_code == 201
    assert [item["stage"] for item in app.get("/files").json()["items"]] == ["uploaded"]
