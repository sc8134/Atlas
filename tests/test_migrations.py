"""Checks that the Alembic migration set applies and rolls back cleanly."""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config as AlembicConfig
from atlas_service.infrastructure.migrations import run_migrations
from sqlalchemy import create_engine, inspect


def _alembic_config(database_url: str, migrations_path: Path) -> AlembicConfig:
    config = AlembicConfig()
    config.set_main_option("script_location", str(migrations_path))
    config.set_main_option("sqlalchemy.url", database_url)
    return config


def test_upgrade_creates_the_atlas_tables(tmp_path: Path, migrations_directory: Path) -> None:
    url = f"sqlite+pysqlite:///{tmp_path / 'schema.db'}"
    run_migrations(url, migrations_directory)
    inspector = inspect(create_engine(url))
    tables = set(inspector.get_table_names())
    assert {"downloads", "app_settings", "alembic_version"} <= tables


def test_downgrade_removes_the_atlas_tables(tmp_path: Path, migrations_directory: Path) -> None:
    url = f"sqlite+pysqlite:///{tmp_path / 'rollback.db'}"
    run_migrations(url, migrations_directory)
    command.downgrade(_alembic_config(url, migrations_directory), "base")
    inspector = inspect(create_engine(url))
    assert "downloads" not in inspector.get_table_names()
    assert "app_settings" not in inspector.get_table_names()
