"""Database schema upgrades with Alembic, run at startup.

Databases created before Alembic (by ``create_all``) have no ``alembic_version`` table: they are first brought
to the baseline schema (missing tables created, missing nullable columns added, as the app did before), then
stamped as the baseline. From there, every database follows the migrations in ``migrations/versions``.

New migration after changing ``models.py``:
    uv run python -m bankparse_api.migrate revision "add something"
then read and adjust the generated file (autogenerate misses some changes, see the Alembic docs).
"""

import sys
from importlib.resources import files

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import MetaData, create_engine, inspect
from sqlalchemy.engine import Connection, Engine

BASELINE = "0001"


def alembic_config(connection: Connection | None = None) -> Config:
    config = Config()
    config.set_main_option("script_location", str(files("bankparse_api") / "migrations"))
    config.attributes["connection"] = connection
    return config


def head() -> str:
    """The latest revision id."""
    return ScriptDirectory.from_config(alembic_config()).get_current_head()


def upgrade(engine: Engine) -> None:
    """Bring any database (empty, created before Alembic, or older) to the latest schema."""
    tables = set(inspect(engine).get_table_names())
    if tables and "alembic_version" not in tables:  # created by create_all before Alembic
        _upgrade_to_baseline(engine)
        with engine.begin() as connection:
            command.stamp(alembic_config(connection), BASELINE)
    with engine.begin() as connection:
        command.upgrade(alembic_config(connection), "head")


def _baseline_metadata() -> MetaData:
    """The schema of the baseline revision, read back from a database created by it in memory."""
    memory = create_engine("sqlite://")
    with memory.begin() as connection:
        command.upgrade(alembic_config(connection), BASELINE)
    metadata = MetaData()
    metadata.reflect(memory, only=lambda name, _: name != "alembic_version")
    memory.dispose()
    return metadata


def _upgrade_to_baseline(engine: Engine) -> None:
    """In-place upgrade of a database created before Alembic. Only the baseline schema is used (never the
    current models), so later migrations still find the database as they expect it."""
    metadata = _baseline_metadata()
    metadata.create_all(engine)  # tables added by versions newer than the database
    with engine.begin() as conn:
        for table in metadata.sorted_tables:
            existing = {row[1] for row in conn.exec_driver_sql(f'PRAGMA table_info("{table.name}")')}
            for column in table.columns:
                if column.name in existing:
                    continue
                if not column.nullable:
                    raise RuntimeError(f"Column {table.name}.{column.name} is NOT NULL and missing: cannot upgrade.")
                ddl = column.type.compile(dialect=engine.dialect)
                conn.exec_driver_sql(f'ALTER TABLE "{table.name}" ADD COLUMN "{column.name}" {ddl}')


def _revision(message: str) -> None:
    """Autogenerate a migration by comparing the models with a database upgraded to the latest revision."""
    import tempfile
    from pathlib import Path

    with tempfile.TemporaryDirectory() as tmp:
        engine = create_engine(f"sqlite:///{Path(tmp) / 'revision.db'}")
        upgrade(engine)
        with engine.begin() as connection:
            # Readable, ordered ids: 0001, 0002…
            rev_id = f"{int(head()) + 1:04d}"
            command.revision(alembic_config(connection), message=message, autogenerate=True, rev_id=rev_id)
        engine.dispose()


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "revision":
        _revision(sys.argv[2])
    else:
        sys.exit('usage: python -m bankparse_api.migrate revision "message"')
