"""ModelManager: state machine for local LLM download, load, and readiness.

States
------
not_downloaded -> downloading -> loading -> ready
                              -> failed
not_downloaded -> failed  (on download error)
ready -> failed  (on load error; model file is deleted for clean re-download)
"""

from __future__ import annotations

import asyncio
import logging
import threading
import urllib.request
from enum import StrEnum
from pathlib import Path

logger = logging.getLogger(__name__)


class ModelState(StrEnum):
    """Life-cycle states of the local model file and runtime."""

    NOT_DOWNLOADED = "not_downloaded"
    DOWNLOADING = "downloading"
    LOADING = "loading"
    READY = "ready"
    FAILED = "failed"


class ModelManager:
    """Manages download, load, and readiness of a GGUF model file.

    Thread-safe. All public async methods are safe to call from the event loop.
    """

    def __init__(
        self,
        model_path: Path,
        download_url: str,
    ) -> None:
        self._model_path = model_path
        self._download_url = download_url
        self._lock = threading.Lock()

        self.current_state: ModelState = (
            ModelState.NOT_DOWNLOADED
            if not model_path.exists()
            else ModelState.NOT_DOWNLOADED  # will be verified on load
        )
        self.download_progress_percent: float = 0.0
        self.error_message: str | None = None

        # Treat partial files as not downloaded.
        self._partial_path = model_path.with_suffix(model_path.suffix + ".part")

        model_path.parent.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def is_ready(self) -> bool:
        """Return True when the model is loaded and ready for inference."""
        return self.current_state == ModelState.READY

    async def download_model(self) -> None:
        """Start downloading the model in the background (idempotent).

        Resumes from a partial file if one already exists.
        """
        with self._lock:
            if self.current_state in (
                ModelState.DOWNLOADING,
                ModelState.LOADING,
                ModelState.READY,
            ):
                return
            self.current_state = ModelState.DOWNLOADING
            self.download_progress_percent = 0.0
            self.error_message = None

        asyncio.create_task(self._do_download())

    async def load_model(self) -> None:
        """Load the model from disk into memory with a 60-second timeout.

        If the file is missing, transitions to NOT_DOWNLOADED.
        If loading raises an exception and the file exists, the corrupted
        file is deleted and state is reset to NOT_DOWNLOADED so the next
        call to download_model() will re-download cleanly.
        """
        with self._lock:
            if self.current_state == ModelState.READY:
                return
            if not self._model_path.exists():
                self.current_state = ModelState.NOT_DOWNLOADED
                return
            if self.current_state == ModelState.LOADING:
                # Already in progress; still check the file each time.
                pass
            self.current_state = ModelState.LOADING
            self.error_message = None

        try:
            load_coro = asyncio.to_thread(self._init_model)
            await asyncio.wait_for(load_coro, timeout=60.0)
            with self._lock:
                self.current_state = ModelState.READY
            logger.info("Model loaded and ready: %s", self._model_path)
        except TimeoutError:
            logger.error("Model load timed out after 60 s: %s", self._model_path)
            with self._lock:
                self.current_state = ModelState.FAILED
                self.error_message = "load timeout"
        except Exception as exc:
            logger.error("Model load failed: %s", exc)
            # Corrupted file detection: delete and reset for re-download.
            if self._model_path.exists():
                try:
                    self._model_path.unlink()
                    logger.info(
                        "Deleted potentially corrupted model file: %s", self._model_path
                    )
                except OSError as rm_exc:
                    logger.warning("Could not delete model file: %s", rm_exc)
            with self._lock:
                self.current_state = ModelState.NOT_DOWNLOADED
                self.error_message = str(exc)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    async def _do_download(self) -> None:
        try:
            await asyncio.to_thread(self._download_with_resume)
        except Exception as exc:
            logger.error("Model download failed: %s", exc)
            with self._lock:
                self.current_state = ModelState.FAILED
                self.error_message = f"Download failed: {exc}"
            return

        await self.load_model()

    def _download_with_resume(self) -> None:
        """Download the model, resuming from an existing partial file."""
        start_offset = 0
        if self._partial_path.exists():
            start_offset = self._partial_path.stat().st_size
            logger.info(
                "Resuming download from byte %d: %s", start_offset, self._download_url
            )

        req = urllib.request.Request(self._download_url)
        if start_offset > 0:
            req.add_header("Range", f"bytes={start_offset}-")

        last_logged = 0

        with urllib.request.urlopen(req, timeout=30) as resp:
            total_from_header = int(resp.headers.get("Content-Length", 0) or 0)
            # Content-Length in a Range response is the remaining bytes.
            total = start_offset + total_from_header if total_from_header else 0

            mode = "ab" if start_offset > 0 else "wb"
            downloaded = start_offset
            with self._partial_path.open(mode) as fh:
                while True:
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    fh.write(chunk)
                    downloaded += len(chunk)
                    if total > 0:
                        pct = min(100.0, downloaded / total * 100.0)
                        self.download_progress_percent = pct
                    if downloaded - last_logged >= 50 * 1024 * 1024:
                        logger.info(
                            "Model download %.0f%%", self.download_progress_percent
                        )
                        last_logged = downloaded

        self._partial_path.rename(self._model_path)
        self.download_progress_percent = 100.0
        logger.info("Model download complete: %s", self._model_path)

    def _init_model(self) -> None:
        """Blocking model initialisation (run via asyncio.to_thread)."""
        try:
            from llama_cpp import Llama  # noqa: PLC0415
        except ImportError as exc:
            raise RuntimeError(
                "llama-cpp-python is not installed. Run: pip install llama-cpp-python"
            ) from exc
        # Keep a reference on the instance for callers that need raw access.
        self._llm = Llama(  # type: ignore[attr-defined]
            model_path=str(self._model_path),
            n_ctx=2048,
            n_threads=4,
            verbose=False,
        )
