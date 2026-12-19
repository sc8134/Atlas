"""First-run dependency bootstrapper.

On startup this module checks whether ffmpeg, ffprobe, and aria2c are available.
If any are missing it attempts to provision them from two sources:

1. Bundled binaries inside the frozen exe (aria2c is always bundled).
2. GitHub releases downloaded silently into the data_directory/bin/ folder
   (ffmpeg and ffprobe, Windows x64 only).

All paths resolved here are stored back into the service settings so the
engines pick them up without any user action.
"""

from __future__ import annotations

import logging
import os
import shutil
import stat
import sys
import zipfile
from pathlib import Path
from urllib.request import urlretrieve

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# GitHub release download manifests
# ---------------------------------------------------------------------------

FFMPEG_VERSION = "7.1"
FFMPEG_DOWNLOAD_URL = (
    "https://github.com/GyanD/codexffmpeg/releases/download/"
    f"{FFMPEG_VERSION}/ffmpeg-{FFMPEG_VERSION}-essentials_build.zip"
)
FFMPEG_EXE_PATH_IN_ZIP = f"ffmpeg-{FFMPEG_VERSION}-essentials_build/bin/ffmpeg.exe"
FFPROBE_EXE_PATH_IN_ZIP = f"ffmpeg-{FFMPEG_VERSION}-essentials_build/bin/ffprobe.exe"

# aria2c is bundled inside the frozen exe under "vendor/aria2c.exe"
ARIA2C_BUNDLED_NAME = "aria2c.exe"


def _bundled_path(relative: str) -> Path | None:
    """Return path to a file bundled inside the frozen exe, or None."""
    base = getattr(sys, "_MEIPASS", None)
    if base is None:
        # Development: look in vendor/ at repo root
        repo_root = Path(__file__).resolve().parents[4]
        candidate = repo_root / "vendor" / "aria2" / relative
        return candidate if candidate.is_file() else None
    candidate = Path(base) / "vendor" / relative
    return candidate if candidate.is_file() else None


def _make_executable(path: Path) -> None:
    path.chmod(path.stat().st_mode | stat.S_IEXEC | stat.S_IXGRP | stat.S_IXOTH)


def _ensure_aria2c(bin_dir: Path) -> str | None:
    """Return path to aria2c, extracting from bundle when needed."""
    # Already on PATH?
    on_path = shutil.which("aria2c")
    if on_path:
        return on_path

    # Already extracted to our bin dir?
    local = bin_dir / "aria2c.exe"
    if local.is_file():
        return str(local)

    # Extract from bundle
    bundled = _bundled_path(ARIA2C_BUNDLED_NAME)
    if bundled:
        bin_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(str(bundled), str(local))
        _make_executable(local)
        logger.info("aria2c extracted to %s", local)
        return str(local)

    logger.warning("aria2c not available and not bundled")
    return None


def _download_with_progress(url: str, dest: Path) -> None:
    """Download url to dest, logging progress every 10 MB."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    last_logged = 0

    def _hook(block: int, block_size: int, total: int) -> None:
        nonlocal last_logged
        downloaded = block * block_size
        if total > 0 and downloaded - last_logged >= 10 * 1024 * 1024:
            pct = min(100, int(downloaded / total * 100))
            logger.info("downloading %s ... %d%%", url.split("/")[-1], pct)
            last_logged = downloaded

    urlretrieve(url, str(dest), reporthook=_hook)


def _ensure_ffmpeg(bin_dir: Path) -> tuple[str | None, str | None]:
    """Return (ffmpeg_path, ffprobe_path), downloading if necessary."""
    ffmpeg_local = bin_dir / "ffmpeg.exe"
    ffprobe_local = bin_dir / "ffprobe.exe"

    if ffmpeg_local.is_file() and ffprobe_local.is_file():
        return str(ffmpeg_local), str(ffprobe_local)

    # On PATH already?
    ff_path = shutil.which("ffmpeg")
    ffprobe_path = shutil.which("ffprobe")
    if ff_path and ffprobe_path:
        return ff_path, ffprobe_path

    # Only attempt download on Windows x64
    if sys.platform != "win32":
        logger.info("ffmpeg auto-download is only supported on Windows")
        return ff_path, ffprobe_path

    zip_path = bin_dir / "ffmpeg_download.zip"
    logger.info("ffmpeg not found, downloading essentials build (~80 MB)...")
    try:
        _download_with_progress(FFMPEG_DOWNLOAD_URL, zip_path)
        with zipfile.ZipFile(str(zip_path)) as zf:
            # Extract only the two exe files
            for member, dest in (
                (FFMPEG_EXE_PATH_IN_ZIP, ffmpeg_local),
                (FFPROBE_EXE_PATH_IN_ZIP, ffprobe_local),
            ):
                with zf.open(member) as src, open(str(dest), "wb") as out:
                    shutil.copyfileobj(src, out)
                _make_executable(dest)
        zip_path.unlink(missing_ok=True)
        logger.info("ffmpeg provisioned at %s", ffmpeg_local)
        return str(ffmpeg_local), str(ffprobe_local)
    except Exception as exc:
        logger.warning("ffmpeg auto-download failed: %s", exc)
        zip_path.unlink(missing_ok=True)
        return shutil.which("ffmpeg"), shutil.which("ffprobe")


class DependencyPaths:
    """Resolved paths for each optional engine binary."""

    def __init__(
        self,
        aria2c: str | None,
        ffmpeg: str | None,
        ffprobe: str | None,
    ) -> None:
        self.aria2c = aria2c
        self.ffmpeg = ffmpeg
        self.ffprobe = ffprobe

    def __repr__(self) -> str:
        return (
            f"DependencyPaths(aria2c={self.aria2c!r}, "
            f"ffmpeg={self.ffmpeg!r}, ffprobe={self.ffprobe!r})"
        )


def bootstrap(data_directory: Path) -> DependencyPaths:
    """Provision all optional engine binaries and return their resolved paths.

    Safe to call every startup — skips already-provisioned binaries.
    """
    bin_dir = data_directory / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)

    # Extend PATH so engines discovered by shutil.which pick up our bin dir
    current_path = os.environ.get("PATH", "")
    if str(bin_dir) not in current_path:
        os.environ["PATH"] = f"{bin_dir}{os.pathsep}{current_path}"

    aria2c_path = _ensure_aria2c(bin_dir)
    ffmpeg_path, ffprobe_path = _ensure_ffmpeg(bin_dir)

    paths = DependencyPaths(
        aria2c=aria2c_path,
        ffmpeg=ffmpeg_path,
        ffprobe=ffprobe_path,
    )
    logger.info("dependency bootstrap complete: %s", paths)
    return paths
