"""Local authentication primitives and per-process request limits."""

from collections import Counter, deque
from hashlib import scrypt, sha256
from secrets import compare_digest, token_bytes
from threading import Lock
from time import monotonic, time

import jwt

from app.config import MINUTES, SECRET


def _derive(password: str, salt: bytes) -> bytes:
    return scrypt(
        password.encode(),
        salt=salt,
        n=2**15,
        r=8,
        p=3,
        maxmem=64 * 1024**2,
        dklen=32,
    )


def hash_password(password: str) -> str:
    salt = token_bytes(16)
    return f"scrypt-v1${salt.hex()}${_derive(password, salt).hex()}"


def verify_password(password: str, encoded: str) -> bool:
    if not isinstance(encoded, str) or not isinstance(password, str):
        return False
    try:
        version, salt, digest = encoded.split("$")
        if version != "scrypt-v1" or len(salt) != 32 or len(digest) != 64:
            return False
        raw = bytes.fromhex(salt)
        if raw.hex() != salt:
            return False
        return compare_digest(_derive(password, raw).hex(), digest)
    except (ValueError, TypeError):
        return False


def issue(username: str) -> str:
    if not isinstance(username, str) or not username.strip():
        raise ValueError("Invalid username")
    now = int(time())
    claims = {"sub": username, "iat": now, "exp": now + 60 * MINUTES}
    return jwt.encode(claims, SECRET, algorithm="HS256")


def decode(token: str) -> str:
    if not isinstance(token, str):
        raise ValueError("Invalid token")
    try:
        claims = jwt.decode(
            token,
            SECRET,
            algorithms=["HS256"],
            options={"require": ["sub", "exp", "iat"]},
        )
    except (jwt.PyJWTError, ValueError, TypeError, OverflowError, RecursionError) as exc:
        raise ValueError("Invalid token") from exc
    username = claims["sub"]
    if not isinstance(username, str) or not username.strip():
        raise ValueError("Invalid subject")
    if any(type(claims[name]) is not int for name in ("iat", "exp")):
        raise ValueError("Invalid token timestamps")
    return username


class Limiter:
    """Count admitted events only; fail closed if the global queue fills."""

    _capacity = 100_000

    def __init__(self) -> None:
        self._lock = Lock()
        self._events: deque[tuple[float, bytes]] = deque()
        self._counts: Counter[bytes] = Counter()

    def allow(self, key: str, limit: int) -> bool:
        identity = sha256(key.encode()).digest()
        with self._lock:
            now = monotonic()
            while self._events and self._events[0][0] <= now - 60:
                _, expired = self._events.popleft()
                self._counts[expired] -= 1
                if not self._counts[expired]:
                    del self._counts[expired]
            if len(self._events) >= self._capacity or self._counts[identity] >= limit:
                return False
            self._events.append((now, identity))
            self._counts[identity] += 1
            return True
