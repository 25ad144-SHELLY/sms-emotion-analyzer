"""What the endpoints need to work with accounts: the database, the passwords, the sessions and the current user."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import exists, select
from sqlalchemy.orm import Session, sessionmaker

from backend.app.config import Settings
from backend.app.db import make_engine, parse_url
from backend.app.errors import ApiError
from backend.app.models import RevokedToken, User
from backend.app.ratelimit import RateLimiter
from backend.app.security import Passwords, Sessions


class Accounts:
    def __init__(self, settings: Settings) -> None:
        missing = [name for name, value in (("DATABASE_URL", settings.database_url), ("EMOTIS_JWT_SECRET", settings.jwt_secret))
                   if not value]
        if missing:
            raise RuntimeError(f"{' and '.join(missing)} must be set. See .env.example.")
        self.engine = make_engine(parse_url(settings.database_url, "DATABASE_URL"))
        self.database = sessionmaker(self.engine, expire_on_commit=False)
        self.passwords = Passwords()
        self.sessions = Sessions(settings.jwt_secret, settings.cookie_secure)
        self.attempts = RateLimiter(settings.login_email_rate_limit) if settings.login_email_rate_limit else None


def get_accounts(request: Request) -> Accounts:
    if request.app.state.accounts is None:
        raise ApiError(503, "accounts_unavailable", "Accounts are not set up on this server.")
    return request.app.state.accounts


AccountsDep = Annotated[Accounts, Depends(get_accounts)]


def get_database(accounts: AccountsDep) -> Iterator[Session]:
    with accounts.database() as database:
        yield database


Database = Annotated[Session, Depends(get_database)]


def current_user(request: Request, accounts: AccountsDep, database: Database) -> User:
    """The only place that decides who is asking. No endpoint takes a user id from the request."""
    user = None
    if token := accounts.sessions.read(request):
        user_id, jti, _ = token
        user = database.scalar(select(User).where(User.id == user_id, ~exists().where(RevokedToken.jti == jti)))
        database.commit()  # gives the connection back while the model works
    if user is None:
        raise ApiError(401, "not_authenticated", "Please log in.")
    return user


CurrentUser = Annotated[User, Depends(current_user)]
