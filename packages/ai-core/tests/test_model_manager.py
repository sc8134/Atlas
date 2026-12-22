"""Tests for ModelManager (Sprint A2)."""

from __future__ import annotations

import asyncio
from pathlib import Path
from unittest.mock import patch

import pytest
from atlas_ai.llm.manager import ModelManager, ModelState

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_manager(tmp_path: Path, model_exists: bool = False) -> ModelManager:
    model_path = tmp_path / "model.gguf"
    if model_exists:
        model_path.write_bytes(b"fake model data")
    return ModelManager(
        model_path=model_path,
        download_url="http://example.com/model.gguf",
    )


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


def test_initial_state_not_downloaded(tmp_path: Path) -> None:
    """Manager starts in NOT_DOWNLOADED when file is absent."""
    mgr = _make_manager(tmp_path, model_exists=False)
    assert mgr.current_state == ModelState.NOT_DOWNLOADED
    assert not mgr.is_ready()


def test_is_ready_false_when_not_downloaded(tmp_path: Path) -> None:
    mgr = _make_manager(tmp_path)
    assert mgr.is_ready() is False


@pytest.mark.asyncio
async def test_missing_model_fallback_to_not_downloaded(tmp_path: Path) -> None:
    """load_model() on a missing file sets state to NOT_DOWNLOADED (NLP fallback trigger)."""
    mgr = _make_manager(tmp_path, model_exists=False)
    # Pretend state is LOADING but file is gone.
    mgr.current_state = ModelState.LOADING

    await mgr.load_model()

    assert mgr.current_state == ModelState.NOT_DOWNLOADED


@pytest.mark.asyncio
async def test_corrupted_file_detection_triggers_re_download(tmp_path: Path) -> None:
    """When load raises an exception and the file exists, it is deleted and state resets."""
    mgr = _make_manager(tmp_path, model_exists=True)
    assert mgr._model_path.exists()

    def _bad_init() -> None:
        raise RuntimeError("model file corrupt")

    with patch.object(mgr, "_init_model", side_effect=_bad_init):
        await mgr.load_model()

    assert mgr.current_state == ModelState.NOT_DOWNLOADED
    assert not mgr._model_path.exists(), "corrupted model file should have been deleted"


@pytest.mark.asyncio
async def test_timeout_sets_state_to_failed(tmp_path: Path) -> None:
    """A 60-second timeout during load sets state=FAILED with error='load timeout'."""
    mgr = _make_manager(tmp_path, model_exists=True)

    async def _slow_thread(*_: object) -> None:
        await asyncio.sleep(999)

    with patch("asyncio.to_thread", side_effect=_slow_thread):
        with patch("asyncio.wait_for", side_effect=TimeoutError):
            await mgr.load_model()

    assert mgr.current_state == ModelState.FAILED
    assert mgr.error_message == "load timeout"


@pytest.mark.asyncio
async def test_download_idempotent_while_downloading(tmp_path: Path) -> None:
    """Calling download_model() while already downloading does nothing."""
    mgr = _make_manager(tmp_path)
    mgr.current_state = ModelState.DOWNLOADING

    # Should return without spawning a task.
    await mgr.download_model()
    # State must remain DOWNLOADING (no reset).
    assert mgr.current_state == ModelState.DOWNLOADING


@pytest.mark.asyncio
async def test_ready_state_after_successful_load(tmp_path: Path) -> None:
    """After a successful load, state transitions to READY and is_ready() returns True."""
    mgr = _make_manager(tmp_path, model_exists=True)

    with patch.object(mgr, "_init_model", return_value=None):
        await mgr.load_model()

    assert mgr.current_state == ModelState.READY
    assert mgr.is_ready() is True
