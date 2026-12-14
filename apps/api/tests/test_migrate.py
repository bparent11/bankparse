"""Schema upgrades: every database, new or created by an older version, ends at the latest revision."""

import sqlite3

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from bankparse_api import migrate
from sqlalchemy import create_engine
from sqlmodel import SQLModel


def columns(conn, table: str) -> set[str]:
    return {r[1] for r in conn.execute(f'PRAGMA table_info("{table}")')}


def test_migrations_match_the_models(tmp_path):
    """A new database built by the migrations has exactly the schema of models.py (no missing migration)."""
    engine = create_engine(f"sqlite:///{tmp_path / 'new.db'}")
    migrate.upgrade(engine)
    with engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), SQLModel.metadata)
    engine.dispose()
    assert diff == [], "models.py changed without a migration: python -m bankparse_api.migrate revision '…'"


def test_database_created_before_alembic_is_upgraded(tmp_path):
    """A database created by ``create_all`` in an older version (columns and tables missing) is brought to the
    baseline, stamped, then upgraded to the latest revision."""
    path = tmp_path / "old.db"
    old = create_engine(f"sqlite:///{path}")
    migrate._baseline_metadata().create_all(old)
    old.dispose()
    with sqlite3.connect(path) as conn:  # simulate a version from before these columns and tables
        conn.execute("ALTER TABLE categorizationjob DROP COLUMN model")
        conn.execute('ALTER TABLE "transaction" DROP COLUMN category_model')
        conn.execute("ALTER TABLE category DROP COLUMN description")
        conn.execute("DROP TABLE correction")
        conn.execute("INSERT INTO category (name, position, is_system) VALUES ('Logement', 1, 0)")

    engine = create_engine(f"sqlite:///{path}")
    migrate.upgrade(engine)
    migrate.upgrade(engine)  # idempotent
    engine.dispose()
    with sqlite3.connect(path) as conn:
        assert "model" in columns(conn, "categorizationjob")
        assert "category_model" in columns(conn, "transaction")
        assert "description" in columns(conn, "category")
        assert columns(conn, "correction")
        assert conn.execute("SELECT name FROM category").fetchall() == [("Logement",)]  # data kept
        [(version,)] = conn.execute("SELECT version_num FROM alembic_version").fetchall()
    assert version == migrate.head()
