"""Login, the token, who is asking, and the limits on logins and registrations."""

import asyncio
import time
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit
from uuid import UUID

import bcrypt
import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from infra2_sdk.http import RateLimitWindow
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from wealth_book.platform.config import config
from wealth_book.platform.database import session
from wealth_book.platform.errors import Forbidden, Unauthorized
from wealth_book.platform.users import User, normalize_email

COOKIE = "wealth_book_token"
TOKEN_LIFETIME = timedelta(days=1)

_bearer = HTTPBearer(auto_error=False)
_READS = ("GET", "HEAD", "OPTIONS")
# A client picks the e-mail that it tries, so the number of keys is bounded: the one not asked longest goes first.
_MAX_KEYS = 10_000


class _Limit:
    """So many attempts of each key in a window, then no more for a while. Kept in memory."""

    def __init__(self, attempts: int, seconds: float, block: float = 0) -> None:
        self.attempts, self.seconds, self.block = attempts, seconds, block
        self._keys: dict[object, tuple[RateLimitWindow, float]] = {}  # the window, and when the block of it ends

    def wait(self, key: object) -> float:
        """Count one attempt. 0 when it may go on, else the seconds until the key may try again."""
        now = time.monotonic()
        window, blocked_until = self._keys.pop(key, None) or (RateLimitWindow(self.attempts, self.seconds), 0.0)
        wait = max(0.0, blocked_until - now)
        if not wait:
            allowed, wait = window.acquire()
            if not allowed and self.block:
                wait, blocked_until = self.block, now + self.block
        self._keys[key] = (window, blocked_until)
        if len(self._keys) > _MAX_KEYS:
            del self._keys[next(iter(self._keys))]
        return wait


# Behind the web server every browser has one address. So a login is counted for the address and the e-mail that is
# tried: who does not know the owner's e-mail cannot use up the owner's attempts.
_logins = _Limit(5, 60)
# As the old application: 10 registrations in 10 minutes from an address, then none for 10 minutes.
_registrations = _Limit(10, 600, block=600)
# The hash that a password is checked against when nobody has the email, so that the answer takes as long.
_NOBODY_HASH = bcrypt.hashpw(b"nobody", bcrypt.gensalt()).decode()


def _secret() -> str:
    return config().secret_key.get_secret_value()


async def login(db: AsyncSession, email: str, password: str) -> str:
    """A token for the user of this email and password."""
    user = await db.scalar(select(User).where(User.email == normalize_email(email)))
    password_hash = user.password_hash if user else _NOBODY_HASH
    matches = await asyncio.to_thread(bcrypt.checkpw, password.encode(), password_hash.encode())
    if user is None or not matches:
        raise Unauthorized("Invalid email or password")
    claims = {"sub": str(user.id), "exp": datetime.now(UTC) + TOKEN_LIFETIME}
    return jwt.encode(claims, _secret(), algorithm="HS256")


def _from_another_site(request: Request) -> bool:
    """Whether a browser says that a page of another host sent this. A program that is no browser sends no `Origin`.

    The web server hands a request on under its own name and keeps the host that the browser asked in
    `X-Forwarded-Host`. No page can set either header of another site's request.
    """
    origin = request.headers.get("Origin")
    asked = request.headers.get("X-Forwarded-Host") or request.headers.get("Host")
    return origin is not None and urlsplit(origin).netloc != asked


async def current_user(request: Request, bearer: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> UUID:
    """The id of the user who is asking: by a Bearer header, or else by the cookie."""
    token = bearer.credentials if bearer else request.cookies.get(COOKIE)
    if token is None:
        raise Unauthorized("Not authenticated")
    try:
        claims = jwt.decode(token, _secret(), algorithms=["HS256"], options={"require": ["exp", "sub"]})
    except jwt.PyJWTError as error:
        raise Unauthorized("Not authenticated") from error
    # A browser sends the cookie along whoever asked it to, so a write by cookie has to come from the app's own pages.
    if not bearer and request.method not in _READS and _from_another_site(request):
        raise Forbidden("This request comes from another site")
    user_id = UUID(claims["sub"])
    async with session() as db:
        if await db.get(User, user_id) is None:  # a deleted user's token is refused
            raise Unauthorized("Not authenticated")
    return user_id


def client_address(request: Request) -> str:
    """The CDN's header only when the proxy is trusted: a client can set it to anything."""
    if config().trust_proxy and (connecting := request.headers.get("CF-Connecting-IP", "").strip()):
        return connecting
    return request.client.host if request.client else "unknown"


def login_wait(request: Request, email: str) -> float:
    """Count one login attempt. 0 when it may go on, else the seconds until it may be tried again."""
    return _logins.wait((client_address(request), normalize_email(email)))


def registration_wait(request: Request) -> float:
    """Count one registration attempt. 0 when it may go on, else the seconds until the address may try again."""
    return _registrations.wait(client_address(request))
