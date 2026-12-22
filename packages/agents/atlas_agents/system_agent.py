"""System agent: health monitoring, queue status, and periodic telemetry snapshots.

Collects health from all registered agents, monitors queue depth, disk space,
and memory usage via psutil. Publishes periodic snapshots every 30 seconds.

Topic ownership:
  Consumes: command.system.snapshot
  Publishes: telemetry.system.snapshot, event.agent.health
"""

from __future__ import annotations

import asyncio
import shutil
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

import psutil

from atlas_agents.base import AgentHealth, AgentStatus, BaseAgent
from atlas_agents.bus.envelope import MessageEnvelope
from atlas_agents.bus.topics import Topics

if TYPE_CHECKING:
    from atlas_agents.base import AgentRegistry
    from atlas_agents.bus.message_bus import MessageBus

HEALTH_INTERVAL_SECONDS = 30.0


@dataclass
class SystemHealth:
    """Aggregate health of the entire agent framework."""

    status: AgentStatus
    agents: dict[str, AgentHealth]
    queue_depth: int
    active_workers: int
    disk_free_bytes: int
    memory_used_bytes: int
    dlq_count: int
    checked_at: datetime


class SystemAgent(BaseAgent):
    """Agent that monitors overall system and agent health."""

    def __init__(
        self,
        bus: MessageBus,
        registry: AgentRegistry,
        download_service: Any,
        download_directory: str,
    ) -> None:
        super().__init__(name="system", description="System and agent health monitor")
        self._bus = bus
        self._attach_bus(bus)
        self._registry = registry
        self._download_service = download_service
        self._download_directory = download_directory
        self._last_snapshot: SystemHealth | None = None
        self._monitor_task: asyncio.Task[None] | None = None

    async def start(self) -> None:
        self._bus.subscribe(Topics.CMD_SYSTEM_SNAPSHOT, self._handle_snapshot_request)
        self._monitor_task = asyncio.ensure_future(self._periodic_monitor())
        self._logger.info("system agent started")

    async def stop(self) -> None:
        self._bus.unsubscribe(Topics.CMD_SYSTEM_SNAPSHOT, self._handle_snapshot_request)
        if self._monitor_task is not None:
            self._monitor_task.cancel()
            self._monitor_task = None
        self._logger.info("system agent stopped")

    async def health_check(self) -> AgentHealth:
        return self._healthy()

    def capabilities(self) -> list[str]:
        return [
            Topics.CMD_SYSTEM_SNAPSHOT,
            Topics.TELEMETRY_SYSTEM_SNAPSHOT,
            Topics.EVT_AGENT_HEALTH,
        ]

    def aggregated_capabilities(self) -> dict[str, list[str]]:
        """Return a mapping of agent_name to its declared capabilities."""
        result: dict[str, list[str]] = {}
        for agent in self._registry.list_all():
            result[agent.name] = agent.capabilities()
        return result

    async def collect_system_health(self) -> SystemHealth:
        """Collect a point-in-time SystemHealth snapshot."""
        agent_healths: dict[str, AgentHealth] = {}
        worst = AgentStatus.HEALTHY

        for agent in self._registry.list_all():
            try:
                health = await agent.health_check()
                agent_healths[agent.name] = health
                if health.status == AgentStatus.FAILED:
                    worst = AgentStatus.FAILED
                elif health.status == AgentStatus.DEGRADED and worst != AgentStatus.FAILED:
                    worst = AgentStatus.DEGRADED
            except Exception as exc:
                self._logger.warning("health check failed for agent %s: %s", agent.name, exc)
                agent_healths[agent.name] = AgentHealth(
                    status=AgentStatus.FAILED,
                    last_check=datetime.now(tz=UTC),
                    metrics={"error": str(exc)},
                )
                worst = AgentStatus.FAILED

        queue_depth = 0
        active_workers = 0
        try:
            m = self._download_service.get_metrics()
            queue_depth = m.queued_items
            active_workers = m.active_workers
        except Exception:
            pass

        disk_free = 0
        try:
            disk_free = int(shutil.disk_usage(self._download_directory).free)
        except Exception:
            pass

        memory_used = 0
        try:
            memory_used = int(psutil.Process().memory_info().rss)
        except Exception:
            pass

        dlq_count = 0
        try:
            bus_stats = self._bus.stats()
            dlq_count = bus_stats.total_dead_letters
            if self._bus.dlq_store is not None:
                dlq_count = self._bus.dlq_store.count()
        except Exception:
            pass

        snapshot = SystemHealth(
            status=worst,
            agents=agent_healths,
            queue_depth=queue_depth,
            active_workers=active_workers,
            disk_free_bytes=disk_free,
            memory_used_bytes=memory_used,
            dlq_count=dlq_count,
            checked_at=datetime.now(tz=UTC),
        )
        self._last_snapshot = snapshot
        return snapshot

    async def _handle_snapshot_request(self, envelope: MessageEnvelope) -> None:
        self._check_envelope_version(envelope)
        self._record_processed()
        snapshot = await self.collect_system_health()
        await self._publish_snapshot(snapshot)

    async def _periodic_monitor(self) -> None:
        while True:
            try:
                await asyncio.sleep(HEALTH_INTERVAL_SECONDS)
                snapshot = await self.collect_system_health()
                await self._publish_snapshot(snapshot)
            except asyncio.CancelledError:
                break
            except Exception as exc:
                self._logger.warning("periodic monitor error: %s", exc)

    async def _publish_snapshot(self, snapshot: SystemHealth) -> None:
        agent_data: dict[str, Any] = {
            name: {
                "status": h.status.value,
                "last_check": h.last_check.isoformat(),
                "metrics": h.metrics,
            }
            for name, h in snapshot.agents.items()
        }
        await self._bus.publish(
            Topics.TELEMETRY_SYSTEM_SNAPSHOT,
            {
                "status": snapshot.status.value,
                "agents": agent_data,
                "queue_depth": snapshot.queue_depth,
                "active_workers": snapshot.active_workers,
                "disk_free_bytes": snapshot.disk_free_bytes,
                "memory_used_bytes": snapshot.memory_used_bytes,
                "dlq_count": snapshot.dlq_count,
                "checked_at": snapshot.checked_at.isoformat(),
            },
            source_agent=self.name,
        )
        await self._bus.publish(
            Topics.EVT_AGENT_HEALTH,
            {"agents": agent_data, "checked_at": snapshot.checked_at.isoformat()},
            source_agent=self.name,
        )
