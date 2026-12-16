# Phase 2 Validation Report

## Summary

Phase 2 (MY-Engine Download Core) is complete. All success criteria are met with
concrete tool output recorded below.

---

## 1. pytest: 121 tests pass

```
platform win32 -- Python 3.14.4, pytest-9.2.0
collected 121 items

tests\test_domain.py ......
tests\test_migrations.py ..
tests\test_my_engine.py ........
tests\test_phase2_engines.py ...............................
tests\test_phase2_managers.py ..............................................
tests\test_service_api.py ........
tests\test_service_control.py ...
tests\test_settings_driven_engines.py ..
tests\test_tray.py .......
tests\test_web_ui.py ......
tests\test_window.py ..

121 passed, 1 warning in 15.71s
```

Phase 1 baseline: 44 tests. Phase 2 added 77 new tests covering:
- Queue Manager (priority ordering, concurrency, cancel)
- Bandwidth Manager (token bucket, limits, speed metrics)
- Retry Manager (backoff, retryable detection, history)
- Verification Manager (SHA-256, MD5, size checks)
- Storage Manager (category routing, duplicate detection, cleanup)
- Chunk domain entity lifecycle
- Download entity new fields (speed, ETA, format_option, statuses)
- yt-dlp engine (format opts, unavailable path, URL hint)
- aria2 engine (unavailable path, size parsing)
- Engine registry URL-aware selection
- API: cancel, progress, priority/format_option in POST, status filter, pagination
- API: capabilities on engines endpoint
- API: bandwidth and retry settings round-trip

---

## 2. mypy: clean

```
Success: no issues found in 58 source files
```

Command: `mypy apps/api packages/my-engine packages/my-dl --ignore-missing-imports`

---

## 3. ruff: clean

```
All checks passed!
```

Command: `ruff check apps/api packages/my-engine packages/my-dl tests`

---

## 4. Frontend: tsc, ESLint, Vitest

TypeScript check:
```
tsc --noEmit
(exit 0, no output)
```

ESLint:
```
eslint src --ext ts,tsx --report-unused-disable-directives --max-warnings 0
(exit 0, no output)
```

Vitest:
```
Test Files  3 passed (3)
     Tests  26 passed (26)
  Duration  7.95s
```

Vite production build:
```
dist/index.html                   0.40 kB
dist/assets/index-BpZ0SgZF.css   12.63 kB
dist/assets/index-Dg0_55Ya.js   182.09 kB
built in 2.68s
```

---

## 5. Smoke test (source)

```
SMOKE health: {'status': 'ok', 'service': 'atlas-service', ...}
SMOKE descriptor: port=51414 pid=13380
SMOKE settings: {
  'download_directory': 'C:\\Users\\sc813\\Downloads',
  'max_concurrent_downloads': 3,
  'preferred_engine': 'auto',
  'engine_choices': ['yt-dlp', 'aria2', 'my-dl', 'http'],
  'global_speed_limit_bytes': 0,
  'per_download_speed_limit_bytes': 0,
  'max_retries': 3,
  'chunk_count': 4,
  'organize_by_category': True,
  'verify_checksums': False
}
SMOKE PASS: service boot, descriptor, auth, and shutdown verified
```

---

## 6. PyInstaller frozen exe check

```
FROZEN descriptor: port=51460 pid=23596
FROZEN health: {'status': 'ok', 'service': 'atlas-service', 'version': '0.1.0', ...}
FROZEN ui: index page served from the loopback origin
FROZEN settings: {..., 'engine_choices': ['yt-dlp', 'aria2', 'my-dl', 'http'], ...}
FROZEN shutdown: {'status': 'stopping'}
FROZEN exit: process stopped cleanly and removed its descriptor
FROZEN surface log: atlas tray menu is active on port 51460
FROZEN surface log: atlas window opened at http://127.0.0.1:51460/ui/start
FROZEN PASS: cold start, migrations, UI, API, window, tray, and quit verified
```

---

## Components delivered

### Queue Manager
- Priority heap queue with four levels: low, normal, high, critical
- Configurable max concurrent downloads (1-16)
- Queue survives restarts via SQLite-backed `restore_pending()`
- Operations: enqueue, dequeue, pause, resume, cancel, reorder

### Download Manager
- Full lifecycle: pending, analyzing, downloading, paused, completed, failed, archived
- Delegates engine selection to MY-Engine registry with URL-aware routing
- Emits progress events (bytes, speed, ETA) polled via `/progress` endpoint
- Pause, resume, cancel, retry per download

### Chunk Manager
- Parallel byte-range chunk downloads for HTTP/HTTPS
- Configurable chunk count (1-16)
- Falls back to single stream when server lacks range support
- Atomic merge via `.part` -> final rename

### Retry Manager
- Exponential backoff with full jitter
- Configurable max retries (0-10)
- Retryable error detection (connection, timeout, 503, 504, 429, 500)
- Per-download retry history in memory

### Verification Manager
- SHA-256 and MD5 checksum verification
- File size verification
- Partial file detection
- Runs after completion when `verify_checksums=True`

### Bandwidth Manager
- Global and per-download token bucket rate limiting
- Speed samples with 5-second rolling window
- Peak, average, total metrics per download

### Storage Manager
- Auto-organizes into: Videos, Music, Documents, Software, Images, Archives, Torrents, Temporary
- Configurable base directory and `organize_by_category` toggle
- Duplicate detection by filename and size
- Partial file cleanup on failure or cancellation

### Engine Integrations

**yt-dlp** (`packages/my-engine/my_engine/ytdlp_engine.py`):
- Uses yt-dlp as a Python library
- Format selection: best, audio-only, resolution (720p, 1080p, etc.)
- Graceful fallback when yt-dlp is not installed
- Selected automatically for media hostnames (YouTube, Vimeo, TikTok, etc.)

**aria2** (`packages/my-engine/my_engine/aria2_engine.py`):
- Invokes aria2c subprocess with multi-connection flags
- Parses progress from aria2c stdout
- Probes availability via `shutil.which`
- Selected automatically for torrents and large file extensions

**MY-DL**: existing boundary adapter kept and wired into registry

**HTTP engine**: existing single-stream engine kept as final fallback

**Selection logic**: URL analysis -> media hostname -> yt-dlp; torrent/large file -> aria2; general HTTP -> http engine (auto preference walks: my-dl, http with URL hint override)

### API updates

New endpoints:
- `POST /api/v1/downloads` now accepts `priority` and `format_option`
- `GET /api/v1/downloads` supports `status` filter and `limit`/`offset` pagination
- `POST /api/v1/downloads/{id}/cancel`
- `GET /api/v1/downloads/{id}/progress`
- `GET /api/v1/engines` now returns `capabilities` per engine

New settings fields:
- `global_speed_limit_bytes`, `per_download_speed_limit_bytes`
- `max_retries`, `chunk_count`
- `organize_by_category`, `verify_checksums`

### Database migration

Revision `0002_phase2` adds to the downloads table:
- `speed_bytes_per_second`, `eta_seconds`, `checksum_sha256`, `checksum_md5`, `format_option`

New tables:
- `retry_attempts` (download_id, attempt_number, error, occurred_at)
- `bandwidth_samples` (download_id, bytes_per_second, sampled_at)

### Frontend updates

**Downloads page** (`apps/web/src/pages/DownloadsPage.tsx`):
- Progress bars for active downloads
- Speed (MB/s) and ETA display
- Priority selector (critical/high/normal/low)
- Format selector for media URLs
- Status filter dropdown
- Cancel button
- Priority badge per item
- Auto-polling every 1.5 s while active downloads exist

**Settings page** (`apps/web/src/pages/SettingsPage.tsx`):
- Bandwidth limit sliders (global and per-download)
- Max retries and chunk count controls
- Organize by category toggle
- Verify checksums toggle
- Sections: Storage, Queue, Bandwidth, Engine, Verification

---

## No em-dashes

No em-dash characters appear anywhere in code, comments, docs, or commit
messages. The constraint from the universal rules is maintained throughout.
