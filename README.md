<div align="center">

<img src="docs/images/logo.svg" width="120" height="120" alt="Atlas Logo" />

# Atlas AI

**AI-Powered Universal Download & Media Intelligence Platform**

Built by Sagar Roka Chhetri

[![Release](https://img.shields.io/github/v/release/sc8134/Atlas?color=f59e0b&labelColor=0a0f1e&style=flat-square)](https://github.com/sc8134/Atlas/releases)
[![Python](https://img.shields.io/badge/Python-3.12%2B-06b6d4?labelColor=0a0f1e&style=flat-square)](https://python.org)
[![License](https://img.shields.io/badge/License-Proprietary-e11d48?labelColor=0a0f1e&style=flat-square)](LICENSE)
[![Platform](https://img.shields.io/badge/Platform-Windows-475569?labelColor=0a0f1e&style=flat-square)](https://github.com/sc8134/Atlas/releases)
[![Tests](https://img.shields.io/badge/Tests-pytest%20%C2%B7%20mypy%20%C2%B7%20ruff-10b981?labelColor=0a0f1e&style=flat-square)](tests/)

</div>

---

## Install

**One click. No setup. No dependencies.**

Download `Atlas-Setup.exe` from [Releases](https://github.com/sc8134/Atlas/releases/latest), run it, click Next, done.

Atlas installs to `%PROGRAMFILES%\Atlas AI\` and puts a shortcut on your desktop. Everything it needs (engines, AI model, database) is handled automatically on first launch.

**Requirements:** Windows 10 or later with WebView2 (included in Windows 11 and any machine with Edge installed).

---

## What is Atlas

Atlas is a local desktop app that combines an intelligent download manager, a media library, and an AI assistant into a single executable. You tell it what you want in plain English. It figures out the best way to get it.

```
Download the latest Ubuntu ISO
Grab the highest quality version of this YouTube video
Convert my video to mp3
What is currently downloading?
```

Atlas understands intent and acts. No buttons, no settings to configure, no engines to install.

---

## What's New

### v0.13.0: New UI & Hardening

**Complete UI redesign.** New dark navy + purple shell with collapsible sidebar, AI Agent drawer, animated progress overlays, and a live stats bar (internet speed, download ratio, disk space, version). Every page (Downloads, Media Library, Search Hub, Analytics, Settings, Status) reskinned to the new design system.

**File thumbnails everywhere.** Every file in the library shows the correct icon: video, audio, image, PDF, JSON, code, archive, executable. Real image/video previews where available, coloured SVG icons for everything else.

**Terminal output hidden.** Long-running backend tasks (scans, downloads, engine ops) now run silently. The frontend shows an animated progress overlay instead of a raw terminal window.

**Improved Atlas icon.** Multi-resolution ICO rebuilt from vector source (16 → 256 px, all frames sharp).

**Hardening.** 6 previously failing tests fixed, NLP classifier auto-trains on first run if the joblib file is missing, search API parallelised with per-backend timeouts, test coverage raised above 50%.

### v0.12.0: CI, Licensing & Reliability

**CI pipeline.** GitHub Actions workflow running pytest, mypy, ruff, tsc, eslint, and vitest on every push and pull request.

**Proprietary licence.** `LICENSE` file added; licence badge in README.

**Reliability fixes.** SSE streaming exits on client disconnect (no orphaned tasks), conversion-queue worker survives failing jobs, 204 DELETE endpoints declare `response_model=None`.

**Code-signing support.** `build-installer.ps1` signs both `atlas-service.exe` and `Atlas-Setup.exe` when signing env vars are set.

### v0.11.0: Media Search Hub

**Search across YouTube, SoundCloud, and the web.** The Search page is now a media search hub: platform pills (All / YouTube / SoundCloud / Web), result cards with thumbnails, durations, and channel names, recent searches kept locally, and a Ctrl+K shortcut to focus the bar.

**Inspect any media URL before downloading.** `POST /api/v1/search/inspect` extracts every downloadable format via yt-dlp without transferring content, and the inspect modal lets you pick an exact format before queueing the download. Pasting an http(s) URL into the search bar opens inspection automatically (400 ms debounce, in-flight requests aborted on new input).

**Agent-backed media search over the bus.** `GET /api/v1/search/media` routes platform queries to the SearchAgent with per-platform rate limiting; results carry channel/uploader metadata and SoundCloud is declared in the agent's capabilities.

**AI chat search upgraded.** The `SearchContent` action now runs the general and YouTube searches concurrently (`asyncio.gather`), merges deduplicated results instead of discarding web results, and only probes YouTube when the query carries a media signal or an explicit YouTube platform choice.

**Hardened contracts.** Inspect URLs are validated server-side: http/https schemes only, private, loopback, and link-local targets rejected with 422. Every route that waits on a correlated bus event now shares one `_await_bus_reply` helper (`atlas_service.api.bus_helpers`) with a configurable timeout. The agent search cache is per-key lock guarded and LRU-capped at 256 entries.

### v0.10.0: Hardening sprints and release

**Sprints A, B, and C landed back to back:** Sprint A reliability core, Sprint B observability + tracing + critical-path integration tests, Sprint C maturity and extensibility, followed by the v0.10.0 release with the phase roadmap removed from the product UI.

**Conversion queue always starts** in the application lifespan so FFmpeg availability is checked and the worker runs regardless of which agents are enabled; orphaned RUNNING jobs are marked FAILED on restart.


### Phase 5: Media Ecosystem

**Media Library.** Every completed download is automatically scanned and indexed. The Media Library page shows a responsive card grid with thumbnails, duration badges, codec and resolution info, and a built-in HTML5 player for video and audio files.

**FFmpeg integration.** Video and audio conversion built in. Convert to MP4, MKV, WebM, MP3, AAC, FLAC, WAV, OGG. Change resolution (720p, 1080p, 4K). Extract audio from video. Thumbnail extraction at any timestamp.

**Conversion queue.** Queue multiple conversion jobs. Progress tracked per job. Output files automatically indexed into the Media Library.

**Analytics page.** Live stats dashboard: service health, download breakdown by status, media library metrics, bar charts, data received, success rate.

**Search page.** Search media across YouTube, SoundCloud, and the web; paste any URL to inspect its downloadable formats and queue the chosen one.

**Local AI model.** The AI Chat panel now uses Phi-4 Mini (Microsoft) running entirely on your machine via llama-cpp-python. No internet, no API key, no Ollama required. The ~2.3 GB model downloads in the background the first time you open the AI Agent drawer, then loads automatically on later launches.

**Auto-provisioned engines.** aria2c is bundled inside the installer. FFmpeg downloads itself silently on first launch. Users never need to install anything manually.

**Windows installer.** `Atlas-Setup.exe` installs the app, creates shortcuts, registers with Windows Add/Remove Programs, and defers the AI model download to the first time the AI drawer is opened. The user just runs one file.

---

## Pages

| Page | Description |
|---|---|
| Downloads | Queue management, live progress, SSE streaming, filter by status |
| Media Library | Card grid of indexed media, HTML5 player, convert, filter by type |
| Analytics | Live stats: service, downloads, media library, queue |
| Search | Media search hub: YouTube, SoundCloud, and web results; URL inspect with format picker |
| Status | Agent health, engine availability, message bus stats |
| Settings | Download directory, speed limits, engine preference, concurrency |
| AI Chat | Natural language chat powered by local Phi-4 Mini LLM |

---

## Download Engines

| Engine | Purpose | Availability |
|---|---|---|
| yt-dlp | 1000+ streaming sites, quality selection, audio extraction | Bundled (Python package) |
| aria2 | Multi-connection HTTP, large files, torrents | Bundled (extracted on first run) |
| FFmpeg | Media conversion, thumbnail extraction | Auto-downloaded on first launch |
| HTTP | General HTTP/HTTPS direct downloads | Built-in |
| MY-DL | Custom and unsupported sources | Optional (configure path in Settings) |

---

## AI Architecture

```
User message
     |
     v
NLP Classifier (sklearn, intent + slot extraction -- always runs)
     |
     |-- LLM ready --> Phi-4 Mini (PRIMARY)
     |                 Runs locally, no internet, grounded in Atlas
     |                 knowledge dataset (engines, sites, commands)
     |
     +-- LLM unavailable --> Rule-based router (FALLBACK)
                             Uses NLP dataset, structured replies
                             Every exchange logged as training sample
                             Dataset improves continuously
```

Groq cloud API (Option B): set `ATLAS_GROQ_API_KEY` env var for instant Llama 70B via free Groq API while the local model downloads.

---

## Architecture

Atlas ships as a single executable. Everything runs in one process:

```
Atlas-Setup.exe  (Windows installer, 33 MB)
  |
  installs
  |
  v
atlas-service.exe  (94 MB, PyInstaller bundle)
  |-- FastAPI service  (127.0.0.1, dynamic port, session cookie auth)
  |-- React frontend   (served at /ui, bundled inside exe)
  |-- pystray tray     (keeps service alive after window close)
  |-- pywebview window (native desktop window via WebView2)
```

Layered Clean Architecture: Domain → Application → Infrastructure → API. No business logic in the API layer.

```
apps/
  api/        atlas_service: FastAPI, container, routes, migrations
  web/        React 18, TypeScript, Vite, Tailwind CSS

packages/
  ai-core/    atlas_ai: NLP, pipeline, LLM provider, training logger
  my-engine/  Download engine contracts, registry, HTTP + yt-dlp + aria2
  my-dl/      MY-DL CLI adapter
  agents/     atlas_agents: message bus, 6 agents (Download, Search, Media,
              Browser, System, Verification)
  media/      atlas_media: FFmpeg probe/convert/thumbnail, media library,
              thumbnail service, conversion queue

database/     Alembic migrations (5 revisions, SQLite)
vendor/       Bundled binaries (aria2c.exe)
installer/    NSIS installer script
scripts/      PyInstaller spec, build-installer.ps1, train_nlp.py, validate.ps1
tests/        pytest suites: domain, engines, agents, media, AI core,
              service API, and the focused reliability passes
```

---

## Build from Source

**Prerequisites:** Python 3.12+, Node 18+, .venv, NSIS 3.x (for installer)

```powershell
git clone https://github.com/sc8134/Atlas.git
cd Atlas

# Python setup
python -m venv .venv
.venv\Scripts\python -m pip install -e .[dev]

# Frontend
cd apps\web && npm install && cd ..\..

# Train NLP classifier
.venv\Scripts\python scripts\train_nlp.py

# Run from source (no build needed)
.venv\Scripts\python -m atlas_service

# Build installer (frontend + exe + NSIS in one command)
.\scripts\build-installer.ps1
# Output: installer\Atlas-Setup.exe
```

---

## Validation

```powershell
# Full suite
.\scripts\validate.ps1

# Python only
.venv\Scripts\python -m pytest          # full suite
.venv\Scripts\python -m mypy apps\api packages\my-engine packages\my-dl tests   # type check (same scope as scripts/validate.ps1 and CI)
.venv\Scripts\python -m ruff check .    # lint

# Frontend only
cd apps\web
npx tsc --noEmit
npm run lint
npm test                                # component tests
```

---

## Roadmap

| Phase | Scope | Status |
|---|---|---|
| 1 | FastAPI service, SQLite, pywebview, pystray, React UI | Done |
| 2 | MY-Engine: queue, chunks, retries, verification, bandwidth, storage, yt-dlp, aria2 | Done |
| 3 | AI Core: NLP, intent classifier, knowledge base, memory, conversation | Done |
| 4 | Agent framework, UI redesign, status-driven colors, stat cards | Done |
| 5 | Media Ecosystem: FFmpeg, media library, player, thumbnails, conversion, local LLM, installer | Done |
| **5.1** | **Hardening sprints A, B, and C: reliability core, observability + tracing + critical-path tests, maturity and extensibility** | **Done (v0.10.0)** |
| **5.2** | **Media Search Hub: YouTube/SoundCloud/web platform search, URL inspect + format picker, hardened bus/search contracts** | **Done (v0.11.0)** |
| 6 | Cloud Platform: accounts, sync, remote downloads, web dashboard | Planned |

---

## Known limitations
These limitations are evidenced by the code and docs in this repository; they are documented as-is, not as promises to fix.

- **Windows only.** Atlas ships as a Windows installer (`Atlas-Setup.exe`, NSIS) and requires Windows 10 or later with WebView2. The bundled engine binary (`vendor/aria2c.exe`) and the native folder picker (`POST /settings/browse-folder`, backed by a PowerShell `FolderBrowserDialog`) are Windows-specific. There is no macOS or Linux build.
- **Local, single-user scope.** The service binds to `127.0.0.1` on a dynamic port with session-cookie auth. It is designed for one machine and one local user, not for exposure to a network. Accounts, sync, remote downloads, and the cloud dashboard (Phase 6) are planned, not implemented.
- **First-launch network and disk dependency.** FFmpeg downloads itself silently on first launch; the ~2.3 GB Phi-4 Mini model download is deferred until the user first opens the AI Agent drawer. Until the model is ready the chat falls back to the NLP classifier and rule-based router; the optional Groq fallback requires `ATLAS_GROQ_API_KEY`.
- **Engine availability is environmental.** MY-DL is optional and only used when its path is configured in Settings. Conversion depends on FFmpeg availability, and download engine choice depends on what is provisioned on the machine; the graceful-degradation matrix in `docs/hardening-maturity-plan.md` documents the intended behaviour per missing dependency.
- **Installer is not code-signed.** Signing (and deterministic builds) are tracked as open items in `docs/hardening-maturity-plan.md` (release and packaging maturity), so the executable and installer currently carry no signature.
- **Untested ceilings.** Large media libraries (1k to 10k items), concurrent download/conversion limits, and memory ceilings for the LLM plus multiple FFmpeg jobs are documented as open hardening items rather than tested guarantees.
---
## License

Proprietary. All rights reserved by Sagar RC. Modification, testing, and
redistribution require the author's prior written permission. See `LICENSE`
for details.

---

## Related projects

**[ShoreKeep](https://github.com/sc8134/ShoreKeep)** - a companion tool by the same author.

---

<div align="center">

Built with purpose by Sagar Roka Chhetri

*Users should tell Atlas what they want, not how to do it.*

</div>
