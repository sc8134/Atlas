"""Database engine and session wiring for the service."""

from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

SQLITE_SCHEME = "sqlite"


def create_session_factory(database_url: str) -> sessionmaker[Session]:
    """Build the session factory, tuning connect args for SQLite files."""
    connect_args: dict[str, object] = {}
    if database_url.startswith(SQLITE_SCHEME):
        connect_args["check_same_thread"] = False
    engine = create_engine(database_url, connect_args=connect_args, future=True)
    return sessionmaker(bind=engine, expire_on_commit=False, future=True)
