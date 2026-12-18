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

## What is Atlas

Atlas is a download platform that combines a smart download engine, a multi-engine architecture, and a clean desktop interface into a single packaged application. The name comes from the Greek Titan who carries the world, and from the atlas book, a structured collection of everything mapped and known. That is exactly what Atlas does for your downloads: it carries the load and keeps everything organized.

You paste a URL. Atlas figures out the best way to get it, picks the right engine, manages the connection, handles retries, verifies the file, and puts it where it belongs.

---

## What's New in v0.6.0

**Complete UI redesign.** The interface has been rebuilt from scratch with a new design language:

- **Sidebar** — 280px pure black panel with a gold gradient border, engine status pills, live speed sparkline, Phase 4 build badge, and a user block showing your initials.
- **Download rows** — each row is fully color-coded by status. Downloading rows are amber-tinted, completed rows are green, failed rows are red, queued rows are slate. Every row has a thumbnail slot, left-edge status strip, engine pill, priority badge, and JetBrains Mono numeric data.
- **Stat cards** — five summary cards (Total, Bandwidth, Success, Speed, Agents) displayed above the download list in a single row.
- **Roadmap section** — six phase cards (Phase 1 through 6) below the list, color-coded done/active/planned.
- **Status bar** — white bottom bar with five live stats, an AI health dot, and a build badge.
- **Top bar** — white gradient header with Inter 800 title, warm search input, and an amber New Download button.
- **Settings page** — centered two-column layout with white cards, amber toggles, and light inputs.
- **Status page** — white card system matching the new light design.

---

## Interface

The interface runs on a warm-grey background (`#f0f2f5`) with white card surfaces that lift cleanly off the page. The sidebar remains pure black with a gold gradient border — a premium dark panel anchoring the left edge. Amber (`#f59e0b`) is used for active state, controls, and downloading status. Green (`#10b981`) for completed. Red (`#ef4444`) for failed. Cyan (`#06b6d4`) for live speed data. JetBrains Mono is used exclusively for all numeric readouts.

The app runs as a native desktop window powered by WebView2, with a system tray icon that keeps it alive after the window is closed.

---

## Core Features

**Smart engine selection.** Atlas looks at your URL and picks the right tool automatically. YouTube and media sites go through yt-dlp. Large HTTP files and torrents go through aria2 with up to 16 parallel connections. General HTTP downloads use the built-in streaming engine. Custom sources route through MY-DL.

**Parallel chunk downloads.** Large files are split into chunks and downloaded simultaneously. If the connection drops, Atlas resumes from the last verified chunk.

**Automatic retry.** Failed connections retry with exponential backoff and jitter. Atlas tracks retry history per download.

**File verification.** Every completed download is verified by SHA-256 and MD5 checksum and file size.

**Bandwidth control.** Set global or per-download speed limits. The sidebar shows live total bandwidth at all times.

**Smart storage.** Downloads are organized into category folders automatically: Videos, Music, Documents, Software, Images, Archives, Torrents.

**Priority queue.** Four priority levels (Low, Normal, High, Critical) with configurable concurrency. The queue persists across service restarts.

**AI Chat.** Ask Atlas to queue downloads, check status, pause or resume, or answer questions about your library. The AI Chat panel slides in from the right.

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
  FastAPI service (127.0.0.1, dynamic port, session cookie auth)
  React frontend (served at /ui, bundled inside the exe)
  pystray tray (system tray icon, keeps service alive)
  pywebview window (native desktop window via WebView2)
```

The service follows Clean Architecture with four strict layers: Domain, Application, Infrastructure, and API. No business logic lives in the API layer.

The frontend is React 18 with TypeScript, Vite, and Tailwind CSS. All fonts (Space Grotesk, Inter, JetBrains Mono) are bundled so the UI works fully offline inside the WebView2 window.

For a full architecture description see `docs/architecture.md`.

---

## Getting Started

### Run from the release

1. Download `Atlas-AI-v0.6.0-windows-x64.zip` from the [Releases](https://github.com/sc8134/Atlas/releases) page.
2. Extract `atlas-service.exe` to any folder.
3. Run `atlas-service.exe`.

The Atlas window opens automatically. The tray icon appears in your system tray.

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
  greetings.json
  download_commands.json
  media_commands.json
  search_commands.json
  system_commands.json
  troubleshooting_commands.json

docs/
  architecture.md
  open-points.md
  validation/       Per-phase validation reports
  images/           Logo and screenshots

scripts/
  atlas-service.spec    PyInstaller build spec
  train_nlp.py          Trains the intent classifier
  smoke_service.py      Socket-level smoke check
  validate.ps1          Full validation loop

tests/              Python unit and integration tests
```

---

## Validation

Run the full validation loop from the repo root:

```powershell
.\scripts\validate.ps1
```

This runs Alembic migrations, pytest, mypy, ruff, the service smoke check, and the frontend typecheck, lint, Vitest, and production build.

Frontend only:

```powershell
cd apps\web
npx tsc --noEmit       # TypeScript
npm run build          # Vite production build
npx eslint src --ext ts,tsx --max-warnings 0
npx vitest run         # 46 tests
```

---

## Roadmap

| Phase | Scope | Status |
|-------|-------|--------|
| 1 | Foundation: FastAPI service, SQLite, pywebview window, pystray tray, React UI | Done |
| 2 | MY-Engine download core: queue, chunks, retries, verification, bandwidth, storage, yt-dlp, aria2 | Done |
| 3 | AI Core: NLP engine, intent classifier, knowledge base, memory layer, conversation layer, AI Chat panel | Done |
| 4 | Atlas RC: Agent Framework, approved UI redesign, status-driven row colors, stat cards, roadmap section | Active |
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
