"""Login, the token, who is asking, and the login limit."""

import asyncio
from collections import defaultdict
from datetime import UTC, datetime, timedelta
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
from wealth_book.platform.errors import Unauthorized
from wealth_book.platform.users import User, normalize_email

COOKIE = "wealth_book_token"
TOKEN_LIFETIME = timedelta(days=1)

_bearer = HTTPBearer(auto_error=False)
# Login attempts of each client address: 5 a minute, kept in memory.
_attempts: defaultdict[str, RateLimitWindow] = defaultdict(lambda: RateLimitWindow(5, 60))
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


async def current_user(request: Request, bearer: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> UUID:
    """The id of the user who is asking: by a Bearer header, or else by the cookie."""
    token = bearer.credentials if bearer else request.cookies.get(COOKIE)
    if token is None:
        raise Unauthorized("Not authenticated")
    try:
        claims = jwt.decode(token, _secret(), algorithms=["HS256"], options={"require": ["exp", "sub"]})
    except jwt.PyJWTError as error:
        raise Unauthorized("Not authenticated") from error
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


def login_wait(request: Request) -> float:
    """Count one login attempt. 0 when it may go on, else the seconds until the address may try again."""
    allowed, retry_after = _attempts[client_address(request)].acquire()
    return 0 if allowed else retry_after
