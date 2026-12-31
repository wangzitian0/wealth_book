"""Stored file bytes under a key. A key is written once; only a purge that a person asks for deletes one, and there is
no sweep."""

import asyncio
import logging
from functools import lru_cache

from botocore.exceptions import BotoCoreError, ClientError
from infra2_sdk.service import ProbeResult
from infra2_sdk.storage import S3, S3NotFoundError, S3UnavailableError

from wealth_book.platform.errors import NotFound, Unavailable

logger = logging.getLogger(__name__)


@lru_cache
def _s3() -> S3:
    return S3.from_env()


async def put(key: str, data: bytes, content_type: str) -> None:
    try:
        await _s3().aput_bytes(key, data, content_type=content_type)
    except S3UnavailableError as error:
        logger.warning("file store failed: %s", error)
        raise Unavailable("The file store is not available") from error


async def get(key: str) -> bytes:
    try:
        return await _s3().aget_bytes(key)
    except S3NotFoundError as error:
        raise NotFound("File not found") from error
    except S3UnavailableError as error:
        logger.warning("file store failed: %s", error)
        raise Unavailable("The file store is not available") from error


async def delete(key: str) -> None:
    """Take the bytes away for good. A key that holds nothing is no fault."""
    s3 = _s3()
    try:
        await asyncio.to_thread(lambda: s3.client().delete_object(Bucket=s3.bucket, Key=key))
    except (BotoCoreError, ClientError) as error:
        logger.warning("file store failed: %s", type(error).__name__)
        raise Unavailable("The file store is not available") from error


def probe() -> ProbeResult:
    """For `/health`: is the bucket there. The timeouts are below the bound of a health check."""
    return S3.from_env(connect_timeout=1, read_timeout=1).probe()
