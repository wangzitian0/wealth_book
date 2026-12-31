"""The one error of a model call: its kind, a summary without prompt or reply text, one count and one log line."""

import logging
from enum import StrEnum

from infra2_sdk.telemetry import redact
from opentelemetry import metrics
from pydantic_ai.exceptions import (
    ModelAPIError,
    ModelConnectionError,
    ModelQuotaExceededError,
    ModelRateLimitError,
    ModelRequestTimeout,
    ModelServerError,
    ModelTimeoutError,
    ModelUnavailableError,
    UnexpectedModelBehavior,
    UsageLimitExceeded,
    UserError,
)

logger = logging.getLogger(__name__)
_failures = metrics.get_meter("wealth_book.llm").create_counter(
    "wealth_book.llm.call.failed", description="Model calls that gave no usable answer, by call site and kind."
)


class CallSite(StrEnum):
    """Who calls the model. The list is closed, so that the metric labels are bounded."""

    ADVISOR_CHAT = "advisor.chat"
    EXTRACTION_STATEMENT = "extraction.statement"
    EXTRACTION_PICTURES = "extraction.pictures"
    CSV_COLUMN_MAPPING = "extraction.csv_mapping"
    ACCOUNT_NATURE = "book.account_nature"
    BOOK_PAYERS = "book.payers"
    BOOK_TAGS = "book.tags"
    BOOK_MATCHES = "book.matches"


class ModelFailureKind(StrEnum):
    """Why a model call failed."""

    RATE_LIMIT = "rate_limit"
    TIMEOUT = "timeout"
    UNAVAILABLE = "unavailable"
    REJECTED = "rejected"
    USAGE_LIMIT = "usage_limit"
    NOT_CONFIGURED = "not_configured"
    BAD_REPLY = "bad_reply"
    UNCLASSIFIED = "unclassified"


class ModelCallFailed(Exception):
    """A model call gave no usable answer."""

    def __init__(self, kind: ModelFailureKind, summary: str) -> None:
        super().__init__(f"Model call failed ({kind}): {summary}")
        self.kind = kind
        self.summary = summary

    @property
    def retryable(self) -> bool:
        """The same call may work later."""
        return self.kind in (ModelFailureKind.RATE_LIMIT, ModelFailureKind.TIMEOUT, ModelFailureKind.UNAVAILABLE)


def failed(call_site: CallSite, kind: ModelFailureKind, summary: str, error_class: str = "") -> ModelCallFailed:
    """Count and log one failed call, and give the error to raise."""
    _failures.add(1, {"call_site": call_site.value, "kind": kind.value})
    level = logging.ERROR if kind is ModelFailureKind.UNCLASSIFIED else logging.WARNING
    logger.log(level, "model call failed: call_site=%s kind=%s error=%s", call_site, kind, error_class or kind)
    return ModelCallFailed(kind, redact(" ".join(summary.split()))[:300])


def bad_reply(call_site: CallSite, why: str) -> ModelCallFailed:
    """For a reply that the caller cannot use. `why` holds no text of the prompt or of the reply."""
    return failed(call_site, ModelFailureKind.BAD_REPLY, why)


def _kind_of(error: Exception) -> ModelFailureKind:
    # The order matters: a timeout is also a connection error, and an empty stream is also an API error.
    match error:
        case UsageLimitExceeded():
            return ModelFailureKind.USAGE_LIMIT
        case UserError():
            return ModelFailureKind.NOT_CONFIGURED
        case ModelRateLimitError() | ModelQuotaExceededError():
            return ModelFailureKind.RATE_LIMIT
        case ModelTimeoutError() | ModelRequestTimeout():
            return ModelFailureKind.TIMEOUT
        case ModelServerError() | ModelUnavailableError() | ModelConnectionError():
            return ModelFailureKind.UNAVAILABLE
        case UnexpectedModelBehavior():
            return ModelFailureKind.BAD_REPLY
        case ModelAPIError():
            return ModelFailureKind.REJECTED
    return ModelFailureKind.UNCLASSIFIED


def call_failed(call_site: CallSite, error: Exception) -> ModelCallFailed:
    """The failure of an exception of the model library. Its text is not kept: it can hold prompt or reply text."""
    name = type(error).__name__
    summary = name
    if isinstance(error, ModelAPIError):
        status = getattr(error, "status_code", None)
        code = getattr(error, "provider_error_code", None)
        summary = f"{name} (http={status or 'none'}, provider_code={code or 'none'})"
    return failed(call_site, _kind_of(error), summary, name)
