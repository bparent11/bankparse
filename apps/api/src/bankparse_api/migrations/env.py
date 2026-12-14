"""Alembic environment. Migrations run at startup through ``bankparse_api.migrate.upgrade`` (no alembic.ini)."""

from alembic import context
from bankparse_api import models  # noqa: F401  (register tables)
from sqlmodel import SQLModel

config = context.config
target_metadata = SQLModel.metadata


def run_migrations_online() -> None:
    connection = config.attributes["connection"]
    # SQLite cannot ALTER most things: batch mode rebuilds the table when a migration needs it.
    context.configure(connection=connection, target_metadata=target_metadata, render_as_batch=True)
    with context.begin_transaction():
        context.run_migrations()


run_migrations_online()
