"""Sign up, log in, log out and who am I."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError

from backend.app.accounts import AccountsDep, CurrentUser, Database
from backend.app.errors import ApiError
from backend.app.models import RevokedToken, User
from backend.app.schemas import Account, AccountChange, ErrorResponse, LoginRequest, SignupRequest
from backend.app.security import refuse_forged


def described(**codes: str) -> dict[int | str, dict[str, Any]]:
    return {int(code[1:]): {"model": ErrorResponse, "description": text} for code, text in codes.items()}


FORGED = "The Origin is not allowed or the X-EMOTIS-Request header is missing"
TOO_MANY = "Too many requests; Retry-After says how many seconds to wait"
UNAVAILABLE = "Accounts or their database are not available"
router = APIRouter(prefix="/api/auth", tags=["accounts"])


@router.post("/signup", response_model=Account, status_code=201, dependencies=[Depends(refuse_forged)],
             responses=described(_403=FORGED, _409="The email already has an account", _422="Invalid input", _429=TOO_MANY,
                                 _503=UNAVAILABLE))
def signup(body: SignupRequest, response: Response, accounts: AccountsDep, database: Database) -> Any:
    """Create an account and log in."""
    user = User(full_name=body.full_name, email=body.email, password_hash=accounts.passwords.hash(body.password))
    database.add(user)
    try:
        database.commit()
    except IntegrityError as exc:  # asking the database first would let two simultaneous sign-ups through
        if exc.orig.diag.constraint_name != "uq_users_email":
            raise
        raise ApiError(409, "email_taken", "An account with this email already exists.") from None
    accounts.sessions.start(response, user.id)
    return user


@router.post("/login", response_model=Account, dependencies=[Depends(refuse_forged)],
             responses=described(_401="Wrong email or password", _403=FORGED, _422="Invalid input", _429=TOO_MANY,
                                 _503=UNAVAILABLE))
def login(body: LoginRequest, response: Response, accounts: AccountsDep, database: Database) -> Any:
    """Log in. The answer does not show whether the email or the password was wrong."""
    if accounts.attempts and (seconds := accounts.attempts.wait(body.email)):
        raise ApiError(429, "rate_limited", "Too many login attempts for this email. Try again in a minute.",
                       {"Retry-After": str(seconds)})
    user = database.scalar(select(User).where(User.email == body.email))
    database.commit()  # gives the connection back while the password is checked
    if not accounts.passwords.verify(user and user.password_hash, body.password):
        raise ApiError(401, "wrong_credentials", "The email or password is not correct.")
    if accounts.passwords.outdated(user.password_hash):
        user.password_hash = accounts.passwords.hash(body.password)
        database.commit()
    accounts.sessions.start(response, user.id)
    return user


@router.post("/logout", status_code=204, dependencies=[Depends(refuse_forged)],
             responses=described(_403=FORGED, _503=UNAVAILABLE))
def logout(request: Request, response: Response, accounts: AccountsDep, database: Database) -> None:
    """End this session, so that a copy of its token stops working too. Fine to call when not logged in."""
    if token := accounts.sessions.read(request):
        _, jti, expires_at = token
        database.execute(delete(RevokedToken).where(RevokedToken.expires_at < datetime.now(UTC)))
        database.execute(insert(RevokedToken).values(jti=jti, expires_at=expires_at).on_conflict_do_nothing())
        database.commit()
    accounts.sessions.end(response)


@router.get("/me", response_model=Account, responses=described(_401="Not logged in", _503=UNAVAILABLE))
def me(user: CurrentUser) -> Any:
    """The account that is logged in."""
    return user


@router.patch("/me", response_model=Account, dependencies=[Depends(refuse_forged)],
              responses=described(_401="Not logged in", _403=FORGED, _422="Invalid input", _503=UNAVAILABLE))
def change_me(body: AccountChange, user: CurrentUser, database: Database) -> Any:
    """Turn saving new results on or off. What is already saved stays."""
    user.save_history = body.save_history
    database.commit()
    return user
