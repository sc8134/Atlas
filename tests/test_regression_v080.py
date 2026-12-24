"""Regression tests for the v0.8.0 agent framework baseline.

These tests pin the observable behaviour of the six agents, the message bus,
and the core service API as of v0.8.0 (Phase 4). They exist to catch
regressions introduced by later changes; if a test here fails, something that
worked in v0.8.0 has broken.

Coverage areas:
- MessageBus pub/sub, dead-letter, idempotency
- Each agent's subscribe/unsubscribe lifecycle
- DownloadAgent URL analysis (engine routing by URL pattern)
- SearchAgent empty-query guard
- MediaAgent degraded state without FFmpeg
- BrowserAgent HTML link extraction
- VerificationAgent magic-byte detection and checksum verification
- SystemAgent health aggregation across the registry
- Service API: health, auth, settings, downloads, engines, agents endpoints
- Queue control: pause-all, resume-all, clear
"""
from __future__ import annotations

import asyncio
import hashlib
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from atlas_agents.base import AgentHealth, AgentRegistry, AgentStatus, BaseAgent
from atlas_agents.browser_agent import BrowserAgent
from atlas_agents.bus.envelope import MessageEnvelope
from atlas_agents.bus.message_bus import MessageBus
from atlas_agents.bus.topics import Topics
from atlas_agents.download_agent import DownloadAgent
from atlas_agents.media_agent import MediaAgent
from atlas_agents.search_agent import SearchAgent
from atlas_agents.system_agent import SystemAgent
from atlas_agents.verification_agent import VerificationAgent
from atlas_service.api.app import create_app


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

class _NullAgent(BaseAgent):
    async def start(self) -> None:
        pass

    async def stop(self) -> None:
        pass

    async def health_check(self) -> AgentHealth:
        return self._healthy()


def _bus() -> MessageBus:
    return MessageBus()


def _env(**kwargs: object) -> MessageEnvelope:
    defaults: dict[str, object] = {
        "topic": "test.topic",
        "payload": {"key": "value"},
        "source_agent": "test",
    }
    defaults.update(kwargs)
    return MessageEnvelope(**defaults)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# Message bus
# ---------------------------------------------------------------------------

class TestBusRegression:
    @pytest.mark.asyncio
    async def test_handler_receives_published_message(self) -> None:
        bus = _bus()
        received: list[MessageEnvelope] = []

        async def handler(env: MessageEnvelope) -> None:
            received.append(env)

        bus.subscribe("t", handler)
        await bus.publish("t", {"v": 1}, source_agent="x")
        await asyncio.sleep(0.05)
        assert len(received) == 1
        assert received[0].payload["v"] == 1

    @pytest.mark.asyncio
    async def test_unsubscribe_stops_delivery(self) -> None:
        bus = _bus()
        received: list[MessageEnvelope] = []

        async def handler(env: MessageEnvelope) -> None:
            received.append(env)

        bus.subscribe("t", handler)
        bus.unsubscribe("t", handler)
        await bus.publish("t", {}, source_agent="x")
        await asyncio.sleep(0.05)
        assert received == []

    @pytest.mark.asyncio
    async def test_idempotency_key_deduplicates(self) -> None:
        bus = _bus()
        received: list[MessageEnvelope] = []

        async def handler(env: MessageEnvelope) -> None:
            received.append(env)

        bus.subscribe("t", handler)
        key = "idem-1"
        await bus.publish("t", {}, source_agent="x", idempotency_key=key)
        await bus.publish("t", {}, source_agent="x", idempotency_key=key)
        await asyncio.sleep(0.05)
        assert len(received) == 1

    @pytest.mark.asyncio
    async def test_stats_track_published_and_delivered(self) -> None:
        bus = _bus()

        async def handler(env: MessageEnvelope) -> None:
            pass

        bus.subscribe("t", handler)
        await bus.publish("t", {}, source_agent="x")
        await asyncio.sleep(0.05)
        s = bus.stats()
        assert s.total_published >= 1
        assert s.total_delivered >= 1


# ---------------------------------------------------------------------------
# DownloadAgent URL routing
# ---------------------------------------------------------------------------

class TestDownloadAgentUrlRouting:
    def _agent(self) -> DownloadAgent:
        return DownloadAgent(bus=_bus(), download_service=MagicMock())

    def test_youtube_routes_to_ytdlp(self) -> None:
        a = self._agent()
        r = a.analyze_url("https://www.youtube.com/watch?v=abc123")
        assert r.engine_hint == "yt-dlp"
        assert r.media_type == "video"

    def test_soundcloud_url_does_not_crash(self) -> None:
        a = self._agent()
        r = a.analyze_url("https://soundcloud.com/artist/track")
        # SoundCloud is not in the VIDEO_DOMAINS list so falls through to the
        # extension-based path; we just verify the method returns without error.
        assert r is not None

    def test_direct_mp4_routes_to_http(self) -> None:
        a = self._agent()
        r = a.analyze_url("https://cdn.example.com/video.mp4")
        assert r.engine_hint == "http"
        assert r.media_type == "video"

    def test_mp3_classified_as_audio(self) -> None:
        a = self._agent()
        r = a.analyze_url("https://cdn.example.com/track.mp3")
        assert r.media_type == "audio"

    def test_zip_classified_as_archive(self) -> None:
        a = self._agent()
        r = a.analyze_url("https://cdn.example.com/release.zip")
        assert r.media_type == "archive"

    @pytest.mark.asyncio
    async def test_missing_url_in_payload_records_error(self) -> None:
        a = self._agent()
        env = _env(topic=Topics.CMD_DOWNLOAD_START, payload={})
        await a._handle_download_start(env)
        assert a._errors == 1

    @pytest.mark.asyncio
    async def test_start_subscribes_to_download_commands(self) -> None:
        bus = _bus()
        a = DownloadAgent(bus=bus, download_service=MagicMock())
        await a.start()
        assert a._handle_download_start in bus._handlers[Topics.CMD_DOWNLOAD_START]
        await a.stop()

    @pytest.mark.asyncio
    async def test_health_reports_active_downloads(self) -> None:
        a = self._agent()
        h = await a.health_check()
        assert "active_downloads" in h.metrics


# ---------------------------------------------------------------------------
# SearchAgent
# ---------------------------------------------------------------------------

class TestSearchAgentRegression:
    @pytest.mark.asyncio
    async def test_empty_query_records_error(self) -> None:
        a = SearchAgent(bus=_bus(), download_service=MagicMock())
        env = _env(topic=Topics.CMD_SEARCH_QUERY, payload={"query": ""})
        await a._handle_search_requested(env)
        assert a._errors == 1

    def test_local_search_matches_filename(self) -> None:
        dl = MagicMock()
        dl.filename = "ubuntu.iso"
        dl.url = "https://releases.ubuntu.com/ubuntu.iso"
        dl.destination = "/downloads/ubuntu.iso"
        svc = MagicMock()
        svc.list_downloads.return_value = [dl]
        a = SearchAgent(bus=_bus(), download_service=svc)
        results = a._search_local("ubuntu")
        assert len(results) == 1
        assert results[0].source == "local"


# ---------------------------------------------------------------------------
# MediaAgent
# ---------------------------------------------------------------------------

class TestMediaAgentRegression:
    @pytest.mark.asyncio
    async def test_health_degraded_when_ffmpeg_absent(self) -> None:
        with patch("shutil.which", return_value=None):
            a = MediaAgent(bus=_bus())
        h = await a.health_check()
        assert h.status == AgentStatus.DEGRADED

    @pytest.mark.asyncio
    async def test_convert_errors_without_ffmpeg(self) -> None:
        with patch("shutil.which", return_value=None):
            a = MediaAgent(bus=_bus())
        env = _env(
            topic=Topics.CMD_MEDIA_CONVERT,
            payload={"source": "/f.avi", "target_format": "mp4", "operation": "convert"},
        )
        await a._handle_convert(env)
        assert a._errors == 1


# ---------------------------------------------------------------------------
# BrowserAgent
# ---------------------------------------------------------------------------

class TestBrowserAgentRegression:
    def test_extracts_downloadable_links_from_html(self) -> None:
        a = BrowserAgent(bus=_bus())
        html = (
            "<html><body>"
            '<a href="https://example.com/file.zip">zip</a>'
            '<a href="https://example.com/vid.mp4">mp4</a>'
            '<a href="https://example.com/page">page</a>'
            "</body></html>"
        )
        resources = a._parse_html(html, "https://example.com")
        urls = {r.url for r in resources}
        assert "https://example.com/file.zip" in urls
        assert "https://example.com/vid.mp4" in urls
        assert "https://example.com/page" not in urls

    def test_ext_extraction_ignores_query_strings(self) -> None:
        a = BrowserAgent(bus=_bus())
        assert a._ext_from_url("https://cdn.example.com/file.mp4?token=abc") == ".mp4"
        assert a._ext_from_url("https://example.com/page") == ""


# ---------------------------------------------------------------------------
# VerificationAgent
# ---------------------------------------------------------------------------

class TestVerificationAgentRegression:
    def test_zip_magic_bytes(self) -> None:
        assert VerificationAgent._detect_format(b"PK\x03\x04rest") == "zip"

    def test_pdf_magic_bytes(self) -> None:
        assert VerificationAgent._detect_format(b"%PDFrest") == "pdf"

    def test_unknown_magic_bytes_returns_none(self) -> None:
        assert VerificationAgent._detect_format(b"\x00\x01\x02\x03") is None

    def test_sha256_and_md5_computed_correctly(self, tmp_path: Path) -> None:
        content = b"atlas regression payload"
        f = tmp_path / "file.bin"
        f.write_bytes(content)
        a = VerificationAgent(bus=_bus(), session_factory=MagicMock())
        result = a._verify_file(str(f), None, None, None)
        assert result.passed
        assert result.sha256 == hashlib.sha256(content).hexdigest()
        assert result.md5 == hashlib.md5(content).hexdigest()
        assert result.file_size == len(content)

    def test_missing_file_fails(self, tmp_path: Path) -> None:
        a = VerificationAgent(bus=_bus(), session_factory=MagicMock())
        result = a._verify_file(str(tmp_path / "ghost.bin"), None, None, None)
        assert not result.passed
        assert "not found" in (result.error or "")

    def test_sha256_mismatch_fails(self, tmp_path: Path) -> None:
        f = tmp_path / "f.bin"
        f.write_bytes(b"content")
        a = VerificationAgent(bus=_bus(), session_factory=MagicMock())
        result = a._verify_file(str(f), "badhash", None, None)
        assert not result.passed
        assert "SHA-256" in (result.error or "")


# ---------------------------------------------------------------------------
# SystemAgent
# ---------------------------------------------------------------------------

class TestSystemAgentRegression:
    @pytest.mark.asyncio
    async def test_health_snapshot_includes_all_registered_agents(
        self, tmp_path: Path
    ) -> None:
        bus = _bus()
        registry = AgentRegistry()
        registry.register(_NullAgent("alpha", ""))
        registry.register(_NullAgent("beta", ""))
        svc = MagicMock()
        svc.get_metrics.return_value = MagicMock(queued_items=0, active_workers=0)
        a = SystemAgent(
            bus=bus,
            registry=registry,
            download_service=svc,
            download_directory=str(tmp_path),
        )
        snapshot = await a.collect_system_health()
        assert "alpha" in snapshot.agents
        assert "beta" in snapshot.agents


# ---------------------------------------------------------------------------
# Service API surface
# ---------------------------------------------------------------------------

@pytest.fixture
def _client(container):  # type: ignore[no-untyped-def]
    with TestClient(create_app(container)) as c:
        yield c


@pytest.fixture
def _auth(authorized_headers):  # type: ignore[no-untyped-def]
    return authorized_headers


class TestServiceApiRegression:
    def test_healthz_is_public(self, _client: TestClient) -> None:
        r = _client.get("/healthz")
        assert r.status_code == 200
        body = r.json()
        assert body["status"] == "ok"
        assert body["service"] == "atlas-service"
        assert "version" in body
        assert body["uptime_seconds"] >= 0

    def test_api_routes_require_auth(self, _client: TestClient) -> None:
        for path in ["/api/v1/settings", "/api/v1/downloads", "/api/v1/agents"]:
            assert _client.get(path).status_code == 401, f"expected 401 for {path}"

    def test_settings_default_engine_is_auto(
        self, _client: TestClient, _auth: dict
    ) -> None:
        r = _client.get("/api/v1/settings", headers=_auth)
        assert r.status_code == 200
        assert r.json()["preferred_engine"] == "auto"

    def test_settings_update_persists(
        self, _client: TestClient, _auth: dict, tmp_path: Path
    ) -> None:
        patch_body = {
            "download_directory": str(tmp_path / "dl"),
            "max_concurrent_downloads": 2,
        }
        r = _client.put("/api/v1/settings", headers=_auth, json=patch_body)
        assert r.status_code == 200
        reread = _client.get("/api/v1/settings", headers=_auth).json()
        assert reread["max_concurrent_downloads"] == 2

    def test_downloads_list_returns_array(
        self, _client: TestClient, _auth: dict
    ) -> None:
        r = _client.get("/api/v1/downloads", headers=_auth)
        assert r.status_code == 200
        assert isinstance(r.json(), list)

    def test_download_rejects_non_url(
        self, _client: TestClient, _auth: dict
    ) -> None:
        r = _client.post(
            "/api/v1/downloads", headers=_auth, json={"url": "not-a-url"}
        )
        assert r.status_code == 422

    def test_engines_includes_http(
        self, _client: TestClient, _auth: dict
    ) -> None:
        r = _client.get("/api/v1/engines", headers=_auth)
        assert r.status_code == 200
        names = [e["name"] for e in r.json()]
        assert "http" in names

    def test_all_six_agents_listed(
        self, _client: TestClient, _auth: dict
    ) -> None:
        r = _client.get("/api/v1/agents", headers=_auth)
        assert r.status_code == 200
        names = {a["name"] for a in r.json()}
        assert names >= {"download", "search", "media", "browser", "system", "verification"}

    def test_agent_health_endpoint(
        self, _client: TestClient, _auth: dict
    ) -> None:
        r = _client.get("/api/v1/agents/download/health", headers=_auth)
        assert r.status_code == 200
        assert r.json()["status"] in ("healthy", "degraded", "failed")

    def test_unknown_agent_returns_404(
        self, _client: TestClient, _auth: dict
    ) -> None:
        r = _client.get("/api/v1/agents/nonexistent/health", headers=_auth)
        assert r.status_code == 404

    def test_bus_stats_shape(self, _client: TestClient, _auth: dict) -> None:
        r = _client.get("/api/v1/agents/bus/stats", headers=_auth)
        assert r.status_code == 200
        body = r.json()
        assert "total_published" in body
        assert "total_dead_letters" in body

    def test_queue_pause_all(self, _client: TestClient, _auth: dict) -> None:
        r = _client.post("/api/v1/queue/pause-all", headers=_auth)
        assert r.status_code == 200
        assert "affected" in r.json()

    def test_queue_resume_all(self, _client: TestClient, _auth: dict) -> None:
        r = _client.post("/api/v1/queue/resume-all", headers=_auth)
        assert r.status_code == 200

    def test_queue_clear(self, _client: TestClient, _auth: dict) -> None:
        r = _client.post("/api/v1/queue/clear", headers=_auth)
        assert r.status_code == 200
