"""The database connection. The address comes only from the environment, and is never logged or shown in errors."""

from __future__ import annotations

import os

from sqlalchemy import Engine, create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError


def database_url(variable: str = "DATABASE_URL") -> str:
    """Read the address from the environment."""
    value = os.environ.get(variable, "").strip()
    if not value:
        raise RuntimeError(f"{variable} is not set. See .env.example.")
    return parse_url(value, variable)


def parse_url(value: str, variable: str) -> str:
    """Choose the psycopg driver. Hosts write the address as postgres:// or postgresql://."""
    try:
        url = make_url(value)
    except ArgumentError:
        url = None
    if url is None or url.drivername not in {"postgres", "postgresql", "postgresql+psycopg"}:
        raise RuntimeError(f"{variable} is not a PostgreSQL address.") from None
    return url.set(drivername="postgresql+psycopg").render_as_string(hide_password=False)


def make_engine(url: str) -> Engine:
    # pre_ping replaces connections the database closed while the server was quiet. hide_parameters keeps messages
    # and email addresses out of error texts.
    return create_engine(url, pool_pre_ping=True, pool_size=5, max_overflow=5, hide_parameters=True,
                         connect_args={"connect_timeout": 10})
