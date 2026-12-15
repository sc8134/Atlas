"""Unit coverage for domain entities, settings, and the descriptor file."""

from __future__ import annotations

from pathlib import Path

from atlas_service.domain.downloads import Download, DownloadStatus, suggested_filename
from atlas_service.domain.settings import AppSettings, EnginePreference, SettingsUpdate
from atlas_service.infrastructure.descriptor import (
    ServiceDescriptor,
    read_descriptor,
    remove_descriptor,
    write_descriptor,
)


def _download(status: DownloadStatus = DownloadStatus.PENDING) -> Download:
    download = Download.create(
        download_id="abc",
        url="http://atlas.test/media/video.mp4",
        destination=Path("C:/downloads/video.mp4"),
    )
    download.status = status
    return download


def test_suggested_filename_uses_the_url_path() -> None:
    assert suggested_filename("http://atlas.test/files/Ubuntu%2024.04.iso") == "Ubuntu-24.04.iso"


def test_suggested_filename_falls_back_to_a_stable_digest() -> None:
    first = suggested_filename("http://atlas.test/")
    second = suggested_filename("http://atlas.test/")

    assert first.startswith("atlas-")
    assert first == second


def test_download_lifecycle_transitions() -> None:
    download = _download()

    download.mark_downloading("http")
    assert download.status is DownloadStatus.DOWNLOADING
    assert download.engine_name == "http"

    download.apply_progress(120, 240)
    assert download.received_bytes == 120
    assert download.total_bytes == 240

    download.mark_failed("connection reset")
    assert download.error == "connection reset"

    download.mark_completed()
    assert download.status is DownloadStatus.COMPLETED
    assert download.filename == "video.mp4"


def test_settings_merge_keeps_unset_fields() -> None:
    settings = AppSettings(download_directory=Path("C:/Downloads"))

    updated = settings.model_copy(
        update=SettingsUpdate(max_concurrent_downloads=5).model_dump(exclude_unset=True)
    )

    assert updated.max_concurrent_downloads == 5
    assert updated.preferred_engine is EnginePreference.AUTO
    assert updated.download_directory == Path("C:/Downloads")


def test_descriptor_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "state" / "service.json"
    descriptor = ServiceDescriptor(port=8123, token="token", pid=42, started_at="2025-09-12")

    write_descriptor(path, descriptor)

    assert read_descriptor(path) == descriptor

    remove_descriptor(path)

    assert read_descriptor(path) is None


def test_descriptor_reader_ignores_corrupt_files(tmp_path: Path) -> None:
    path = tmp_path / "service.json"
    path.write_text("{not json", encoding="utf-8")

    assert read_descriptor(path) is None
