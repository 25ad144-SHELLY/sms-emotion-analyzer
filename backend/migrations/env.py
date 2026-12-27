"""Connects Alembic to the database in DATABASE_URL, or to the one the tests pass in."""

from alembic import context
from sqlalchemy import create_engine, pool, text

from backend.app.db import database_url
from backend.app.models import Base

if context.is_offline_mode():
    raise SystemExit("Offline migrations are not supported.")

url = context.config.attributes.get("url") or database_url()
engine = create_engine(url, poolclass=pool.NullPool, hide_parameters=True)
with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata, compare_server_default=True)
    with context.begin_transaction():
        # Two servers can start at the same moment. The second waits here and then finds nothing left to do.
        connection.execute(text("SELECT pg_advisory_xact_lock(hashtext('emotis migrations'))"))
        context.run_migrations()
