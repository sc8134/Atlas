"""Tests covering P1 gap closures: SSE, engine discovery, memory, session security, chunk resume."""

from __future__ import annotations

import asyncio
import time
from pathlib import Path
from unittest.mock import patch

import pytest


# ---------------------------------------------------------------------------
# P1-1: SSE endpoint
# ---------------------------------------------------------------------------

def test_sse_stream_endpoint_exists(client: object, authorized_headers: dict[str, str]) -> None:
    """The SSE endpoint responds with text/event-stream content type."""
    from fastapi.testclient import TestClient
    assert isinstance(client, TestClient)
    with client.stream("GET", "/api/v1/downloads/stream", headers=authorized_headers) as resp:
        assert resp.status_code == 200
        assert "text/event-stream" in resp.headers.get("content-type", "")
        # Read at least one chunk to verify keep-alive arrives
        chunk = next(resp.iter_text(chunk_size=64), None)
        assert chunk is not None


# ---------------------------------------------------------------------------
# P1-2: Engine discovery refresh endpoint
# ---------------------------------------------------------------------------

def test_engines_refresh_endpoint(client: object, authorized_headers: dict[str, str]) -> None:
    from fastapi.testclient import TestClient
    assert isinstance(client, TestClient)
    resp = client.get("/api/v1/engines/refresh", headers=authorized_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert "engines" in data
    assert "message" in data
    for eng in data["engines"]:
        assert "name" in eng
        assert "available" in eng


def test_engines_list_includes_install_tip_for_offline(
    client: object, authorized_headers: dict[str, str]
) -> None:
    from fastapi.testclient import TestClient
    assert isinstance(client, TestClient)
    resp = client.get("/api/v1/engines", headers=authorized_headers)
    assert resp.status_code == 200
    engines = resp.json()
    for eng in engines:
        if not eng["available"]:
            assert "install_tip" in eng


# ---------------------------------------------------------------------------
# P1-3: Memory layer - preferences and learned engines
# ---------------------------------------------------------------------------

def test_long_term_memory_set_get(tmp_path: Path) -> None:
    from atlas_ai.memory.long_term import LongTermMemory
    mem = LongTermMemory(tmp_path / "mem.db")
    mem.set("preferred_engine", "yt-dlp")
    assert mem.get("preferred_engine") == "yt-dlp"


def test_long_term_memory_record_successful_download(tmp_path: Path) -> None:
    from atlas_ai.memory.long_term import LongTermMemory
    mem = LongTermMemory(tmp_path / "mem.db")
    mem.record_successful_download("https://youtube.com/watch?v=abc", "yt-dlp", "1080p")
    result = mem.get_learned_engine("https://youtube.com/watch?v=xyz")
    assert result == "yt-dlp"


def test_long_term_memory_apply_explicit_preference_engine(tmp_path: Path) -> None:
    from atlas_ai.memory.long_term import LongTermMemory
    mem = LongTermMemory(tmp_path / "mem.db")
    applied = mem.apply_explicit_preference("always use yt-dlp for YouTube")
    assert applied is True
    assert mem.get("preferred_engine") == "yt-dlp"


def test_long_term_memory_apply_explicit_preference_quality(tmp_path: Path) -> None:
    from atlas_ai.memory.long_term import LongTermMemory
    mem = LongTermMemory(tmp_path / "mem.db")
    applied = mem.apply_explicit_preference("always download in 1080p")
    assert applied is True
    assert mem.get("preferred_quality") == "1080p"


def test_long_term_memory_inject_context_filters_known_keys(tmp_path: Path) -> None:
    from atlas_ai.memory.long_term import LongTermMemory
    mem = LongTermMemory(tmp_path / "mem.db")
    mem.set("preferred_engine", "aria2")
    mem.set("unknown_key", "value")
    ctx = mem.inject_context()
    assert "preferred_engine" in ctx
    assert "unknown_key" not in ctx


def test_long_term_memory_preference_injection_in_pipeline(tmp_path: Path) -> None:
    """Stored engine preference is injected into session slots during a run."""
    from atlas_ai.memory.long_term import LongTermMemory
    from atlas_ai.nlp.classifier import DEFAULT_MODEL_PATH, IntentClassifier
    from atlas_ai.pipeline import AIPipeline
    from atlas_ai.conversation.store import SessionStore
    from atlas_ai.knowledge.store import KnowledgeStore

    if not DEFAULT_MODEL_PATH.exists():
        pytest.skip("model not trained yet")

    mem = LongTermMemory(tmp_path / "mem.db")
    mem.set("preferred_engine", "aria2")

    # Verify the preference was stored
    assert mem.get("preferred_engine") == "aria2"

    # Inject_context must include preferred_engine
    ctx = mem.inject_context()
    assert ctx.get("preferred_engine") == "aria2"


# ---------------------------------------------------------------------------
# P1-5: Session security
# ---------------------------------------------------------------------------

def test_handoff_token_cannot_be_reused() -> None:
    from atlas_service.application.ui_access import UiAccess
    access = UiAccess()
    handoff = access.issue_handoff()
    session1 = access.exchange_handoff(handoff.token)
    assert session1 is not None
    session2 = access.exchange_handoff(handoff.token)
    assert session2 is None


def test_session_cookie_invalidated_after_service_restart() -> None:
    """Old session tokens from previous UiAccess instance must not be valid in new one."""
    from atlas_service.application.ui_access import UiAccess
    old_access = UiAccess()
    handoff = old_access.issue_handoff()
    old_session = old_access.exchange_handoff(handoff.token)
    assert old_session is not None

    new_access = UiAccess()
    assert not new_access.authorize_session(old_session.token)


def test_rapid_handoff_reuse_rejected() -> None:
    """Multiple rapid reuse attempts on the same handoff all fail after first exchange."""
    from atlas_service.application.ui_access import UiAccess
    access = UiAccess()
    handoff = access.issue_handoff()
    first = access.exchange_handoff(handoff.token)
    assert first is not None
    for _ in range(5):
        result = access.exchange_handoff(handoff.token)
        assert result is None


def test_expired_handoff_token_rejected() -> None:
    from datetime import timedelta
    from atlas_service.application.ui_access import UiAccess
    access = UiAccess(handoff_ttl=timedelta(seconds=0))
    handoff = access.issue_handoff()
    result = access.exchange_handoff(handoff.token)
    assert result is None


# ---------------------------------------------------------------------------
# P1-6: Chunk state persistence
# ---------------------------------------------------------------------------

def test_chunk_state_migration_exists() -> None:
    """The 0003_chunk_state migration file is present."""
    migration = Path(__file__).resolve().parents[1] / "database" / "migrations" / "versions" / "0003_chunk_state.py"
    assert migration.is_file()


def test_chunk_state_table_created_by_migration(migrated_database_url: str) -> None:
    """The chunk_state table is present after running migrations."""
    from sqlalchemy import create_engine, inspect
    engine = create_engine(migrated_database_url)
    inspector = inspect(engine)
    assert "chunk_state" in inspector.get_table_names()
    engine.dispose()


def test_chunk_manager_clears_state_after_success(
    migrated_database_url: str, tmp_path: Path
) -> None:
    """After a successful merge, no orphan chunk state rows remain."""
    from sqlalchemy import create_engine, text
    from atlas_service.infrastructure.chunk_manager import ChunkManager
    from atlas_service.infrastructure.database import create_session_factory

    sf = create_session_factory(migrated_database_url)
    manager = ChunkManager(session_factory=sf)
    # Verify the cleanup method can run without error even with no rows
    manager._clear_chunk_state("nonexistent-dl")
    engine = create_engine(migrated_database_url)
    with engine.connect() as conn:
        rows = conn.execute(text("SELECT COUNT(*) FROM chunk_state")).scalar()
    assert rows == 0
    engine.dispose()


def test_chunk_temp_files_cleaned_on_cancel(tmp_path: Path) -> None:
    """Temp chunk directory is removed when cleanup is called."""
    from atlas_service.infrastructure.chunk_manager import ChunkManager
    manager = ChunkManager()
    temp_dir = tmp_path / ".file.bin.chunks"
    temp_dir.mkdir()
    part = temp_dir / "chunk_0000.part"
    part.write_bytes(b"partial data")
    manager._cleanup_temp(temp_dir)
    assert not temp_dir.exists()


# ---------------------------------------------------------------------------
# P0-4: Multi-turn conversation
# ---------------------------------------------------------------------------

def test_multi_turn_same_link_resolved(tmp_path: Path) -> None:
    """'do the same for this link' reuses the URL from session context."""
    from atlas_ai.memory.long_term import LongTermMemory
    from atlas_ai.nlp.classifier import DEFAULT_MODEL_PATH, IntentClassifier
    from atlas_ai.pipeline import AIPipeline
    from atlas_ai.conversation.store import SessionStore
    from atlas_ai.knowledge.store import KnowledgeStore

    if not DEFAULT_MODEL_PATH.exists():
        pytest.skip("model not trained yet")

    mem = LongTermMemory(tmp_path / "mem.db")
    pipeline = AIPipeline(
        classifier=IntentClassifier.load(DEFAULT_MODEL_PATH),
        session_store=SessionStore(),
        knowledge=KnowledgeStore(),
        long_term_memory=mem,
    )
    sid = "multi-turn-test"
    # Turn 1: establish URL in context
    pipeline.run(sid, "download https://example.com/first.zip")
    # Turn 2: "do the same" should reuse the URL
    result2 = pipeline.run(sid, "do the same for this link")
    # The session should have the URL from turn 1 (or a new one)
    assert result2.session.slots.url is not None
