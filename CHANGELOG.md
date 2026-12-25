# Changelog

All notable changes to Atlas are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Entries below are derived from the annotated release tags in this repository
(`git tag -n`, `git log <prev>..<tag>`); nothing is listed that the history and
the repository's own release notes cannot evidence. This changelog starts at
v0.8.0: earlier tags (v0.1.0 to v0.7.0) exist in the repository but their changes
are not reconstructed here.

## [Unreleased]

## [0.13.0] - 2026-12-25

### Added
- Full UI redesign: new shell layout with collapsible sidebar, main content area, and AI Agent drawer (`AIAgentDrawer.tsx`).
- Dashboard hero section, stats bar, and header action buttons.
- Reskinned Downloads, Settings, Status, Analytics, Media Library, and Search pages to the new dark design system with Space Grotesk and JetBrains Mono fonts.
- New page shells for Search Hub and Analytics with live-data wiring.
- File thumbnail component (`FileThumbnail.tsx`) covering all supported media types.
- Task progress overlay (`TaskProgressOverlay.tsx`) with animated terminal-output UI.
- Animated terminal output hidden behind the new frontend progress overlay.
- Correct file-type thumbnails for all supported formats via `atlas_media` thumbnail service.
- Improved Atlas app icon (multi-resolution ICO rebuilt from vector source).

### Changed
- CSS design tokens (`tokens.css`) migrated to new palette; Tailwind config extended with brand colours and fonts.
- Sidebar navigation refactored to new theme with hover-guard and active-route highlighting.
- `TopBar` and `StatusBar` updated to match new header layout.
- `Logo` component updated to render the proprietary vector logo.

### Fixed
- Unused imports and dead `bandwidth` prop removed from `DownloadRow` and related components (TypeScript build errors resolved).
- Header offset, dead `ChatPanel` wiring, nav hover guard, and Space Grotesk font-loading issues addressed.
- Failing tests hardened; documented bugs resolved across API routes and agent layer.

## [0.12.0] - 2026-12-25

### Added

- Proprietary `LICENSE` at the repo root (Copyright (c) 2026 Sagar RC, all
  rights reserved; prior written permission required for use).
- Repository-operations hygiene set: `.github/workflows/ci.yml` enforcing
  pytest, mypy, ruff, tsc, eslint, and vitest on every push and pull request;
  `CONTRIBUTING.md`, `SECURITY.md`, issue/PR templates; `CHANGELOG.md`.
- `README.md`: "Known limitations" section evidenced from code and docs;
  proprietary license badge and section; v0.11.0 "What's New" and Related
  projects sections; scoped mypy command aligned to CI.
- Reliability-pass tests in `tests/test_reliability_pass.py`.
- Regression tests for the v0.8.0 download-event fan-out work in
  `tests/test_regression_v080.py`.
- Component tests for the Analytics and Settings pages
  (`apps/web/src/pages/AnalyticsPage.test.tsx`,
  `apps/web/src/pages/SettingsPage.test.tsx`).
- Optional code-signing support in `scripts/build-installer.ps1`: when
  `ATLAS_SIGN_CERT`/`ATLAS_SIGN_PASSWORD` or `ATLAS_SIGN_THUMBPRINT` are set,
  signtool signs both `atlas-service.exe` and `Atlas-Setup.exe`; builds stay
  unsigned otherwise.
- A `requirements.lock` dependency lock file at the repo root.

### Changed

- Regenerated `installer/atlas.ico` as a multi-resolution PNG ICO built from
  the vector logo; `scripts/make_ico.py` updated.
- Version metadata synced to 0.11.0 across `pyproject.toml`,
  `atlas_service.__version__`, `apps/web/package.json`,
  `apps/web/package-lock.json`, `installer/atlas-setup.nsi`, and the root
  `package-lock.json`.
- `pyproject.toml` pytest addopts gained coverage reporting with a
  `--cov-fail-under=45` gate, plus a `pytest-cov` dev dependency and
  `[tool.coverage]` omit/exclude rules.
- SSE `/downloads/stream` progress generator exits as soon as the client
  disconnects, so no orphaned streaming task keeps running per closed
  connection (`apps/api/atlas_service/api/routes/downloads.py`).
- Conversion-queue worker survives a failing job: `_process` failures are
  caught and logged without stopping the worker loop
  (`packages/media/atlas_media/conversion/queue.py`).
- 204 DELETE endpoints declare `response_model=None` across the agents, ai,
  downloads, and media route modules.
- `docs/hardening-maturity-plan.md` baseline updated to v0.11.0, with Phase
  5.1 marked done and the Media Search Hub recorded as Phase 5.2.
- `.gitignore` extended to cover `.coverage`, `.worktrees/`, and `.agents/`.

## [0.11.0] - 2026-12-23

### Added

- Atlas Media Search Hub on the Search page: search across YouTube,
  SoundCloud, and the web, with platform pills, result cards with thumbnails,
  durations, channel names, recent searches kept locally, and a Ctrl+K
  shortcut to focus the search bar.
- URL intercept/inspect flow: pasting an http(s) URL into the search bar opens
  the format inspector (`POST /api/v1/search/inspect` extracts every
  downloadable format via yt-dlp without transferring content), and the inspect
  modal lets the user queue an exact format.
- Agent-backed media search over the bus (`GET /api/v1/search/media`) with
  per-platform rate limiting; SoundCloud declared in the SearchAgent's
  capabilities.

### Changed

- AI chat `SearchContent` action now runs general and YouTube searches
  concurrently (`asyncio.gather`), merges deduplicated results instead of
  discarding web results, and only probes YouTube for media-signalled queries
  or an explicit YouTube platform choice.
- Every route waiting on a correlated bus event now shares one
  `_await_bus_reply` helper (`atlas_service.api.bus_helpers`) with a
  configurable timeout.
- Agent search cache is per-key lock guarded and LRU-capped at 256 entries.
- URL inspection is debounced (400 ms) with in-flight requests aborted on new
  input; channel/uploader metadata is populated in search results.

### Security

- Inspect URLs are validated server-side: http/https schemes only; private,
  loopback, and link-local targets are rejected with 422.

### Fixed

- Addressed the ten review findings raised against the Media Search Hub work
  (commit `e40d09c`) before the v0.11.0 merge.

## [0.10.0] - 2026-12-22

### Added

- Sprint A (reliability core): explicit conversion job state machine
  (queued → running → completed | failed | cancelled) with FFmpeg process
  termination on cancel, exit-code/stderr capture, disk-space checks before
  jobs, and restart recovery marking orphaned RUNNING jobs FAILED; new
  `ffmpeg_exit_code`/`ffmpeg_stderr` columns with Alembic migration
  `0006_conversion_ffmpeg_fields`.
- LLM lifecycle management: `atlas_ai.llm.manager.ModelManager` with explicit
  model states, resumable download (Range requests), 60-second load timeout,
  and corrupted-file detection with re-download; new endpoints
  `GET /api/v1/ai/model/status` and `POST /api/v1/ai/model/prepare`, with
  status banner, progress, and "Prepare AI" action in the chat panel.
- Download event guarantees: per-service and per-agent idempotency sets so
  `event.download.completed` is published and handled exactly once; duplicate
  agent registrations and starts are skipped.
- Restart safety: pending downloads interrupted by a restart are failed or
  re-queued depending on remaining retries.
- Sprint B (observability): trace/correlation IDs on bus envelopes,
  `TracingMiddleware` with an `X-Trace-Id` response header, trace IDs in log
  lines, diagnostics endpoints (`GET /api/v1/diagnostics/traces`,
  `GET /api/v1/diagnostics/export`) and a Diagnostics section with bundle
  export on the Status page.
- Critical-path integration tests (`tests/test_integration_pipelines.py`) and
  tracing tests (`apps/api/tests/test_tracing.py`), plus a standalone conftest
  for the API test directory.
- Sprint C: maturity and extensibility work (per the hardening plan's sprint
  C scope) and the Atlas vision/core-concepts document.

### Fixed

- ConversionQueue now starts and stops in the application lifespan
  unconditionally, so FFmpeg availability is enforced and jobs are processed
  even when the media agent is disabled; `.chunks` artifacts are excluded from
  library indexing and a `scan_for_missing()` pass detects moved/deleted files.

### Changed

- Removed the phase roadmap UI (Roadmap section, PhaseCard, phase badge, and
  the related design tokens) and bumped the version to 0.10.0 across
  `pyproject.toml`, `atlas_service.__version__`, the web package files, and
  the NSIS installer version.

## [0.9.0] - 2026-12-22

### Added

- Conversion as a full modal with format and resolution selectors and a
  progress bar (replacing the inline dropdown).
- Download-directory Browse button backed by a native Windows folder picker
  (`POST /settings/browse-folder`).
- YouTube platform search on the Search page via yt-dlp `ytsearch`, with a
  platform toggle, thumbnail result grid, and download-modal pre-fill.

### Changed

- Non-media extensions (PDF, DOC/X, XLS/X, PPT/X, ZIP, EXE, ISO) are routed to
  aria2/HTTP instead of yt-dlp.
- Sidebar simplified: engines section and current-build badge removed in favour
  of clean workspace navigation.
- Atlas logo `.ico` applied to the executable, installer, and system tray icon.
- Installer model download now uses aria2c for fast chunked transfer.

### Fixed

- Bus event fan-out and AI chat actions verified end to end; confidence
  fallback no longer discards LLM replies; MY-DL resume restarts cleanly on a
  `200` response to a Range request; the frozen build falls back to an
  in-process MY-DL runner when `cli.py` is missing.

### Documentation

- Added the Atlas hardening, reliability, extensibility and architecture
  maturity plan to `docs/hardening-maturity-plan.md`.

## [0.8.0] - 2026-12-21

### Added

- `event.download.{started,completed,failed}` fan-out from every REST, UI, and
  chat download, so the Verification Agent and Media Agent run automatically
  on all transfers.
- New endpoints: `GET /api/v1/search` (agent-backed DuckDuckGo plus local
  search), `GET /api/v1/analytics/storage` (download-directory disk usage),
  and `GET /api/v1/downloads/{id}/verification` (latest verification result).
- Chat panel polls `/ai/llm/status`, shows the model download progress, and
  exposes a "Prepare AI" button; sidebar shows live agent count, storage,
  speed, and version; the status bar reflects real LLM state.
- Windows installer improvements: single model-download owner, upgrade-safe
  taskkill before file copy, bundled aria2c, and async model download
  (commit `71102a3`).

### Changed

- Bandwidth limits are enforced live (aria2c and yt-dlp) without a restart;
  the ChunkManager is wired into the HTTP transfer path; downloads enqueue
  through collision-safe unique filenames; cancel semantics mark the job failed
  as "cancelled by user" rather than pausing it; media library aggregations
  use SQL GROUP BY/SUM instead of full-table scans; Groq model switched to
  `llama-3.3-70b-versatile` (`ATLAS_GROQ_MODEL`).

### Fixed

- Library scans skip `.part`, `.aria2`, `.ytdl`, and `.chunks` artifacts;
  image thumbnails are produced via Pillow; conversion outputs are scanned
  before jobs are marked COMPLETED; the dead `ui_sessions.py` module and the
  DMG magic-byte check were removed.

[Unreleased]: https://github.com/sc8134/Atlas/compare/v0.12.0...HEAD
[0.12.0]: https://github.com/sc8134/Atlas/releases/tag/v0.12.0
[0.11.0]: https://github.com/sc8134/Atlas/releases/tag/v0.11.0
[0.10.0]: https://github.com/sc8134/Atlas/releases/tag/v0.10.0
[0.9.0]: https://github.com/sc8134/Atlas/releases/tag/v0.9.0
[0.8.0]: https://github.com/sc8134/Atlas/releases/tag/v0.8.0
