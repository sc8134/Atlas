<div align="center">

<img src="docs/images/logo.svg" width="120" height="120" alt="Atlas Logo" />

# Atlas

**AI-Powered Universal Download Platform**

Built by Sagar Roka Chhetri

[![Release](https://img.shields.io/github/v/release/sc8134/Atlas?color=f59e0b&labelColor=0a0f1e&style=flat-square)](https://github.com/sc8134/Atlas/releases)
[![Python](https://img.shields.io/badge/Python-3.12%2B-06b6d4?labelColor=0a0f1e&style=flat-square)](https://python.org)
[![License](https://img.shields.io/badge/License-MIT-10b981?labelColor=0a0f1e&style=flat-square)](LICENSE)
[![Platform](https://img.shields.io/badge/Platform-Windows-475569?labelColor=0a0f1e&style=flat-square)](https://github.com/sc8134/Atlas/releases)

</div>

---



---

## What is Atlas

Atlas is a download platform that combines a smart download engine, a multi-engine architecture, and a clean desktop interface into a single packaged application. The name comes from the Greek Titan who carries the world, and from the atlas book, a structured collection of everything mapped and known. That is exactly what Atlas does for your downloads: it carries the load and keeps everything organized.

You paste a URL. Atlas figures out the best way to get it, picks the right engine, manages the connection, handles retries, verifies the file, and puts it where it belongs.

---

## Interface

The interface is built around a cartographic dark design language. Deep navy backgrounds, amber accents for active state and controls, cyan for live data like speed and progress, and JetBrains Mono for all numeric readouts. Every download is a row with a colored left-edge strip that tells you its status before you read a word.

The app runs as a native desktop window powered by WebView2, the same engine behind Microsoft Edge, with a system tray icon that keeps it alive even after you close the window.

---

## Core Features

**Smart engine selection.** Atlas looks at your URL and picks the right tool automatically. YouTube and media sites go through yt-dlp. Large HTTP files and torrents go through aria2 with up to 16 parallel connections. General HTTP downloads use the built-in streaming engine. Custom and unsupported sources route through MY-DL.

**Parallel chunk downloads.** Large files are split into chunks and downloaded simultaneously across multiple connections. If the connection drops, Atlas resumes from the last verified chunk, not from the beginning.

**Automatic retry.** Failed connections retry with exponential backoff and jitter. Atlas tracks retry history per download so you can see exactly what happened and when.

**File verification.** Every completed download is verified by SHA-256 and MD5 checksum and file size. Partial or corrupted files are detected before they reach your library.

**Bandwidth control.** Set global or per-download speed limits using a token bucket rate limiter. The sidebar shows your live total bandwidth at all times.

**Smart storage.** Downloads are organized into category folders automatically based on file type: Videos, Music, Documents, Software, Images, Archives, Torrents. Duplicate detection prevents the same file from being downloaded twice.

**Priority queue.** Four priority levels (Low, Normal, High, Critical) with configurable concurrency. The queue persists across service restarts so nothing is lost if you reboot.

---

## Download Engines

| Engine | Purpose | Status |
|--------|---------|--------|
| yt-dlp | Video and audio from 1000+ sites | Bundled |
| aria2 | Multi-connection HTTP and torrents | Requires aria2c on PATH |
| HTTP | General HTTP and HTTPS downloads | Built-in |
| MY-DL | Custom and unsupported sources | Requires MY-DL CLI |

---

## Architecture

Atlas is a single PyInstaller packaged executable that runs three things together:

```
atlas-service.exe
  FastAPI service (127.0.0.1, dynamic port, bearer token auth)
  React frontend (served at /ui, bundled inside the exe)
  pystray tray (system tray icon, keeps service alive)
  pywebview window (native desktop window via WebView2)
```

The service follows Clean Architecture with four strict layers: Domain (entities and ports), Application (use cases), Infrastructure (engines, repositories, storage), and API (routes and schemas). No business logic lives in the API layer. No hardcoded values anywhere.

The frontend is React 18 with TypeScript and Vite, built to static files and bundled into the exe. All fonts (Space Grotesk, Inter, JetBrains Mono) are bundled so the UI works fully offline inside the WebView2 window.

For a full architecture description see `docs/architecture.md`.

---

## Getting Started

### Run from the release

1. Download `Atlas-AI-v0.2.0-windows-x64.zip` from the [Releases](https://github.com/sc8134/Atlas/releases) page.
2. Extract `atlas-service.exe` to any folder.
3. Run `atlas-service.exe`.

The Atlas window opens automatically. The tray icon appears in your system tray. Downloads continue running if you close the window.

**Requirements:** Windows 10 or later. WebView2 runtime is included in Windows 11 and in any machine with Microsoft Edge installed.

---

### Build from source

**Step 1. Clone and set up Python**

```powershell
git clone https://github.com/sc8134/Atlas.git
cd Atlas
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e .[dev]
```

**Step 2. Build the frontend**

```powershell
cd apps\web
npm install
npm run build
cd ..\..
```

**Step 3. Train the NLP classifier**

```powershell
.venv\Scripts\python.exe scripts\train_nlp.py
```

This loads the six intent datasets, trains the scikit-learn classifier, and saves the model to `packages/ai-core/atlas_ai/nlp/model/intent_classifier.joblib`. The model file is not committed to git; it is a build artifact you regenerate from the datasets.

**Step 4. Package the exe**

```powershell
.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --workpath build\pyinstaller --distpath build\service scripts\atlas-service.spec
```

**Step 5. Run**

```powershell
build\service\atlas-service.exe
```

Start the service directly from the venv without packaging:

```powershell
.venv\Scripts\python.exe -m atlas_service
```

The service applies migrations, writes its descriptor and bearer token to `%LOCALAPPDATA%\AtlasAI\service.json`, starts the tray, and opens the WebView2 window.

---

## Project Layout

```
apps/
  api/              FastAPI service (atlas_service Python package)
  web/              React frontend (Vite, TypeScript, Tailwind)

packages/
  ai-core/          AI Core (atlas_ai): NLP, conversation, memory, knowledge, routing
  my-engine/        Download engine contracts, registry, and HTTP engine
  my-dl/            Adapter for the MY-DL command line tool

database/
  migrations/       Alembic migration revisions

datasets/
  greetings.json          Training examples for greet intent
  download_commands.json  Training examples for download_file intent
  media_commands.json     Training examples for media_action intent
  search_commands.json    Training examples for search_content intent
  system_commands.json    Training examples for system_control intent
  troubleshooting_commands.json  Training examples for troubleshoot intent

docs/
  architecture.md   Layer diagram and dependency rules
  open-points.md    Decisions deferred to future phases
  validation/       Per-phase validation reports
  images/           Logo and screenshots

scripts/
  atlas-service.spec    PyInstaller build spec
  train_nlp.py          Trains the intent classifier and saves the model
  smoke_service.py      Socket-level smoke check
  validate.ps1          Full validation loop (pytest, mypy, ruff, build)

tests/              Python unit and integration tests
```

---

## Validation

Run the full validation loop from the repo root:

```powershell
.\scripts\validate.ps1
```

This runs Alembic migrations against a temporary database, pytest (121 tests), mypy, ruff, the service socket smoke check, and the frontend typecheck, lint, Vitest, and production build. Results are written to `docs/validation/`.

---

## Roadmap

| Phase | Scope | Status |
|-------|-------|--------|
| 1 | Foundation: FastAPI service, SQLite, pywebview window, pystray tray, React UI | Done |
| 2 | MY-Engine download core: queue, chunks, retries, verification, bandwidth, storage, yt-dlp, aria2 | Done |
| 3 | AI Core: NLP engine, intent classifier, knowledge base, memory layer, conversation layer, AI Chat panel | Done |
| 4 | Agent Framework: Download, Search, Media, Browser, System, Verification agents | Planned |
| 5 | Media Ecosystem: FFmpeg integration, media library, player, thumbnails, metadata | Planned |
| 6 | Cloud Platform: accounts, sync, remote downloads, web dashboard, team features | Planned |

---

## License

MIT. See `LICENSE` for details.

---

<div align="center">

Built with purpose by Sagar Roka Chhetri

*Users should tell Atlas what they want, not how to do it.*

</div>
