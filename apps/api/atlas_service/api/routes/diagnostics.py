"""Diagnostics endpoints: traces and full export bundle."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from fastapi import APIRouter

from atlas_service.infrastructure.tracing import get_tracer

if TYPE_CHECKING:
    from atlas_agents.base import AgentRegistry
    from atlas_agents.bus.message_bus import MessageBus

    from atlas_service.config import ServiceSettings


def diagnostics_router(
    settings: ServiceSettings,
    bus: MessageBus,
    agent_registry: AgentRegistry,
) -> APIRouter:
    router = APIRouter(prefix="/diagnostics", tags=["diagnostics"])

    @router.get("/traces")
    async def list_traces() -> list[dict[str, Any]]:
        """Return the last 50 recorded spans."""
        return [s.to_dict() for s in get_tracer().get_recent(50)]

    @router.get("/export")
    async def export_diagnostics() -> dict[str, Any]:
        """Return a JSON bundle for offline debugging."""
        # Last 100 log lines
        log_lines: list[str] = []
        log_file = settings.log_directory / "atlas-service.log"
        if log_file.is_file():
            try:
                with log_file.open(encoding="utf-8", errors="replace") as fh:
                    all_lines = fh.readlines()
                log_lines = [line.rstrip("\n") for line in all_lines[-100:]]
            except OSError:
                pass

        # Bus stats as dict
        raw_stats = bus.stats()
        bus_stats: dict[str, Any] = {
            "total_published": raw_stats.total_published,
            "total_delivered": raw_stats.total_delivered,
            "total_dead_letters": raw_stats.total_dead_letters,
            "active_topics": raw_stats.active_topics,
            "topic_counts": raw_stats.topic_counts,
        }

        # Agent health
        agent_health: list[dict[str, Any]] = []
        for agent in agent_registry.list_all():
            try:
                health = await agent.health_check()
                agent_health.append(
                    {
                        "name": agent.name,
                        "status": health.status.value,
                        "last_check": health.last_check.isoformat(),
                        "metrics": health.metrics,
                    }
                )
            except Exception as exc:
                agent_health.append(
                    {"name": agent.name, "status": "failed", "error": str(exc)}
                )

        # Recent traces
        recent_traces = [s.to_dict() for s in get_tracer().get_recent(50)]

        import atlas_service  # noqa: PLC0415

        return {
            "version": atlas_service.__version__,
            "timestamp": datetime.now(tz=UTC).isoformat(),
            "last_100_log_lines": log_lines,
            "bus_stats": bus_stats,
            "agent_health": agent_health,
            "recent_traces": recent_traces,
        }

    return router
