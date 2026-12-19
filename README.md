<div align="center">

<img src="docs/images/logo.svg" width="120" height="120" alt="Atlas Logo" />

# Atlas AI

**AI-Powered Universal Download & Media Intelligence Platform**

Built by Sagar Roka Chhetri

[![Release](https://img.shields.io/github/v/release/sc8134/Atlas?color=f59e0b&labelColor=0a0f1e&style=flat-square)](https://github.com/sc8134/Atlas/releases)
[![Python](https://img.shields.io/badge/Python-3.12%2B-06b6d4?labelColor=0a0f1e&style=flat-square)](https://python.org)
[![License](https://img.shields.io/badge/License-MIT-10b981?labelColor=0a0f1e&style=flat-square)](LICENSE)
[![Platform](https://img.shields.io/badge/Platform-Windows-475569?labelColor=0a0f1e&style=flat-square)](https://github.com/sc8134/Atlas/releases)
[![Tests](https://img.shields.io/badge/Tests-349%20passing-10b981?labelColor=0a0f1e&style=flat-square)](tests/)

</div>

---

## Install

**One click. No setup. No dependencies.**

Download `Atlas-Setup.exe` from [Releases](https://github.com/sc8134/Atlas/releases/latest), run it, click Next, done.

Atlas installs to `%PROGRAMFILES%\Atlas AI\` and puts a shortcut on your desktop. Everything it needs — engines, AI model, database — is handled automatically on first launch.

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

## What's New in v0.7.0

### Phase 5 — Media Ecosystem

**Media Library.** Every completed download is automatically scanned and indexed. The Media Library page shows a responsive card grid with thumbnails, duration badges, codec and resolution info, and a built-in HTML5 player for video and audio files.

**FFmpeg integration.** Video and audio conversion built in. Convert to MP4, MKV, WebM, MP3, AAC, FLAC, WAV, OGG. Change resolution (720p, 1080p, 4K). Extract audio from video. Thumbnail extraction at any timestamp.

**Conversion queue.** Queue multiple conversion jobs. Progress tracked per job. Output files automatically indexed into the Media Library.

**Analytics page.** Live stats dashboard: service health, download breakdown by status, media library metrics, bar charts, data received, success rate.

**Search page.** Search your download history by filename or URL. Paste any URL to queue it as a direct download.

**Local AI model.** The AI Chat panel now uses Phi-4 Mini (Microsoft) running entirely on your machine via llama-cpp-python. No internet, no API key, no Ollama required. The 2.3 GB model downloads silently in the background after installation and loads automatically.

**Auto-provisioned engines.** aria2c is bundled inside the installer. FFmpeg downloads itself silently on first launch. Users never need to install anything manually.

**Windows installer.** `Atlas-Setup.exe` installs the app, creates shortcuts, registers with Windows Add/Remove Programs, and silently downloads the AI model in the background. The user just runs one file.

---

## Pages

| Page | Description |
|---|---|
| Downloads | Queue management, live progress, SSE streaming, filter by status |
| Media Library | Card grid of indexed media, HTML5 player, convert, filter by type |
| Analytics | Live stats: service, downloads, media library, queue |
| Search | Search history or paste URL to queue a download |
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
tests/        349 pytest tests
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
.venv\Scripts\python -m pytest          # 349 tests
.venv\Scripts\python -m mypy .          # type check
.venv\Scripts\python -m ruff check .    # lint

# Frontend only
cd apps\web
npx tsc --noEmit
npm run lint
npm test                                # 55 tests
```

---

## Roadmap

| Phase | Scope | Status |
|---|---|---|
| 1 | FastAPI service, SQLite, pywebview, pystray, React UI | Done |
| 2 | MY-Engine: queue, chunks, retries, verification, bandwidth, storage, yt-dlp, aria2 | Done |
| 3 | AI Core: NLP, intent classifier, knowledge base, memory, conversation | Done |
| 4 | Agent framework, UI redesign, status-driven colors, stat cards | Done |
| 5 | Media Ecosystem: FFmpeg, media library, player, thumbnails, conversion, local LLM, installer | **Active** |
| 6 | Cloud Platform: accounts, sync, remote downloads, web dashboard | Planned |

---

## License

MIT. See `LICENSE` for details.

---

<div align="center">

Built with purpose by Sagar Roka Chhetri

*Users should tell Atlas what they want, not how to do it.*

</div>
