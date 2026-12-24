"""Focused reliability pass (post-v0.11.0 review recommendation).

Covers the three areas the review called out as under-proven:
- Conversion cancel/crash paths: pending cancel, running cancel with a
  killed subprocess, converter crash recovery, disk-space failure without
  losing the worker, and restart recovery of orphaned RUNNING jobs.
- LLM failure paths: provider crash, not-ready status message, and the
  ready success path, including training-sample recording for fallbacks.
- Concurrent load on the SearchAgent cache: duplicate concurrent misses
  collapse to a single backend call, and the LRU cache respects its cap.
"""

from __future__ import annotations

import asyncio
import json
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
from atlas_agents.bus.envelope import MessageEnvelope
from atlas_agents.bus.topics import Topics
from atlas_agents.search_agent import SEARCH_CACHE_MAX_SIZE, SearchAgent, SearchResult
from atlas_media.conversion.queue import ConversionQueue
from atlas_media.domain.entities import ConversionJob, ConversionStatus, MediaItem, MediaType
from atlas_media.domain.errors import DiskSpaceError
from atlas_media.infrastructure.repository import MediaRepository

from tests.test_ai_core import MODEL_PATH
from tests.test_phase5_media import _make_media_session_factory


# ---------------------------------------------------------------------------
# Conversion reliability
# ---------------------------------------------------------------------------


class _StubConverter:
    """Converter stub routed through the high-level async API path."""

    def __init__(self, outcomes: list[Any] | None = None) -> None:
        self.calls = 0
        self.outcomes = list(outcomes or [])
        self.release = asyncio.Event()

    async def convert(self, source_path: str, target_format: str, **_: Any) -> str:
        self.calls += 1
        outcome = self.outcomes.pop(0) if self.outcomes else self.release
        if isinstance(outcome, BaseException):
            raise outcome
        if outcome is self.release:
            await self.release.wait()
        return str(outcome)

    async def extract_audio(self, source_path: str, **_: Any) -> str:
        return await self.convert(source_path, "")

    async def change_resolution(self, source_path: str, **_: Any) -> str:
        return await self.convert(source_path, "")


def _make_queue(
    tmp_path: Path,
    converter: Any,
) -> tuple[ConversionQueue, MediaRepository, Path]:
    factory = _make_media_session_factory(tmp_path)
    repo = MediaRepository(factory)
    from atlas_media.application.library_service import MediaLibraryService

    library = MediaLibraryService(repo)
    source = tmp_path / "source.mp4"
    source.write_bytes(b"0" * 2048)
    repo.add_item(
        MediaItem(
            id="media-1",
            file_path=str(source),
            filename="source.mp4",
            media_type=MediaType.VIDEO,
            file_size_bytes=2048,
            created_at=datetime.now(tz=UTC),
        )
    )
    queue = ConversionQueue(repository=repo, library_service=library, converter=converter)  # type: ignore[arg-type]
    return queue, repo, source


class TestConversionCancelAndCrash:
    async def test_cancel_pending_job_skips_worker(self, tmp_path: Path) -> None:
        blocker = _StubConverter()
        queue, repo, source = _make_queue(tmp_path, blocker)
        out = tmp_path / "first_out.mp4"
        out.write_bytes(b"1")

        await queue.start()
        try:
            first = await queue.enqueue("media-1", "mp4")
            second = await queue.enqueue("media-1", "mp4")

            cancelled = await queue.cancel(second.id)
            assert cancelled.status == ConversionStatus.CANCELLED

            blocker.release.set()
            for _ in range(50):
                if repo.get_job(first.id).status == ConversionStatus.COMPLETED:
                    break
                await asyncio.sleep(0.05)

            assert repo.get_job(first.id).status == ConversionStatus.COMPLETED
            # The cancelled job was drained from the queue and never ran.
            assert repo.get_job(second.id).status == ConversionStatus.CANCELLED
            assert blocker.calls == 1
        finally:
            blocker.release.set()
            await queue.stop()

    async def test_cancel_running_job_kills_process(self, tmp_path: Path) -> None:
        blocker = _StubConverter()
        queue, repo, _ = _make_queue(tmp_path, blocker)
        fake_proc = MagicMock()
        fake_proc.wait.return_value = 0

        await queue.start()
        try:
            job = await queue.enqueue("media-1", "mp4")
            for _ in range(50):
                if repo.get_job(job.id).status == ConversionStatus.RUNNING:
                    break
                await asyncio.sleep(0.05)
            assert repo.get_job(job.id).status == ConversionStatus.RUNNING

            queue._current_process = fake_proc  # noqa: SLF001
            cancelled = await queue.cancel(job.id)

            assert cancelled.status == ConversionStatus.CANCELLED
            fake_proc.terminate.assert_called_once()
        finally:
            blocker.release.set()
            await queue.stop()

    async def test_cancel_terminal_job_raises(self, tmp_path: Path) -> None:
        queue, repo, _ = _make_queue(tmp_path, _StubConverter())
        job = ConversionJob(
            id=str(uuid.uuid4()),
            media_item_id="media-1",
            target_format="mp4",
            created_at=datetime.now(tz=UTC),
            status=ConversionStatus.COMPLETED,
        )
        repo.add_job(job)

        with pytest.raises(ValueError, match="terminal state"):
            await queue.cancel(job.id)

    async def test_converter_crash_does_not_stop_worker(self, tmp_path: Path) -> None:
        good_out = tmp_path / "good.mp4"
        good_out.write_bytes(b"ok")
        converter = _StubConverter(outcomes=[RuntimeError("ffmpeg exploded"), str(good_out)])
        queue, repo, _ = _make_queue(tmp_path, converter)

        await queue.start()
        try:
            crashed = await queue.enqueue("media-1", "mp4")
            healthy = await queue.enqueue("media-1", "mp4")

            for _ in range(100):
                statuses = (
                    repo.get_job(crashed.id).status,
                    repo.get_job(healthy.id).status,
                )
                if statuses == (ConversionStatus.FAILED, ConversionStatus.COMPLETED):
                    break
                await asyncio.sleep(0.05)

            failed = repo.get_job(crashed.id)
            assert failed.status == ConversionStatus.FAILED
            assert failed.error is not None
            assert repo.get_job(healthy.id).status == ConversionStatus.COMPLETED
            assert converter.calls == 2
        finally:
            await queue.stop()

    async def test_disk_space_failure_keeps_worker_alive(self, tmp_path: Path) -> None:
        good_out = tmp_path / "good.mp4"
        good_out.write_bytes(b"ok")
        converter = _StubConverter(
            outcomes=[DiskSpaceError("Insufficient disk space: need 2 bytes"), str(good_out)]
        )
        queue, repo, _ = _make_queue(tmp_path, converter)

        await queue.start()
        try:
            starved = await queue.enqueue("media-1", "mp4")
            followup = await queue.enqueue("media-1", "mp4")

            for _ in range(100):
                statuses = (
                    repo.get_job(starved.id).status,
                    repo.get_job(followup.id).status,
                )
                if statuses == (ConversionStatus.FAILED, ConversionStatus.COMPLETED):
                    break
                await asyncio.sleep(0.05)

            assert repo.get_job(starved.id).status == ConversionStatus.FAILED
            assert repo.get_job(starved.id).error is not None
            assert repo.get_job(followup.id).status == ConversionStatus.COMPLETED
        finally:
            await queue.stop()

    async def test_restart_marks_orphaned_running_job_failed(self, tmp_path: Path) -> None:
        queue, repo, _ = _make_queue(tmp_path, _StubConverter())
        orphan = ConversionJob(
            id=str(uuid.uuid4()),
            media_item_id="media-1",
            target_format="mp4",
            created_at=datetime.now(tz=UTC),
            status=ConversionStatus.RUNNING,
        )
        repo.add_job(orphan)

        await queue.start()
        try:
            updated = repo.get_job(orphan.id)
            assert updated.status == ConversionStatus.FAILED
            assert updated.error == "interrupted by restart"
        finally:
            await queue.stop()

    async def test_ffmpeg_missing_marks_job_failed(self, tmp_path: Path) -> None:
        queue, repo, _ = _make_queue(tmp_path, None)
        await queue.start()
        try:
            job = await queue.enqueue("media-1", "mp3")
            for _ in range(50):
                if repo.get_job(job.id).status == ConversionStatus.FAILED:
                    break
                await asyncio.sleep(0.05)
            failed = repo.get_job(job.id)
            assert failed.status == ConversionStatus.FAILED
            assert failed.error is not None
        finally:
            await queue.stop()


# ---------------------------------------------------------------------------
# LLM failure paths
# ---------------------------------------------------------------------------


class _StubLLM:
    def __init__(self, status: Any, reply: str | BaseException) -> None:
        self._status = status
        self._reply = reply
        self.calls = 0

    async def chat(self, messages: list[dict[str, str]]) -> str:
        self.calls += 1
        if isinstance(self._reply, BaseException):
            raise self._reply
        return self._reply


def _make_pipeline(llm: Any, tmp_path: Path) -> Any:
    from atlas_ai.knowledge.store import KnowledgeStore
    from atlas_ai.memory.long_term import LongTermMemory
    from atlas_ai.nlp.classifier import IntentClassifier
    from atlas_ai.pipeline import AIPipeline
    from atlas_ai.conversation.store import SessionStore

    return AIPipeline(
        classifier=IntentClassifier.load(MODEL_PATH),
        session_store=SessionStore(),
        knowledge=KnowledgeStore(),
        long_term_memory=LongTermMemory(tmp_path / "prefs.db"),
        llm_provider=llm,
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


class TestLLMFailurePaths:
    async def test_provider_crash_falls_back_and_still_routes_action(
        self, tmp_path: Path
    ) -> None:
        from atlas_ai.llm.provider import LLMStatus
        from atlas_ai.routing.actions import ActionType

        llm = _StubLLM(LLMStatus.READY, RuntimeError("model segfaulted"))
        pipeline = _make_pipeline(llm, tmp_path)

        result = await pipeline.run(
            "reliability-crash",
            "download https://example.com/reliability.zip",
        )

        assert llm.calls == 1
        assert result.used_llm is False
        assert result.used_fallback is True
        assert result.reply  # dataset reply, never empty
        # Structured actions still execute when the LLM crashes.
        assert result.action.action_type == ActionType.START_DOWNLOAD
        assert "fallback_llm_error" in _training_sources(tmp_path / "training.jsonl")

    async def test_not_ready_status_uses_fallback_reply_and_logs_sample(
        self, tmp_path: Path
    ) -> None:
        from atlas_ai.llm.provider import LLMStatus

        llm = _StubLLM(LLMStatus.DOWNLOADING, "Model download in progress (42%).")
        pipeline = _make_pipeline(llm, tmp_path)

        result = await pipeline.run("reliability-loading", "hello there")

        assert result.used_llm is False
        assert result.used_fallback is True
        assert result.reply == "Model download in progress (42%)."
        assert "fallback_llm_unavailable" in _training_sources(tmp_path / "training.jsonl")

    async def test_ready_llm_reply_wins_without_fallback_sample(
        self, tmp_path: Path
    ) -> None:
        from atlas_ai.llm.provider import LLMStatus

        llm = _StubLLM(LLMStatus.READY, "Atlas at your service.")
        pipeline = _make_pipeline(llm, tmp_path)

        result = await pipeline.run("reliability-ready", "hello there")

        assert result.used_llm is True
        assert result.used_fallback is False
        assert result.reply == "Atlas at your service."
        assert _training_sources(tmp_path / "training.jsonl") == []

    async def test_missing_llm_uses_dataset_fallback(self, tmp_path: Path) -> None:
        pipeline = _make_pipeline(None, tmp_path)

        result = await pipeline.run("reliability-none", "pause all downloads")

        assert result.used_llm is False
        assert result.used_fallback is True
        assert result.reply
        assert "fallback_no_llm" in _training_sources(tmp_path / "training.jsonl")


# ---------------------------------------------------------------------------
# Concurrent search cache load
# ---------------------------------------------------------------------------


class _RecordingBus:
    def __init__(self) -> None:
        self.published: list[tuple[str, dict[str, Any]]] = []
        self.subscriptions: list[tuple[str, Any]] = []

    def subscribe(self, topic: str, handler: Any) -> None:
        self.subscriptions.append((topic, handler))

    def unsubscribe(self, topic: str, handler: Any) -> None:
        self.subscriptions = [s for s in self.subscriptions if s[1] is not handler]

    async def publish(
        self, topic: str, payload: dict[str, Any], **_: Any
    ) -> None:
        self.published.append((topic, payload))


def _make_search_agent() -> tuple[SearchAgent, _RecordingBus]:
    bus = _RecordingBus()
    downloads = MagicMock()
    downloads.list_downloads.return_value = []
    return SearchAgent(bus=bus, download_service=downloads), bus


def _search_envelope(query: str) -> MessageEnvelope:
    return MessageEnvelope(
        topic=Topics.CMD_SEARCH_QUERY,
        payload={"query": query, "source": "youtube"},
        source_agent="reliability-test",
    )


class TestSearchCacheConcurrency:
    async def test_duplicate_concurrent_miss_hits_backend_once(self) -> None:
        agent, bus = _make_search_agent()
        backend_calls = 0

        def counting_backend(query: str, max_results: int = 8) -> list[SearchResult]:
            nonlocal backend_calls
            backend_calls += 1
            return [
                SearchResult(
                    title=f"hit {query}",
                    url="https://youtube.com/watch?v=rel",
                    snippet="",
                    source="youtube",
                )
            ]

        agent.youtube_search = counting_backend  # type: ignore[method-assign]

        await asyncio.gather(
            agent._handle_search_requested(_search_envelope("duplicate query")),  # noqa: SLF001
            agent._handle_search_requested(_search_envelope("duplicate query")),  # noqa: SLF001
        )

        completions = [p for t, p in bus.published if t == Topics.EVT_SEARCH_COMPLETED]
        assert len(completions) == 2
        for payload in completions:
            results = payload["results"]
            assert len(results) == 1
            assert results[0]["channel"] is None
        cached_flags = sorted(str(p.get("cached")) for p in completions)
        assert cached_flags == ["False", "True"]
        assert backend_calls == 1

    async def test_distinct_concurrent_queries_each_run(self) -> None:
        agent, bus = _make_search_agent()
        seen: list[str] = []

        def backend(query: str, max_results: int = 8) -> list[SearchResult]:
            seen.append(query)
            return []

        agent.youtube_search = backend  # type: ignore[method-assign]

        await asyncio.gather(
            agent._handle_search_requested(_search_envelope("alpha song")),  # noqa: SLF001
            agent._handle_search_requested(_search_envelope("beta song")),  # noqa: SLF001
        )

        assert sorted(seen) == ["alpha song", "beta song"]
        completions = [p for t, p in bus.published if t == Topics.EVT_SEARCH_COMPLETED]
        assert len(completions) == 2

    def test_lru_cache_evicts_beyond_cap(self) -> None:
        agent, _bus = _make_search_agent()

        for i in range(SEARCH_CACHE_MAX_SIZE + 50):
            agent._cache_put(f"query-{i}::all", [])  # noqa: SLF001

        cache = agent._search_cache  # noqa: SLF001
        assert len(cache) == SEARCH_CACHE_MAX_SIZE
        assert "query-0::all" not in cache
        assert "query-49::all" not in cache
        assert f"query-{SEARCH_CACHE_MAX_SIZE + 49}::all" in cache
