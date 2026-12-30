"""The stand-in model and the settings that reading asks for. Nothing is connected to."""

import pytest
from through_the_books import Model

from wealth_book import llm
from wealth_book.platform.config import config

_UNUSED = ("DATABASE_URL", "REDIS_URL", "S3_ENDPOINT", "S3_BUCKET", "S3_ACCESS_KEY", "S3_SECRET_KEY", "PREFECT_API_URL")


@pytest.fixture
def model(monkeypatch: pytest.MonkeyPatch):
    for name in _UNUSED:
        monkeypatch.setenv(name, "unused")
    monkeypatch.setenv("ENVIRONMENT", "local_test")
    config.cache_clear()
    stand_in = Model()
    monkeypatch.setattr(llm, "complete", stand_in.complete)
    yield stand_in
    config.cache_clear()
