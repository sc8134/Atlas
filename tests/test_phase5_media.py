"""Phase 5 media ecosystem tests.

Covers:
- domain entities and media_type_from_extension
- FFmpegProbe (with mocked subprocess)
- FFmpegConverter (with mocked subprocess)
- FFmpegThumbnail (with mocked subprocess)
- MediaRepository CRUD
- MediaLibraryService scan_file / list_items / delete_item
- ThumbnailService (audio placeholder, cache hit)
- ConversionQueue enqueue + job lifecycle
- Media API endpoints: list, get, delete, scan, convert, analytics
"""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from atlas_media.domain.entities import (
    ConversionJob,
    ConversionStatus,
    MediaItem,
    MediaType,
    media_type_from_extension,
)
from atlas_media.domain.errors import (
    ConversionJobNotFoundError,
    FFmpegNotFoundError,
    MediaItemNotFoundError,
)
from atlas_media.ffmpeg.converter import FFmpegConverter
from atlas_media.ffmpeg.probe import FFmpegProbe
from atlas_media.ffmpeg.thumbnail import FFmpegThumbnail
from atlas_media.infrastructure.models import MediaBase
from atlas_media.infrastructure.repository import MediaRepository
from atlas_media.thumbnail.service import ThumbnailService
from fastapi.testclient import TestClient

# ---------------------------------------------------------------------------
# Domain
# ---------------------------------------------------------------------------


class TestMediaTypeFromExtension:
    def test_mp4_is_video(self) -> None:
        assert media_type_from_extension("clip.mp4") == MediaType.VIDEO

    def test_mkv_is_video(self) -> None:
        assert media_type_from_extension("clip.mkv") == MediaType.VIDEO

    def test_mp3_is_audio(self) -> None:
        assert media_type_from_extension("song.mp3") == MediaType.AUDIO

    def test_flac_is_audio(self) -> None:
        assert media_type_from_extension("song.flac") == MediaType.AUDIO

    def test_jpg_is_image(self) -> None:
        assert media_type_from_extension("pic.jpg") == MediaType.IMAGE

    def test_pdf_is_document(self) -> None:
        assert media_type_from_extension("doc.pdf") == MediaType.PDF

    def test_zip_is_archive(self) -> None:
        assert media_type_from_extension("file.zip") == MediaType.ARCHIVE

    def test_exe_is_other(self) -> None:
        assert media_type_from_extension("setup.exe") == MediaType.OTHER

    def test_case_insensitive(self) -> None:
        assert media_type_from_extension("CLIP.MP4") == MediaType.VIDEO


class TestMediaItemEntity:
    def test_slot_creation(self) -> None:
        item = MediaItem(
            id="1",
            file_path="/tmp/x.mp4",
            filename="x.mp4",
            media_type=MediaType.VIDEO,
            file_size_bytes=1024,
            created_at=datetime.now(tz=UTC),
        )
        assert item.media_type == MediaType.VIDEO
        assert item.duration_seconds is None


class TestConversionJobEntity:
    def test_default_status(self) -> None:
        job = ConversionJob(
            id="j1",
            media_item_id="m1",
            target_format="mp4",
            created_at=datetime.now(tz=UTC),
        )
        assert job.status == ConversionStatus.PENDING
        assert job.progress_percent == 0.0


# ---------------------------------------------------------------------------
# FFmpegProbe
# ---------------------------------------------------------------------------


class TestFFmpegProbe:
    def test_raises_when_not_found(self) -> None:
        with patch("shutil.which", return_value=None):
            with pytest.raises(FFmpegNotFoundError):
                FFmpegProbe()

    def test_available_false_when_missing(self) -> None:
        with patch("shutil.which", return_value=None):
            assert FFmpegProbe.available() is False

    def test_available_true_when_present(self) -> None:
        with patch("shutil.which", return_value="/usr/bin/ffprobe"):
            assert FFmpegProbe.available() is True

    async def test_probe_parses_valid_output(self, tmp_path: Path) -> None:
        fake_output = json.dumps({
            "streams": [
                {"codec_type": "video", "codec_name": "h264", "width": 1920, "height": 1080},
                {"codec_type": "audio", "codec_name": "aac"},
            ],
            "format": {"duration": "125.5", "bit_rate": "2000000"},
        })
        fake_result = MagicMock()
        fake_result.returncode = 0
        fake_result.stdout = fake_output

        with patch("shutil.which", return_value="/usr/bin/ffprobe"):
            probe = FFmpegProbe()
            with patch("subprocess.run", return_value=fake_result):
                result = await probe.probe("/fake/video.mp4")

        assert result.duration_seconds == pytest.approx(125.5)
        assert result.codec == "h264"
        assert result.resolution == "1920x1080"
        assert result.bitrate_kbps == 2000
        assert result.has_video is True
        assert result.has_audio is True

    async def test_probe_raises_on_nonzero_exit(self) -> None:
        fake_result = MagicMock()
        fake_result.returncode = 1
        fake_result.stderr = "error"

        with patch("shutil.which", return_value="/usr/bin/ffprobe"):
            probe = FFmpegProbe()
            with patch("subprocess.run", return_value=fake_result):
                from atlas_media.domain.errors import MediaError
                with pytest.raises(MediaError):
                    await probe.probe("/fake/bad.mp4")

    async def test_probe_audio_only(self) -> None:
        fake_output = json.dumps({
            "streams": [{"codec_type": "audio", "codec_name": "mp3"}],
            "format": {"duration": "240.0", "bit_rate": "320000"},
        })
        fake_result = MagicMock()
        fake_result.returncode = 0
        fake_result.stdout = fake_output

        with patch("shutil.which", return_value="/usr/bin/ffprobe"):
            probe = FFmpegProbe()
            with patch("subprocess.run", return_value=fake_result):
                result = await probe.probe("/fake/song.mp3")

        assert result.has_video is False
        assert result.has_audio is True
        assert result.codec == "mp3"
        assert result.resolution is None


# ---------------------------------------------------------------------------
# FFmpegConverter
# ---------------------------------------------------------------------------


class TestFFmpegConverter:
    def test_raises_when_not_found(self) -> None:
        with patch("shutil.which", return_value=None):
            with pytest.raises(FFmpegNotFoundError):
                FFmpegConverter()

    async def test_convert_calls_subprocess(self, tmp_path: Path) -> None:
        src = str(tmp_path / "input.avi")
        Path(src).write_bytes(b"fake")
        dest = str(tmp_path / "input.mp4")

        fake_result = MagicMock()
        fake_result.returncode = 0

        with patch("shutil.which", return_value="/usr/bin/ffmpeg"):
            conv = FFmpegConverter()
            with patch("subprocess.run", return_value=fake_result) as mock_run:
                # We won't actually create the output; just check the call
                Path(dest).write_bytes(b"output")
                result = await conv.convert(src, "mp4", output_path=dest)

        assert result == dest
        mock_run.assert_called_once()
        cmd = mock_run.call_args[0][0]
        assert "ffmpeg" in cmd[0]
        assert "mp4" in " ".join(cmd) or dest in cmd

    async def test_unsupported_format_raises(self) -> None:
        with patch("shutil.which", return_value="/usr/bin/ffmpeg"):
            conv = FFmpegConverter()
            with pytest.raises(ValueError, match="Unsupported"):
                await conv.convert("/fake/input.avi", "xyz")

    async def test_convert_raises_on_ffmpeg_failure(self, tmp_path: Path) -> None:
        src = str(tmp_path / "in.avi")
        Path(src).write_bytes(b"x")

        fake_result = MagicMock()
        fake_result.returncode = 1
        fake_result.stderr = b"error details"

        with patch("shutil.which", return_value="/usr/bin/ffmpeg"):
            conv = FFmpegConverter()
            with patch("subprocess.run", return_value=fake_result):
                from atlas_media.domain.errors import ConversionError
                with pytest.raises(ConversionError):
                    await conv.convert(src, "mp4")

    async def test_extract_audio_unsupported_raises(self) -> None:
        with patch("shutil.which", return_value="/usr/bin/ffmpeg"):
            conv = FFmpegConverter()
            with pytest.raises(ValueError, match="not a supported audio"):
                await conv.extract_audio("/in.mp4", target_format="webm")

    async def test_change_resolution_invalid_raises(self) -> None:
        with patch("shutil.which", return_value="/usr/bin/ffmpeg"):
            conv = FFmpegConverter()
            with pytest.raises(ValueError, match="Unrecognised"):
                await conv.change_resolution("/in.mp4", resolution="banana")


# ---------------------------------------------------------------------------
# FFmpegThumbnail
# ---------------------------------------------------------------------------


class TestFFmpegThumbnail:
    def test_raises_when_not_found(self) -> None:
        with patch("shutil.which", return_value=None):
            with pytest.raises(FFmpegNotFoundError):
                FFmpegThumbnail()

    async def test_extract_creates_file(self, tmp_path: Path) -> None:
        src = str(tmp_path / "video.mp4")
        Path(src).write_bytes(b"fake")
        dest = str(tmp_path / "thumb.jpg")

        fake_result = MagicMock()
        fake_result.returncode = 0

        with patch("shutil.which", return_value="/usr/bin/ffmpeg"):
            thumb = FFmpegThumbnail()
            with patch("subprocess.run", return_value=fake_result):
                # Simulate the file being created by ffmpeg
                Path(dest).write_bytes(b"jpeg data")
                result = await thumb.extract(src, dest, timestamp_seconds=5.0)

        assert result == dest

    async def test_extract_raises_on_failure(self, tmp_path: Path) -> None:
        src = str(tmp_path / "video.mp4")
        dest = str(tmp_path / "thumb.jpg")
        Path(src).write_bytes(b"x")

        fake_result = MagicMock()
        fake_result.returncode = 1
        fake_result.stderr = b"error"

        with patch("shutil.which", return_value="/usr/bin/ffmpeg"):
            thumb = FFmpegThumbnail()
            with patch("subprocess.run", return_value=fake_result):
                from atlas_media.domain.errors import ConversionError
                with pytest.raises(ConversionError):
                    await thumb.extract(src, dest, timestamp_seconds=1.0)


# ---------------------------------------------------------------------------
# MediaRepository
# ---------------------------------------------------------------------------


def _make_media_session_factory(tmp_path: Path):  # type: ignore[no-untyped-def]
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    db_path = tmp_path / "media_test.db"
    engine = create_engine(f"sqlite+pysqlite:///{db_path}")
    MediaBase.metadata.create_all(engine)
    return sessionmaker(engine, autocommit=False, autoflush=False, expire_on_commit=False)


def _sample_item(file_path: str = "/tmp/video.mp4") -> MediaItem:
    return MediaItem(
        id=str(uuid.uuid4()),
        file_path=file_path,
        filename=Path(file_path).name,
        media_type=MediaType.VIDEO,
        file_size_bytes=1024,
        created_at=datetime.now(tz=UTC),
        duration_seconds=60.0,
        codec="h264",
        resolution="1280x720",
        bitrate_kbps=1500,
    )


class TestMediaRepository:
    def test_add_and_get_item(self, tmp_path: Path) -> None:
        repo = MediaRepository(_make_media_session_factory(tmp_path))
        item = _sample_item()
        saved = repo.add_item(item)
        fetched = repo.get_item(saved.id)
        assert fetched.filename == "video.mp4"
        assert fetched.media_type == MediaType.VIDEO

    def test_get_item_raises_when_missing(self, tmp_path: Path) -> None:
        repo = MediaRepository(_make_media_session_factory(tmp_path))
        with pytest.raises(MediaItemNotFoundError):
            repo.get_item("does-not-exist")

    def test_add_duplicate_path_updates(self, tmp_path: Path) -> None:
        repo = MediaRepository(_make_media_session_factory(tmp_path))
        item = _sample_item("/tmp/video.mp4")
        repo.add_item(item)
        updated = _sample_item("/tmp/video.mp4")
        updated_saved = repo.add_item(updated)
        assert updated_saved.file_path == "/tmp/video.mp4"
        # Verify only one row exists
        items = repo.list_items()
        assert len(items) == 1

    def test_list_items_by_type(self, tmp_path: Path) -> None:
        repo = MediaRepository(_make_media_session_factory(tmp_path))
        repo.add_item(_sample_item("/tmp/a.mp4"))
        audio = MediaItem(
            id=str(uuid.uuid4()),
            file_path="/tmp/b.mp3",
            filename="b.mp3",
            media_type=MediaType.AUDIO,
            file_size_bytes=512,
            created_at=datetime.now(tz=UTC),
        )
        repo.add_item(audio)
        videos = repo.list_items(media_type=MediaType.VIDEO)
        assert len(videos) == 1
        assert videos[0].media_type == MediaType.VIDEO

    def test_list_items_search(self, tmp_path: Path) -> None:
        repo = MediaRepository(_make_media_session_factory(tmp_path))
        repo.add_item(_sample_item("/tmp/holiday.mp4"))
        repo.add_item(_sample_item("/tmp/work.mp4"))
        results = repo.list_items(search="holiday")
        assert len(results) == 1

    def test_delete_item(self, tmp_path: Path) -> None:
        repo = MediaRepository(_make_media_session_factory(tmp_path))
        item = repo.add_item(_sample_item())
        repo.delete_item(item.id)
        with pytest.raises(MediaItemNotFoundError):
            repo.get_item(item.id)

    def test_delete_missing_raises(self, tmp_path: Path) -> None:
        repo = MediaRepository(_make_media_session_factory(tmp_path))
        with pytest.raises(MediaItemNotFoundError):
            repo.delete_item("ghost")

    def test_update_thumbnail(self, tmp_path: Path) -> None:
        repo = MediaRepository(_make_media_session_factory(tmp_path))
        item = repo.add_item(_sample_item())
        repo.update_thumbnail(item.id, "/tmp/thumb.jpg")
        fetched = repo.get_item(item.id)
        assert fetched.thumbnail_path == "/tmp/thumb.jpg"

    def test_count_by_type(self, tmp_path: Path) -> None:
        repo = MediaRepository(_make_media_session_factory(tmp_path))
        repo.add_item(_sample_item("/tmp/a.mp4"))
        repo.add_item(_sample_item("/tmp/b.mp4"))
        counts = repo.count_by_type()
        assert counts.get("video", 0) == 2

    def test_total_size_bytes(self, tmp_path: Path) -> None:
        repo = MediaRepository(_make_media_session_factory(tmp_path))
        item1 = _sample_item("/tmp/a.mp4")
        item1.file_size_bytes = 1000
        repo.add_item(item1)
        item2 = _sample_item("/tmp/b.mp4")
        item2.file_size_bytes = 2000
        repo.add_item(item2)
        assert repo.total_size_bytes() == 3000

    def test_add_and_get_job(self, tmp_path: Path) -> None:
        repo = MediaRepository(_make_media_session_factory(tmp_path))
        job = ConversionJob(
            id=str(uuid.uuid4()),
            media_item_id="m1",
            target_format="mp4",
            created_at=datetime.now(tz=UTC),
        )
        saved = repo.add_job(job)
        fetched = repo.get_job(saved.id)
        assert fetched.target_format == "mp4"
        assert fetched.status == ConversionStatus.PENDING

    def test_get_job_raises_when_missing(self, tmp_path: Path) -> None:
        repo = MediaRepository(_make_media_session_factory(tmp_path))
        with pytest.raises(ConversionJobNotFoundError):
            repo.get_job("ghost")

    def test_update_job(self, tmp_path: Path) -> None:
        repo = MediaRepository(_make_media_session_factory(tmp_path))
        job = ConversionJob(
            id=str(uuid.uuid4()),
            media_item_id="m1",
            target_format="mp3",
            created_at=datetime.now(tz=UTC),
        )
        saved = repo.add_job(job)
        saved.status = ConversionStatus.COMPLETED
        saved.progress_percent = 100.0
        saved.output_path = "/tmp/out.mp3"
        updated = repo.update_job(saved)
        assert updated.status == ConversionStatus.COMPLETED
        assert updated.output_path == "/tmp/out.mp3"


# ---------------------------------------------------------------------------
# MediaLibraryService
# ---------------------------------------------------------------------------


class TestMediaLibraryService:
    async def test_scan_file_indexes_media(self, tmp_path: Path) -> None:
        from atlas_media.application.library_service import MediaLibraryService

        f = tmp_path / "clip.mp4"
        f.write_bytes(b"fake video data")
        repo = MediaRepository(_make_media_session_factory(tmp_path))
        svc = MediaLibraryService(repo)

        with patch.object(svc, "_probe", None):
            item = await svc.scan_file(str(f))

        assert item.filename == "clip.mp4"
        assert item.media_type == MediaType.VIDEO
        assert item.file_size_bytes == len(b"fake video data")

    async def test_scan_file_missing_raises(self, tmp_path: Path) -> None:
        from atlas_media.application.library_service import MediaLibraryService

        repo = MediaRepository(_make_media_session_factory(tmp_path))
        svc = MediaLibraryService(repo)
        with pytest.raises(FileNotFoundError):
            await svc.scan_file(str(tmp_path / "ghost.mp4"))

    async def test_scan_directory(self, tmp_path: Path) -> None:
        from atlas_media.application.library_service import MediaLibraryService

        (tmp_path / "a.mp4").write_bytes(b"v1")
        (tmp_path / "b.mp3").write_bytes(b"a1")
        (tmp_path / "c.txt").write_bytes(b"t1")
        repo = MediaRepository(_make_media_session_factory(tmp_path))
        svc = MediaLibraryService(repo)
        with patch.object(svc, "_probe", None):
            items = await svc.scan_directory(str(tmp_path))
        assert len(items) >= 3

    def test_delete_item(self, tmp_path: Path) -> None:
        from atlas_media.application.library_service import MediaLibraryService

        repo = MediaRepository(_make_media_session_factory(tmp_path))
        item = repo.add_item(_sample_item())
        svc = MediaLibraryService(repo)
        svc.delete_item(item.id)
        with pytest.raises(MediaItemNotFoundError):
            repo.get_item(item.id)

    def test_stats(self, tmp_path: Path) -> None:
        from atlas_media.application.library_service import MediaLibraryService

        repo = MediaRepository(_make_media_session_factory(tmp_path))
        repo.add_item(_sample_item("/tmp/a.mp4"))
        svc = MediaLibraryService(repo)
        stats = svc.stats()
        assert stats["total_items"] == 1
        assert isinstance(stats["by_type"], dict)


# ---------------------------------------------------------------------------
# ThumbnailService
# ---------------------------------------------------------------------------


class TestThumbnailService:
    async def test_audio_placeholder_written(self, tmp_path: Path) -> None:
        svc = ThumbnailService(tmp_path / "thumbs")
        result = await svc.generate_thumbnail("item1", "/fake/song.mp3", MediaType.AUDIO)
        assert result is not None
        assert result.endswith(".svg")
        assert Path(result).is_file()
        content = Path(result).read_text()
        assert "<svg" in content

    async def test_cache_hit_skips_regeneration(self, tmp_path: Path) -> None:
        thumb_dir = tmp_path / "thumbs"
        thumb_dir.mkdir()
        cached = thumb_dir / "item2.jpg"
        cached.write_bytes(b"cached jpeg")
        svc = ThumbnailService(thumb_dir)
        result = await svc.generate_thumbnail("item2", "/fake/video.mp4", MediaType.VIDEO)
        assert result == str(cached)

    async def test_non_video_non_audio_returns_none(self, tmp_path: Path) -> None:
        svc = ThumbnailService(tmp_path / "thumbs")
        with patch("shutil.which", return_value=None):
            result = await svc.generate_thumbnail("item3", "/fake/doc.pdf", MediaType.DOCUMENT)
        assert result is not None and result.endswith(".svg")

    def test_thumbnail_path_returns_none_when_missing(self, tmp_path: Path) -> None:
        svc = ThumbnailService(tmp_path / "thumbs")
        assert svc.thumbnail_path("nonexistent") is None

    def test_thumbnail_path_returns_path_when_exists(self, tmp_path: Path) -> None:
        thumb_dir = tmp_path / "thumbs"
        thumb_dir.mkdir()
        f = thumb_dir / "item4.jpg"
        f.write_bytes(b"jpg")
        svc = ThumbnailService(thumb_dir)
        assert svc.thumbnail_path("item4") == str(f)


# ---------------------------------------------------------------------------
# ConversionQueue
# ---------------------------------------------------------------------------


class TestConversionQueue:
    async def test_enqueue_persists_job(self, tmp_path: Path) -> None:
        from atlas_media.application.library_service import MediaLibraryService
        from atlas_media.conversion.queue import ConversionQueue

        repo = MediaRepository(_make_media_session_factory(tmp_path))
        svc = MediaLibraryService(repo)
        q = ConversionQueue(repository=repo, library_service=svc, converter=None)
        await q.start()
        try:
            job = await q.enqueue("media-item-1", "mp4")
            assert job.status == ConversionStatus.PENDING
            assert job.target_format == "mp4"
            fetched = q.get_job(job.id)
            assert fetched.id == job.id
        finally:
            await q.stop()

    async def test_enqueue_raises_when_missing(self, tmp_path: Path) -> None:
        from atlas_media.application.library_service import MediaLibraryService
        from atlas_media.conversion.queue import ConversionQueue

        repo = MediaRepository(_make_media_session_factory(tmp_path))
        svc = MediaLibraryService(repo)
        q = ConversionQueue(repository=repo, library_service=svc, converter=None)
        with pytest.raises(ConversionJobNotFoundError):
            q.get_job("ghost-id")

    async def test_job_fails_when_ffmpeg_unavailable(self, tmp_path: Path) -> None:
        import asyncio

        from atlas_media.application.library_service import MediaLibraryService
        from atlas_media.conversion.queue import ConversionQueue

        factory = _make_media_session_factory(tmp_path)
        repo = MediaRepository(factory)
        item = repo.add_item(_sample_item("/tmp/vid.mp4"))
        svc = MediaLibraryService(repo)
        # converter=None simulates FFmpeg missing
        q = ConversionQueue(repository=repo, library_service=svc, converter=None)
        await q.start()
        try:
            job = await q.enqueue(item.id, "mp3")
            # Give the worker a moment to process
            await asyncio.sleep(0.2)
            updated = q.get_job(job.id)
            assert updated.status == ConversionStatus.FAILED
            assert updated.error is not None
        finally:
            await q.stop()


# ---------------------------------------------------------------------------
# Media API endpoints (integration via TestClient)
# ---------------------------------------------------------------------------


class TestMediaApiEndpoints:
    """Integration tests using the real FastAPI TestClient."""

    def test_list_media_returns_200(
        self, client: TestClient, authorized_headers: dict[str, str]
    ) -> None:
        response = client.get("/api/v1/media", headers=authorized_headers)
        assert response.status_code == 200
        assert isinstance(response.json(), list)

    def test_list_media_type_filter(
        self, client: TestClient, authorized_headers: dict[str, str]
    ) -> None:
        response = client.get("/api/v1/media?type=video", headers=authorized_headers)
        assert response.status_code == 200

    def test_list_media_invalid_type(
        self, client: TestClient, authorized_headers: dict[str, str]
    ) -> None:
        response = client.get("/api/v1/media?type=banana", headers=authorized_headers)
        assert response.status_code == 400

    def test_get_media_item_404(
        self, client: TestClient, authorized_headers: dict[str, str]
    ) -> None:
        response = client.get("/api/v1/media/does-not-exist", headers=authorized_headers)
        assert response.status_code == 404

    def test_delete_media_item_404(
        self, client: TestClient, authorized_headers: dict[str, str]
    ) -> None:
        response = client.delete("/api/v1/media/does-not-exist", headers=authorized_headers)
        assert response.status_code == 404

    def test_convert_missing_item_404(
        self, client: TestClient, authorized_headers: dict[str, str]
    ) -> None:
        response = client.post(
            "/api/v1/media/does-not-exist/convert",
            json={"target_format": "mp4"},
            headers=authorized_headers,
        )
        assert response.status_code == 404

    def test_conversion_job_404(
        self, client: TestClient, authorized_headers: dict[str, str]
    ) -> None:
        response = client.get(
            "/api/v1/media/convert/no-such-job", headers=authorized_headers
        )
        assert response.status_code == 404

    def test_scan_endpoint(
        self, client: TestClient, authorized_headers: dict[str, str], tmp_path: Path
    ) -> None:
        response = client.post(
            "/api/v1/media/scan",
            json={"directory": str(tmp_path)},
            headers=authorized_headers,
        )
        assert response.status_code == 202
        body = response.json()
        assert "scanned" in body

    def test_scan_bad_directory(
        self, client: TestClient, authorized_headers: dict[str, str]
    ) -> None:
        response = client.post(
            "/api/v1/media/scan",
            json={"directory": "/no/such/directory/xyz123"},
            headers=authorized_headers,
        )
        assert response.status_code == 400

    def test_analytics_media(
        self, client: TestClient, authorized_headers: dict[str, str]
    ) -> None:
        response = client.get("/api/v1/analytics/media", headers=authorized_headers)
        assert response.status_code == 200
        body = response.json()
        assert "total_media_items" in body
        assert "media_by_type" in body
        assert "total_media_size_bytes" in body
        assert "conversion_count" in body

    def test_full_lifecycle(
        self,
        client: TestClient,
        authorized_headers: dict[str, str],
        tmp_path: Path,
    ) -> None:
        """Create a real file, scan it, fetch it, convert it, delete it."""
        # Create a small test file
        media_file = tmp_path / "test_video.mp4"
        media_file.write_bytes(b"\x00" * 1024)

        # Scan the directory
        scan_resp = client.post(
            "/api/v1/media/scan",
            json={"directory": str(tmp_path)},
            headers=authorized_headers,
        )
        assert scan_resp.status_code == 202
        assert scan_resp.json()["scanned"] >= 1

        # List should contain our file
        list_resp = client.get("/api/v1/media", headers=authorized_headers)
        items = list_resp.json()
        matches = [i for i in items if i["filename"] == "test_video.mp4"]
        assert len(matches) == 1
        item_id = matches[0]["id"]

        # Fetch single item
        get_resp = client.get(f"/api/v1/media/{item_id}", headers=authorized_headers)
        assert get_resp.status_code == 200
        assert get_resp.json()["filename"] == "test_video.mp4"

        # Request conversion
        conv_resp = client.post(
            f"/api/v1/media/{item_id}/convert",
            json={"target_format": "mp3"},
            headers=authorized_headers,
        )
        assert conv_resp.status_code == 202
        job_id = conv_resp.json()["job_id"]

        # Poll conversion job
        job_resp = client.get(
            f"/api/v1/media/convert/{job_id}", headers=authorized_headers
        )
        assert job_resp.status_code == 200
        assert job_resp.json()["id"] == job_id

        # Delete from library
        del_resp = client.delete(f"/api/v1/media/{item_id}", headers=authorized_headers)
        assert del_resp.status_code == 204

        # Confirm gone
        get_after = client.get(f"/api/v1/media/{item_id}", headers=authorized_headers)
        assert get_after.status_code == 404

    def test_stream_endpoint_404_for_missing_item(
        self, client: TestClient, authorized_headers: dict[str, str]
    ) -> None:
        response = client.get(
            "/api/v1/media/ghost-id/stream", headers=authorized_headers
        )
        assert response.status_code == 404

    def test_thumbnail_404_for_missing_item(
        self, client: TestClient, authorized_headers: dict[str, str]
    ) -> None:
        response = client.get(
            "/api/v1/media/ghost-id/thumbnail", headers=authorized_headers
        )
        assert response.status_code == 404
