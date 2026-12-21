"""Phase 2 engine adapter tests: yt-dlp and aria2."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from my_engine.engine import EngineRequest, TransferStatus
from my_engine.registry import EngineRegistry, _url_engine_hint

# ---------------------------------------------------------------------------
# Engine registry URL hint analysis
# ---------------------------------------------------------------------------


def test_url_hint_youtube() -> None:
    assert _url_engine_hint("https://www.youtube.com/watch?v=abc") == "yt-dlp"


def test_url_hint_youtu_be() -> None:
    assert _url_engine_hint("https://youtu.be/abc123") == "yt-dlp"


def test_url_hint_vimeo() -> None:
    assert _url_engine_hint("https://vimeo.com/123456") == "yt-dlp"


def test_url_hint_torrent() -> None:
    assert _url_engine_hint("http://tracker.example.com/file.torrent") == "aria2"


def test_url_hint_large_file_zip() -> None:
    assert _url_engine_hint("https://example.com/archive.zip") == "aria2"


def test_url_hint_large_file_exe() -> None:
    assert _url_engine_hint("https://example.com/setup.exe") == "aria2"


def test_url_hint_plain_http_no_hint() -> None:
    assert _url_engine_hint("http://127.0.0.1:8080/file.txt") is None


def test_url_hint_plain_http_bin_no_hint() -> None:
    assert _url_engine_hint("http://example.com/data.bin") is None


# ---------------------------------------------------------------------------
# EngineRegistry URL-aware selection
# ---------------------------------------------------------------------------


def test_registry_selects_ytdlp_for_youtube_url() -> None:
    registry = EngineRegistry(selection_order=("my-dl", "http"))
    mock_ytdlp = MagicMock()
    mock_ytdlp.name = "yt-dlp"
    mock_ytdlp.available = True
    mock_http = MagicMock()
    mock_http.name = "http"
    mock_http.available = True
    registry.register(mock_ytdlp)
    registry.register(mock_http)

    result = registry.select("auto", url="https://www.youtube.com/watch?v=xyz")
    assert result.name == "yt-dlp"


def test_registry_falls_back_to_http_for_loopback_url() -> None:
    registry = EngineRegistry(selection_order=("my-dl", "http"))
    mock_ytdlp = MagicMock()
    mock_ytdlp.name = "yt-dlp"
    mock_ytdlp.available = False
    mock_http = MagicMock()
    mock_http.name = "http"
    mock_http.available = True
    registry.register(mock_ytdlp)
    registry.register(mock_http)

    result = registry.select("auto", url="http://127.0.0.1:9000/file.bin")
    assert result.name == "http"


def test_registry_explicit_preference_ignores_url() -> None:
    registry = EngineRegistry()
    mock_http = MagicMock()
    mock_http.name = "http"
    mock_http.available = True
    registry.register(mock_http)

    result = registry.select("http", url="https://www.youtube.com/watch?v=xyz")
    assert result.name == "http"


# ---------------------------------------------------------------------------
# YtDlpEngine
# ---------------------------------------------------------------------------


def test_ytdlp_engine_name() -> None:
    from my_engine.ytdlp_engine import YtDlpEngine
    engine = YtDlpEngine()
    assert engine.name == "yt-dlp"


def test_ytdlp_engine_available_when_package_present() -> None:
    from my_engine.ytdlp_engine import YTDLP_AVAILABLE, YtDlpEngine
    engine = YtDlpEngine()
    assert engine.available == YTDLP_AVAILABLE


@pytest.mark.asyncio
async def test_ytdlp_engine_unavailable_returns_failed() -> None:
    from my_engine.ytdlp_engine import YtDlpEngine
    engine = YtDlpEngine()
    with patch("my_engine.ytdlp_engine.YTDLP_AVAILABLE", False):
        req = EngineRequest(
            download_id="dl1",
            url="https://www.youtube.com/watch?v=abc",
            destination=Path("/tmp/video.mp4"),
        )
        result = await engine.download(req)
    assert result.status == TransferStatus.FAILED
    assert result.error is not None
    assert "not installed" in result.error


def test_ytdlp_format_opts_best() -> None:
    from my_engine.ytdlp_engine import _format_opts
    opts = _format_opts("best")
    assert "format" in opts


def test_ytdlp_format_opts_audio_only() -> None:
    from my_engine.ytdlp_engine import _format_opts
    opts = _format_opts("audio-only")
    assert "postprocessors" in opts


def test_ytdlp_format_opts_resolution() -> None:
    from my_engine.ytdlp_engine import _format_opts
    opts = _format_opts("720p")
    assert "720" in opts["format"]


def test_ytdlp_format_opts_none_gives_best() -> None:
    from my_engine.ytdlp_engine import _format_opts
    opts = _format_opts(None)
    assert "bestvideo" in opts["format"]


# ---------------------------------------------------------------------------
# Aria2Engine
# ---------------------------------------------------------------------------


def test_aria2_engine_name() -> None:
    from my_engine.aria2_engine import Aria2Engine
    engine = Aria2Engine()
    assert engine.name == "aria2"


def test_aria2_engine_unavailable_when_no_executable() -> None:
    from my_engine.aria2_engine import Aria2Engine
    with patch("my_engine.aria2_engine.shutil.which", return_value=None):
        engine = Aria2Engine()
        assert engine.available is False


@pytest.mark.asyncio
async def test_aria2_engine_no_executable_returns_failed() -> None:
    from my_engine.aria2_engine import Aria2Engine
    with patch("my_engine.aria2_engine.shutil.which", return_value=None):
        engine = Aria2Engine()
        req = EngineRequest(
            download_id="dl1",
            url="http://example.com/file.bin",
            destination=Path("/tmp/file.bin"),
        )
        result = await engine.download(req)
    assert result.status == TransferStatus.FAILED
    assert result.error is not None
    assert "aria2c" in result.error


def test_aria2_parse_size() -> None:
    from my_engine.aria2_engine import _parse_size
    assert _parse_size("1024B") == 1024
    assert _parse_size("1KiB") == 1024
    assert _parse_size("2MiB") == 2 * 1024 * 1024
    assert _parse_size("1GiB") == 1024 ** 3


# ---------------------------------------------------------------------------
# Phase 2 API endpoint coverage
# ---------------------------------------------------------------------------


def test_downloads_list_with_status_filter(client: object, authorized_headers: object) -> None:
    from fastapi.testclient import TestClient
    assert isinstance(client, TestClient)
    assert isinstance(authorized_headers, dict)

    response = client.get(
        "/api/v1/downloads?status=pending",
        headers=authorized_headers,
    )
    assert response.status_code == 200
    assert isinstance(response.json(), list)


def test_downloads_list_pagination(client: object, authorized_headers: object) -> None:
    from fastapi.testclient import TestClient
    assert isinstance(client, TestClient)
    assert isinstance(authorized_headers, dict)

    response = client.get(
        "/api/v1/downloads?limit=5&offset=0",
        headers=authorized_headers,
    )
    assert response.status_code == 200


def test_create_download_with_priority(
    client: object,
    authorized_headers: object,
    loopback_server: object,
    tmp_path: Path,
) -> None:
    from fastapi.testclient import TestClient

    from tests.support import LoopbackUrls
    assert isinstance(client, TestClient)
    assert isinstance(authorized_headers, dict)
    assert isinstance(loopback_server, LoopbackUrls)

    client.put(
        "/api/v1/settings",
        headers=authorized_headers,
        json={"download_directory": str(tmp_path), "organize_by_category": False},
    )
    response = client.post(
        "/api/v1/downloads",
        headers=authorized_headers,
        json={"url": loopback_server.fast, "priority": "high"},
    )
    assert response.status_code == 201
    data = response.json()
    assert data["priority"] == "high"


def test_create_download_with_format_option(
    client: object,
    authorized_headers: object,
    loopback_server: object,
    tmp_path: Path,
) -> None:
    from fastapi.testclient import TestClient

    from tests.support import LoopbackUrls
    assert isinstance(client, TestClient)
    assert isinstance(authorized_headers, dict)
    assert isinstance(loopback_server, LoopbackUrls)

    client.put(
        "/api/v1/settings",
        headers=authorized_headers,
        json={"download_directory": str(tmp_path), "organize_by_category": False},
    )
    response = client.post(
        "/api/v1/downloads",
        headers=authorized_headers,
        json={"url": loopback_server.fast, "format_option": "audio-only"},
    )
    assert response.status_code == 201
    data = response.json()
    assert data["format_option"] == "audio-only"


def test_cancel_download(
    client: object,
    authorized_headers: object,
    loopback_server: object,
    tmp_path: Path,
) -> None:
    from fastapi.testclient import TestClient

    from tests.support import LoopbackUrls
    assert isinstance(client, TestClient)
    assert isinstance(authorized_headers, dict)
    assert isinstance(loopback_server, LoopbackUrls)

    client.put(
        "/api/v1/settings",
        headers=authorized_headers,
        json={"download_directory": str(tmp_path), "organize_by_category": False},
    )
    created = client.post(
        "/api/v1/downloads",
        headers=authorized_headers,
        json={"url": loopback_server.slow},
    )
    download_id = created.json()["download_id"]
    response = client.post(
        f"/api/v1/downloads/{download_id}/cancel",
        headers=authorized_headers,
    )
    assert response.status_code == 200


def test_progress_endpoint(
    client: object,
    authorized_headers: object,
    loopback_server: object,
    tmp_path: Path,
) -> None:
    from fastapi.testclient import TestClient

    from tests.support import LoopbackUrls
    assert isinstance(client, TestClient)
    assert isinstance(authorized_headers, dict)
    assert isinstance(loopback_server, LoopbackUrls)

    client.put(
        "/api/v1/settings",
        headers=authorized_headers,
        json={"download_directory": str(tmp_path), "organize_by_category": False},
    )
    created = client.post(
        "/api/v1/downloads",
        headers=authorized_headers,
        json={"url": loopback_server.fast},
    )
    download_id = created.json()["download_id"]
    response = client.get(
        f"/api/v1/downloads/{download_id}/progress",
        headers=authorized_headers,
    )
    assert response.status_code == 200
    data = response.json()
    assert "received_bytes" in data
    assert "speed_bytes_per_second" in data
    assert "eta_seconds" in data


def test_engines_report_capabilities(client: object, authorized_headers: object) -> None:
    from fastapi.testclient import TestClient
    assert isinstance(client, TestClient)
    assert isinstance(authorized_headers, dict)

    response = client.get("/api/v1/engines", headers=authorized_headers)
    assert response.status_code == 200
    engines = {e["name"]: e for e in response.json()}
    assert "capabilities" in engines["http"]
    assert "http" in engines["http"]["capabilities"]
    assert "capabilities" in engines["yt-dlp"]
    assert "media_sites" in engines["yt-dlp"]["capabilities"]


def test_settings_bandwidth_limits(client: object, authorized_headers: object) -> None:
    from fastapi.testclient import TestClient
    assert isinstance(client, TestClient)
    assert isinstance(authorized_headers, dict)

    response = client.put(
        "/api/v1/settings",
        headers=authorized_headers,
        json={"global_speed_limit_bytes": 1_000_000, "per_download_speed_limit_bytes": 500_000},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["global_speed_limit_bytes"] == 1_000_000
    assert data["per_download_speed_limit_bytes"] == 500_000


def test_settings_max_retries(client: object, authorized_headers: object) -> None:
    from fastapi.testclient import TestClient
    assert isinstance(client, TestClient)
    assert isinstance(authorized_headers, dict)

    response = client.put(
        "/api/v1/settings",
        headers=authorized_headers,
        json={"max_retries": 5},
    )
    assert response.status_code == 200
    assert response.json()["max_retries"] == 5
