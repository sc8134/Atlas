"""Alembic environment for the Atlas local database."""

from __future__ import annotations

import os

from alembic import context
from atlas_media.infrastructure.models import MediaBase
from atlas_service.infrastructure.models import Base
from sqlalchemy import engine_from_config, pool

config = context.config
# Combine metadata from the core service and the media package so that a
# single migration run covers all tables.
target_metadata = [Base.metadata, MediaBase.metadata]

DATABASE_URL_ENV = "ATLAS_DATABASE_URL"


def database_url() -> str:
    """Prefer the explicit URL, then the environment, then the data directory."""
    configured = config.get_main_option("sqlalchemy.url")
    if configured:
        return configured
    from atlas_service.config import ServiceSettings

    return os.environ.get(DATABASE_URL_ENV) or ServiceSettings().database_url


def run_migrations_offline() -> None:
    """Emit SQL to stdout when no live connection is requested."""
    context.configure(
        url=database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations against a live database connection."""
    section = config.get_section(config.config_ini_section) or {}
    section["sqlalchemy.url"] = database_url()
    connectable = engine_from_config(
        section,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
