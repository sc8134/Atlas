"""Applies Alembic migrations to the local service database."""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config as AlembicConfig


def run_migrations(database_url: str, migrations_path: Path) -> None:
    """Upgrade the database to head using the bundled migrations folder."""
    env_module = migrations_path / "env.py"
    if not env_module.is_file():
        raise FileNotFoundError(
            f"migrations folder is missing its env.py at {migrations_path}"
        )
    config = AlembicConfig()
    config.set_main_option("script_location", str(migrations_path))
    config.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(config, "head")
