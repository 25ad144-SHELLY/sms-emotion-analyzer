"""Passwords, session tokens and the check against forged requests."""

from __future__ import annotations

import secrets
import uuid
from datetime import UTC, datetime, timedelta
from threading import BoundedSemaphore
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Request, Response

from backend.app.config import Settings
from backend.app.errors import ApiError

SESSION = timedelta(hours=8)
CSRF_HEADER = "X-EMOTIS-Request"


class Passwords:
    """Argon2id. Each hash needs 19 MiB, so only a few run at once: the free server has 512 MB."""

    def __init__(self) -> None:
        self._hasher = PasswordHasher(time_cost=2, memory_cost=19 * 1024, parallelism=1)
        self._slots = BoundedSemaphore(4)
        self._nobody = self.hash(secrets.token_urlsafe())

    def hash(self, password: str) -> str:
        with self._slots:
            return self._hasher.hash(password)

    def verify(self, stored: str | None, password: str) -> bool:
        """Without a stored hash the same work is done, so timing does not show whether an account exists."""
        try:
            with self._slots:
                self._hasher.verify(stored or self._nobody, password)
        except (VerificationError, InvalidHashError):
            return False
        return stored is not None

    def outdated(self, stored: str) -> bool:
        return self._hasher.check_needs_rehash(stored)


class Sessions:
    """A signed token in a cookie that JavaScript cannot read."""

    def __init__(self, secret: str, secure: bool) -> None:
        self._secret = secret
        # Browsers accept a __Host- cookie only over HTTPS and never from a neighbouring subdomain.
        self.cookie = "__Host-emotis_session" if secure else "emotis_session"
        self._attributes: dict[str, Any] = {"path": "/", "secure": secure, "httponly": True, "samesite": "lax"}

    def start(self, response: Response, user_id: uuid.UUID) -> None:
        now = datetime.now(UTC)
        claims = {"sub": str(user_id), "jti": str(uuid.uuid4()), "iat": now, "exp": now + SESSION}
        token = jwt.encode(claims, self._secret, algorithm="HS256")
        response.set_cookie(self.cookie, token, max_age=int(SESSION.total_seconds()), **self._attributes)

    def end(self, response: Response) -> None:
        response.delete_cookie(self.cookie, **self._attributes)

    def read(self, request: Request) -> tuple[uuid.UUID, uuid.UUID, datetime] | None:
        """Return the user, the token's id and when it expires, or None if there is no valid token."""
        try:
            claims = jwt.decode(request.cookies.get(self.cookie, ""), self._secret, algorithms=["HS256"],
                                options={"require": ["sub", "jti", "exp"]})
            return uuid.UUID(claims["sub"]), uuid.UUID(claims["jti"]), datetime.fromtimestamp(claims["exp"], UTC)
        except (jwt.InvalidTokenError, ValueError):
            return None


def refuse_forged(request: Request) -> None:
    """Another website can make a browser send our cookie, but not this header and an Origin we allow."""
    settings: Settings = request.app.state.settings
    if request.headers.get("Origin") not in settings.allowed_origins or request.headers.get(CSRF_HEADER) != "1":
        raise ApiError(403, "forbidden_origin", "This request did not come from the EMOTIS website.")
