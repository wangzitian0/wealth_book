"""A person registers, signs in and out through infra2_sdk.auth; legacy bcrypt accounts migrate cleanly."""

import subprocess
import sys
import uuid
from datetime import UTC, datetime
from http.cookies import SimpleCookie
from urllib.parse import urlsplit, urlunsplit

import psycopg
import pytest
from conftest import PASSWORD, ROOT
from pwdlib.hashers.bcrypt import BcryptHasher

OWNER = {"email": "owner@example.com", "password": PASSWORD, "display_name": "Home"}


def _cookie_value(response, name: str = "wealth_book_token") -> str:
    cookie = SimpleCookie()
    cookie.load(response.headers["set-cookie"])
    return cookie[name].value


def _create_temp_db(base_url: str, name: str) -> str:
    parsed = urlsplit(base_url)
    with psycopg.connect(base_url, autocommit=True) as conn:
        conn.execute(f'CREATE DATABASE "{name}"')
    return urlunsplit((parsed.scheme, parsed.netloc, f"/{name}", parsed.query, parsed.fragment))


def _drop_temp_db(base_url: str, name: str) -> None:
    with psycopg.connect(base_url, autocommit=True) as conn:
        conn.execute(
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = %s AND pid <> pg_backend_pid()",
            (name,),
        )
        conn.execute(f'DROP DATABASE IF EXISTS "{name}"')


@pytest.mark.uc("UC-01")
def test_register_log_in_read_me_log_out(start):
    app = start()
    registered = app.post(
        "/auth/register", json={"email": "Owner@Example.com", "password": PASSWORD, "display_name": "Home"}
    )
    assert registered.status_code == 201, registered.text
    assert registered.json()["display_name"] == "Home"
    assert app.get("/auth/me").status_code == 401

    wrong = app.post("/auth/login", data={"username": OWNER["email"], "password": "not the password"})
    assert wrong.status_code == 400
    assert wrong.json()["detail"] == "LOGIN_BAD_CREDENTIALS"

    login = app.post("/auth/login", data={"username": "OWNER@example.com", "password": PASSWORD})
    assert login.status_code == 204, login.text
    raw_cookie = login.headers["set-cookie"].lower()
    assert "httponly" in raw_cookie and "samesite=lax" in raw_cookie and "secure" in raw_cookie
    session_cookie = {"wealth_book_token": _cookie_value(login)}

    assert app.get("/auth/me", cookies=session_cookie).json()["id"] == registered.json()["id"]
    logout = app.post("/auth/logout", cookies=session_cookie)
    assert logout.status_code == 204
    assert app.get("/auth/me", cookies=session_cookie).status_code == 401

    bearer_login = app.post("/auth/bearer/login", data={"username": "OWNER@example.com", "password": PASSWORD})
    assert bearer_login.status_code == 200, bearer_login.text
    token = bearer_login.json()["access_token"]
    assert bearer_login.json()["token_type"] == "bearer"
    bearer = {"Authorization": f"Bearer {token}"}
    assert app.get("/auth/me", headers=bearer).json()["id"] == registered.json()["id"]
    assert app.post("/auth/bearer/logout", headers=bearer).status_code == 204
    assert app.get("/auth/me", headers=bearer).status_code == 401


def test_a_deleted_user_and_a_forged_token_are_refused(start, sign_in, sql):
    app = sign_in(start())
    assert app.get("/auth/me", headers={"Authorization": "Bearer forged-token"}).status_code == 401

    sql("DELETE FROM users")
    for path in ("/auth/me", "/settings", "/files"):
        refused = app.get(path)
        assert (refused.status_code, refused.json()["error_id"]) == (401, "unauthorized"), path


def test_registration_is_closed_after_the_first_account(start):
    app = start()
    assert app.post("/auth/register", json=OWNER).status_code == 201
    second = app.post("/auth/register", json={**OWNER, "email": "second@example.com"})
    assert (second.status_code, second.json()["detail"]) == (403, "Registration is closed")
    assert app.post("/auth/login", data={"username": "second@example.com", "password": PASSWORD}).status_code == 400


def test_the_operator_can_open_registration_and_an_email_is_taken_once(start):
    app = start(REGISTRATION_OPEN="true")
    assert app.post("/auth/register", json=OWNER).status_code == 201
    assert app.post("/auth/register", json={**OWNER, "email": "second@example.com"}).status_code == 201
    again = app.post("/auth/register", json={**OWNER, "email": " OWNER@Example.com "})
    assert again.status_code == 400
    assert again.json()["detail"] == "REGISTER_USER_ALREADY_EXISTS"


def test_the_sixth_login_of_a_minute_waits(start):
    app = start()
    wrong = {"username": OWNER["email"], "password": "not the password"}
    assert [app.post("/auth/login", data=wrong).status_code for _ in range(5)] == [400] * 5
    # The CDN header of an untrusted client changes nothing.
    sixth = app.post("/auth/login", data=wrong, headers={"CF-Connecting-IP": "203.0.113.7"})
    assert (sixth.status_code, sixth.json()["error_id"]) == (429, "too_many_requests")
    assert 0 < int(sixth.headers["retry-after"]) <= 60


def test_a_trusted_proxy_names_the_client(start):
    app = start(TRUST_PROXY="true")
    wrong = {"username": OWNER["email"], "password": "not the password"}
    first = {"CF-Connecting-IP": "203.0.113.7"}
    assert [app.post("/auth/login", data=wrong, headers=first).status_code for _ in range(6)] == [400] * 5 + [429]
    assert app.post("/auth/login", data=wrong, headers={"CF-Connecting-IP": "203.0.113.8"}).status_code == 400


def test_legacy_bcrypt_accounts_migrate_and_overlong_password_is_400(stack, start):
    db_name = f"wb_mig_{uuid.uuid4().hex[:12]}"
    db_url = _create_temp_db(stack["DATABASE_URL"], db_name)
    env = {**stack, "DATABASE_URL": db_url}
    try:
        subprocess.run([sys.executable, "-m", "alembic", "upgrade", "0028"], cwd=ROOT, env=env, check=True, timeout=120)
        bcrypt_hash = BcryptHasher().hash(PASSWORD)
        now = datetime.now(UTC)
        with psycopg.connect(db_url, autocommit=True) as conn:
            conn.execute(
                """
                INSERT INTO users (id, created_at, updated_at, email, password_hash, name, base_currency, settings)
                VALUES (%s, %s, %s, %s, %s, %s, 'SGD', '{}'::jsonb),
                       (%s, %s, %s, %s, %s, %s, 'USD', '{}'::jsonb)
                """,
                (
                    uuid.uuid4(),
                    now,
                    now,
                    "named@example.com",
                    bcrypt_hash,
                    "Home",
                    uuid.uuid4(),
                    now,
                    now,
                    "noname@example.com",
                    bcrypt_hash,
                    None,
                ),
            )
        subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=ROOT, env=env, check=True, timeout=120)

        app = start(DATABASE_URL=db_url, REDIS_KEY_PREFIX=f"wealth_book:{db_name}:auth:")
        for email, expected_name in (("named@example.com", "Home"), ("noname@example.com", "noname")):
            too_long = app.post("/auth/bearer/login", data={"username": email, "password": "p" * 100})
            assert too_long.status_code == 400, (email, too_long.status_code, too_long.text)
            login = app.post("/auth/bearer/login", data={"username": email, "password": PASSWORD})
            assert login.status_code == 200, login.text
            headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
            me = app.get("/auth/me", headers=headers)
            assert me.status_code == 200, me.text
            assert me.json()["display_name"] == expected_name
            assert app.get("/settings", headers=headers).status_code == 200
    finally:
        _drop_temp_db(stack["DATABASE_URL"], db_name)


def test_migration_0029_lists_invalid_stored_emails_before_altering_users(stack):
    db_name = f"wb_bad_{uuid.uuid4().hex[:12]}"
    db_url = _create_temp_db(stack["DATABASE_URL"], db_name)
    env = {**stack, "DATABASE_URL": db_url}
    try:
        subprocess.run([sys.executable, "-m", "alembic", "upgrade", "0028"], cwd=ROOT, env=env, check=True, timeout=120)
        bcrypt_hash = BcryptHasher().hash(PASSWORD)
        now = datetime.now(UTC)
        with psycopg.connect(db_url, autocommit=True) as conn:
            conn.execute(
                """
                INSERT INTO users (id, created_at, updated_at, email, password_hash, name, base_currency, settings)
                VALUES (%s, %s, %s, %s, %s, NULL, 'SGD', '{}'::jsonb)
                """,
                (uuid.uuid4(), now, now, "admin@localhost", bcrypt_hash),
            )
        run = subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=ROOT,
            env=env,
            capture_output=True,
            text=True,
            timeout=120,
        )
        assert run.returncode != 0
        assert "admin@localhost" in run.stdout + run.stderr
    finally:
        _drop_temp_db(stack["DATABASE_URL"], db_name)
