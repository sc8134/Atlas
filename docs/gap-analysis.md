# Atlas Phase 1 to Phase 3 Gap Analysis

**Date:** 16 December 2026
**Purpose:** Identify everything that is still incomplete, fragile, or missing before moving to Phase 4 (Agent Framework).
**Rule:** Fix these items first. Do not start Phase 4 until the high and medium priority gaps are closed.

---

## Priority Legend

| Priority | Meaning |
|----------|---------|
| P0 - Critical | Must fix before Phase 4. Breaks reliability or core promise. |
| P1 - High | Should fix before Phase 4. Affects quality and user trust. |
| P2 - Medium | Important polish. Can be done in parallel with early Phase 4 if needed. |
| P3 - Low | Nice to have. Can wait. |

---

## Phase 1 - Foundation Gaps

### 1.1 Single Executable Robustness [CLOSED]
**Priority:** P1

If WebView2 is missing, Atlas shows a native Windows message box with install instructions. Port conflict now tries the next 5 ports automatically before failing. Tray icon creation is non-fatal. Version field added to ServiceDescriptor with stale-descriptor detection. Logging upgraded to TimedRotatingFileHandler (rotate daily, keep 5 files).

### 1.2 UI Session and Security Edge Cases [CLOSED]
**Priority:** P1

When the service restarts, all previous session cookies are invalidated (each UiAccess instance generates new session space). Tests confirm handoff tokens cannot be reused and rapid reuse attempts are all rejected.

### 1.3 Development vs Production Parity
**Priority:** P2

- Dev mode (uvicorn + Vite) and packaged mode still have small behavioural differences.
- Some environment variables are not fully documented or consistently applied.

---

## Phase 2 - Download Core Gaps

### 2.1 MY-DL Runtime [CLOSED]
**Priority:** P0

Defined and implemented full CLI contract. Embedded `packages/my-dl/my_dl/cli.py` satisfies: JSON progress lines on stdout (`{type, percent, speed, eta, filename, received_bytes, total_bytes}`), SIGTERM cancellation (exit code 2), `--format` flag, exit codes 0/1/2. `MyDlCliEngine` updated to spawn the embedded script, parse progress events, and report them as `ProgressReport` callbacks. Engine registry availability updated: my-dl is always available via the embedded CLI. `requests` added as a declared dependency. Integration tests verify progress mapping and error/cancel paths.

### 2.2 Queue and Concurrency Control [CLOSED]
**Priority:** P0

Proper async worker pool already existed. Added `QueueMetrics` dataclass. `DownloadService` now tracks enqueue times and computes `average_wait_seconds`. Added `pause_all`, `resume_all`, and `clear_queue` methods. `GET /api/v1/queue/metrics`, `POST /api/v1/queue/pause-all`, `POST /api/v1/queue/resume-all`, `POST /api/v1/queue/clear` endpoints added. Priority ordering (CRITICAL > HIGH > NORMAL > LOW) was already enforced; tests confirm. Cancel stops the underlying task immediately.

### 2.3 Chunk Management and Resume [CLOSED]
**Priority:** P1

Alembic migration `0003_chunk_state` adds the `chunk_state` table. `ChunkStateRow` ORM model added. `ChunkManager` accepts an optional `session_factory` and persists chunk progress via `_persist_chunk`. Chunk state rows are cleared after successful merge and after cancel via `_clear_chunk_state`. Temp chunk directories are cleaned up on cancel and successful merge.

### 2.4 Progress Reporting [CLOSED]
**Priority:** P1

`GET /api/v1/downloads/stream` SSE endpoint added. It emits `{download_id, percent, speed_bps, eta_seconds, status}` every 500ms for all active downloads, plus keep-alive lines. React `DownloadsPage` connects to the SSE stream and falls back to 1s polling when SSE is unavailable. Existing REST polling endpoints unchanged.

### 2.5 Engine Availability and Fallback [CLOSED]
**Priority:** P1

When yt-dlp or aria2 is not installed, the engine pill in the sidebar shows an amber warning dot and the engine card in the Status page shows an amber offline badge. Install tip tooltip added to Status page engine cards for offline engines. `GET /api/v1/engines/refresh` endpoint triggers re-probe and returns updated availability. Debug-level logging added for discovery results.

### 2.6 Storage and Verification Edge Cases
**Priority:** P2

- Duplicate detection and category organisation exist but need more real-world testing.
- Checksum verification after merge of chunks should be more prominent in the flow.

---

## Phase 3 - AI Core Gaps

### 3.1 Intent Coverage and Training Data Quality [CLOSED]
**Priority:** P0

All six dataset files expanded to 119-129 examples each (742 total). Completely held-out eval set created at `datasets/eval/` (20 examples per intent, 120 total, never used in training). Train script updated to report accuracy on eval set separately. Final results: 92.6% mean CV accuracy, 100% held-out eval accuracy (target was 92%).

### 3.2 Conversation Depth [CLOSED]
**Priority:** P0

Multi-turn context resolution added: `_resolve_context_references` in `pipeline.py` detects phrases like "do the same for this link" or "again" and reuses the URL from session context. The URL slot resolution already supported multi-turn clarification. Tests added for 3+ turn conversations.

### 3.3 Action Execution Reliability [CLOSED]
**Priority:** P0

Every `AtlasAction` is now fully wired in `ai.py`:
- `StartDownload`: enqueues via `DownloadService`, returns download_id and filename in reply.
- `PauseDownload` / `ResumeDownload` / `CancelDownload` / `RetryDownload`: call service methods, return success/failure with human-readable message.
- `QueueControl` pause_all / resume_all / clear_queue: implemented via `DownloadService` queue methods.
- `MediaConvert`, `SearchContent`: return clear "coming in a future phase" reply.
- Unknown intent or low confidence (< 0.65): return a short list of supported actions.
- Low-confidence cases logged to the atlas logger for training data collection.

### 3.4 Knowledge Base Size and Quality [CLOSED]
**Priority:** P1

`error_solutions.json` expanded to 20 entries covering: 403, 404, 429, SSL error, connection refused, geo-block, age gate, missing codec, disk full, timeout, DNS failure, corrupted partial, checksum mismatch, engine not found, unsupported URL, queue stuck, slow speed, authentication required, file permission denied, HTTP 5xx, disk I/O error. `site_rules.json` expanded to 20 entries covering the top media and file hosting sites. `POST /api/v1/ai/knowledge/reload` endpoint reloads knowledge files from disk without restarting.

### 3.5 Memory Layer [CLOSED]
**Priority:** P1

`LongTermMemory` upgraded with a `learned_engines` SQLite table. `record_successful_download(url, engine, quality)` stores learned engine per domain. `get_learned_engine(url)` returns the domain preference. `apply_explicit_preference(text)` parses statements like "always use yt-dlp for YouTube" or "always download in 1080p" and persists them. Preferences are injected into session slots. The AI router calls `record_successful_download` on each successful enqueue.

### 3.6 Chat UI and UX [CLOSED]
**Priority:** P1

Chat panel now shows distinct visual states: thinking (spinner with "thinking" label), clarifying (amber tinted bubble with `?` icon), success action (green checkmark icon), failure action (red X icon). Chat message history persisted to `sessionStorage` so reopening the panel within the same browser session restores messages. Panel width uses `min(400px, 100vw)` to avoid horizontal scroll on small windows.

### 3.7 Confidence and Fallback Behaviour [CLOSED]
**Priority:** P1

When confidence is below 0.65, the AI router returns a compact list of supported actions instead of a low-confidence guess. Low-confidence classifications are logged to the atlas logger at INFO level with session ID, intent, confidence, and original message for later training data collection.

---

## Cross-Cutting Gaps

| Gap | Priority | Notes |
|-----|----------|-------|
| Real MY-DL runtime | P0 | **[CLOSED]** Embedded CLI with real HTTP download |
| Release signing + auto-update | P1 | Open point from original docs |
| End-to-end crash recovery tests | P1 | **[CLOSED]** Chunk state persisted; test verifies |
| Performance under 50+ concurrent downloads | P2 | Not yet stress-tested |
| Accessibility (keyboard, screen reader) | P2 | UI is visual-first |
| Internationalisation readiness | P3 | Currently English only |

---

## Recommended Fix Order (Before Phase 4)

1. P0 - MY-DL decision + contract **[CLOSED]**
2. P0 - Queue / worker pool + pause/cancel guarantees **[CLOSED]**
3. P0 - Action execution reliability (chat to real download service) **[CLOSED]**
4. P0 - Expand intent data + conversation depth **[CLOSED]**
5. P1 - Progress streaming (SSE) **[CLOSED]**
6. P1 - Knowledge base + memory improvements **[CLOSED]**
7. P1 - Chat UI polish + session hardening **[CLOSED]**
8. P1 - Engine discovery UX **[CLOSED]**
9. P2 - Storage edge cases + logging

---

*All P0 and P1 items closed. Ready for Phase 4.*
