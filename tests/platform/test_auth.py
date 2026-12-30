"""Focused unit tests for rate limits in `wealth_book.platform.auth`."""

from types import SimpleNamespace

from infra2_sdk.http import KeyedRateLimiter

from wealth_book.platform import auth


def _request(host: str = "198.51.100.1", *, cf_ip: str | None = None) -> SimpleNamespace:
    headers = {"CF-Connecting-IP": cf_ip} if cf_ip is not None else {}
    return SimpleNamespace(client=SimpleNamespace(host=host), headers=headers)


def _fake_config(*, trust_proxy: bool = False) -> SimpleNamespace:
    return SimpleNamespace(trust_proxy=trust_proxy)


def test_login_wait_allows_five_per_ip_and_email(monkeypatch) -> None:
    now = [100.0]
    monkeypatch.setattr(auth, "config", lambda: _fake_config(trust_proxy=False))
    monkeypatch.setattr(auth, "_logins", KeyedRateLimiter(5, 60, max_keys=auth._MAX_KEYS, clock=lambda: now[0]))

    req = _request("203.0.113.10")
    assert [auth.login_wait(req, "Owner@Example.com") for _ in range(5)] == [0.0] * 5
    wait = auth.login_wait(_request("203.0.113.10", cf_ip="203.0.113.99"), " owner@example.com ")
    assert 0.0 < wait <= 60.0
    assert auth.login_wait(req, "other@example.com") == 0.0

    monkeypatch.setattr(auth, "config", lambda: _fake_config(trust_proxy=True))
    assert auth.login_wait(_request("203.0.113.10", cf_ip="203.0.113.11"), "owner@example.com") == 0.0

    now[0] += 60.1
    assert auth.login_wait(req, "owner@example.com") == 0.0


def test_registration_wait_blocks_full_600s_after_eleventh_attempt(monkeypatch) -> None:
    now = [1000.0]
    monkeypatch.setattr(auth, "config", lambda: _fake_config(trust_proxy=False))
    monkeypatch.setattr(
        auth, "_registrations", KeyedRateLimiter(10, 600, max_keys=auth._MAX_KEYS, clock=lambda: now[0])
    )
    monkeypatch.setattr(auth, "_registration_blocks", auth.OrderedDict())
    monkeypatch.setattr(auth.time, "monotonic", lambda: now[0])

    req = _request("203.0.113.20")
    assert [auth.registration_wait(req) for _ in range(10)] == [0.0] * 10

    # Advance inside the window before the 11th attempt: block still lasts a full 600 s from the refusal.
    now[0] += 500.0
    assert auth.registration_wait(req) == 600.0

    # Repeating during the block returns remaining time without extending it.
    now[0] += 200.0
    assert auth.registration_wait(req) == 400.0

    # After the 600 s block expires, the old window entries are evicted and requests succeed again.
    now[0] += 400.1
    assert auth.registration_wait(req) == 0.0
