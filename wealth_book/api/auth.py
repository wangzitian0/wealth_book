"""`/auth`: register, login, logout, me."""

from datetime import datetime
from math import ceil
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

from wealth_book.api.deps import CurrentUser
from wealth_book.platform import auth, users
from wealth_book.platform.config import config
from wealth_book.platform.database import session

router = APIRouter(prefix="/auth", tags=["auth"])


def _fits_bcrypt(password: str) -> str:
    if len(password.encode()) > 72:  # bcrypt refuses a longer one
        raise ValueError("a password is at most 72 bytes")
    return password


Email = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[^@\s]+@[^@\s]+$")]
Password = Annotated[str, AfterValidator(_fits_bcrypt)]


class Registration(BaseModel):
    email: Email
    password: Annotated[Password, Field(min_length=8)]
    name: str | None = None


class Credentials(BaseModel):
    email: str
    password: Password


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str
    name: str | None
    created_at: datetime


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


def _cookie_flags() -> dict:
    return {"path": "/", "httponly": True, "samesite": "lax", "secure": not config().local}


@router.post("/register", status_code=201, response_model=UserOut)
async def register(body: Registration):
    async with session() as db:
        return await users.register(db, body.email, body.password, body.name)


@router.post("/login")
async def login(body: Credentials, request: Request, response: Response) -> Token:
    if wait := auth.login_wait(request):
        raise HTTPException(429, "Too many login attempts", headers={"Retry-After": str(ceil(wait))})
    async with session() as db:
        token = await auth.login(db, body.email, body.password)
    response.set_cookie(auth.COOKIE, token, max_age=int(auth.TOKEN_LIFETIME.total_seconds()), **_cookie_flags())
    return Token(access_token=token)


@router.post("/logout", status_code=204)
async def logout(response: Response) -> None:
    """End the session of this browser. A token held elsewhere stays good until it expires."""
    response.delete_cookie(auth.COOKIE, **_cookie_flags())


@router.get("/me", response_model=UserOut)
async def me(user_id: CurrentUser):
    async with session() as db:
        return await users.get_user(db, user_id)
