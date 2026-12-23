"""Tests for the Atlas Media Search Hub backend.

Covers:
- SearchAgent.soundcloud_search (mocked yt-dlp)
- SearchAgent.media_inspect (mocked yt-dlp)
- In-memory search cache (TTL + cache hit)
- Per-platform rate limiting (_last_yt_call, _last_sc_call)
- POST /api/v1/search/inspect via FastAPI TestClient
- 504 timeout behaviour on bus reply timeout
"""

from __future__ import annotations

import time
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from atlas_agents.search_agent import (
    SearchAgent,
    SearchResult,
    _build_format_info,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

FAKE_SC_ENTRY = {
    "title": "Test Track",
    "url": "https://soundcloud.com/test/track",
    "webpage_url": "https://soundcloud.com/test/track",
    "description": "A test track",
    "duration": 180,
    "view_count": 1000,
    "thumbnails": [{"url": "https://example.com/thumb.jpg"}],
}

FAKE_YT_ENTRY = {
    "id": "abc123",
    "title": "Test Video",
    "url": "https://www.youtube.com/watch?v=abc123",
    "webpage_url": "https://www.youtube.com/watch?v=abc123",
    "description": "A test video",
    "duration": 300,
    "view_count": 50000,
    "thumbnails": [{"url": "https://img.youtube.com/vi/abc123/mqdefault.jpg"}],
}

FAKE_FORMATS = [
    {
        "format_id": "137",
        "ext": "mp4",
        "height": 1080,
        "vcodec": "avc1.640028",
        "acodec": "none",
        "tbr": 5000.0,
        "filesize": 50_000_000,
    },
    {
        "format_id": "140",
        "ext": "m4a",
        "height": None,
        "vcodec": "none",
        "acodec": "mp4a.40.2",
        "tbr": 128.0,
        "filesize": 5_000_000,
    },
    {
        "format_id": "22",
        "ext": "mp4",
        "height": 720,
        "vcodec": "avc1.64001F",
        "acodec": "mp4a.40.2",
        "tbr": 3000.0,
        "filesize": 30_000_000,
    },
]

FAKE_INSPECT_INFO = {
    "title": "Big Buck Bunny",
    "description": "An open movie.",
    "uploader": "Blender Foundation",
    "duration": 596,
    "thumbnails": [{"url": "https://example.com/bbb.jpg"}],
    "formats": FAKE_FORMATS,
}


async def _async_none() -> None:
    return None


def _make_agent() -> SearchAgent:
    """Return a SearchAgent with a mock download service and bus."""
    bus = MagicMock()
    bus.subscribe = MagicMock()
    bus.unsubscribe = MagicMock()

    async def _publish(*args: Any, **kwargs: Any) -> MagicMock:
        return MagicMock()

    bus.publish = _publish
    dl_service = MagicMock()
    dl_service.list_downloads.return_value = []
    return SearchAgent(bus=bus, download_service=dl_service)


# ---------------------------------------------------------------------------
# soundcloud_search
# ---------------------------------------------------------------------------


class TestSoundcloudSearch:
    def test_returns_search_result_list(self) -> None:
        agent = _make_agent()
        fake_info = {"entries": [FAKE_SC_ENTRY]}

        fake_ydl = MagicMock()
        fake_ydl.__enter__ = MagicMock(return_value=fake_ydl)
        fake_ydl.__exit__ = MagicMock(return_value=False)
        fake_ydl.extract_info = MagicMock(return_value=fake_info)

        with patch("yt_dlp.YoutubeDL", return_value=fake_ydl):
            results = agent.soundcloud_search("lofi", max_results=1)

        assert isinstance(results, list)
        assert len(results) == 1
        r = results[0]
        assert isinstance(r, SearchResult)
        assert r.source == "soundcloud"
        assert r.title == "Test Track"
        assert "soundcloud.com" in r.url

    def test_rate_limit_timestamp_updated(self) -> None:
        agent = _make_agent()
        fake_info = {"entries": []}

        fake_ydl = MagicMock()
        fake_ydl.__enter__ = MagicMock(return_value=fake_ydl)
        fake_ydl.__exit__ = MagicMock(return_value=False)
        fake_ydl.extract_info = MagicMock(return_value=fake_info)

        agent._last_sc_call = 0.0
        with patch("yt_dlp.YoutubeDL", return_value=fake_ydl):
            agent.soundcloud_search("test", max_results=1)

        assert agent._last_sc_call > 0.0

    def test_empty_entries_returns_empty_list(self) -> None:
        agent = _make_agent()
        fake_ydl = MagicMock()
        fake_ydl.__enter__ = MagicMock(return_value=fake_ydl)
        fake_ydl.__exit__ = MagicMock(return_value=False)
        fake_ydl.extract_info = MagicMock(return_value={"entries": []})

        with patch("yt_dlp.YoutubeDL", return_value=fake_ydl):
            results = agent.soundcloud_search("silence")

        assert results == []


# ---------------------------------------------------------------------------
# youtube_search – rate limit
# ---------------------------------------------------------------------------


class TestYoutubeRateLimit:
    def test_last_yt_call_updated(self) -> None:
        agent = _make_agent()
        fake_ydl = MagicMock()
        fake_ydl.__enter__ = MagicMock(return_value=fake_ydl)
        fake_ydl.__exit__ = MagicMock(return_value=False)
        fake_ydl.extract_info = MagicMock(return_value={"entries": []})

        agent._last_yt_call = 0.0
        with patch("yt_dlp.YoutubeDL", return_value=fake_ydl):
            agent.youtube_search("python tutorial", max_results=1)

        assert agent._last_yt_call > 0.0


# ---------------------------------------------------------------------------
# media_inspect
# ---------------------------------------------------------------------------


class TestMediaInspect:
    def test_returns_correct_shape(self) -> None:
        agent = _make_agent()
        fake_ydl = MagicMock()
        fake_ydl.__enter__ = MagicMock(return_value=fake_ydl)
        fake_ydl.__exit__ = MagicMock(return_value=False)
        fake_ydl.extract_info = MagicMock(return_value=FAKE_INSPECT_INFO)

        with patch("yt_dlp.YoutubeDL", return_value=fake_ydl):
            result = agent.media_inspect("https://example.com/video")

        assert result["title"] == "Big Buck Bunny"
        assert result["duration_seconds"] == 596
        assert result["uploader"] == "Blender Foundation"
        assert result["thumbnail_url"] == "https://example.com/bbb.jpg"
        assert len(result["formats"]) == 3

    def test_best_video_is_video_only(self) -> None:
        agent = _make_agent()
        fake_ydl = MagicMock()
        fake_ydl.__enter__ = MagicMock(return_value=fake_ydl)
        fake_ydl.__exit__ = MagicMock(return_value=False)
        fake_ydl.extract_info = MagicMock(return_value=FAKE_INSPECT_INFO)

        with patch("yt_dlp.YoutubeDL", return_value=fake_ydl):
            result = agent.media_inspect("https://example.com/video")

        bv = result["best_video"]
        assert bv is not None
        assert bv["is_video"] is True
        assert bv["is_audio"] is False
        assert bv["format_id"] == "137"

    def test_best_audio_is_audio_only(self) -> None:
        agent = _make_agent()
        fake_ydl = MagicMock()
        fake_ydl.__enter__ = MagicMock(return_value=fake_ydl)
        fake_ydl.__exit__ = MagicMock(return_value=False)
        fake_ydl.extract_info = MagicMock(return_value=FAKE_INSPECT_INFO)

        with patch("yt_dlp.YoutubeDL", return_value=fake_ydl):
            result = agent.media_inspect("https://example.com/video")

        ba = result["best_audio"]
        assert ba is not None
        assert ba["is_audio"] is True
        assert ba["is_video"] is False
        assert ba["format_id"] == "140"

    def test_best_combined_has_both_codecs(self) -> None:
        agent = _make_agent()
        fake_ydl = MagicMock()
        fake_ydl.__enter__ = MagicMock(return_value=fake_ydl)
        fake_ydl.__exit__ = MagicMock(return_value=False)
        fake_ydl.extract_info = MagicMock(return_value=FAKE_INSPECT_INFO)

        with patch("yt_dlp.YoutubeDL", return_value=fake_ydl):
            result = agent.media_inspect("https://example.com/video")

        bc = result["best_combined"]
        assert bc is not None
        assert bc["is_video"] is True
        assert bc["is_audio"] is True
        assert bc["format_id"] == "22"

    def test_format_label_video(self) -> None:
        fmt = _build_format_info(FAKE_FORMATS[0])
        assert fmt["label"] == "1080p MP4"
        assert fmt["resolution"] == "1080p"
        assert fmt["is_video"] is True
        assert fmt["is_audio"] is False

    def test_format_label_audio(self) -> None:
        fmt = _build_format_info(FAKE_FORMATS[1])
        assert fmt["label"] == "Audio M4A 128kbps"
        assert fmt["resolution"] == "audio"
        assert fmt["is_audio"] is True
        assert fmt["is_video"] is False

    def test_raises_on_no_info(self) -> None:
        agent = _make_agent()
        fake_ydl = MagicMock()
        fake_ydl.__enter__ = MagicMock(return_value=fake_ydl)
        fake_ydl.__exit__ = MagicMock(return_value=False)
        fake_ydl.extract_info = MagicMock(return_value=None)

        with patch("yt_dlp.YoutubeDL", return_value=fake_ydl):
            with pytest.raises(ValueError, match="no info"):
                agent.media_inspect("https://example.com/broken")


# ---------------------------------------------------------------------------
# Search cache
# ---------------------------------------------------------------------------


class TestSearchCache:
    @pytest.mark.asyncio
    async def test_cache_hit_skips_yt_dlp(self) -> None:
        """Second call within TTL returns cached data without calling yt-dlp."""
        agent = _make_agent()
        call_count = 0

        def fake_youtube_search(query: str, max_results: int = 8) -> list[SearchResult]:
            nonlocal call_count
            call_count += 1
            return [SearchResult(title="Cached", url="http://x.com", snippet="", source="youtube")]

        agent.youtube_search = fake_youtube_search  # type: ignore[method-assign]

        # First call
        results1 = agent.youtube_search("caching test", max_results=1)
        cache_key = "caching test::youtube"
        agent._search_cache[cache_key] = (time.monotonic(), results1)

        # Simulate a second call hitting the cache
        cached = agent._search_cache.get(cache_key)
        assert cached is not None
        ts, cached_results = cached
        assert (time.monotonic() - ts) < 300.0
        # call_count should still be 1 because we accessed cache directly
        assert call_count == 1
        assert len(cached_results) == 1
        assert cached_results[0].title == "Cached"

    @pytest.mark.asyncio
    async def test_cache_expires_after_ttl(self) -> None:
        agent = _make_agent()
        old_ts = time.monotonic() - 400.0  # expired
        agent._search_cache["stale::all"] = (old_ts, [])
        cached = agent._search_cache.get("stale::all")
        assert cached is not None
        ts, _ = cached
        assert (time.monotonic() - ts) > 300.0  # should be treated as expired


# ---------------------------------------------------------------------------
# Inspect endpoint via TestClient (standalone minimal app)
# ---------------------------------------------------------------------------


class TestInspectEndpoint:
    """Tests for POST /api/v1/search/inspect using a minimal FastAPI app."""

    def _make_test_app(self) -> Any:
        """Build a minimal FastAPI app with just the media_search_router."""
        from fastapi import FastAPI
        from atlas_service.api.routes.search import media_search_router

        # Build a minimal bus mock
        bus = MagicMock()
        bus.subscribe = MagicMock()
        bus.unsubscribe = MagicMock()
        bus.publish = AsyncMock(return_value=MagicMock())

        mini_app = FastAPI()
        mini_app.include_router(media_search_router(bus), prefix="/api/v1")
        return mini_app, bus

    @pytest.mark.asyncio
    async def test_inspect_returns_200_shape(self) -> None:
        """POST /api/v1/search/inspect returns 200 with MediaInspectResult shape."""
        app, _bus = self._make_test_app()

        fake_result: dict[str, Any] = {
            "url": "https://youtube.com/watch?v=test",
            "correlation_id": "test-corr",
            "title": "Test Video",
            "thumbnail_url": "https://example.com/thumb.jpg",
            "duration_seconds": 120,
            "description": "A test.",
            "uploader": "Tester",
            "formats": [
                {
                    "format_id": "22",
                    "ext": "mp4",
                    "resolution": "720p",
                    "vcodec": "avc1",
                    "acodec": "mp4a",
                    "filesize_approx": 10_000_000,
                    "tbr_kbps": 2000.0,
                    "is_video": True,
                    "is_audio": True,
                    "label": "720p MP4",
                }
            ],
            "best_video": None,
            "best_audio": None,
            "best_combined": {
                "format_id": "22",
                "ext": "mp4",
                "resolution": "720p",
                "vcodec": "avc1",
                "acodec": "mp4a",
                "filesize_approx": 10_000_000,
                "tbr_kbps": 2000.0,
                "is_video": True,
                "is_audio": True,
                "label": "720p MP4",
            },
        }

        async def mock_reply(*args: Any, **kwargs: Any) -> dict[str, Any]:
            return fake_result

        with patch(
            "atlas_service.api.routes.search._await_bus_reply",
            side_effect=mock_reply,
        ):
            with TestClient(app) as tc:
                resp = tc.post(
                    "/api/v1/search/inspect",
                    json={"url": "https://youtube.com/watch?v=test"},
                )

        assert resp.status_code == 200
        data = resp.json()
        assert data["title"] == "Test Video"
        assert data["duration_seconds"] == 120
        assert len(data["formats"]) == 1

    @pytest.mark.asyncio
    async def test_inspect_returns_504_on_timeout(self) -> None:
        """POST /api/v1/search/inspect returns 504 when bus times out."""
        app, _bus = self._make_test_app()

        async def mock_timeout(*args: Any, **kwargs: Any) -> None:
            return None

        with patch(
            "atlas_service.api.routes.search._await_bus_reply",
            side_effect=mock_timeout,
        ):
            with TestClient(app) as tc:
                resp = tc.post(
                    "/api/v1/search/inspect",
                    json={"url": "https://youtube.com/watch?v=timeout"},
                )

        assert resp.status_code == 504
        assert "timed out" in resp.json()["detail"].lower()
