"""The bound on a request body. It holds before the body is parsed, so also before anybody is asked who they are."""

from fastapi import HTTPException
from starlette.datastructures import Headers
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from wealth_book import extraction

# The largest body is an upload: the file, and the boundaries and part headers of its multipart body around it.
MAX_BODY_BYTES = extraction.MAX_FILE_BYTES + 64 * 1024


class BodyLimit:
    """ASGI middleware. A body over the bound is a 413, by its Content-Length or else by what arrives."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        declared = int(Headers(scope=scope).get("content-length", "0"))
        arrived = 0

        async def bounded() -> Message:
            nonlocal arrived
            if declared <= MAX_BODY_BYTES:
                message = await receive()
                arrived += len(message.get("body", b""))
                if arrived <= MAX_BODY_BYTES:
                    return message
            raise HTTPException(413, "The request body is too large")

        await self.app(scope, bounded, send)
