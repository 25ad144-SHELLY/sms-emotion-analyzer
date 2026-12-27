"""Shared fixtures. Every message in these tests is made up."""

from __future__ import annotations

import os
import sys
import uuid
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from dotenv import load_dotenv
from sqlalchemy import NullPool, create_engine, delete, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ml.evaluation.data_access import install_test_lock  # noqa: E402

install_test_lock()

from fastapi.testclient import TestClient  # noqa: E402

from backend.app import service as service_module  # noqa: E402
from backend.app.config import REPO_ROOT, Settings  # noqa: E402
from backend.app.db import database_url, make_engine  # noqa: E402
from backend.app.main import create_app  # noqa: E402
from backend.app.models import RevokedToken, User  # noqa: E402
from backend.app.service import EmotionService  # noqa: E402
from helpers import SECRET, SITE, without_accounts  # noqa: E402

load_dotenv(REPO_ROOT / ".env")  # local settings only; variables that are already set win


@pytest.fixture(scope="session", autouse=True)
def load_each_model_once():
    """Many tests start a server, and reading V2 takes a second. Models never change, so the servers can share them."""
    load = service_module.load_model
    once = lru_cache(lambda model, models_dir: load(Settings(model=model, models_dir=models_dir)))
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(service_module, "load_model", lambda settings: once(settings.model, settings.models_dir))
        yield


@pytest.fixture(scope="session")
def service() -> EmotionService:
    """The model the website uses."""
    return EmotionService(Settings())


@pytest.fixture(scope="session")
def service_v1() -> EmotionService:
    """The earlier model, which must keep working so that it is possible to go back to it."""
    return EmotionService(Settings(model="v1"))


@pytest.fixture(params=["v1", "v2"])
def either(request, service, service_v1) -> EmotionService:
    return service_v1 if request.param == "v1" else service


@pytest.fixture(scope="session")
def client():
    with TestClient(without_accounts(create_app(Settings(rate_limit=0, batch_rate_limit=0))), base_url="http://127.0.0.1") as c:
        yield c


@contextmanager
def temporary_database():
    """Make an empty database with a random name, and remove it afterwards. Never touches an existing database."""
    if not os.environ.get("EMOTIS_TEST_DATABASE_URL"):
        if os.environ.get("CI"):
            pytest.fail("EMOTIS_TEST_DATABASE_URL is not set.")
        pytest.skip("EMOTIS_TEST_DATABASE_URL is not set, so the database tests cannot run.")
    server = make_url(database_url("EMOTIS_TEST_DATABASE_URL"))
    name = f"emotis_test_{uuid.uuid4().hex}"
    admin = create_engine(server, isolation_level="AUTOCOMMIT", poolclass=NullPool)
    with admin.connect() as connection:
        connection.execute(text(f'CREATE DATABASE "{name}"'))
    url = server.set(database=name).render_as_string(hide_password=False)
    engine = make_engine(url)
    config = Config(REPO_ROOT / "backend" / "alembic.ini")
    config.attributes["url"] = url
    try:
        yield config, engine
    finally:
        engine.dispose()
        with admin.connect() as connection:
            connection.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))


@pytest.fixture
def empty_database():
    with temporary_database() as database:
        yield database


@pytest.fixture(scope="session")
def engine():
    """A database with the current tables, shared by all tests."""
    with temporary_database() as (config, engine):
        command.upgrade(config, "head")
        yield engine


@pytest.fixture
def db(engine):
    with Session(engine) as session:
        yield session
        session.rollback()
        session.execute(delete(User))
        session.execute(delete(RevokedToken))
        session.commit()


@pytest.fixture
def make_app(db, engine):
    """Settings for a server that uses the test database."""
    def make(**changes):
        url = engine.url.render_as_string(hide_password=False)
        return create_app(Settings(**{
            "database_url": url, "jwt_secret": SECRET, "allowed_origins": (SITE,), "signup_rate_limit": 0,
            "login_rate_limit": 0, "login_email_rate_limit": 0} | changes))
    return make


@pytest.fixture
def app(make_app):
    app = make_app()
    with TestClient(app):  # starts and stops the server; the tests open their own browsers
        yield app
