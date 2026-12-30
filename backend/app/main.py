"""EMOTIS API. Run from the repository root: python -m uvicorn backend.app.main:app --host 127.0.0.1"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError, TimeoutError as PoolTimeout
from starlette.exceptions import HTTPException

from backend.app.accounts import Accounts
from backend.app.auth_routes import router as auth_router
from backend.app.config import Settings
from backend.app.guard import RequestGuard
from backend.app.history_routes import router as history_router
from backend.app.ratelimit import RateLimit, RateLimiter
from backend.app.routes import router
from backend.app.service import EmotionService

logger = logging.getLogger("emotis")

DESCRIPTION = """Predicts the main emotion of a short English message. `/api/health` lists the emotions the model in use knows;
V1 and V2 have no neutral class.

Scores and margins come from a linear SVM and are **not probabilities**. The model ignores emoji and does not understand
negation."""
CODES = {404: "not_found", 405: "method_not_allowed", 503: "model_unavailable"}


def error(status: int, code: str, message: str, headers: Any = None) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message}}, status, headers=headers)


def describe(err: dict[str, Any]) -> str:
    """Describe a validation error without repeating anything the client sent."""
    if err["type"] == "json_invalid":
        return "The body is not valid JSON."
    if err["type"] == "extra_forbidden":
        return "The body contains an unknown field."
    where = ""
    for part in err["loc"][1:]:
        where += f"[{part}]" if isinstance(part, int) else f".{part}"
    where = where.removeprefix(".")
    message = "contains invalid Unicode" if err["type"] == "string_unicode" else err["msg"].removeprefix("Value error, ")
    return f"{where or 'body'}: {message}"


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if settings.accounts_required or settings.database_url:
            app.state.accounts = Accounts(settings)
        try:
            app.state.service = EmotionService(settings)
        except Exception as exc:  # stay up, so that /api/health can report the problem
            logger.error("Model not loaded: %s: %s", type(exc).__name__, exc)
        yield
        if app.state.accounts is not None:
            app.state.accounts.engine.dispose()

    app = FastAPI(title="EMOTIS API", version="0.1.0", description=DESCRIPTION, lifespan=lifespan)
    app.state.settings = settings
    app.state.service = app.state.accounts = None
    app.include_router(router)
    app.include_router(auth_router)
    app.include_router(history_router)

    @app.exception_handler(RequestValidationError)
    async def invalid_input(_: Request, exc: RequestValidationError) -> JSONResponse:
        return error(422, "invalid_input", describe(exc.errors()[0]))

    @app.exception_handler(HTTPException)
    async def http_error(_: Request, exc: HTTPException) -> JSONResponse:
        return error(exc.status_code, getattr(exc, "code", None) or CODES.get(exc.status_code, "http_error"),
                     str(exc.detail), exc.headers)

    @app.exception_handler(OperationalError)
    @app.exception_handler(PoolTimeout)
    async def database_down(request: Request, exc: Exception) -> JSONResponse:
        logger.error("Database not reachable: %s in %s", type(exc).__name__, request.url.path)
        return error(503, "database_unavailable", "The database is not reachable. Try again in a moment.")

    @app.middleware("http")
    async def finish_reply(request: Request, call_next: Any) -> Any:
        # Only the error type is logged, because its text could contain the message.
        try:
            response = await call_next(request)
        except Exception as exc:
            logger.error("%s in %s", type(exc).__name__, request.url.path)
            response = error(500, "internal_error", "Something went wrong.")
        # The website's host passes replies on. A copy kept there or in the browser could reach another user.
        response.headers["Cache-Control"] = "no-store"
        return response

    app.add_middleware(RequestGuard, allowed_hosts=settings.allowed_hosts, error=error)
    limiters = {}
    if settings.rate_limit:
        limiters["/api/predict"] = limiters["/api/explain"] = RateLimiter(settings.rate_limit)
    if settings.batch_rate_limit:
        limiters["/api/batch-predict"] = limiters["/api/history/import"] = RateLimiter(settings.batch_rate_limit)
    if settings.signup_rate_limit:
        limiters["/api/auth/signup"] = RateLimiter(settings.signup_rate_limit)
    if settings.login_rate_limit:
        limiters["/api/auth/login"] = RateLimiter(settings.login_rate_limit)
    app.add_middleware(RateLimit, limiters=limiters, trusted_proxies=settings.trusted_proxies, error=error)
    # Added last, so it runs first: it answers OPTIONS itself and adds its headers to every refusal below it.
    if settings.allowed_origins:
        app.add_middleware(
            CORSMiddleware, allow_origins=list(settings.allowed_origins),
            allow_methods=["GET", "POST"], allow_headers=["Content-Type"],
            expose_headers=["Retry-After"],
        )
    return app


app = create_app()
