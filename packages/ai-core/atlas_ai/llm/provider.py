"""LocalLLMProvider: manages a local GGUF model via llama-cpp-python.

Architecture
------------
LLM is PRIMARY. NLP dataset is the FALLBACK.

  User message
       |
       v
  Try LLM first (Phi-4 Mini with Atlas knowledge dataset in system prompt)
       |
       |-- LLM ready  --> natural fluent reply grounded in Atlas domain
       |
       +-- LLM not ready (downloading/loading/error)
                |
                v
           NLP Classifier + Rule Router (dataset fallback)
           Exchange is logged as training sample for future improvement

The system prompt is built from the loaded KnowledgeStore at startup so the
LLM knows all Atlas engine rules, site rules, error solutions and commands.
Its replies match Atlas tone and terminology exactly.

Download strategy
-----------------
If ARIA2C_PATH is set (pointing to vendor/aria2/aria2c.exe), the model is
downloaded via aria2c with --continue=true for full resume support and
real-time progress tracking (progress_pct, downloaded_mb, total_mb,
speed_mbps, eta_seconds).  Falls back to urllib.request.urlretrieve when
aria2c is unavailable.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import threading
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.request import urlretrieve

if TYPE_CHECKING:
    from atlas_ai.knowledge.store import KnowledgeStore

from atlas_ai.llm.aria2_download_manager import (
    Aria2cDownloadManager,
    DownloadState,
)

logger = logging.getLogger(__name__)

MODEL_FILENAME = "phi-4-mini-q4_k_s.gguf"
MODEL_DOWNLOAD_URL = (
    "https://huggingface.co/bartowski/microsoft_Phi-4-mini-instruct-GGUF/"
    "resolve/main/microsoft_Phi-4-mini-instruct-Q4_K_S.gguf"
)

# Default aria2c path; can be overridden via ATLAS_ARIA2C_PATH env var.
_DEFAULT_ARIA2C_PATH = Path(__file__).resolve().parents[6] / "vendor" / "aria2" / "aria2c.exe"

# The retired "llama3-70b-8192" id must not be hardcoded; allow overriding the
# Groq model through the environment so the free cloud fallback keeps working
# as Groq rotates its catalog.
GROQ_MODEL = os.environ.get("ATLAS_GROQ_MODEL", "llama-3.3-70b-versatile")

_BASE_SYSTEM_PROMPT = """\
You are Atlas AI, the intelligent assistant built into the Atlas download manager.

Your personality: concise, knowledgeable, helpful. You respond exactly like Atlas
would -- same domain, same terminology, same actions. Never break character.
Never suggest external tools, browsers, or other apps. Everything happens inside Atlas.

You can help with:
- Downloading files and media (YouTube, Vimeo, direct URLs, torrents)
- Managing the download queue (pause, resume, cancel, retry, clear)
- Media conversion and thumbnail extraction via FFmpeg
- Engine selection (yt-dlp, aria2, ffmpeg, http, my-dl)
- Troubleshooting download errors
- Explaining Atlas features and settings

When a user asks to download something, tell them what engine Atlas will use
and confirm. Keep replies short and direct -- 1-3 sentences unless detail is
specifically requested.
"""

_KNOWLEDGE_SECTION = """
--- Atlas Knowledge Base ---
{knowledge_text}
--- End Knowledge Base ---
"""


class LLMStatus(StrEnum):
    """Current state of the local LLM provider."""

    NOT_DOWNLOADED = "not_downloaded"
    DOWNLOADING = "downloading"
    LOADING = "loading"
    READY = "ready"
    ERROR = "error"
    DISABLED = "disabled"


def _build_system_prompt(knowledge: KnowledgeStore | None) -> str:
    """Build the system prompt injecting the Atlas knowledge dataset."""
    if knowledge is None:
        return _BASE_SYSTEM_PROMPT

    sections: list[str] = []

    engine_entries = [
        e for e in knowledge.entries  # noqa: SLF001
        if "engine_rules" in e.get("_source_file", "")
    ]
    if engine_entries:
        lines = ["Engine routing rules:"]
        for e in engine_entries:
            best = ", ".join(e.get("best_for", []))
            notes = e.get("notes", "")
            lines.append(f"  {e.get('engine', '?')}: best for {best}. {notes}")
        sections.append("\n".join(lines))

    site_entries = [
        e for e in knowledge.entries  # noqa: SLF001
        if "site_rules" in e.get("_source_file", "")
    ]
    if site_entries:
        lines = ["Site-specific rules:"]
        for e in site_entries[:10]:
            site = e.get("site") or e.get("domain") or e.get("id", "?")
            engine = e.get("preferred_engine", "yt-dlp")
            lines.append(f"  {site}: use {engine}")
        sections.append("\n".join(lines))

    error_entries = [
        e for e in knowledge.entries  # noqa: SLF001
        if "error_solutions" in e.get("_source_file", "")
    ]
    if error_entries:
        lines = ["Common error solutions:"]
        for e in error_entries[:8]:
            problem = e.get("problem") or e.get("error") or e.get("id", "?")
            solutions = e.get("solutions", [])
            if solutions:
                lines.append(f"  {problem}: {solutions[0]}")
        sections.append("\n".join(lines))

    opt_entries = [
        e for e in knowledge.entries  # noqa: SLF001
        if "optimization" in e.get("_source_file", "")
    ]
    if opt_entries:
        lines = ["Optimization policies:"]
        for e in opt_entries[:5]:
            name = e.get("policy") or e.get("id", "?")
            desc = e.get("description") or e.get("rule") or ""
            lines.append(f"  {name}: {desc}")
        sections.append("\n".join(lines))

    if not sections:
        return _BASE_SYSTEM_PROMPT

    knowledge_text = "\n\n".join(sections)
    return _BASE_SYSTEM_PROMPT + _KNOWLEDGE_SECTION.format(
        knowledge_text=knowledge_text
    )


class LocalLLMProvider:
    """Manages a local Phi-4 Mini GGUF model for Atlas AI conversational replies.

    The system prompt is built from the Atlas KnowledgeStore so replies stay
    domain-specific and match the same tone as the rule-based fallback.
    Thread-safe. The model loads once and is reused across all requests.
    """

    def __init__(
        self,
        models_dir: Path,
        model_filename: str = MODEL_FILENAME,
        download_url: str = MODEL_DOWNLOAD_URL,
        n_ctx: int = 2048,
        n_threads: int = 4,
        groq_api_key: str | None = None,
        knowledge: KnowledgeStore | None = None,
        aria2c_path: Path | None = None,
        enable_bt_seeding: bool = False,
    ) -> None:
        self._models_dir = models_dir
        self._model_filename = model_filename
        self._download_url = download_url
        self._n_ctx = n_ctx
        self._n_threads = n_threads
        self._groq_api_key = groq_api_key

        self._model_path = models_dir / model_filename
        self._system_prompt = _build_system_prompt(knowledge)
        self._llm: Any = None
        self._status = LLMStatus.NOT_DOWNLOADED
        self._error: str | None = None
        self._download_progress: float = 0.0
        self._lock = threading.Lock()

        models_dir.mkdir(parents=True, exist_ok=True)
        # Do NOT set LOADING here — ensure_ready() will detect the file and
        # spawn the load task. Setting LOADING in __init__ without a running
        # task causes ensure_ready() to return early and the model never loads.

        # Aria2c download manager (used when aria2c is available)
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
        """Opt-in seeding of the downloaded model; logs instead of raising."""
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
        # When aria2c manager is active, prefer its richer progress data.
        if self._aria2c_manager is not None:
            prog = self._aria2c_manager.get_progress()
            # Map aria2 DownloadState to LLMStatus for compatibility.
            state_map = {
                DownloadState.NOT_STARTED: LLMStatus.NOT_DOWNLOADED,
                DownloadState.DOWNLOADING: LLMStatus.DOWNLOADING,
                DownloadState.READY: LLMStatus.READY,
                DownloadState.ERROR: LLMStatus.ERROR,
            }
            # LLM loading/ready overrides the manager state once download done.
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
                "groq_available": bool(self._groq_api_key),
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
            "groq_available": bool(self._groq_api_key),
            "bt_seed_magnet": None,
        }

    async def ensure_ready(self, allow_download: bool = True) -> None:
        """Trigger download + load in background. Idempotent.

        With ``allow_download=False`` the model is only loaded when the file
        is already on disk; a missing model is left for the lazy trigger
        (POST /api/v1/ai/model-start) so startup never starts a download.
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
                # Use aria2c for download; monitor completion in background task.
                await self._aria2c_manager.ensure_started()
                asyncio.create_task(self._wait_for_aria2c_then_load())
            else:
                asyncio.create_task(self._download_and_load())
        else:
            asyncio.create_task(self._load_model())

    async def _wait_for_aria2c_then_load(self) -> None:
        """Poll the aria2c manager until download finishes, then load the model."""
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

    async def chat(
        self,
        messages: list[dict[str, str]],
        max_tokens: int = 512,
        temperature: float = 0.7,
    ) -> str:
        """Generate a reply using the local model or Groq fallback.

        Returns a human-readable string in all cases -- including status
        messages when the model is not yet ready (downloading, loading, etc.)
        so the caller always gets something useful.
        """
        if self._groq_api_key:
            try:
                return await asyncio.to_thread(
                    self._groq_chat, messages, max_tokens, temperature
                )
            except Exception as exc:
                logger.warning("Groq fallback failed: %s", exc)

        if self._status == LLMStatus.NOT_DOWNLOADED:
            asyncio.create_task(self._download_and_load())
            return (
                "I'm downloading the AI model for the first time (~2.3 GB). "
                "Atlas works normally while this happens. "
                "I'll be fully conversational once the download finishes -- "
                "try again in a few minutes."
            )

        if self._status == LLMStatus.DOWNLOADING:
            return (
                f"Still downloading the AI model "
                f"({self._download_progress:.0f}% complete). "
                "Please try again shortly."
            )

        if self._status == LLMStatus.LOADING:
            return (
                "Loading the AI model into memory. "
                "Please try again in a few seconds."
            )

        if self._status == LLMStatus.ERROR:
            return (
                f"The AI model failed to load ({self._error}). "
                "You can still use Atlas for downloads and media."
            )

        if self._llm is None:
            return "AI model is not available right now."

        return await asyncio.to_thread(
            self._run_inference, messages, max_tokens, temperature
        )

    # ------------------------------------------------------------------
    # Groq cloud fallback (Tier 3)
    # ------------------------------------------------------------------

    async def groq_chat(
        self,
        messages: list[dict[str, str]],
        max_tokens: int = 512,
        temperature: float = 0.7,
        api_key: str | None = None,
    ) -> str:
        """Run one Groq cloud completion; raises when no key is available.

        ``api_key`` overrides the stored key so callers can gate Tier 3
        escalation behind the ATLAS_GROQ_API_KEY setting themselves.
        """
        key = api_key or self._groq_api_key
        if not key:
            raise RuntimeError("Groq API key is not configured")
        return await asyncio.to_thread(
            self._groq_chat, messages, max_tokens, temperature, key
        )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    async def _download_and_load(self) -> None:
        with self._lock:
            if self._status == LLMStatus.DOWNLOADING:
                return
            self._status = LLMStatus.DOWNLOADING
            self._download_progress = 0.0

        logger.info("starting model download: %s", self._download_url)
        try:
            await asyncio.to_thread(self._download_model)
        except Exception as exc:
            logger.error("model download failed: %s", exc)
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
                if downloaded - last_logged >= 50 * 1024 * 1024:
                    logger.info("model download %.0f%%", pct)
                    last_logged = downloaded

        urlretrieve(self._download_url, str(tmp), reporthook=_hook)
        tmp.rename(self._model_path)
        self._download_progress = 100.0
        logger.info("model download complete: %s", self._model_path)

    async def _load_model(self) -> None:
        with self._lock:
            if self._status == LLMStatus.READY:
                return
            self._status = LLMStatus.LOADING

        logger.info("loading model: %s", self._model_path)
        try:
            llm = await asyncio.to_thread(self._init_llm)
            with self._lock:
                self._llm = llm
                self._status = LLMStatus.READY
            logger.info("model ready")
        except Exception as exc:
            logger.error("model load failed: %s", exc)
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
            # WinError 8 = not enough memory, WinError 107341795 = no system
            # resources. Both mean the system ran out of RAM to map the model.
            err_str = str(exc)
            if any(code in err_str for code in ("8", "107341795", "1455", "14")):
                raise RuntimeError(
                    f"Not enough memory to load AI model ({self._model_path.name}). "
                    "Close other applications to free up RAM (need ~2.5 GB free) "
                    "and try again."
                ) from exc
            raise

    def _run_inference(
        self,
        messages: list[dict[str, str]],
        max_tokens: int,
        temperature: float,
    ) -> str:
        # If the caller already provided a system message, honour it instead of
        # prepending the stored self._system_prompt (used for tool catalogue injection).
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
                stop=["<|end|>", "<|endoftext|>"],
            )
            content = response["choices"][0]["message"]["content"]
            return str(content).strip()
        except Exception as exc:
            logger.error("inference failed: %s", exc)
            return f"I encountered an error: {exc}"

    def _groq_chat(
        self,
        messages: list[dict[str, str]],
        max_tokens: int,
        temperature: float,
        api_key: str | None = None,
    ) -> str:
        """Groq cloud API (Option B) -- uses same Atlas system prompt."""
        import urllib.request  # noqa: PLC0415

        key = api_key or self._groq_api_key

        # If the caller already provided a system message, honour it instead of
        # prepending the stored self._system_prompt (used for tool catalogue injection).
        has_system = any(m.get("role") == "system" for m in messages)
        if has_system:
            full_messages: list[dict[str, str]] = list(messages)
        else:
            full_messages = [{"role": "system", "content": self._system_prompt}]
            for m in messages:
                if m.get("role") != "system":
                    full_messages.append(m)

        payload = json.dumps({
            "model": GROQ_MODEL,
            "messages": full_messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }).encode()

        req = urllib.request.Request(
            "https://api.groq.com/openai/v1/chat/completions",
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {key}",
            },
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read())
        return str(data["choices"][0]["message"]["content"]).strip()
