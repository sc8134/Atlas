"""Abstract base agent and agent registry for the Atlas agent framework."""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from atlas_agents.bus.envelope import MessageEnvelope
    from atlas_agents.bus.message_bus import MessageBus


class AgentStatus(StrEnum):
    """Operational health states an agent can report."""

    HEALTHY = "healthy"
    DEGRADED = "degraded"
    FAILED = "failed"


@dataclass(slots=True)
class AgentHealth:
    """Point-in-time health snapshot for a single agent.

    Attributes:
        status: Current health classification.
        last_check: UTC time of the check.
        metrics: Arbitrary key-value telemetry counters.
    """

    status: AgentStatus
    last_check: datetime
    metrics: dict[str, Any] = field(default_factory=dict)


class HandlerResult(StrEnum):
    """Explicit result of a message handler invocation."""

    SUCCESS = "success"
    RETRYABLE_FAILURE = "retryable_failure"
    PERMANENT_FAILURE = "permanent_failure"


class BaseAgent(ABC):
    """Abstract base class all Atlas agents must implement.

    Provides built-in logging, telemetry counters (messages_processed,
    errors, retries, task durations), emission of task lifecycle events
    on the bus, and structured health reporting.

    Subclasses must implement start(), stop(), and health_check().
    """

    version: str = "1.0.0"

    def __init__(self, name: str, description: str) -> None:
        self.name = name
        self.description = description
        self._logger = logging.getLogger(f"atlas.agents.{name}")
        self._messages_processed: int = 0
        self._errors: int = 0
        self._retries: int = 0
        self._task_durations: list[float] = []

    def _attach_bus(self, bus: MessageBus) -> None:
        """Called by subclasses to register the bus for telemetry events."""
        self._bus: MessageBus = bus

    def _check_envelope_version(self, envelope: MessageEnvelope) -> None:
        """Log a warning when the envelope schema_version is not a '1.x' version."""
        v = getattr(envelope, "schema_version", "")
        if not str(v).startswith("1"):
            self._logger.warning(
                "Unrecognised envelope version %s, processing anyway", v
            )

    def capabilities(self) -> list[str]:
        """Return the list of Topics this agent handles. Override in subclasses."""
        return []

    @abstractmethod
    async def start(self) -> None:
        """Subscribe to bus topics and begin processing. Must be idempotent."""

    @abstractmethod
    async def stop(self) -> None:
        """Unsubscribe from all topics and release resources gracefully."""

    @abstractmethod
    async def health_check(self) -> AgentHealth:
        """Return the current health of this agent."""

    async def metrics(self) -> dict[str, Any]:
        """Return a snapshot of this agent's telemetry counters."""
        avg_duration = (
            sum(self._task_durations[-100:]) / len(self._task_durations[-100:])
            if self._task_durations
            else 0.0
        )
        return {
            "messages_processed": self._messages_processed,
            "errors": self._errors,
            "retries": self._retries,
            "avg_task_duration_seconds": round(avg_duration, 4),
        }

    def _record_processed(self) -> None:
        self._messages_processed += 1

    def _record_error(self) -> None:
        self._errors += 1

    def _record_retry(self) -> None:
        self._retries += 1

    def _record_duration(self, seconds: float) -> None:
        self._task_durations.append(seconds)
        if len(self._task_durations) > 1000:
            self._task_durations = self._task_durations[-1000:]

    def _base_metrics(self) -> dict[str, Any]:
        return {
            "messages_processed": self._messages_processed,
            "errors": self._errors,
            "retries": self._retries,
        }

    def _healthy(self, extra: dict[str, Any] | None = None) -> AgentHealth:
        metrics = self._base_metrics()
        if extra:
            metrics.update(extra)
        return AgentHealth(
            status=AgentStatus.HEALTHY,
            last_check=datetime.now(tz=UTC),
            metrics=metrics,
        )

    def _degraded(self, extra: dict[str, Any] | None = None) -> AgentHealth:
        metrics = self._base_metrics()
        if extra:
            metrics.update(extra)
        return AgentHealth(
            status=AgentStatus.DEGRADED,
            last_check=datetime.now(tz=UTC),
            metrics=metrics,
        )

    def _failed(self, extra: dict[str, Any] | None = None) -> AgentHealth:
        metrics = self._base_metrics()
        if extra:
            metrics.update(extra)
        return AgentHealth(
            status=AgentStatus.FAILED,
            last_check=datetime.now(tz=UTC),
            metrics=metrics,
        )

    async def _emit_task_started(self, task_name: str, correlation_id: str) -> None:
        bus = getattr(self, "_bus", None)
        if bus is None:
            return
        try:
            from atlas_agents.bus.topics import Topics  # noqa: PLC0415

            await bus.publish(
                Topics.EVT_AGENT_TASK_STARTED,
                {"agent": self.name, "task": task_name, "correlation_id": correlation_id},
                source_agent=self.name,
                correlation_id=correlation_id,
            )
        except Exception:
            pass

    async def _emit_task_completed(
        self, task_name: str, correlation_id: str, duration: float
    ) -> None:
        bus = getattr(self, "_bus", None)
        if bus is None:
            return
        try:
            from atlas_agents.bus.topics import Topics  # noqa: PLC0415

            await bus.publish(
                Topics.EVT_AGENT_TASK_COMPLETED,
                {
                    "agent": self.name,
                    "task": task_name,
                    "correlation_id": correlation_id,
                    "duration_seconds": round(duration, 4),
                },
                source_agent=self.name,
                correlation_id=correlation_id,
            )
        except Exception:
            pass

    async def _emit_task_failed(
        self, task_name: str, correlation_id: str, error: str
    ) -> None:
        bus = getattr(self, "_bus", None)
        if bus is None:
            return
        try:
            from atlas_agents.bus.topics import Topics  # noqa: PLC0415

            await bus.publish(
                Topics.EVT_AGENT_TASK_FAILED,
                {"agent": self.name, "task": task_name,
                 "correlation_id": correlation_id, "error": error},
                source_agent=self.name,
                correlation_id=correlation_id,
            )
        except Exception:
            pass


class AgentRegistry:
    """Central registry for all running agents."""

    def __init__(self) -> None:
        self._agents: dict[str, BaseAgent] = {}
        self._log = logging.getLogger("atlas.agents.registry")

    def register(self, agent: BaseAgent) -> None:
        """Add an agent to the registry.

        If an agent with the same name is already registered a warning is
        logged and the existing instance is kept (no duplicate registration).
        """
        if agent.name in self._agents:
            self._log.warning(
                "agent '%s' is already registered; skipping duplicate registration",
                agent.name,
            )
            return
        self._agents[agent.name] = agent
        self._log.info("registered agent: %s", agent.name)

    def get(self, name: str) -> BaseAgent:
        """Return the agent with the given name. Raises KeyError if not found."""
        return self._agents[name]

    def list_all(self) -> list[BaseAgent]:
        """Return all registered agents in registration order."""
        return list(self._agents.values())

    async def start_all(self) -> None:
        """Start every registered agent in registration order.

        Before calling agent.start(), checks if the agent is already started
        (tracked by _started_agents set) and skips duplicate starts.
        """
        if not hasattr(self, "_started_agents"):
            self._started_agents: set[str] = set()
        for agent in self._agents.values():
            if agent.name in self._started_agents:
                self._log.warning(
                    "agent '%s' already started; skipping duplicate start", agent.name
                )
                continue
            try:
                await agent.start()
                self._started_agents.add(agent.name)
                self._log.info("started agent: %s", agent.name)
            except Exception:
                self._log.exception("failed to start agent: %s", agent.name)

    async def stop_all(self) -> None:
        """Stop every registered agent. Errors are logged but do not abort remaining stops."""
        for agent in self._agents.values():
            try:
                await agent.stop()
                self._log.info("stopped agent: %s", agent.name)
            except Exception:
                self._log.exception("failed to stop agent: %s", agent.name)
