"""Unit tests for the Tier 2 TinyLLMProvider (Qwen2.5-0.5B GGUF)."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest

from atlas_ai.llm.provider import LLMStatus
from atlas_ai.llm.tiny_provider import (
    TINY_MODEL_DOWNLOAD_URL,
    TINY_MODEL_FILENAME,
    TinyLLMProvider,
    default_tiny_models_dir,
)


class _FakeLlama:
    """Stands in for llama_cpp.Llama and records the completion calls."""

    def __init__(self, content: str) -> None:
        self.content = content
        self.calls: list[dict[str, Any]] = []

    def create_chat_completion(self, **kwargs: Any) -> dict[str, Any]:
        self.calls.append(kwargs)
        return {"choices": [{"message": {"content": self.content}}]}


def _make_provider(tmp_path: Path) -> TinyLLMProvider:
    # No aria2c binary next to a tmp checkout, so the plain download path runs.
    return TinyLLMProvider(
        models_dir=tmp_path / "models",
        aria2c_path=tmp_path / "missing" / "aria2c.exe",
    )


def test_tiny_model_constants() -> None:
    """The tiny model is the Qwen2.5-0.5B Q4_K_M GGUF from the official repo."""
    assert TINY_MODEL_FILENAME == "qwen2.5-0.5b-instruct-q4_k_m.gguf"
    assert TINY_MODEL_DOWNLOAD_URL.endswith(TINY_MODEL_FILENAME)
    assert "Qwen/Qwen2.5-0.5B-Instruct-GGUF" in TINY_MODEL_DOWNLOAD_URL


def test_default_models_dir_uses_appdata_atlas() -> None:
    """Tiny model files live under %APPDATA%\\Atlas\\models."""
    resolved = default_tiny_models_dir()
    assert resolved.name == "models"
    assert resolved.parent.name == "Atlas"


def test_status_info_reports_not_downloaded(tmp_path: Path) -> None:
    provider = _make_provider(tmp_path)
    info = provider.status_info()
    assert info["status"] == LLMStatus.NOT_DOWNLOADED.value
    assert info["model"] == TINY_MODEL_FILENAME
    assert info["ready"] is False
    assert info["groq_available"] is False
    assert str(info["model_path"]).endswith(TINY_MODEL_FILENAME)


def test_ensure_ready_without_download_leaves_model_missing(tmp_path: Path) -> None:
    provider = _make_provider(tmp_path)
    await_result = asyncio.run(provider.ensure_ready(allow_download=False))
    assert await_result is None
    assert not provider._model_path.exists()  # noqa: SLF001
    # The shared test suite disables model downloads globally, so the tiny
    # provider reports itself disabled rather than starting any transfer.
    assert provider.status_info()["status"] in (
        LLMStatus.NOT_DOWNLOADED.value,
        LLMStatus.DISABLED.value,
    )


def test_existing_model_file_starts_in_loading_state(tmp_path: Path) -> None:
    models_dir = tmp_path / "models"
    models_dir.mkdir(parents=True)
    (models_dir / TINY_MODEL_FILENAME).write_bytes(b"gguf-bytes")
    provider = TinyLLMProvider(models_dir=models_dir)
    assert provider.status_info()["status"] == LLMStatus.LOADING.value


@pytest.mark.asyncio
async def test_chat_without_model_returns_status_reply(tmp_path: Path) -> None:
    provider = _make_provider(tmp_path)
    reply = await provider.chat([{"role": "user", "content": "hello"}])
    assert isinstance(reply, str)
    assert "tiny AI model" in reply
    assert provider.status_info()["ready"] is False


@pytest.mark.asyncio
async def test_disabled_env_keeps_tiny_model_unused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ATLAS_DISABLE_LLM_DOWNLOAD", "1")
    provider = _make_provider(tmp_path)
    await provider.ensure_ready()
    assert provider.status_info()["status"] == LLMStatus.DISABLED.value
    reply = await provider.chat([{"role": "user", "content": "hi"}])
    assert "disabled" in reply.lower()


@pytest.mark.asyncio
async def test_ensure_ready_downloads_and_loads_lazily(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("ATLAS_DISABLE_LLM_DOWNLOAD", raising=False)
    provider = _make_provider(tmp_path)

    def _fake_download() -> None:
        provider._model_path.write_bytes(b"gguf-bytes")  # noqa: SLF001

    monkeypatch.setattr(provider, "_download_model", _fake_download)
    monkeypatch.setattr(
        TinyLLMProvider, "_init_llm", lambda self: _FakeLlama("tiny reply")
    )

    await provider.ensure_ready(allow_download=True)
    for _ in range(200):
        await asyncio.sleep(0.01)
        if provider.status_info()["status"] == LLMStatus.READY.value:
            break
    assert provider.status_info()["status"] == LLMStatus.READY.value
    assert provider.status_info()["ready"] is True


@pytest.mark.asyncio
async def test_ready_tiny_model_runs_inference_and_keeps_system_prompt(
    tmp_path: Path,
) -> None:
    provider = _make_provider(tmp_path)
    fake = _FakeLlama('ok <tool_call>{"tool": "list_downloads", "args": {}}</tool_call>')
    provider._llm = fake  # noqa: SLF001
    provider._status = LLMStatus.READY  # noqa: SLF001

    reply = await provider.chat([{"role": "user", "content": "what is running?"}])
    assert reply.startswith("ok")
    assert "<tool_call>" in reply

    sent = fake.calls[0]["messages"]
    assert sent[0]["role"] == "system"
    assert "Atlas AI" in sent[0]["content"]
    assert sent[-1]["content"] == "what is running?"

    # A caller-supplied system message (tool catalogue) is honoured as-is.
    await provider.chat(
        [
            {"role": "system", "content": "tool catalogue prompt"},
            {"role": "user", "content": "list downloads"},
        ]
    )
    honoured = fake.calls[1]["messages"]
    assert honoured[0]["content"] == "tool catalogue prompt"
