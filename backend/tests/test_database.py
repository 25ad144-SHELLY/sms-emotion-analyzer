"""The tables and the migration, checked on a real PostgreSQL database that is made for the tests and removed again."""

from __future__ import annotations

import os
import subprocess
import sys
from datetime import UTC, datetime, timedelta

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import delete, func, inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.config import REPO_ROOT
from backend.app.db import database_url, make_engine
from backend.app.models import Base, BatchRecord, SavedPrediction, User
from backend.app.schemas import EMOTIONS

TABLES = {"users", "predictions", "batch_history", "revoked_tokens"}


@pytest.fixture
def session(engine):
    """Everything a test writes is undone afterwards."""
    with engine.connect() as connection:
        outer = connection.begin()
        with Session(connection, join_transaction_mode="create_savepoint") as s:
            yield s
        outer.rollback()


def add_user(session, email="a@example.test") -> User:
    user = User(full_name="Test Person", email=email, password_hash="not-a-real-hash")
    session.add(user)
    session.flush()
    return user


def prediction(user, **changes) -> SavedPrediction:
    return SavedPrediction(**{"user_id": user.id, "message": "made up", "predicted_emotion": "joy",
                              "confidence_status": "confident", "margin": 1.5} | changes)


def batch(user, **changes) -> BatchRecord:
    return BatchRecord(**{"user_id": user.id, "filename": "a.csv", "total_messages": 2, "uncertain_count": 1,
                          "emotion_summary": {"joy": {"count": 2, "sure": 1}}} | changes)


def test_the_migration_builds_exactly_the_models(engine):
    with engine.connect() as connection:
        context = MigrationContext.configure(connection, opts={"compare_server_default": True})
        assert compare_metadata(context, Base.metadata) == []


def test_named_constraints_match_the_models(engine):
    """Autogenerate does not compare check constraints, so compare their names here."""
    for table in Base.metadata.sorted_tables:
        in_models = {c.name for c in table.constraints if type(c).__name__ == "CheckConstraint"}
        assert {c["name"] for c in inspect(engine).get_check_constraints(table.name)} == in_models


def test_the_migration_can_be_undone_and_repeated(empty_database):
    config, engine = empty_database
    command.upgrade(config, "head")
    assert TABLES <= set(inspect(engine).get_table_names())
    command.downgrade(config, "base")
    assert TABLES & set(inspect(engine).get_table_names()) == set()
    command.upgrade(config, "head")
    assert TABLES <= set(inspect(engine).get_table_names())


def test_defaults(session):
    user = add_user(session)
    session.add(saved := prediction(user))
    session.flush()
    session.refresh(user)
    assert user.save_history is True
    assert user.created_at.utcoffset() is not None and user.updated_at == user.created_at
    assert saved.created_at.utcoffset() is not None
    assert saved.received_at is None
    assert saved.analyzed_at is None


def test_prediction_event_timestamps_are_optional_and_preserve_created_at(session):
    user = add_user(session)
    created = datetime(2025, 1, 1, 12, 0, tzinfo=UTC)
    received = datetime(2025, 1, 1, 12, 0, 1, tzinfo=UTC)
    analyzed = received + timedelta(milliseconds=250)
    saved = prediction(user, created_at=created, received_at=received, analyzed_at=analyzed)
    session.add(saved)
    session.flush()
    session.refresh(saved)
    assert saved.created_at == created
    assert saved.received_at == received and saved.received_at.utcoffset() is not None
    assert saved.analyzed_at == analyzed and saved.analyzed_at.utcoffset() is not None


@pytest.mark.parametrize("email", ["a@example.test", "B@example.test"])
def test_an_email_is_unique_and_lower_case(session, email):
    add_user(session)
    with pytest.raises(IntegrityError):
        add_user(session, email)


@pytest.mark.parametrize("emotion", EMOTIONS)
def test_every_emotion_can_be_saved(session, emotion):
    session.add(prediction(add_user(session), predicted_emotion=emotion))
    session.flush()


def test_adding_neutral_keeps_what_is_saved_and_is_not_undone_while_it_is_used(empty_database):
    config, engine = empty_database
    command.upgrade(config, "0002")
    with Session(engine) as s:
        user = add_user(s)
        s.add_all([prediction(user, predicted_emotion=e) for e in EMOTIONS if e != "neutral"] + [batch(user)])
        s.commit()
        s.add(prediction(user, predicted_emotion="neutral"))
        with pytest.raises(IntegrityError):
            s.flush()
    command.upgrade(config, "0003")
    command.downgrade(config, "0002")  # nothing neutral yet
    command.upgrade(config, "head")
    with Session(engine) as s:
        s.add(prediction(s.scalars(select(User)).one(), predicted_emotion="neutral"))
        s.commit()
    with pytest.raises(IntegrityError):
        command.downgrade(config, "0002")
    with Session(engine) as s:  # the failed step changed nothing
        assert sorted(s.scalars(select(SavedPrediction.predicted_emotion))) == sorted(EMOTIONS)
        assert s.scalar(select(func.count()).select_from(BatchRecord)) == 1
    with engine.connect() as connection:
        assert MigrationContext.configure(connection).get_current_revision() == "0003"


@pytest.mark.parametrize("make", [
    lambda u: prediction(u, predicted_emotion="bored"),
    lambda u: prediction(u, confidence_status="sure"),
    lambda u: prediction(u, user_id=None),
    lambda u: prediction(u, user_id="00000000-0000-4000-8000-000000000000"),
    lambda u: batch(u, uncertain_count=3),
    lambda u: batch(u, skipped_count=-1),
    lambda u: batch(u, emotion_summary=[1]),
])
def test_impossible_records_are_refused(session, make):
    session.add(make(add_user(session)))
    with pytest.raises(IntegrityError):
        session.flush()


def test_deleting_a_user_deletes_only_their_records(session):
    first, second = add_user(session), add_user(session, "b@example.test")
    session.add_all([prediction(first), batch(first), prediction(second), batch(second)])
    session.flush()
    session.execute(delete(User).where(User.id == first.id))
    for model in (SavedPrediction, BatchRecord):
        assert session.scalars(select(model.user_id)).all() == [second.id]
    assert session.scalar(select(func.count()).select_from(User)) == 1


def test_errors_do_not_repeat_what_was_stored(session):
    session.add(prediction(add_user(session), message="very private", predicted_emotion="bored"))
    with pytest.raises(IntegrityError) as caught:
        session.flush()
    assert "[SQL parameters hidden" in str(caught.value)


@pytest.mark.parametrize("address", ["postgres://u:p@h/d", "postgresql://u:p@h/d", " postgresql+psycopg://u:p@h/d "])
def test_every_way_of_writing_the_address(monkeypatch, address):
    monkeypatch.setenv("DATABASE_URL", address)
    assert database_url() == "postgresql+psycopg://u:p@h/d"
    make_engine(database_url()).dispose()  # connects only when first used


@pytest.mark.parametrize("address", ["", "sqlite:///secret.db", "secret"])
def test_a_missing_or_wrong_address_is_refused_without_repeating_it(monkeypatch, address):
    monkeypatch.setenv("DATABASE_URL", address)
    with pytest.raises(RuntimeError) as caught:
        database_url()
    assert "secret" not in str(caught.value)


def test_servers_that_start_together_do_not_disturb_each_other(empty_database):
    config, engine = empty_database
    address = config.attributes["url"]
    program = ("import sys; from alembic import command; from alembic.config import Config; c = Config(sys.argv[1]);"
               "command.upgrade(c, 'head')")
    servers = [subprocess.Popen([sys.executable, "-c", program, config.config_file_name], cwd=REPO_ROOT,
                                env=os.environ | {"DATABASE_URL": address}, stderr=subprocess.PIPE) for _ in range(3)]
    assert [(s.communicate(timeout=60)[1][-300:], s.returncode)[1] for s in servers] == [0, 0, 0]
    assert TABLES <= set(inspect(engine).get_table_names())
