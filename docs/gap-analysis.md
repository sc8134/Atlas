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

### 1.1 Single Executable Robustness
**Priority:** P1

Improve the Atlas service startup sequence so that:
1. If WebView2 is missing, show a clear native message instead of crashing.
2. If the chosen port is already in use, automatically try the next 5 ports and update the descriptor.
3. Add a simple version field to the service descriptor and reject mismatched clients.
4. Make tray icon creation non-fatal: log the error and continue running headless.

Add structured logging with rotation to the Atlas service:
- Use Python logging with TimedRotatingFileHandler or size-based rotation.
- Keep the last 5 log files.
- Include request_id / download_id in log context where possible.

### 1.2 UI Session and Security Edge Cases
**Priority:** P1

Harden the Atlas UI session scheme:
- When the service restarts, all previous session cookies must become invalid.
- Add an endpoint or mechanism so that external tools can safely re-read the latest bearer token from the descriptor file.
- Add tests that rapidly open and close the pywebview window and verify handoff tokens cannot be reused.

### 1.3 Development vs Production Parity
**Priority:** P2

- Dev mode (uvicorn + Vite) and packaged mode still have small behavioural differences.
- Some environment variables are not fully documented or consistently applied.

---

## Phase 2 - Download Core Gaps

### 2.1 MY-DL Runtime
**Priority:** P0

Decide and implement the real MY-DL runtime contract for Atlas:
1. Define the exact CLI interface MY-DL must support (progress reporting, pause/resume, format selection, error codes).
2. Either embed a minimal MY-DL implementation or document the external binary requirements clearly.
3. Update the engine registry and availability reporting so the UI shows accurate status.
4. Add integration tests that mock the MY-DL process and verify progress events are correctly mapped.

### 2.2 Queue and Concurrency Control
**Priority:** P0

Strengthen the Atlas download queue:
- Implement a proper worker pool with max concurrent downloads (global + per-engine).
- Respect priority (CRITICAL > HIGH > NORMAL > LOW) when choosing the next job.
- Guarantee that pause / cancel stops the underlying engine as quickly as possible and leaves the download in a consistent state.
- Add metrics: active workers, queued items, average wait time.

### 2.3 Chunk Management and Resume
**Priority:** P1

Make Atlas chunked downloads production-grade:
- Persist chunk state so that after a crash or service restart the download can resume from the last verified chunk.
- Add thorough tests for interrupted multi-connection downloads (kill process mid-transfer).
- Ensure temporary chunk files are cleaned up correctly on cancel and on successful merge.

### 2.4 Progress Reporting
**Priority:** P1

Replace polling with real-time progress in Atlas:
- Add an SSE endpoint (or WebSocket) that streams progress updates for active downloads.
- Keep the existing REST endpoints for compatibility.
- Update the React DownloadsPage to prefer the streaming channel when available and fall back to polling.

### 2.5 Engine Availability and Fallback
**Priority:** P1

Improve engine discovery and user feedback in Atlas:
- When yt-dlp or aria2 is not found, the UI should show a clear status and a short "How to install" tip.
- Add a "Check engines" button on the Status or Settings page that re-scans availability.
- Log detailed discovery results for debugging.

### 2.6 Storage and Verification Edge Cases
**Priority:** P2

- Duplicate detection and category organisation exist but need more real-world testing.
- Checksum verification after merge of chunks should be more prominent in the flow.

---

## Phase 3 - AI Core Gaps

### 3.1 Intent Coverage and Training Data Quality
**Priority:** P0

Expand and harden the Atlas intent classifier:
1. Increase high-quality examples for each intent to at least 120-150 (aim for 800+ total).
2. Add a completely held-out evaluation set (never used in training or CV) and report accuracy on it.
3. Add more natural variations, typos, and mixed-language examples where realistic.
4. Document the exact intent taxonomy and decision boundaries.

### 3.2 Conversation Depth
**Priority:** P0

Deepen the Atlas conversation layer:
- Support multi-turn clarification for all actions that require multiple pieces of information.
- Persist useful conversation context (last few intents + slots) across messages in the same session.
- When the user says "do the same for this link" or "pause that one", resolve references correctly.
- Add tests for 3-4 turn conversations.

### 3.3 Action Execution Reliability
**Priority:** P0

Make every AtlasAction actually do something useful or give a clear "not implemented yet" response:
- Wire StartDownload / Pause / Resume / Cancel / Retry fully to the DownloadService with proper error messages returned to the chat.
- For actions that are not ready (MediaConvert, SearchContent, etc.), return a polite, consistent reply instead of silent failure.
- Ensure the chat always shows what action was taken and its result.

### 3.4 Knowledge Base Size and Quality
**Priority:** P1

Grow the Atlas knowledge base to a useful level:
- Expand error_solutions.json with the most common download failures (403, 429, geo-block, age gate, missing codec, disk full, etc.) and concrete fix steps.
- Improve site_rules.json for the top 20 media and file hosts.
- Add a simple way to reload knowledge without restarting the whole service (for development).

### 3.5 Memory Layer
**Priority:** P1

Upgrade Atlas long-term memory:
- Store user preferences (default quality, preferred engine, download folder) and inject them into every relevant action.
- Remember recent successful downloads and common patterns.
- Allow the user to say "always use yt-dlp for YouTube" and have it persist.

### 3.6 Chat UI and UX
**Priority:** P1

Polish the Atlas Chat UI:
- Show clear states: thinking, clarifying, action executing, result.
- Persist chat history for the current session across window close/reopen (within the same service run).
- Make the chat feel responsive even when the backend takes time (optimistic UI or typing indicator).
- Ensure small window layouts still work reasonably.

### 3.7 Confidence and Fallback Behaviour
**Priority:** P1

Improve low-confidence behaviour in Atlas AI:
- When confidence is below a configurable threshold, ask a clarifying question or show a short list of supported actions instead of guessing.
- Log low-confidence cases so they can be used to improve the training set later.

---

## Cross-Cutting Gaps

| Gap | Priority | Notes |
|-----|----------|-------|
| Real MY-DL runtime | P0 | Biggest product gap |
| Release signing + auto-update | P1 | Open point from original docs |
| End-to-end crash recovery tests | P1 | Kill process mid-download and verify resume |
| Performance under 50+ concurrent downloads | P2 | Not yet stress-tested |
| Accessibility (keyboard, screen reader) | P2 | UI is visual-first |
| Internationalisation readiness | P3 | Currently English only |

---

## Recommended Fix Order (Before Phase 4)

1. P0 - MY-DL decision + contract
2. P0 - Queue / worker pool + pause/cancel guarantees
3. P0 - Action execution reliability (chat to real download service)
4. P0 - Expand intent data + conversation depth
5. P1 - Progress streaming (SSE)
6. P1 - Knowledge base + memory improvements
7. P1 - Chat UI polish + session hardening
8. P1 - Engine discovery UX
9. P2 - Storage edge cases + logging

---

*Keep this document updated as items are closed.*
