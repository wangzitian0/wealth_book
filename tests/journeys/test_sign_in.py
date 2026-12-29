"""A person registers, signs in and out; nobody else gets in."""

from datetime import UTC, datetime, timedelta

import jwt
import pytest
from conftest import PASSWORD

OWNER = {"email": "owner@example.com", "password": PASSWORD}


@pytest.mark.uc("UC-01")
def test_register_log_in_read_me_log_out(start):
    app = start()
    registered = app.post("/auth/register", json={"email": "Owner@Example.com", "password": PASSWORD, "name": "Home"})
    assert registered.status_code == 201
    assert set(registered.json()) == {"id", "email", "name", "created_at"}
    assert (registered.json()["email"], registered.json()["name"]) == ("owner@example.com", "Home")
    assert app.get("/auth/me").status_code == 401

    wrong = app.post("/auth/login", json={**OWNER, "password": "not the password"})
    assert wrong.status_code == 401
    assert wrong.json() == {
        "error_id": "unauthorized",
        "detail": "Invalid email or password",
        "request_id": wrong.headers["x-request-id"],
    }

    login = app.post("/auth/login", json={**OWNER, "email": "OWNER@example.com"})
    assert login.status_code == 200
    assert login.json()["token_type"] == "bearer"
    cookie = login.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie and "secure" not in cookie

    assert app.get("/auth/me").json() == registered.json()  # by the cookie
    assert app.post("/auth/logout").status_code == 204
    assert app.get("/auth/me").status_code == 401

    bearer = {"Authorization": f"Bearer {login.json()['access_token']}"}
    assert app.get("/auth/me", headers=bearer).json() == registered.json()


def test_a_deleted_user_and_a_forged_or_old_token_are_refused(start, sign_in, sql, database):
    app = sign_in(start())
    user_id = app.get("/auth/me").json()["id"]
    later, earlier = datetime.now(UTC) + timedelta(hours=1), datetime.now(UTC) - timedelta(seconds=1)
    for claims, key in (
        ({"sub": user_id, "exp": later}, "another-key-another-key-another-key"),
        ({"sub": user_id, "exp": earlier}, database["SECRET_KEY"]),
    ):
        token = jwt.encode(claims, key, algorithm="HS256")
        assert app.get("/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401

    sql("DELETE FROM users")
    for path in ("/auth/me", "/settings", "/files"):
        refused = app.get(path)
        assert (refused.status_code, refused.json()["error_id"]) == (401, "unauthorized"), path


def test_registration_is_closed_after_the_first_account(start):
    app = start()
    assert app.post("/auth/register", json=OWNER).status_code == 201
    second = app.post("/auth/register", json={**OWNER, "email": "second@example.com"})
    assert (second.status_code, second.json()["detail"]) == (409, "Registration is closed")
    assert app.post("/auth/login", json={**OWNER, "email": "second@example.com"}).status_code == 401


def test_the_operator_can_open_registration_and_an_email_is_taken_once(start):
    app = start(REGISTRATION_OPEN="true")
    assert app.post("/auth/register", json=OWNER).status_code == 201
    assert app.post("/auth/register", json={**OWNER, "email": "second@example.com"}).status_code == 201
    again = app.post("/auth/register", json={**OWNER, "email": " OWNER@Example.com "})
    assert (again.status_code, again.json()["error_id"]) == (409, "conflict")


def test_an_unknown_email_takes_as_long_to_refuse_as_a_wrong_password(start):
    app = start()
    assert app.post("/auth/register", json=OWNER).status_code == 201

    def seconds(email: str) -> float:
        refused = app.post("/auth/login", json={"email": email, "password": "not the password"})
        assert (refused.status_code, refused.json()["detail"]) == (401, "Invalid email or password")
        return refused.elapsed.total_seconds()

    # In turns, so that a busy moment of the machine slows both kinds.
    known, unknown = map(min, zip(*((seconds(OWNER["email"]), seconds("nobody@example.com")) for _ in range(2))))
    assert unknown > known / 2, f"unknown {unknown:.3f}s, known {known:.3f}s"


def test_the_sixth_login_of_a_minute_waits(start):
    app = start()
    wrong = {**OWNER, "password": "not the password"}
    assert [app.post("/auth/login", json=wrong).status_code for _ in range(5)] == [401] * 5
    # The CDN header of an untrusted client changes nothing.
    sixth = app.post("/auth/login", json=wrong, headers={"CF-Connecting-IP": "203.0.113.7"})
    assert (sixth.status_code, sixth.json()["error_id"]) == (429, "too_many_requests")
    assert 0 < int(sixth.headers["retry-after"]) <= 60


def test_a_trusted_proxy_names_the_client(start):
    app = start(TRUST_PROXY="true")
    wrong = {**OWNER, "password": "not the password"}
    first = {"CF-Connecting-IP": "203.0.113.7"}
    assert [app.post("/auth/login", json=wrong, headers=first).status_code for _ in range(6)] == [401] * 5 + [429]
    assert app.post("/auth/login", json=wrong, headers={"CF-Connecting-IP": "203.0.113.8"}).status_code == 401


def test_the_cookie_is_secure_outside_local_runs(start):
    app = start(ENVIRONMENT="production")
    assert app.post("/auth/register", json=OWNER).status_code == 201
    assert "secure" in app.post("/auth/login", json=OWNER).headers["set-cookie"].lower()
