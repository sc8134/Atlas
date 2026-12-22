# Agent Topic Ownership

This table maps every topic defined in `atlas_agents/bus/topics.py` to the agent(s) that publish (P) or consume (C) it. An agent that both publishes and consumes a topic shows PC.

Topics are grouped by their naming prefix: **command.** (single primary consumer), **event.** (may have multiple consumers), and **telemetry.** (metrics).

---

## Commands

| Topic | DownloadAgent | SearchAgent | MediaAgent | BrowserAgent | SystemAgent | VerificationAgent |
|-------|:---:|:---:|:---:|:---:|:---:|:---:|
| `command.download.start` | C | | | | | |
| `command.download.pause` | | | | | | |
| `command.download.resume` | | | | | | |
| `command.download.cancel` | | | | | | |
| `command.download.retry` | | | | | | |
| `command.search.query` | | C | | | | |
| `command.media.convert` | | | C | | | |
| `command.media.thumbnail` | | | C | | | |
| `command.verification.verify` | | | | | | C |
| `command.browser.fetch` | | | | C | | |
| `command.system.snapshot` | | | | | C | |

> **Notes on command.download.pause/resume/cancel/retry:** These are defined in `Topics` as named constants but are not currently subscribed to by any agent — pause/resume/cancel/retry are called directly on `DownloadService` by the API layer. They are reserved for future agent-driven lifecycle control.

---

## Events

| Topic | DownloadAgent | SearchAgent | MediaAgent | BrowserAgent | SystemAgent | VerificationAgent |
|-------|:---:|:---:|:---:|:---:|:---:|:---:|
| `event.download.started` | P | | | | | |
| `event.download.progress` | P | | | | | |
| `event.download.completed` | P | | C | | | C |
| `event.download.failed` | P | | | | | |
| `event.download.paused` | P | | | | | |
| `event.search.completed` | | P | | | | |
| `event.verification.completed` | | | | | | P |
| `event.verification.failed` | | | | | | P |
| `event.media.thumbnail.ready` | | | P | | | |
| `event.media.convert.completed` | | | P | | | |
| `event.media.library.updated` | | | P | | | |
| `event.agent.health` | | | | | P | |
| `event.agent.task_started` | P | P | P | P | P | P |
| `event.agent.task_completed` | P | P | P | P | P | P |
| `event.agent.task_failed` | P | P | P | P | P | P |
| `event.browser.resource_discovered` | | | | P | | |

> **event.agent.task_started/completed/failed:** Published by every agent via `BaseAgent._emit_task_started/completed/failed()`. No agent subscribes to these — they are consumed by the diagnostics layer and observable externally via the DLQ/bus stats API.

---

## Telemetry

| Topic | DownloadAgent | SearchAgent | MediaAgent | BrowserAgent | SystemAgent | VerificationAgent |
|-------|:---:|:---:|:---:|:---:|:---:|:---:|
| `telemetry.bus.stats` | | | | | | |
| `telemetry.system.snapshot` | | | | | P | |

> **telemetry.bus.stats:** Published internally by `MessageBus` itself, not by any agent.

---

## Legend

| Symbol | Meaning |
|--------|---------|
| **C** | Agent consumes (subscribes to) this topic |
| **P** | Agent publishes to this topic |
| **PC** | Agent both publishes and consumes this topic |
| *(blank)* | Agent has no involvement with this topic |

---

## Source references

- Topic constants: `packages/agents/atlas_agents/bus/topics.py`
- DownloadAgent subscriptions: `packages/agents/atlas_agents/download_agent.py` → `start()`
- SearchAgent subscriptions: `packages/agents/atlas_agents/search_agent.py` → `start()`
- MediaAgent subscriptions: `packages/agents/atlas_agents/media_agent.py` → `start()`
- BrowserAgent subscriptions: `packages/agents/atlas_agents/browser_agent.py` → `start()`
- SystemAgent subscriptions: `packages/agents/atlas_agents/system_agent.py` → `start()`
- VerificationAgent subscriptions: `packages/agents/atlas_agents/verification_agent.py` → `start()`
- Lifecycle events published by all agents: `packages/agents/atlas_agents/base.py` → `_emit_task_*`
- Download lifecycle events published by DownloadService (source_agent="download.service"): `apps/api/atlas_service/application/download_service.py`
