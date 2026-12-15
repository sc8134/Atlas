"""Registry that owns engine selection for the download router."""

from __future__ import annotations

from collections.abc import Sequence

from my_engine.engine import DownloadEngine


class EngineSelectionError(RuntimeError):
    """Raised when no engine satisfies a selection request."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class EngineRegistry:
    """Keeps the installed engines and answers selection queries."""

    def __init__(self, selection_order: Sequence[str] = ("my-dl", "http")) -> None:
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

    def select(self, preference: str = "auto") -> DownloadEngine:
        """Pick an engine, honouring an explicit preference when given.

        A concrete preference must name a registered engine that is available.
        The automatic fallback walks the configured selection order and picks
        the first engine that is installed.
        """
        if preference != "auto":
            engine = self._engines.get(preference)
            if engine is None:
                raise EngineSelectionError(f"engine '{preference}' is not registered")
            if not engine.available:
                raise EngineSelectionError(f"engine '{preference}' is not available")
            return engine
        for name in self._selection_order:
            engine = self._engines.get(name)
            if engine is not None and engine.available:
                return engine
        raise EngineSelectionError("no download engine is available on this machine")
