"""`/auth`: register, login, logout, me."""

from datetime import datetime
from math import ceil
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

from wealth_book.api.deps import CurrentUser, Text
from wealth_book.platform import auth, users
from wealth_book.platform.config import config
from wealth_book.platform.database import session

router = APIRouter(prefix="/auth", tags=["auth"])


def _fits_bcrypt(password: str) -> str:
    if len(password.encode()) > 72:  # bcrypt refuses a longer one
        raise ValueError("a password is at most 72 bytes")
    return password


Email = Annotated[str, StringConstraints(strip_whitespace=True, max_length=320, pattern=r"^[^@\s\x00]+@[^@\s\x00]+$")]
Password = Annotated[str, AfterValidator(_fits_bcrypt)]


class Registration(BaseModel):
    email: Email
    password: Annotated[Password, Field(min_length=8)]
    name: Text | None = None


class Credentials(BaseModel):
    email: Annotated[Text, StringConstraints(max_length=320)]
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


def _refuse_for(seconds: float, of: str) -> None:
    if seconds:
        raise HTTPException(429, f"Too many {of} attempts", headers={"Retry-After": str(ceil(seconds))})


@router.post("/register", status_code=201, response_model=UserOut)
async def register(body: Registration, request: Request):
    _refuse_for(auth.registration_wait(request), "registration")
    async with session() as db:
        return await users.register(db, body.email, body.password, body.name)


@router.post("/login")
async def login(body: Credentials, request: Request, response: Response) -> Token:
    _refuse_for(auth.login_wait(request, body.email), "login")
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
