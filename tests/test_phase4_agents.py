"""Phase 4 agent framework tests.

Covers:
- MessageEnvelope validation
- MessageBus pub/sub, dead letter queue, idempotency, back-pressure
- Bus graceful drain
- DlqStore persistence (using tmp_path)
- BaseAgent telemetry helpers
- DownloadAgent URL analysis and start handler
- SearchAgent local search
- MediaAgent health check (FFmpeg optional)
- BrowserAgent HTML parsing
- VerificationAgent magic bytes and checksum
- SystemAgent health aggregation
- Agent API endpoints (list, health, restart, bus stats, DLQ)
"""

from __future__ import annotations

import asyncio
import hashlib
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from atlas_agents.base import AgentHealth, AgentRegistry, AgentStatus, BaseAgent
from atlas_agents.browser_agent import BrowserAgent
from atlas_agents.bus.dlq_store import DlqStore
from atlas_agents.bus.envelope import MessageEnvelope
from atlas_agents.bus.message_bus import BackPressureError, MessageBus
from atlas_agents.bus.topics import Topics
from atlas_agents.download_agent import DownloadAgent
from atlas_agents.media_agent import MediaAgent
from atlas_agents.search_agent import SearchAgent
from atlas_agents.system_agent import SystemAgent
from atlas_agents.verification_agent import VerificationAgent
from atlas_service.api.app import create_app
from fastapi.testclient import TestClient

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


class DummyAgent(BaseAgent):
    async def start(self) -> None:
        pass

    async def stop(self) -> None:
        pass

    async def health_check(self) -> AgentHealth:
        return self._healthy()


def make_bus(dlq_path: str | None = None) -> MessageBus:
    return MessageBus(dlq_db_path=dlq_path)


def make_envelope(**kwargs: Any) -> MessageEnvelope:
    defaults: dict[str, Any] = {
        "topic": "test.topic",
        "payload": {"key": "value"},
        "source_agent": "test",
    }
    defaults.update(kwargs)
    return MessageEnvelope(**defaults)


# ---------------------------------------------------------------------------
# MessageEnvelope
# ---------------------------------------------------------------------------


class TestMessageEnvelope:
    def test_creates_with_defaults(self) -> None:
        env = make_envelope()
        assert env.topic == "test.topic"
        assert env.schema_version == "1.0"
        assert env.retry_count == 0
        assert env.id
        assert env.correlation_id

    def test_missing_topic_raises(self) -> None:
        with pytest.raises(ValueError, match="topic"):
            MessageEnvelope(topic="", payload={}, source_agent="x")

    def test_missing_source_agent_raises(self) -> None:
        with pytest.raises(ValueError, match="source_agent"):
            MessageEnvelope(topic="a.b", payload={}, source_agent="")

    def test_with_retry_increments(self) -> None:
        env = make_envelope()
        env2 = env.with_retry()
        assert env2.retry_count == 1
        assert env2.id == env.id

    def test_to_dict_round_trip(self) -> None:
        env = make_envelope()
        d = env.to_dict()
        assert d["topic"] == "test.topic"
        assert d["schema_version"] == "1.0"
        assert d["retry_count"] == 0


# ---------------------------------------------------------------------------
# MessageBus pub/sub
# ---------------------------------------------------------------------------


class TestMessageBus:
    @pytest.mark.asyncio
    async def test_handler_called(self) -> None:
        bus = make_bus()
        received: list[MessageEnvelope] = []

        async def handler(env: MessageEnvelope) -> None:
            received.append(env)

        bus.subscribe("test.topic", handler)
        await bus.publish("test.topic", {"x": 1}, source_agent="test")
        await asyncio.sleep(0.05)
        assert len(received) == 1
        assert received[0].payload["x"] == 1

    @pytest.mark.asyncio
    async def test_unsubscribe_stops_delivery(self) -> None:
        bus = make_bus()
        received: list[MessageEnvelope] = []

        async def handler(env: MessageEnvelope) -> None:
            received.append(env)

        bus.subscribe("test.topic", handler)
        bus.unsubscribe("test.topic", handler)
        await bus.publish("test.topic", {}, source_agent="test")
        await asyncio.sleep(0.05)
        assert received == []

    @pytest.mark.asyncio
    async def test_multiple_subscribers(self) -> None:
        bus = make_bus()
        log: list[str] = []

        async def h1(env: MessageEnvelope) -> None:
            log.append("h1")

        async def h2(env: MessageEnvelope) -> None:
            log.append("h2")

        bus.subscribe("t", h1)
        bus.subscribe("t", h2)
        await bus.publish("t", {}, source_agent="test")
        await asyncio.sleep(0.05)
        assert "h1" in log
        assert "h2" in log

    @pytest.mark.asyncio
    async def test_stats_counts(self) -> None:
        bus = make_bus()

        async def handler(env: MessageEnvelope) -> None:
            pass

        bus.subscribe("t", handler)
        await bus.publish("t", {}, source_agent="x")
        await asyncio.sleep(0.05)
        s = bus.stats()
        assert s.total_published == 1
        assert s.total_delivered == 1

    @pytest.mark.asyncio
    async def test_dead_letter_after_retries(self) -> None:
        bus = make_bus()
        call_count = 0

        async def bad_handler(env: MessageEnvelope) -> None:
            nonlocal call_count
            call_count += 1
            raise RuntimeError("always fails")

        bus.subscribe("t", bad_handler)
        await bus.publish("t", {}, source_agent="x")
        # Wait long enough for all retries + backoff (3 retries * 0.5s base = ~3.5s max)
        await asyncio.sleep(4.5)
        assert call_count == 4  # initial + 3 retries
        assert len(bus.dead_letters) == 1

    @pytest.mark.asyncio
    async def test_idempotency_key_deduplicates(self) -> None:
        bus = make_bus()
        received: list[MessageEnvelope] = []

        async def handler(env: MessageEnvelope) -> None:
            received.append(env)

        bus.subscribe("t", handler)
        key = "idem-key-1"
        await bus.publish("t", {}, source_agent="x", idempotency_key=key)
        await bus.publish("t", {}, source_agent="x", idempotency_key=key)
        await asyncio.sleep(0.05)
        assert len(received) == 1

    @pytest.mark.asyncio
    async def test_back_pressure_raises(self) -> None:
        bus = MessageBus(default_max_depth=0)
        with pytest.raises(BackPressureError):
            await bus.publish("t", {}, source_agent="x")

    @pytest.mark.asyncio
    async def test_drain(self) -> None:
        bus = make_bus()
        log: list[int] = []

        async def slow_handler(env: MessageEnvelope) -> None:
            await asyncio.sleep(0.1)
            log.append(1)

        bus.subscribe("t", slow_handler)
        await bus.publish("t", {}, source_agent="x")
        await bus.drain(timeout=5.0)
        assert log == [1]


# ---------------------------------------------------------------------------
# DlqStore
# ---------------------------------------------------------------------------


class TestDlqStore:
    def test_persist_and_list(self, tmp_path: Path) -> None:
        store = DlqStore(tmp_path / "dlq.db")
        env = make_envelope()
        dlq_id = store.persist(env, "handler.name", "some error", [{"attempt": 0, "error": "err"}])
        assert dlq_id
        entries = store.list_entries()
        assert len(entries) == 1
        assert entries[0].last_error == "some error"

    def test_discard(self, tmp_path: Path) -> None:
        store = DlqStore(tmp_path / "dlq.db")
        env = make_envelope()
        dlq_id = store.persist(env, "h", "err", [])
        assert store.discard(dlq_id)
        assert store.count() == 0

    def test_mark_replayed(self, tmp_path: Path) -> None:
        store = DlqStore(tmp_path / "dlq.db")
        env = make_envelope()
        dlq_id = store.persist(env, "h", "err", [])
        assert store.mark_replayed(dlq_id)
        entry = store.get_entry(dlq_id)
        assert entry is not None
        assert entry.replayed

    def test_count(self, tmp_path: Path) -> None:
        store = DlqStore(tmp_path / "dlq.db")
        for _ in range(3):
            store.persist(make_envelope(), "h", "e", [])
        assert store.count() == 3


# ---------------------------------------------------------------------------
# BaseAgent helpers
# ---------------------------------------------------------------------------


class TestBaseAgent:
    def test_healthy_includes_base_metrics(self) -> None:
        agent = DummyAgent("test", "desc")
        agent._record_processed()
        agent._record_error()
        h = agent._healthy()
        assert h.status == AgentStatus.HEALTHY
        assert h.metrics["messages_processed"] == 1
        assert h.metrics["errors"] == 1

    def test_degraded_status(self) -> None:
        agent = DummyAgent("test", "desc")
        h = agent._degraded({"reason": "disk full"})
        assert h.status == AgentStatus.DEGRADED
        assert h.metrics["reason"] == "disk full"

    @pytest.mark.asyncio
    async def test_metrics_method(self) -> None:
        agent = DummyAgent("test", "desc")
        agent._record_processed()
        agent._record_processed()
        agent._record_retry()
        m = await agent.metrics()
        assert m["messages_processed"] == 2
        assert m["retries"] == 1


# ---------------------------------------------------------------------------
# AgentRegistry
# ---------------------------------------------------------------------------


class TestAgentRegistry:
    @pytest.mark.asyncio
    async def test_register_and_list(self) -> None:
        reg = AgentRegistry()
        a = DummyAgent("alpha", "d")
        b = DummyAgent("beta", "d")
        reg.register(a)
        reg.register(b)
        names = [ag.name for ag in reg.list_all()]
        assert names == ["alpha", "beta"]

    @pytest.mark.asyncio
    async def test_start_all_stop_all(self) -> None:
        reg = AgentRegistry()
        started: list[str] = []
        stopped: list[str] = []

        class TrackingAgent(BaseAgent):
            async def start(self) -> None:
                started.append(self.name)

            async def stop(self) -> None:
                stopped.append(self.name)

            async def health_check(self) -> AgentHealth:
                return self._healthy()

        reg.register(TrackingAgent("a", ""))
        reg.register(TrackingAgent("b", ""))
        await reg.start_all()
        await reg.stop_all()
        assert started == ["a", "b"]
        assert stopped == ["a", "b"]


# ---------------------------------------------------------------------------
# DownloadAgent
# ---------------------------------------------------------------------------


class TestDownloadAgent:
    def test_analyze_youtube_url(self) -> None:
        bus = make_bus()
        svc = MagicMock()
        agent = DownloadAgent(bus=bus, download_service=svc)
        analysis = agent.analyze_url("https://www.youtube.com/watch?v=dQw4w9WgXcQ")
        assert analysis.engine_hint == "yt-dlp"
        assert analysis.media_type == "video"

    def test_analyze_direct_mp4(self) -> None:
        bus = make_bus()
        svc = MagicMock()
        agent = DownloadAgent(bus=bus, download_service=svc)
        analysis = agent.analyze_url("https://example.com/video.mp4")
        assert analysis.engine_hint == "http"
        assert analysis.media_type == "video"

    def test_analyze_zip_url(self) -> None:
        bus = make_bus()
        svc = MagicMock()
        agent = DownloadAgent(bus=bus, download_service=svc)
        analysis = agent.analyze_url("https://example.com/archive.zip")
        assert analysis.media_type == "archive"

    @pytest.mark.asyncio
    async def test_handle_download_start_missing_url(self) -> None:
        bus = make_bus()
        svc = MagicMock()
        agent = DownloadAgent(bus=bus, download_service=svc)
        env = MessageEnvelope(topic=Topics.CMD_DOWNLOAD_START, payload={}, source_agent="test")
        await agent._handle_download_start(env)
        assert agent._errors == 1

    @pytest.mark.asyncio
    async def test_subscribe_on_start(self) -> None:
        bus = make_bus()
        svc = MagicMock()
        agent = DownloadAgent(bus=bus, download_service=svc)
        await agent.start()
        assert agent._handle_download_start in bus._handlers[Topics.CMD_DOWNLOAD_START]
        await agent.stop()

    @pytest.mark.asyncio
    async def test_health_includes_active_downloads(self) -> None:
        bus = make_bus()
        svc = MagicMock()
        agent = DownloadAgent(bus=bus, download_service=svc)
        h = await agent.health_check()
        assert h.metrics["active_downloads"] == 0


# ---------------------------------------------------------------------------
# SearchAgent
# ---------------------------------------------------------------------------


class TestSearchAgent:
    @pytest.mark.asyncio
    async def test_local_search_finds_match(self) -> None:
        bus = make_bus()
        dl = MagicMock()
        dl.filename = "my_video.mp4"
        dl.url = "https://example.com/my_video.mp4"
        dl.destination = "/downloads/my_video.mp4"
        svc = MagicMock()
        svc.list_downloads.return_value = [dl]
        agent = SearchAgent(bus=bus, download_service=svc)
        results = agent._search_local("video")
        assert len(results) == 1
        assert results[0].source == "local"

    @pytest.mark.asyncio
    async def test_empty_query_records_error(self) -> None:
        bus = make_bus()
        svc = MagicMock()
        agent = SearchAgent(bus=bus, download_service=svc)
        env = MessageEnvelope(
            topic=Topics.CMD_SEARCH_QUERY, payload={"query": ""}, source_agent="test"
        )
        await agent._handle_search_requested(env)
        assert agent._errors == 1


# ---------------------------------------------------------------------------
# MediaAgent
# ---------------------------------------------------------------------------


class TestMediaAgent:
    @pytest.mark.asyncio
    async def test_health_degraded_without_ffmpeg(self) -> None:
        bus = make_bus()
        with patch("shutil.which", return_value=None):
            agent = MediaAgent(bus=bus)
        h = await agent.health_check()
        assert h.status == AgentStatus.DEGRADED

    @pytest.mark.asyncio
    async def test_convert_skipped_without_ffmpeg(self) -> None:
        bus = make_bus()
        with patch("shutil.which", return_value=None):
            agent = MediaAgent(bus=bus)
        env = MessageEnvelope(
            topic=Topics.CMD_MEDIA_CONVERT,
            payload={"source": "/f.avi", "target_format": "mp4", "operation": "convert"},
            source_agent="test",
        )
        await agent._handle_convert(env)
        assert agent._errors == 1


# ---------------------------------------------------------------------------
# BrowserAgent
# ---------------------------------------------------------------------------


class TestBrowserAgent:
    def test_parse_html_finds_links(self) -> None:
        bus = make_bus()
        agent = BrowserAgent(bus=bus)
        html = """
        <html><body>
        <a href="https://example.com/file.zip">Download</a>
        <a href="https://example.com/page">Not a file</a>
        <a href="https://example.com/vid.mp4">Video</a>
        </body></html>
        """
        resources = agent._parse_html(html, "https://example.com")
        urls = [r.url for r in resources]
        assert "https://example.com/file.zip" in urls
        assert "https://example.com/vid.mp4" in urls
        # Non-downloadable page link should not appear
        assert "https://example.com/page" not in urls

    def test_ext_from_url(self) -> None:
        bus = make_bus()
        agent = BrowserAgent(bus=bus)
        assert agent._ext_from_url("https://example.com/file.mp4?v=1") == ".mp4"
        assert agent._ext_from_url("https://example.com/page") == ""


# ---------------------------------------------------------------------------
# VerificationAgent
# ---------------------------------------------------------------------------


class TestVerificationAgent:
    def test_detect_format_zip(self) -> None:
        result = VerificationAgent._detect_format(b"PK\x03\x04rest")
        assert result == "zip"

    def test_detect_format_pdf(self) -> None:
        result = VerificationAgent._detect_format(b"%PDFrest")
        assert result == "pdf"

    def test_detect_format_unknown(self) -> None:
        result = VerificationAgent._detect_format(b"\x00\x01\x02\x03")
        assert result is None

    def test_verify_file_checksums(self, tmp_path: Path) -> None:
        content = b"hello world"
        f = tmp_path / "test.bin"
        f.write_bytes(content)
        bus = make_bus()
        svc = MagicMock()
        agent = VerificationAgent(bus=bus, session_factory=svc)
        result = agent._verify_file(str(f), None, None, None)
        assert result.passed
        assert result.sha256 == hashlib.sha256(content).hexdigest()
        assert result.md5 == hashlib.md5(content).hexdigest()
        assert result.file_size == len(content)

    def test_verify_file_missing(self, tmp_path: Path) -> None:
        bus = make_bus()
        svc = MagicMock()
        agent = VerificationAgent(bus=bus, session_factory=svc)
        result = agent._verify_file(str(tmp_path / "missing.bin"), None, None, None)
        assert not result.passed
        assert "not found" in (result.error or "")

    def test_verify_sha256_mismatch(self, tmp_path: Path) -> None:
        f = tmp_path / "f.bin"
        f.write_bytes(b"data")
        bus = make_bus()
        svc = MagicMock()
        agent = VerificationAgent(bus=bus, session_factory=svc)
        result = agent._verify_file(str(f), "wronghash", None, None)
        assert not result.passed
        assert "SHA-256" in (result.error or "")

    @pytest.mark.asyncio
    async def test_verification_publishes_completed(self, tmp_path: Path) -> None:
        content = b"test file"
        f = tmp_path / "file.bin"
        f.write_bytes(content)
        bus = make_bus()
        received: list[MessageEnvelope] = []

        async def capture(env: MessageEnvelope) -> None:
            received.append(env)

        bus.subscribe(Topics.EVT_VERIFICATION_COMPLETED, capture)
        bus.subscribe(Topics.EVT_VERIFICATION_FAILED, capture)

        svc = MagicMock()
        svc.return_value.__enter__ = MagicMock(return_value=MagicMock())
        svc.return_value.__exit__ = MagicMock(return_value=False)

        with patch(
            "atlas_agents.verification_agent.VerificationAgent._persist_result"
        ):
            agent = VerificationAgent(bus=bus, session_factory=svc)
            await agent._run_verification(
                file_path=str(f),
                download_id="dl1",
                correlation_id="corr1",
                expected_sha256=None,
                expected_md5=None,
                expected_size=None,
            )

        await asyncio.sleep(0.05)
        assert len(received) == 1
        assert received[0].topic == Topics.EVT_VERIFICATION_COMPLETED


# ---------------------------------------------------------------------------
# SystemAgent
# ---------------------------------------------------------------------------


class TestSystemAgent:
    @pytest.mark.asyncio
    async def test_collect_health_aggregates_agents(self, tmp_path: Path) -> None:
        bus = make_bus()
        registry = AgentRegistry()
        a = DummyAgent("alpha", "")
        b = DummyAgent("beta", "")
        registry.register(a)
        registry.register(b)

        svc = MagicMock()
        svc.get_metrics.return_value = MagicMock(queued_items=2, active_workers=1)

        agent = SystemAgent(
            bus=bus,
            registry=registry,
            download_service=svc,
            download_directory=str(tmp_path),
        )
        snapshot = await agent.collect_system_health()
        assert "alpha" in snapshot.agents
        assert "beta" in snapshot.agents
        assert snapshot.queue_depth == 2


# ---------------------------------------------------------------------------
# API endpoints (using FastAPI TestClient)
# ---------------------------------------------------------------------------


@pytest.fixture
def phase4_client(container):  # type: ignore[no-untyped-def]
    with TestClient(create_app(container)) as client:
        yield client


@pytest.fixture
def auth(authorized_headers):  # type: ignore[no-untyped-def]
    return authorized_headers


class TestAgentsApi:
    def test_list_agents(self, phase4_client: TestClient, auth: dict) -> None:
        resp = phase4_client.get("/api/v1/agents", headers=auth)
        assert resp.status_code == 200
        agents = resp.json()
        assert isinstance(agents, list)
        names = [a["name"] for a in agents]
        assert "download" in names
        assert "search" in names
        assert "media" in names
        assert "browser" in names
        assert "system" in names
        assert "verification" in names

    def test_agent_health_endpoint(self, phase4_client: TestClient, auth: dict) -> None:
        resp = phase4_client.get("/api/v1/agents/download/health", headers=auth)
        assert resp.status_code == 200
        data = resp.json()
        assert data["name"] == "download"
        assert data["status"] in ("healthy", "degraded", "failed")

    def test_agent_not_found(self, phase4_client: TestClient, auth: dict) -> None:
        resp = phase4_client.get("/api/v1/agents/nonexistent/health", headers=auth)
        assert resp.status_code == 404

    def test_bus_stats(self, phase4_client: TestClient, auth: dict) -> None:
        resp = phase4_client.get("/api/v1/agents/bus/stats", headers=auth)
        assert resp.status_code == 200
        data = resp.json()
        assert "total_published" in data
        assert "total_dead_letters" in data

    def test_dlq_list(self, phase4_client: TestClient, auth: dict) -> None:
        resp = phase4_client.get("/api/v1/agents/bus/dlq", headers=auth)
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)

    def test_restart_agent(self, phase4_client: TestClient, auth: dict) -> None:
        resp = phase4_client.post("/api/v1/agents/download/restart", headers=auth)
        assert resp.status_code == 202
        assert resp.json()["agent"] == "download"

    def test_restart_nonexistent_agent(self, phase4_client: TestClient, auth: dict) -> None:
        resp = phase4_client.post("/api/v1/agents/nonexistent/restart", headers=auth)
        assert resp.status_code == 404
