"""SQLite backed implementations of the domain repository ports."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from atlas_service.domain.clock import utc_now
from atlas_service.domain.downloads import Download, DownloadPriority, DownloadStatus
from atlas_service.domain.errors import DownloadNotFoundError
from atlas_service.infrastructure.models import DownloadRow, SettingsRow

SETTINGS_DOCUMENT_KEY = "app"


class SqlDownloadRepository:
    """Download persistence on top of the downloads table."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def add(self, download: Download) -> None:
        with self._session_factory() as session:
            session.add(_row_from(download))
            session.commit()

    def get(self, download_id: str) -> Download:
        with self._session_factory() as session:
            row = session.get(DownloadRow, download_id)
            if row is None:
                raise DownloadNotFoundError(download_id)
            return _entity_from(row)

    def list_all(self) -> Sequence[Download]:
        with self._session_factory() as session:
            rows = session.scalars(select(DownloadRow).order_by(DownloadRow.created_at)).all()
            return [_entity_from(row) for row in rows]

    def save(self, download: Download) -> None:
        with self._session_factory() as session:
            row = session.get(DownloadRow, download.download_id)
            if row is None:
                raise DownloadNotFoundError(download.download_id)
            _apply_entity(row, download)
            session.commit()

    def delete(self, download_id: str) -> None:
        with self._session_factory() as session:
            row = session.get(DownloadRow, download_id)
            if row is None:
                raise DownloadNotFoundError(download_id)
            session.delete(row)
            session.commit()


class SqlSettingsRepository:
    """Settings document persistence on top of the app_settings table."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def load(self) -> Mapping[str, object]:
        with self._session_factory() as session:
            row = session.get(SettingsRow, SETTINGS_DOCUMENT_KEY)
            if row is None:
                return {}
            return dict(row.payload)

    def save(self, values: Mapping[str, object]) -> None:
        with self._session_factory() as session:
            row = session.get(SettingsRow, SETTINGS_DOCUMENT_KEY)
            if row is None:
                row = SettingsRow(
                    key=SETTINGS_DOCUMENT_KEY,
                    payload=dict(values),
                    updated_at=utc_now(),
                )
                session.add(row)
            else:
                row.payload = dict(values)
                row.updated_at = utc_now()
            session.commit()


def _row_from(download: Download) -> DownloadRow:
    row = DownloadRow(id=download.download_id)
    _apply_entity(row, download)
    return row


def _apply_entity(row: DownloadRow, download: Download) -> None:
    row.url = download.url
    row.destination = str(download.destination)
    row.status = download.status.value
    row.priority = download.priority.value
    row.engine_name = download.engine_name
    row.total_bytes = download.total_bytes
    row.received_bytes = download.received_bytes
    row.error = download.error
    row.created_at = download.created_at
    row.updated_at = download.updated_at
    row.speed_bytes_per_second = download.speed_bytes_per_second
    row.eta_seconds = download.eta_seconds
    row.checksum_sha256 = download.checksum_sha256
    row.checksum_md5 = download.checksum_md5
    row.format_option = download.format_option


def _entity_from(row: DownloadRow) -> Download:
    return Download(
        download_id=row.id,
        url=row.url,
        destination=Path(row.destination),
        status=DownloadStatus(row.status),
        priority=DownloadPriority(row.priority),
        engine_name=row.engine_name,
        total_bytes=row.total_bytes,
        received_bytes=row.received_bytes,
        error=row.error,
        created_at=row.created_at,
        updated_at=row.updated_at,
        speed_bytes_per_second=row.speed_bytes_per_second or 0.0,
        eta_seconds=row.eta_seconds,
        checksum_sha256=row.checksum_sha256,
        checksum_md5=row.checksum_md5,
        format_option=row.format_option,
    )
