"""Storage manager: organises downloads into category folders."""

from __future__ import annotations

import shutil
from pathlib import Path

from atlas_service.domain.storage import destination_in
from atlas_service.logging_setup import get_logger

logger = get_logger("storage_manager")


class StorageManager:
    """Manages the filesystem layout for downloaded files."""

    def __init__(self, base_directory: Path, organize_by_category: bool = True) -> None:
        self._base = base_directory
        self._organize = organize_by_category

    def destination_for(self, filename: str) -> Path:
        """Return the full path where this file should be saved."""
        if self._organize:
            return destination_in(self._base, filename)
        return self._base / filename

    def resolve_unique(self, path: Path) -> Path:
        """Resolve a collision by appending a counter to the stem."""
        if not path.exists():
            return path
        stem = path.stem
        suffix = path.suffix
        parent = path.parent
        counter = 1
        while True:
            candidate = parent / f"{stem} ({counter}){suffix}"
            if not candidate.exists():
                return candidate
            counter += 1

    def is_duplicate(self, filename: str, expected_size: int | None) -> Path | None:
        """Return an existing file path when a duplicate is found, else None."""
        candidate = self.destination_for(filename)
        if not candidate.exists():
            return None
        if expected_size is None:
            return candidate
        if candidate.stat().st_size == expected_size:
            return candidate
        return None

    def cleanup_partial(self, path: Path) -> None:
        """Delete the artifacts a cancelled or failed attempt left behind."""
        partial = path.with_name(f"{path.name}.part")
        if partial.exists():
            partial.unlink()
            logger.debug("removed partial file %s", partial)
        chunks_dir = path.parent / f".{path.name}.chunks"
        if chunks_dir.is_dir():
            for entry in chunks_dir.iterdir():
                try:
                    entry.unlink()
                except OSError:
                    pass
            try:
                chunks_dir.rmdir()
            except OSError:
                pass
            logger.debug("removed chunk directory %s", chunks_dir)
        if path.exists():
            path.unlink()
            logger.debug("removed failed file %s", path)

    def ensure_category_dirs(self) -> None:
        """Create all category subdirectories under the base directory."""
        from atlas_service.domain.storage import CATEGORY_EXTENSIONS, DEFAULT_CATEGORY

        categories = list(CATEGORY_EXTENSIONS.keys()) + [DEFAULT_CATEGORY]
        for category in categories:
            (self._base / category).mkdir(parents=True, exist_ok=True)

    def move_to_final(self, source: Path, destination: Path) -> Path:
        """Move the downloaded file from its temp location to its final destination."""
        destination.parent.mkdir(parents=True, exist_ok=True)
        final = self.resolve_unique(destination)
        shutil.move(str(source), str(final))
        logger.debug("moved %s -> %s", source, final)
        return final
