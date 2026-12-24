"""Agent management endpoints.

GET  /api/v1/agents               -- list all agents with health status
GET  /api/v1/agents/{name}/health -- individual agent health
POST /api/v1/agents/{name}/restart -- restart a specific agent
GET  /api/v1/agents/bus/stats     -- message bus statistics
GET  /api/v1/agents/bus/dlq       -- dead letter queue entries
DELETE /api/v1/agents/bus/dlq/{dlq_id} -- discard one DLQ entry
POST /api/v1/agents/bus/dlq/{dlq_id}/replay -- mark DLQ entry as replayed
"""

from __future__ import annotations

from datetime import UTC
from typing import TYPE_CHECKING, Any

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

if TYPE_CHECKING:
    from atlas_agents.base import AgentRegistry
    from atlas_agents.bus.message_bus import MessageBus


class AgentHealthResponse(BaseModel):
    """Health snapshot for one agent."""

    name: str
    description: str
    version: str
    status: str
    last_check: str
    metrics: dict[str, Any]


class BusStatsResponse(BaseModel):
    """Aggregate message bus statistics."""

    total_published: int
    total_delivered: int
    total_dead_letters: int
    active_topics: list[str]
    topic_counts: dict[str, int]


class DlqEntryResponse(BaseModel):
    """One dead letter queue entry."""

    dlq_id: str
    envelope_id: str
    topic: str
    source_agent: str
    correlation_id: str
    handler_name: str
    last_error: str
    recorded_at: str
    replayed: bool


def agents_router(registry: AgentRegistry, bus: MessageBus) -> APIRouter:
    """Build the agents router."""

    router = APIRouter(prefix="/agents", tags=["agents"])

    @router.get("/capabilities", response_model=dict[str, list[str]])
    async def get_capabilities() -> dict[str, list[str]]:
        """Return aggregated capabilities from all registered agents."""
        result: dict[str, list[str]] = {}
        for agent in registry.list_all():
            result[agent.name] = agent.capabilities()
        return result

    @router.get("", response_model=list[AgentHealthResponse])
    async def list_agents() -> list[AgentHealthResponse]:
        """Return all registered agents with their current health status."""
        result = []
        for agent in registry.list_all():
            try:
                health = await agent.health_check()
            except Exception as exc:
                from datetime import datetime  # noqa: PLC0415

                from atlas_agents.base import AgentStatus  # noqa: PLC0415

                health_status = AgentStatus.FAILED
                last_check = datetime.now(tz=UTC).isoformat()
                metrics: dict[str, Any] = {"error": str(exc)}
                result.append(AgentHealthResponse(
                    name=agent.name,
                    description=agent.description,
                    version=getattr(agent, "version", "1.0.0"),
                    status=health_status.value,
                    last_check=last_check,
                    metrics=metrics,
                ))
                continue
            result.append(AgentHealthResponse(
                name=agent.name,
                description=agent.description,
                version=getattr(agent, "version", "1.0.0"),
                status=health.status.value,
                last_check=health.last_check.isoformat(),
                metrics=health.metrics,
            ))
        return result

    @router.get("/bus/stats", response_model=BusStatsResponse)
    async def bus_stats() -> BusStatsResponse:
        """Return message bus statistics."""
        s = bus.stats()
        return BusStatsResponse(
            total_published=s.total_published,
            total_delivered=s.total_delivered,
            total_dead_letters=s.total_dead_letters,
            active_topics=s.active_topics,
            topic_counts=s.topic_counts,
        )

    @router.get("/bus/dlq", response_model=list[DlqEntryResponse])
    async def list_dlq(limit: int = 50, offset: int = 0) -> list[DlqEntryResponse]:
        """Return dead letter queue entries (persistent store if available)."""
        if bus.dlq_store is not None:
            entries = bus.dlq_store.list_entries(limit=limit, offset=offset)
            return [
                DlqEntryResponse(
                    dlq_id=e.dlq_id,
                    envelope_id=e.envelope_id,
                    topic=e.topic,
                    source_agent=e.source_agent,
                    correlation_id=e.correlation_id,
                    handler_name=e.handler_name,
                    last_error=e.last_error,
                    recorded_at=e.recorded_at.isoformat(),
                    replayed=e.replayed,
                )
                for e in entries
            ]
        # Fall back to in-memory list
        in_mem = bus.dead_letters[offset: offset + limit]
        return [
            DlqEntryResponse(
                dlq_id=item.get("envelope", {}).get("id", ""),
                envelope_id=item.get("envelope", {}).get("id", ""),
                topic=item.get("envelope", {}).get("topic", ""),
                source_agent=item.get("envelope", {}).get("source_agent", ""),
                correlation_id=item.get("envelope", {}).get("correlation_id", ""),
                handler_name=item.get("handler_name", ""),
                last_error=item.get("last_error", ""),
                recorded_at=item.get("recorded_at", ""),
                replayed=False,
            )
            for item in in_mem
        ]

    @router.delete(
        "/bus/dlq/{dlq_id}",
        status_code=status.HTTP_204_NO_CONTENT,
        response_model=None,
    )
    async def discard_dlq_entry(dlq_id: str) -> None:
        """Remove a DLQ entry permanently."""
        if bus.dlq_store is None:
            raise HTTPException(status_code=404, detail="Persistent DLQ not configured")
        if not bus.dlq_store.discard(dlq_id):
            raise HTTPException(status_code=404, detail="DLQ entry not found")

    @router.post("/bus/dlq/{dlq_id}/replay", status_code=status.HTTP_202_ACCEPTED)
    async def replay_dlq_entry(dlq_id: str) -> dict[str, str]:
        """Re-publish a DLQ entry back to its original topic."""
        if bus.dlq_store is None:
            raise HTTPException(status_code=404, detail="Persistent DLQ not configured")
        entry = bus.dlq_store.get_entry(dlq_id)
        if entry is None:
            raise HTTPException(status_code=404, detail="DLQ entry not found")
        await bus.publish(
            entry.topic,
            entry.envelope.payload,
            source_agent="dlq.replay",
            correlation_id=entry.correlation_id,
        )
        bus.dlq_store.mark_replayed(dlq_id)
        return {"status": "replayed", "dlq_id": dlq_id}

    # /agents/bus/* routes registered first; parametric routes come after
    @router.get("/{name}/health", response_model=AgentHealthResponse)
    async def get_agent_health(name: str) -> AgentHealthResponse:
        """Return health for one agent by name."""
        try:
            agent = registry.get(name)
        except KeyError:
            raise HTTPException(status_code=404, detail=f"Agent '{name}' not found") from None
        health = await agent.health_check()
        return AgentHealthResponse(
            name=agent.name,
            description=agent.description,
            version=getattr(agent, "version", "1.0.0"),
            status=health.status.value,
            last_check=health.last_check.isoformat(),
            metrics=health.metrics,
        )

    @router.post("/{name}/restart", status_code=status.HTTP_202_ACCEPTED)
    async def restart_agent(name: str) -> dict[str, str]:
        """Stop and restart a specific agent."""
        try:
            agent = registry.get(name)
        except KeyError:
            raise HTTPException(status_code=404, detail=f"Agent '{name}' not found") from None
        await agent.stop()
        await agent.start()
        return {"status": "restarted", "agent": name}

    return router
