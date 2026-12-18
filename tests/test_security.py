from concurrent.futures import ThreadPoolExecutor
from time import time

import jwt
import pytest

from app import security


def test_salted_passwords():
    password = "pass phrase 🔐"
    encoded = security.hash_password(password)
    assert encoded != security.hash_password(password)
    assert security.verify_password(password, encoded)
    assert not security.verify_password("wrong", encoded)
    assert not security.verify_password(password, encoded[:-1])
    assert not security.verify_password(password, "broken")


def test_token_lifetime():
    token = security.issue("alice")
    assert security.decode(token) == "alice"
    claims = jwt.decode(token, security.SECRET, algorithms=["HS256"])
    assert claims["exp"] - claims["iat"] == security.MINUTES * 60


def test_invalid_tokens():
    now = int(time())
    claims = {"sub": "alice", "iat": now - 10, "exp": now + 60}
    for token in (
        "invalid",
        jwt.encode(claims, security.SECRET + "other"),
        jwt.encode(claims, security.SECRET, algorithm="HS512"),
        jwt.encode(dict(claims, exp=now - 1), security.SECRET),
        jwt.encode(dict(claims, sub=123), security.SECRET),
        jwt.encode({"sub": "alice", "iat": now}, security.SECRET),
    ):
        with pytest.raises(ValueError):
            security.decode(token)


def test_sliding_window(monkeypatch):
    limiter = security.Limiter()
    now = 0
    monkeypatch.setattr(security, "monotonic", lambda: now)
    assert limiter.allow("a", 2)
    now = 59
    assert limiter.allow("a", 2)
    assert not limiter.allow("a", 2)
    assert limiter.allow("b", 1)
    now = 60
    assert limiter.allow("a", 2)
    assert not limiter.allow("a", 2)
    assert not limiter.allow("b", 1)


def test_capacity(monkeypatch):
    limiter = security.Limiter()
    limiter._capacity = 1
    now = 0
    monkeypatch.setattr(security, "monotonic", lambda: now)
    assert not limiter.allow("a", 0)
    assert limiter.allow("a", 2)
    assert not limiter.allow("b", 1)
    now = 60
    assert limiter.allow("b", 1)


def test_concurrent_limit():
    limiter = security.Limiter()
    with ThreadPoolExecutor(max_workers=8) as pool:
        assert sum(pool.map(lambda _: limiter.allow("shared", 7), range(100))) == 7
