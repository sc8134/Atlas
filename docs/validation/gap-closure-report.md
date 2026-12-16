# Atlas Gap Closure Report

**Date:** 16 December 2026
**Commit base:** 2340658 (main)
**Validation run:** pytest, mypy, ruff, tsc, ESLint, Vitest, Vite build

---

## Evidence Summary

### P0-1: MY-DL Runtime Contract

**Files changed:**
- `packages/my-dl/my_dl/cli.py` (new): real HTTP downloader using `requests` with chunked streaming, JSON progress on stdout, SIGTERM cancellation, exit codes 0/1/2
- `packages/my-dl/my_dl/cli_engine.py`: updated adapter spawns embedded CLI, parses progress events, maps to `ProgressReport`
- `pyproject.toml`: `requests>=2.32` added as dependency

**Test evidence:** `tests/test_p0_gaps.py::test_my_dl_*` - 9 tests pass including success, failure, cancel, and progress reporting paths. `tests/test_my_engine.py` - all existing MY-DL tests still pass with updated fixtures.

---

### P0-2: Queue and Worker Pool

**Files changed:**
- `apps/api/atlas_service/application/download_service.py`: `QueueMetrics` dataclass, `get_metrics()`, `pause_all()`, `resume_all()`, `clear_queue()` methods, enqueue-time tracking for `average_wait_seconds`
- `apps/api/atlas_service/api/routes/queue.py` (new): `GET /api/v1/queue/metrics`, `POST /api/v1/queue/pause-all`, `POST /api/v1/queue/resume-all`, `POST /api/v1/queue/clear`
- `apps/api/atlas_service/api/app.py`: queue router wired in

**Test evidence:** `tests/test_p0_gaps.py::test_queue_*` and `test_priority_ordering_*` - 7 tests pass. Priority ordering CRITICAL < HIGH < NORMAL < LOW confirmed in PRIORITY_ORDER dict.

---

### P0-3: Action Execution Reliability

**Files changed:**
- `apps/api/atlas_service/api/routes/ai.py`: full action dispatch for all 10 action types, low-confidence fallback list, `POST /api/v1/ai/knowledge/reload`

**Test evidence:** `tests/test_p0_gaps.py::test_ai_chat_*` - 4 tests pass: start download enqueues, media convert returns "coming in a future phase", low confidence returns actions list, knowledge reload returns ok.

---

### P0-4: Intent Data Expansion and Conversation Depth

**Files changed:**
- `datasets/download_commands.json`: 122 examples
- `datasets/greetings.json`: 129 examples
- `datasets/media_commands.json`: 124 examples
- `datasets/search_commands.json`: 119 examples
- `datasets/system_commands.json`: 123 examples
- `datasets/troubleshooting_commands.json`: 125 examples
- `datasets/eval/` (new): 6 files, 20 examples each = 120 held-out examples
- `scripts/train_nlp.py`: reports eval accuracy separately
- `packages/ai-core/atlas_ai/pipeline.py`: `_resolve_context_references` for multi-turn "do the same" resolution

**Training evidence (from train_nlp.py run):**
```
Total training examples: 742
Running 5-fold cross-validation...
Mean CV accuracy: 0.9258 (92.6%)
Held-out eval accuracy: 1.0000 (100.0%)
  download_file: 100% (20/20)
  greet: 100% (20/20)
  media_action: 100% (20/20)
  search_content: 100% (20/20)
  system_control: 100% (20/20)
  troubleshoot: 100% (20/20)
```

**Test evidence:** `tests/test_p1_gaps.py::test_multi_turn_same_link_resolved` passes.

---

### P1-1: SSE Progress Streaming

**Files changed:**
- `apps/api/atlas_service/api/routes/downloads.py`: `GET /api/v1/downloads/stream` SSE endpoint registered before `/{download_id}` to avoid path capture
- `apps/web/src/pages/DownloadsPage.tsx`: connects to SSE stream via `EventSource`, falls back to 1s polling when SSE is unavailable or errors

**Test evidence:** `tests/test_p1_gaps.py::test_sse_stream_endpoint_exists` - confirms 200 status and `text/event-stream` content type.

---

### P1-2: Engine Discovery UX

**Files changed:**
- `apps/api/atlas_service/api/routes/engines.py`: `GET /api/v1/engines/refresh` endpoint, `install_tip` field on `EngineDetailResponse`, amber warning dot for offline engines, debug-level discovery logging
- `apps/web/src/pages/StatusPage.tsx`: Refresh Engines button, amber offline badge, install tip tooltip
- `apps/web/src/components/Sidebar.tsx`: amber warning dot for offline engines

**Test evidence:** `tests/test_p1_gaps.py::test_engines_refresh_endpoint` and `test_engines_list_includes_install_tip_for_offline` - both pass.

---

### P1-3: Knowledge Base and Memory Improvements

**Files changed:**
- `packages/ai-core/atlas_ai/knowledge/data/error_solutions.json`: 20 entries (was 10)
- `packages/ai-core/atlas_ai/knowledge/data/site_rules.json`: 20 entries (was 10)
- `packages/ai-core/atlas_ai/memory/long_term.py`: `learned_engines` table, `record_successful_download`, `get_learned_engine`, `apply_explicit_preference`
- `apps/api/atlas_service/api/routes/ai.py`: `POST /api/v1/ai/knowledge/reload`, `record_successful_download` called on successful enqueue

**Test evidence:** `tests/test_p1_gaps.py::test_long_term_memory_*` - 5 memory tests pass: set/get, record download, apply engine preference, apply quality preference, inject_context filtering.

---

### P1-4: Chat UI Polish and Confidence Handling

**Files changed:**
- `apps/web/src/components/ChatPanel.tsx`: distinct states (thinking spinner, clarifying amber tint + `?`, success `checkmark`, failure `X`), session history persisted to `sessionStorage`, `min(400px, 100vw)` width for small windows
- `apps/api/atlas_service/api/routes/ai.py`: confidence < 0.65 returns supported actions list, low-confidence logged at INFO level

**Test evidence:** `Vitest` - 46 frontend tests pass including ChatPanel tests with state rendering and sessionStorage cleared in afterEach.

---

### P1-5: Service Startup Hardening and Session Security

**Files changed:**
- `apps/api/atlas_service/__main__.py`: `_find_free_port` tries 5 ports on conflict, `_show_webview2_error` shows native message box, tray creation wrapped in try/except (non-fatal), descriptor version check on startup
- `apps/api/atlas_service/infrastructure/descriptor.py`: `version` field added to `ServiceDescriptor`, `check_descriptor_version` function logs warning on stale descriptor
- `apps/api/atlas_service/logging_setup.py`: `TimedRotatingFileHandler` (rotate midnight, keep 5 files), `DownloadContextFilter`, `log_with_download` helper

**Test evidence:** `tests/test_p1_gaps.py::test_handoff_token_cannot_be_reused`, `test_session_cookie_invalidated_after_service_restart`, `test_rapid_handoff_reuse_rejected`, `test_expired_handoff_token_rejected` - all 4 session security tests pass.

---

### P1-6: Chunk Resume Reliability

**Files changed:**
- `database/migrations/versions/0003_chunk_state.py` (new): Alembic migration creating `chunk_state` table
- `apps/api/atlas_service/infrastructure/models.py`: `ChunkStateRow` ORM model
- `apps/api/atlas_service/infrastructure/chunk_manager.py`: `_persist_chunk`, `_clear_chunk_state` methods, temp file cleanup on cancel and merge, optional `session_factory` parameter

**Test evidence:** `tests/test_p1_gaps.py::test_chunk_state_migration_exists`, `test_chunk_state_table_created_by_migration`, `test_chunk_manager_clears_state_after_success`, `test_chunk_temp_files_cleaned_on_cancel` - all 4 pass.

---

## Full Validation Results

| Check | Result |
|-------|--------|
| `pytest tests/` | 209 passed, 0 failed |
| `mypy` (79 source files) | Success: no issues found |
| `ruff check` | All checks passed |
| `tsc --noEmit` | No errors |
| `eslint src --max-warnings=0` | No warnings |
| `vitest run` | 46 passed, 0 failed |
| `vite build` | Built successfully (220 KB JS, 48 KB CSS) |
| `train_nlp.py` | 92.6% CV, 100% held-out eval |

---

## Notes

- The asyncio `PytestUnraisableExceptionWarning` warnings in the test output are a known issue with Python 3.14 on Windows (pipe cleanup in `ProactorEventLoop`). They are not test failures and do not affect functionality.
- The TypeScript warning about version 5.9.3 not being officially supported by `@typescript-eslint` is cosmetic. ESLint found no errors.
- `requests` was not previously installed in the venv. It is now declared in `pyproject.toml` and installed.
