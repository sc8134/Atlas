"""TinyLLMProvider: Qwen2.5-0.5B-Instruct Q4_K_M GGUF via llama-cpp-python.

Role in the hybrid AI architecture
----------------------------------
Tier 2 of the 3-tier routing stack:

  Tier 1  NLP classifier (sklearn, instant) -> confident known intents
  Tier 2  TinyLLMProvider (this module, ~400 MB) -> edge-case phrasing
  Tier 3  Groq cloud API (Llama 3.3 70B) -> complex reasoning

The tiny model handles the messages the classifier misses without loading
the full Phi-4 Mini model. It is a drop-in sibling of LocalLLMProvider:
same constructor shape, same ``status_info``/``ensure_ready``/``chat``
surface, same lazy download pattern (nothing is fetched until a Tier 2
reply is first needed or POST /api/v1/ai/model-start style triggers run).
"""

from __future__ import annotations

import asyncio
import logging
import os
import threading
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.request import urlretrieve

from atlas_ai.llm.aria2_download_manager import (
    Aria2cDownloadManager,
    DownloadState,
)
from atlas_ai.llm.provider import (
    _DEFAULT_ARIA2C_PATH,
    LLMStatus,
    _build_system_prompt,
)

if TYPE_CHECKING:
    from atlas_ai.knowledge.store import KnowledgeStore

logger = logging.getLogger(__name__)

TINY_MODEL_FILENAME = "qwen2.5-0.5b-instruct-q4_k_m.gguf"
TINY_MODEL_DOWNLOAD_URL = (
    "https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/"
    "resolve/main/qwen2.5-0.5b-instruct-q4_k_m.gguf"
)
# Approximate download size surfaced in status replies while fetching.
TINY_MODEL_SIZE_MB = 400.0


def default_tiny_models_dir() -> Path:
    """Directory holding the tiny model: %APPDATA%\\Atlas\\models."""
    base = os.environ.get("APPDATA") or str(Path.home())
    return Path(base) / "Atlas" / "models"


class TinyLLMProvider:
    """Manages the local Qwen2.5-0.5B GGUF model for Tier 2 replies.

    Same interface as :class:`atlas_ai.llm.provider.LocalLLMProvider` so the
    chat endpoint can treat both as interchangeable providers. Thread-safe;
    the model loads once and is reused across all requests.
    """

    def __init__(
        self,
        models_dir: Path | None = None,
        model_filename: str = TINY_MODEL_FILENAME,
        download_url: str = TINY_MODEL_DOWNLOAD_URL,
        n_ctx: int = 2048,
        n_threads: int = 4,
        knowledge: KnowledgeStore | None = None,
        aria2c_path: Path | None = None,
        enable_bt_seeding: bool = False,
    ) -> None:
        self._models_dir = models_dir or default_tiny_models_dir()
        self._model_filename = model_filename
        self._download_url = download_url
        self._n_ctx = n_ctx
        self._n_threads = n_threads

        self._model_path = self._models_dir / model_filename
        self._system_prompt = _build_system_prompt(knowledge)
        self._llm: Any = None
        self._status = LLMStatus.NOT_DOWNLOADED
        self._error: str | None = None
        self._download_progress: float = 0.0
        self._lock = threading.Lock()

        self._models_dir.mkdir(parents=True, exist_ok=True)
        # Do NOT set LOADING here — ensure_ready() will detect the file and
        # spawn the load task. Setting LOADING in __init__ without a running
        # task causes ensure_ready() to return early and the model never loads.

        resolved_aria2c = aria2c_path or Path(
            os.environ.get("ATLAS_ARIA2C_PATH", str(_DEFAULT_ARIA2C_PATH))
        )
        self._aria2c_manager: Aria2cDownloadManager | None = None
        if resolved_aria2c.is_file():
            self._aria2c_manager = Aria2cDownloadManager(
                model_path=self._model_path,
                download_url=self._download_url,
                aria2c_path=resolved_aria2c,
                enable_bt_seeding=enable_bt_seeding,
            )

    def start_bt_seeding(self) -> None:
        """Opt-in seeding of the downloaded tiny model; logs instead of raising."""
        if self._aria2c_manager is None:
            logger.warning(
                "BitTorrent seeding unavailable: aria2c not present for %s",
                self._model_path,
            )
            return
        try:
            # The toggle may have been turned on after this provider was
            # built, so refresh the opt-in flag before spawning the seeder.
            self._aria2c_manager.set_seeding_enabled(True)
            self._aria2c_manager.start_seeding()
        except Exception as exc:  # pragma: no cover - defensive
            logger.warning("BitTorrent seeding failed for %s: %s", self._model_path, exc)

    def stop_bt_seeding(self) -> None:
        """Stop seeding when the user turns the toggle off; never raises."""
        if self._aria2c_manager is None:
            return
        try:
            self._aria2c_manager.stop_seeding()
        except Exception as exc:  # pragma: no cover - defensive
            logger.warning(
                "BitTorrent seeding stop failed for %s: %s", self._model_path, exc
            )

    def bt_seed_magnet(self) -> str | None:
        """Magnet URI of this provider's generated swarm, when one exists."""
        if self._aria2c_manager is None:
            return None
        try:
            return self._aria2c_manager.magnet_link()
        except Exception:  # pragma: no cover - defensive
            return None

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def status_info(self) -> dict[str, object]:
        """Return current provider state for the status endpoint."""
        if self._aria2c_manager is not None:
            prog = self._aria2c_manager.get_progress()
            state_map = {
                DownloadState.NOT_STARTED: LLMStatus.NOT_DOWNLOADED,
                DownloadState.DOWNLOADING: LLMStatus.DOWNLOADING,
                DownloadState.READY: LLMStatus.READY,
                DownloadState.ERROR: LLMStatus.ERROR,
            }
            with self._lock:
                llm_status = self._status
            if llm_status in (LLMStatus.LOADING, LLMStatus.READY, LLMStatus.ERROR):
                reported_status = llm_status
            else:
                reported_status = state_map.get(prog.state, LLMStatus.NOT_DOWNLOADED)
            return {
                "status": reported_status.value,
                "model": self._model_filename,
                "model_path": str(self._model_path),
                "ready": reported_status == LLMStatus.READY,
                "download_progress": round(prog.progress_pct, 1),
                "downloaded_mb": round(prog.downloaded_mb, 2),
                "total_mb": round(prog.total_mb, 2),
                "speed_mbps": round(prog.speed_mbps, 3),
                "eta_seconds": prog.eta_seconds,
                "error": prog.error_message if prog.state == DownloadState.ERROR else self._error,
                "groq_available": False,
                "bt_seed_magnet": self.bt_seed_magnet(),
            }
        return {
            "status": self._status.value,
            "model": self._model_filename,
            "model_path": str(self._model_path),
            "ready": self._status == LLMStatus.READY,
            "download_progress": round(self._download_progress, 1),
            "downloaded_mb": 0.0,
            "total_mb": 0.0,
            "speed_mbps": 0.0,
            "eta_seconds": 0,
            "error": self._error,
            "groq_available": False,
            "bt_seed_magnet": None,
        }

    async def ensure_ready(self, allow_download: bool = True) -> None:
        """Trigger download + load in background. Idempotent.

        With ``allow_download=False`` the tiny model is only loaded when the
        file is already on disk, so startup never starts a download.
        """
        if os.environ.get("ATLAS_DISABLE_LLM_DOWNLOAD"):
            with self._lock:
                if self._status is LLMStatus.NOT_DOWNLOADED:
                    self._status = LLMStatus.DISABLED
            return
        with self._lock:
            if self._status in (
                LLMStatus.READY, LLMStatus.DOWNLOADING, LLMStatus.LOADING
            ):
                return
        if not self._model_path.is_file():
            if not allow_download:
                return
            if self._aria2c_manager is not None:
                await self._aria2c_manager.ensure_started()
                asyncio.create_task(self._wait_for_aria2c_then_load())
            else:
                asyncio.create_task(self._download_and_load())
        else:
            asyncio.create_task(self._load_model())

    async def chat(
        self,
        messages: list[dict[str, str]],
        max_tokens: int = 512,
        temperature: float = 0.7,
    ) -> str:
        """Generate a Tier 2 reply with the tiny local model.

        Returns a human-readable string in all cases, including status
        messages while the ~400 MB model downloads or loads, so callers can
        always hand something useful back to the user.
        """
        if self._status == LLMStatus.NOT_DOWNLOADED:
            # Route the first download through ensure_ready so the aria2c
            # manager is used whenever it is available; /ai/tiny/status then
            # reports live progress instead of staying on "Not installed".
            asyncio.create_task(self.ensure_ready())
            return (
                f"I'm downloading the tiny AI model for the first time "
                f"(~{TINY_MODEL_SIZE_MB:.0f} MB). Atlas works normally while "
                "this happens -- try again in a minute."
            )

        if self._status == LLMStatus.DISABLED:
            return "The tiny AI model is disabled on this machine."

        if self._status == LLMStatus.DOWNLOADING:
            return (
                f"Still downloading the tiny AI model "
                f"({self._download_progress:.0f}% complete). "
                "Please try again shortly."
            )

        if self._status == LLMStatus.LOADING:
            return (
                "Loading the tiny AI model into memory. "
                "Please try again in a few seconds."
            )

        if self._status == LLMStatus.ERROR:
            return (
                f"The tiny AI model failed to load ({self._error}). "
                "You can still use Atlas for downloads and media."
            )

        if self._llm is None:
            return "The tiny AI model is not available right now."

        return await asyncio.to_thread(
            self._run_inference, messages, max_tokens, temperature
        )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    async def _wait_for_aria2c_then_load(self) -> None:
        assert self._aria2c_manager is not None
        with self._lock:
            self._status = LLMStatus.DOWNLOADING
            self._download_progress = 0.0

        while True:
            await asyncio.sleep(1.0)
            prog = self._aria2c_manager.get_progress()
            with self._lock:
                self._download_progress = prog.progress_pct
            if prog.state == DownloadState.READY:
                break
            if prog.state == DownloadState.ERROR:
                with self._lock:
                    self._status = LLMStatus.ERROR
                    self._error = prog.error_message or "aria2c download failed"
                return

        await self._load_model()

    async def _download_and_load(self) -> None:
        with self._lock:
            if self._status == LLMStatus.DOWNLOADING:
                return
            self._status = LLMStatus.DOWNLOADING
            self._download_progress = 0.0

        logger.info("starting tiny model download: %s", self._download_url)
        try:
            await asyncio.to_thread(self._download_model)
        except Exception as exc:
            logger.error("tiny model download failed: %s", exc)
            with self._lock:
                self._status = LLMStatus.ERROR
                self._error = f"Download failed: {exc}"
            return

        await self._load_model()

    def _download_model(self) -> None:
        tmp = self._model_path.with_suffix(".part")
        last_logged = 0

        def _hook(block: int, block_size: int, total: int) -> None:
            nonlocal last_logged
            downloaded = block * block_size
            if total > 0:
                pct = min(100.0, downloaded / total * 100.0)
                self._download_progress = pct
                if downloaded - last_logged >= 25 * 1024 * 1024:
                    logger.info("tiny model download %.0f%%", pct)
                    last_logged = downloaded

        urlretrieve(self._download_url, str(tmp), reporthook=_hook)
        tmp.rename(self._model_path)
        self._download_progress = 100.0
        logger.info("tiny model download complete: %s", self._model_path)

    async def _load_model(self) -> None:
        with self._lock:
            if self._status == LLMStatus.READY:
                return
            self._status = LLMStatus.LOADING

        logger.info("loading tiny model: %s", self._model_path)
        try:
            llm = await asyncio.to_thread(self._init_llm)
            with self._lock:
                self._llm = llm
                self._status = LLMStatus.READY
            logger.info("tiny model ready")
        except Exception as exc:
            logger.error("tiny model load failed: %s", exc)
            with self._lock:
                self._status = LLMStatus.ERROR
                self._error = str(exc)

    def _init_llm(self) -> Any:
        try:
            from llama_cpp import Llama  # noqa: PLC0415
        except ImportError as exc:
            raise RuntimeError(
                "llama-cpp-python is not installed. "
                "Run: pip install llama-cpp-python"
            ) from exc
        try:
            return Llama(
                model_path=str(self._model_path),
                n_ctx=self._n_ctx,
                n_threads=self._n_threads,
                verbose=False,
            )
        except OSError as exc:
            err_str = str(exc)
            if any(code in err_str for code in ("8", "107341795", "1455", "14")):
                raise RuntimeError(
                    f"Not enough memory to load AI model ({self._model_path.name}). "
                    "Close other applications to free up RAM and try again."
                ) from exc
            raise

    def _run_inference(
        self,
        messages: list[dict[str, str]],
        max_tokens: int,
        temperature: float,
    ) -> str:
        has_system = any(m.get("role") == "system" for m in messages)
        if has_system:
            full_messages: list[dict[str, str]] = list(messages)
        else:
            full_messages = [{"role": "system", "content": self._system_prompt}]
            for m in messages:
                if m.get("role") != "system":
                    full_messages.append(m)

        try:
            response = self._llm.create_chat_completion(
                messages=full_messages,
                max_tokens=max_tokens,
                temperature=temperature,
                stop=["<|im_end|>"],
            )
            content = response["choices"][0]["message"]["content"]
            return str(content).strip()
        except Exception as exc:
            logger.error("tiny model inference failed: %s", exc)
            return f"I encountered an error: {exc}"
