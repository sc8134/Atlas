"""Registry that owns engine selection for the download router."""

from __future__ import annotations

from collections.abc import Sequence
from urllib.parse import urlparse

from my_engine.engine import DownloadEngine

TORRENT_EXTENSIONS: frozenset[str] = frozenset({".torrent"})
LARGE_FILE_EXTENSIONS: frozenset[str] = frozenset(
    {".zip", ".tar", ".gz", ".7z", ".rar", ".iso", ".exe", ".msi", ".dmg", ".pkg",
     ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx"}
)

MEDIA_HOSTNAMES: frozenset[str] = frozenset(
    {
        "youtube.com",
        "www.youtube.com",
        "youtu.be",
        "m.youtube.com",
        "vimeo.com",
        "www.vimeo.com",
        "dailymotion.com",
        "www.dailymotion.com",
        "twitch.tv",
        "www.twitch.tv",
        "soundcloud.com",
        "www.soundcloud.com",
        "twitter.com",
        "www.twitter.com",
        "x.com",
        "www.x.com",
        "instagram.com",
        "www.instagram.com",
        "tiktok.com",
        "www.tiktok.com",
        "reddit.com",
        "www.reddit.com",
        "facebook.com",
        "www.facebook.com",
        "bilibili.com",
        "www.bilibili.com",
    }
)


class EngineSelectionError(RuntimeError):
    """Raised when no engine satisfies a selection request."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def _url_engine_hint(url: str) -> str | None:
    """Analyse a URL and return the preferred engine name, or None for auto."""
    try:
        parsed = urlparse(url)
    except Exception:
        return None
    hostname = parsed.hostname or ""
    path = parsed.path.lower()
    if hostname in MEDIA_HOSTNAMES:
        return "yt-dlp"
    for ext in TORRENT_EXTENSIONS:
        if path.endswith(ext):
            return "aria2"
    for ext in LARGE_FILE_EXTENSIONS:
        if path.endswith(ext):
            return "aria2"
    return None


class EngineRegistry:
    """Keeps the installed engines and answers selection queries."""

    def __init__(
        self,
        selection_order: Sequence[str] = ("my-dl", "http"),
    ) -> None:
        self._engines: dict[str, DownloadEngine] = {}
        self._selection_order = tuple(selection_order)

    def register(self, engine: DownloadEngine) -> None:
        """Make an engine eligible for selection."""
        self._engines[engine.name] = engine

    def engine(self, name: str) -> DownloadEngine:
        """Return a registered engine by name, or raise."""
        engine = self._engines.get(name)
        if engine is None:
            raise EngineSelectionError(f"engine '{name}' is not registered")
        return engine

    def names(self) -> list[str]:
        """Registered engine identifiers in registration order."""
        return list(self._engines)

    def available(self) -> list[DownloadEngine]:
        """Engines that can run on this machine right now."""
        return [engine for engine in self._engines.values() if engine.available]

    def describe(self) -> list[tuple[str, bool]]:
        """Availability snapshot for every registered engine."""
        return [(engine.name, engine.available) for engine in self._engines.values()]

    def select(self, preference: str = "auto", url: str = "") -> DownloadEngine:
        """Pick an engine, honouring an explicit preference when given.

        When preference is 'auto', URL analysis runs first to pick yt-dlp for
        media sites or aria2 for large files and torrents. If the URL-preferred
        engine is not available, the selection order fallback applies.
        """
        if preference != "auto":
            engine = self._engines.get(preference)
            if engine is None:
                raise EngineSelectionError(f"engine '{preference}' is not registered")
            if not engine.available:
                raise EngineSelectionError(f"engine '{preference}' is not available")
            return engine

        if url:
            hint = _url_engine_hint(url)
            if hint is not None:
                candidate = self._engines.get(hint)
                if candidate is not None and candidate.available:
                    return candidate

        for name in self._selection_order:
            engine = self._engines.get(name)
            if engine is not None and engine.available:
                return engine
        raise EngineSelectionError("no download engine is available on this machine")
