# ADR 001 – In-Process Async Pub/Sub Message Bus

**Status:** Accepted  
**Date:** 2024-12  
**Deciders:** Atlas core team

---

## Context

Atlas runs as a single Windows desktop process launched by a tray icon launcher. All features—downloading, searching, media conversion, file verification, and AI chat—must cooperate without blocking the user interface. We needed a mechanism to decouple these components so each one can evolve independently and failures in one component (e.g., a media conversion error) cannot crash another (e.g., an in-flight download).

The constraints driving this decision were:

- **Single-process, single-machine**: Atlas is a local desktop application. There is no server, no container orchestration, no network separation. Using a network-based queue (Redis, RabbitMQ) would add an external process that the user has not installed and cannot be bundled in the installer.
- **No background service requirement**: Users should not need to run a Redis server or a Celery worker just to download a file.
- **Async Python already in use**: The service layer already runs under Uvicorn / asyncio. An in-process asyncio-native bus fits naturally and avoids thread-to-coroutine bridging.
- **Dead-letter persistence for reliability**: We need to surface failed message deliveries without losing them on restart. A lightweight SQLite-backed DLQ provides this without Redis.

## Decision

We built `atlas_agents.bus.MessageBus`: an in-process async publish/subscribe bus with:

- Topic-keyed subscriptions using `asyncio.Queue` per subscriber.
- `MessageEnvelope` with schema versioning, correlation IDs, trace IDs, and retry counts.
- A `DlqStore` backed by SQLite for persistent dead-letter queue entries.
- An `AgentRegistry` that manages agent lifecycle (start/stop) and health reporting.

All inter-agent communication goes through the bus. No agent imports another directly. This guarantees that disabling an agent (e.g., `enable_media_agent=False`) requires only skipping its registration, not changing any call sites.

## Consequences

**Positive:**

- Zero external dependencies: no Redis, no Celery, no Kafka.
- Installer bundles everything in a single executable.
- Agents are testable in isolation by injecting a mock `MessageBus`.
- DLQ is persistent across restarts (SQLite file in `%LOCALAPPDATA%\AtlasAI\dlq.db`).
- Topic-ownership is explicit in each agent's `capabilities()` list.

**Negative:**

- Messages cannot cross process boundaries. A second Atlas instance on the same machine runs a completely separate bus.
- Throughput is bounded by the Python asyncio event loop. For Atlas's workloads (< 100 messages/second in normal use) this is not a concern.
- No consumer-group semantics: each subscriber receives every message on its topic.

## Upgrade Path

If Atlas ever needs to distribute work across multiple processes or machines (e.g., a future "Atlas Server" mode), the upgrade path is:

1. Create a `RemoteMessageBus` adapter that implements the same `publish` / `subscribe` / `unsubscribe` interface as the current `MessageBus`.
2. Swap it in `container.py` based on a configuration flag (`bus_backend = "redis"` or similar).
3. No agent code changes: all agents program against the abstract interface, not the concrete class.

The `MessageEnvelope` is already serialisable to JSON (`to_dict()`), which simplifies transport over a wire protocol.
