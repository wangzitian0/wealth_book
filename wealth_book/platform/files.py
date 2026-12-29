"""Stored file bytes under a key. A key is written once; there is no delete and no sweep."""

import asyncio
import logging
from collections.abc import Callable
from functools import lru_cache

from botocore.exceptions import BotoCoreError, ClientError
from infra2_sdk.service import ProbeResult
from infra2_sdk.storage import S3

from wealth_book.platform.errors import Unavailable

logger = logging.getLogger(__name__)


@lru_cache
def _s3() -> S3:
    return S3.from_env()


async def _call[Result](work: Callable[[], Result]) -> Result:
    try:
        return await asyncio.to_thread(work)
    except (BotoCoreError, ClientError) as error:
        logger.warning("file store failed: %s", error)
        raise Unavailable("The file store is not available") from error


async def put(key: str, data: bytes, content_type: str) -> None:
    s3 = _s3()
    await _call(lambda: s3.client().put_object(Bucket=s3.bucket, Key=key, Body=data, ContentType=content_type))


async def get(key: str) -> bytes:
    s3 = _s3()
    return await _call(lambda: s3.client().get_object(Bucket=s3.bucket, Key=key)["Body"].read())


def probe() -> ProbeResult:
    """For `/health`: is the bucket there. The timeouts are below the bound of a health check."""
    return S3.from_env(connect_timeout=1, read_timeout=1).probe()
