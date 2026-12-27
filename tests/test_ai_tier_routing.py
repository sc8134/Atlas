"""Tests for the hybrid 3-tier AI routing (NLP -> tiny Qwen -> Groq)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from atlas_ai.knowledge.store import KnowledgeStore
from atlas_ai.llm.provider import LLMStatus
from atlas_ai.memory.long_term import LongTermMemory
from atlas_ai.nlp.classifier import IntentClassifier
from atlas_ai.pipeline import AIPipeline
from atlas_ai.conversation.store import SessionStore
from atlas_service.api.routes.ai import (
    _cloud_ai_available,
    _looks_complex,
    _tiny_reply_is_uncertain,
)

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
MODEL_PATH = (
    REPOSITORY_ROOT
    / "packages"
    / "ai-core"
    / "atlas_ai"
    / "nlp"
    / "model"
    / "intent_classifier.joblib"
)


class _StubTiny:
    """Stand-in for TinyLLMProvider recording every chat call."""

    def __init__(self, status: LLMStatus, reply: str) -> None:
        self._status = status
        self._reply = reply
        self.calls = 0

    async def chat(
        self,
        messages: list[dict[str, str]],
        max_tokens: int = 256,
        temperature: float = 0.7,
    ) -> str:
        self.calls += 1
        return self._reply


def _make_pipeline(
    tmp_path: Path,
    tiny: _StubTiny | None,
) -> AIPipeline:
    return AIPipeline(
        classifier=IntentClassifier.load(MODEL_PATH),
        session_store=SessionStore(),
        knowledge=KnowledgeStore(),
        long_term_memory=LongTermMemory(tmp_path / "prefs.db"),
        llm_provider=None,
        tiny_provider=tiny,  # type: ignore[arg-type]
        training_log_path=tmp_path / "training.jsonl",
    )


def _training_sources(path: Path) -> list[str]:
    if not path.is_file():
        return []
    return [
        json.loads(line)["source"]
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


# ---------------------------------------------------------------------------
# Heuristics
# ---------------------------------------------------------------------------


def test_looks_complex_flags_questions_long_and_multi_step_text() -> None:
    assert _looks_complex("What is the system status right now?")
    long_query = " ".join(["word"] * 40)
    assert _looks_complex(long_query)
    assert _looks_complex("pause the queue and then resume everything")
    assert not _looks_complex("pause all downloads")


def test_tiny_reply_is_uncertain_detects_status_strings() -> None:
    assert _tiny_reply_is_uncertain(None)
    assert _tiny_reply_is_uncertain(
        "I'm downloading the tiny AI model for the first time."
    )
    assert _tiny_reply_is_uncertain("I encountered an error: boom")
    assert not _tiny_reply_is_uncertain("Paused 2 download(s).")


def test_cloud_ai_needs_key_and_toggle(tmp_path: Path) -> None:
    from atlas_service.config import ServiceSettings

    def settings(**kwargs: Any) -> ServiceSettings:
        return ServiceSettings(
            data_directory=tmp_path / "state",
            service_token="tok",
            enable_tray=False,
            **kwargs,
        )

    key_only = settings(groq_api_key="gsk_test")
    assert _cloud_ai_available(key_only) is True
    toggled_off = settings(groq_api_key="gsk_test", enable_cloud_ai=False)
    assert _cloud_ai_available(toggled_off) is False
    key_missing = settings(enable_cloud_ai=True)
    assert _cloud_ai_available(key_missing) is False
    assert _cloud_ai_available(None) is False


# ---------------------------------------------------------------------------
# Pipeline tier routing
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_tier1_confident_intent_skips_every_model(tmp_path: Path) -> None:
    tiny = _StubTiny(LLMStatus.READY, "tiny reply")
    pipeline = _make_pipeline(tmp_path, tiny)

    result = await pipeline.run(
        "tier-routing-1",
        "download https://example.com/file.zip",
        prefer_tiny_routing=True,
    )

    assert result.ai_tier == "tier1_nlp"
    assert result.used_llm is False
    assert result.used_fallback is False
    assert tiny.calls == 0
    assert result.action.reply


@pytest.mark.asyncio
async def test_tier2_unknown_message_goes_to_tiny_model(tmp_path: Path) -> None:
    tiny = _StubTiny(LLMStatus.READY, "Atlas tiny answer.")
    pipeline = _make_pipeline(tmp_path, tiny)

    result = await pipeline.run(
        "tier-routing-2",
        "xyzzy plugh twisty little passages",
        prefer_tiny_routing=True,
    )

    assert result.ai_tier == "tier2_tiny"
    assert result.used_llm is True
    assert result.used_fallback is False
    assert result.reply == "Atlas tiny answer."
    assert tiny.calls == 1


@pytest.mark.asyncio
async def test_tier2_unavailable_tiny_logs_training_sample(tmp_path: Path) -> None:
    tiny = _StubTiny(
        LLMStatus.DOWNLOADING,
        "Still downloading the tiny AI model (10% complete). Please try again shortly.",
    )
    pipeline = _make_pipeline(tmp_path, tiny)

    result = await pipeline.run(
        "tier-routing-3",
        "xyzzy plugh twisty little passages",
        prefer_tiny_routing=True,
    )

    assert result.ai_tier == "tier2_tiny_unavailable"
    assert result.used_llm is False
    assert result.used_fallback is True
    assert "fallback_tiny_unavailable" in _training_sources(tmp_path / "training.jsonl")


@pytest.mark.asyncio
async def test_drawer_mode_keeps_full_llm_primary_semantics(tmp_path: Path) -> None:
    tiny = _StubTiny(LLMStatus.READY, "tiny reply")
    pipeline = _make_pipeline(tmp_path, tiny)

    result = await pipeline.run(
        "tier-routing-4",
        "download https://example.com/file.zip",
        prefer_tiny_routing=False,
    )

    # No LLM is configured, so the dataset fallback still answers and the
    # tiny Tier 2 model is never consulted for drawer traffic.
    assert result.ai_tier == "fallback"
    assert result.used_fallback is True
    assert tiny.calls == 0


# ---------------------------------------------------------------------------
# Route-level routing through the real API
# ---------------------------------------------------------------------------


def test_chat_known_intent_is_handled_by_tier1_without_llm(
    client: object,
    authorized_headers: dict[str, str],
) -> None:
    from fastapi.testclient import TestClient

    assert isinstance(client, TestClient)
    response = client.post(
        "/api/v1/ai/chat",
        headers=authorized_headers,
        json={
            "session_id": "tier-route-known",
            "message": "pause all downloads",
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["ai_tier"] == "tier1_nlp"
    assert body["used_llm"] is False


def test_chat_unknown_intent_routes_to_tiny_tier2(
    client: object,
    authorized_headers: dict[str, str],
) -> None:
    from fastapi.testclient import TestClient

    assert isinstance(client, TestClient)
    response = client.post(
        "/api/v1/ai/chat",
        headers=authorized_headers,
        json={
            "session_id": "tier-route-unknown",
            "message": "xyzzy plugh twisty little passages",
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["ai_tier"].startswith("tier2_tiny")
    assert body["reply"]


def test_chat_drawer_context_keeps_full_model_path(
    client: object,
    authorized_headers: dict[str, str],
) -> None:
    from fastapi.testclient import TestClient

    assert isinstance(client, TestClient)
    response = client.post(
        "/api/v1/ai/chat",
        headers=authorized_headers,
        json={
            "session_id": "tier-route-drawer",
            "message": "xyzzy plugh twisty little passages",
            "context": "drawer",
        },
    )
    assert response.status_code == 200
    body = response.json()
    # The Phi-4 Mini provider exists but is not ready in tests, so the drawer
    # path reports the full-model fallback tier rather than the tiny one.
    assert body["ai_tier"] in {"llm", "llm_unavailable", "drawer_llm", "fallback"}
    assert body["ai_tier"] != "tier1_nlp"


def test_tiny_status_endpoint_reports_qwen_model(
    client: object,
    authorized_headers: dict[str, str],
) -> None:
    from fastapi.testclient import TestClient

    assert isinstance(client, TestClient)
    response = client.get("/api/v1/ai/tiny/status", headers=authorized_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["model"] == "qwen2.5-0.5b-instruct-q4_k_m.gguf"
    assert body["ready"] is False
    assert body["status"] in {"not_downloaded", "downloading", "loading", "disabled"}


def test_settings_features_expose_cloud_ai_toggle(
    client: object,
    authorized_headers: dict[str, str],
) -> None:
    from fastapi.testclient import TestClient

    assert isinstance(client, TestClient)
    response = client.get("/api/v1/settings/features", headers=authorized_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["enable_cloud_ai"] is True
    assert "groq_key_available" in body

    patch = client.patch(
        "/api/v1/settings",
        headers=authorized_headers,
        json={"enable_cloud_ai": False},
    )
    assert patch.status_code == 200

    after = client.get("/api/v1/settings/features", headers=authorized_headers)
    assert after.json()["enable_cloud_ai"] is False
