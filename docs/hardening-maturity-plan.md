# Atlas Hardening, Reliability, Extensibility and Architecture Maturity Plan

**Target:** Push Atlas from current ~9.7 toward professional-grade (9.9+)
**Current version baseline:** v0.11.0 (Phase 5 Done, Phase 5.1 Hardening Done; sprints A, B, and C landed; Media Search Hub shipped as 5.2)
**Date:** 21 December 2026
**Rule:** Do not start Phase 6 (Cloud) until the P0 and majority of P1 items in this document are closed.

---

## Priority Legend

| Priority | Meaning |
|----------|---------|
| P0 | Must fix before calling Phase 5.1 done. Blocks reliability claims. |
| P1 | Should fix before Phase 6. Strongly affects trust and maintainability. |
| P2 | Important for long-term maturity. Can partially overlap early Phase 6. |
| P3 | Nice-to-have / future polish. |

---

# Part 1 - Reliability Hardening

## 1.1 Conversion Job Reliability (P0)

**Current risk:** Mid-conversion crashes, weak cancel, unclear failure states.

**Required:**
- [ ] Explicit state machine: queued -> running -> completed | failed | cancelled
- [ ] Cancel must terminate the FFmpeg process (not just mark the job)
- [ ] On process/service crash, jobs must resume or fail cleanly on restart (no zombie "running" state)
- [ ] Only successful outputs are indexed into the Media Library
- [ ] Failed jobs store stderr / exit code and support one-click retry
- [ ] Disk-full and permission errors produce clear user-facing messages

**Acceptance:** Kill the service mid-conversion 10 times -> no corrupted library entries, all jobs end in terminal state.

---

## 1.2 Local LLM Lifecycle (P0)

**Current risk:** Model download / load failures leave the UI in unclear states.

**Required:**
- [ ] Model download is resumable and has a single owner (service only)
- [ ] UI states are explicit: not_downloaded | downloading (progress) | loading | ready | failed
- [ ] Memory pressure and load timeouts are handled without freezing the app
- [ ] Clear fallback to rule-based / NLP router when LLM is unavailable
- [ ] "Prepare AI" / retry actions work from the Chat panel and Status page
- [ ] Partial or corrupted model files are detected and re-downloaded

**Acceptance:** Simulate network drop, kill during download, and OOM during load -> UI recovers and user can retry.

---

## 1.3 Download + Verification + Media Pipeline (P0)

**Current risk:** Event fan-out is better in v0.8.0 but still needs guarantees.

**Required:**
- [ ] Every completed download (REST, UI, AI, resume) emits event.download.completed exactly once
- [ ] Verification Agent and Media Agent are idempotent on duplicate events
- [ ] Ordering is deterministic: verify -> index -> thumbnail (or documented parallel with safe merges)
- [ ] Missing / moved / deleted files after indexing are detected on library open or periodic scan
- [ ] .part, .aria2, .ytdl, .chunks and other temp artifacts are never indexed

**Acceptance:** 100 mixed downloads (success, fail, cancel, resume) -> library and verification records stay consistent.

---

## 1.4 Crash Recovery and Restart Safety (P0)

**Required:**
- [ ] On startup: restore queue, mark orphaned "running" jobs as failed or re-queue
- [ ] Chunk state and partial files survive service restart
- [ ] Agent registry and bus recover cleanly (re-subscribe, no duplicate handlers)
- [ ] Descriptor / session tokens invalidate correctly across restarts
- [ ] Database migrations are forward-only and tested on real upgrade paths

**Acceptance:** Force-kill atlas-service.exe during active downloads and conversions -> restart restores a consistent world.

---

## 1.5 Resource and Load Resilience (P1)

**Required:**
- [ ] Concurrent download + conversion limits are enforced and configurable
- [ ] Large media libraries (1k-10k items) remain usable (virtualised grid or pagination)
- [ ] Memory ceiling for LLM + multiple FFmpeg jobs is documented and guarded
- [ ] Disk space checks before starting large downloads or conversions
- [ ] Back-pressure on the message bus when agents are slow

**Acceptance:** Stress test with 50 concurrent downloads + 5 conversions + LLM chat remains responsive.

---

# Part 2 - Engineering Maturity

## 2.1 Observability (P0 / P1)

**Goal:** Any failure should be diagnosable without guessing.

**Required:**
- [ ] Correlation IDs flow across: API -> bus -> agents -> download/media jobs
- [ ] Structured logging (JSON or key=value) with correlation_id, download_id, job_id, agent
- [ ] Central log file rotation already exists - ensure agent and FFmpeg logs are included
- [ ] Basic distributed tracing (even lightweight spans) for:
  - Chat -> intent -> action -> bus -> agent -> result
  - Download lifecycle
  - Conversion lifecycle
- [ ] Export diagnostics bundle (logs + recent bus stats + agent health + versions)

**Minimum viable tracing:**
Propagate correlation_id / trace_id in every envelope and log line. Add start/end spans for major operations. Store recent traces in SQLite or memory for the Status page.

---

## 2.2 Testing Depth (P1)

**Current:** 370 tests - good quantity. Now raise quality of proof.

**Required:**
- [ ] Integration tests for full pipelines:
  - URL -> download -> verify -> index -> thumbnail
  - Chat intent -> bus -> agent -> side effect
  - Conversion -> index -> library appearance
- [ ] Restart / crash recovery tests (simulated)
- [ ] Idempotency tests (duplicate download.completed events)
- [ ] Cancel tests for downloads and conversions
- [ ] LLM unavailable / model missing fallback tests
- [ ] Installer upgrade smoke test (documented manual or automated)

**Target:** Critical user journeys have automated proof, not only unit coverage.

---

## 2.3 Release and Packaging Maturity (P1)

**Required:**
- [ ] Signed installer (or documented path to signing)
- [ ] Deterministic build (lockfiles, pinned tools, reproducible PyInstaller inputs)
- [ ] Upgrade installs work without manual process kill (partially done - verify thoroughly)
- [ ] Uninstall cleans app data optionally (or clear documentation of what remains)
- [ ] Version is visible in UI, logs, and diagnostics bundle
- [ ] Changelog discipline for every release

---

## 2.4 Configuration and Feature Flags (P1)

**Required:**
- [ ] Single source of truth for settings (already partly present)
- [ ] Feature flags or config toggles for:
  - Individual agents
  - LLM vs rule-based primary
  - Experimental media features
- [ ] Safe defaults for low-spec machines (disable LLM, lower concurrency)

---

## 2.5 Documentation for Maintainers (P2)

**Required:**
- [ ] Architecture Decision Records (ADRs) for: bus, agents, LLM choice, installer strategy
- [ ] Runbook: "Service won't start", "Model fails to load", "Conversion stuck"
- [ ] Agent and topic ownership table
- [ ] How to add a new agent / new engine / new media action

---

# Part 3 - Extensibility Upgrades

## 3.1 Agent and Bus Contracts (P1)

**Required:**
- [ ] Strict envelope schema version field enforced
- [ ] Documented topic ownership (who publishes, who consumes)
- [ ] Base Agent interface remains the only way to add agents
- [ ] Capability reporting: System Agent (or registry) exposes what each agent can do
- [ ] No direct agent-to-agent calls (bus only)

**Goal:** Adding a seventh agent should not require touching the core service.

---

## 3.2 Engine Plugin Boundary (P1)

**Required:**
- [ ] Clear DownloadEngine protocol remains the extension point
- [ ] Engine availability and capability discovery is data-driven
- [ ] New engines can be registered without modifying DownloadService internals
- [ ] Engine-specific options pass through a generic metadata/options bag where possible

---

## 3.3 Media Pipeline Extensibility (P2)

**Required:**
- [ ] Thumbnail / probe / convert steps are separable services
- [ ] New output formats can be added via configuration or small adapters
- [ ] Post-download hooks (beyond verify + media) can subscribe to bus events

---

## 3.4 AI / Intent Extensibility (P1)

**Required:**
- [ ] New intents can be added by dataset + retrain + router entry
- [ ] Actions remain typed and mapped in one place
- [ ] LLM prompts / tools are versioned and testable
- [ ] Training logger continues to capture fallback exchanges for future improvement

---

# Part 4 - Architecture Upgrades

## 4.1 Lightweight Distributed Tracing (P0)

**Implement a pragmatic version (no need for full OpenTelemetry yet):**

1. Generate trace_id + span_id at API / chat entry
2. Put them on every bus envelope
3. Every agent and major service method logs start/end with duration
4. Store last N traces in memory or SQLite
5. Expose GET /api/v1/diagnostics/traces/{trace_id} and a simple Status page view

**Later upgrade path:** Swap the internal tracer for OpenTelemetry SDK without changing call sites.

---

## 4.2 Stronger Domain Events (P1)

**Required:**
- [ ] Event payloads are versioned
- [ ] Consumers tolerate unknown fields
- [ ] Important state changes (download terminal states, conversion terminal states, verification results) are always emitted as events

---

## 4.3 Failure Isolation (P1)

**Required:**
- [ ] Circuit breaker or isolation around: DuckDuckGo, FFmpeg, LLM load, external engines
- [ ] One failing agent must not block the bus or other agents
- [ ] System Agent marks agents healthy | degraded | failed

---

## 4.4 Graceful Degradation Matrix (P1)

Document and implement behaviour when:

| Dependency missing | Expected behaviour |
|--------------------|--------------------|
| LLM model | NLP/rule router only, clear UI indicator |
| FFmpeg | Download + library work; conversion disabled with message |
| aria2 | Fallback to HTTP engine where possible |
| WebView2 | Already handled - keep tested |
| Disk full | Refuse new jobs with clear error |

---

## 4.5 Long-term Architecture Guardrails (P2)

- [ ] Import linter or layer tests (domain must not import infrastructure)
- [ ] Package boundary tests
- [ ] Bus topic naming convention enforced in code
- [ ] No new direct service calls from AI layer (bus only)

---

# Part 5 - Recommended Execution Order

### Sprint A - Reliability Core (P0)
1. Conversion state machine + cancel + recovery
2. LLM download/load lifecycle + UI states
3. Download completed event guarantees + idempotent agents
4. Startup orphan cleanup

### Sprint B - Observability and Proof (P0/P1)
5. Correlation IDs + basic tracing
6. Critical path integration tests
7. Diagnostics export

### Sprint C - Maturity and Extensibility (P1)
8. Feature flags / agent toggles
9. Engine and agent contract hardening
10. Stress / load checks
11. Maintainer docs (ADRs + runbooks)

### Sprint D - Polish before Phase 6 (P1/P2)
12. Large library performance
13. Signing path + upgrade/uninstall verification
14. Graceful degradation matrix implemented and tested

**Sprint A-C completed green -> Phase 5.1 marked Done with the v0.10.0 release; Phase 5.2 (Media Search Hub) shipped as v0.11.0.**

---

# Part 6 - Definition of Done for Professional Hardening

Phase 5.1 / Hardening is complete when:

- [ ] All P0 items above are closed and tested
- [ ] At least 80% of P1 items are closed
- [ ] Crash + restart tests pass for downloads and conversions
- [ ] LLM and FFmpeg failure modes are explicit in the UI
- [ ] Correlation/tracing exists for the main flows
- [ ] Critical user journeys have integration test coverage
- [ ] Diagnostics can be exported in one action
- [ ] README / changelog accurately reflect behaviour

---

# Part 7 - Principles to Follow From Now On

1. **No new feature without a failure mode**
   Every new capability must define what happens on crash, cancel, missing dependency, and disk pressure.

2. **Bus is the nervous system**
   Cross-component work goes through events/commands. Avoid new direct calls.

3. **Idempotency by default**
   Agents and indexers must tolerate duplicate events.

4. **Observability is part of the feature**
   If you cannot answer "what happened to this download/job?" from logs/traces, it is not done.

5. **Prefer boring reliability over impressive scope**
   Phase 6 can wait. A stable local product is more valuable than a fragile cloud one.

---

*Keep this document updated as items close.*
*When ready, ask for concrete implementation prompts for any P0 section.*
