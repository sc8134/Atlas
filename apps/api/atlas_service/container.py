"""Composition root that wires the service object graph."""

from __future__ import annotations

import os
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from atlas_agents.base import AgentRegistry
from atlas_agents.browser_agent import BrowserAgent
from atlas_agents.bus.message_bus import MessageBus
from atlas_agents.download_agent import DownloadAgent
from atlas_agents.media_agent import MediaAgent
from atlas_agents.search_agent import SearchAgent
from atlas_agents.system_agent import SystemAgent
from atlas_agents.verification_agent import VerificationAgent
from atlas_ai.knowledge.store import KnowledgeStore
from atlas_ai.llm.provider import LocalLLMProvider
from atlas_ai.llm.tiny_provider import TinyLLMProvider
from atlas_ai.nlp.classifier import DEFAULT_MODEL_PATH
from atlas_ai.pipeline import AIPipeline
from atlas_ai.tools.registry import ToolRegistry
from atlas_media.application.library_service import MediaLibraryService
from atlas_media.conversion.queue import ConversionQueue
from atlas_media.infrastructure.repository import MediaRepository
from atlas_media.thumbnail.service import ThumbnailService

from atlas_service.api.auth import ServiceTokenGuard
from atlas_service.application.download_service import DownloadService
from atlas_service.application.settings_service import SettingsService
from atlas_service.application.shutdown import ShutdownSignal
from atlas_service.application.ui_access import UiAccess
from atlas_service.config import ServiceSettings
from atlas_service.infrastructure.bandwidth_manager import BandwidthManager
from atlas_service.infrastructure.chunk_manager import ChunkManager
from atlas_service.infrastructure.database import create_session_factory
from atlas_service.infrastructure.dependency_bootstrap import DependencyPaths
from atlas_service.infrastructure.engines import SettingsDrivenEngines
from atlas_service.infrastructure.repositories import (
    SqlDownloadRepository,
    SqlSettingsRepository,
)
from atlas_service.infrastructure.retry_manager import RetryManager
from atlas_service.infrastructure.storage_manager import StorageManager
from atlas_service.infrastructure.verification_manager import VerificationManager

if TYPE_CHECKING:
    from sqlalchemy.orm import Session, sessionmaker


def _bundled_model_path() -> Path:
    """Model file location inside a frozen build or the source checkout."""
    base = getattr(sys, "_MEIPASS", None)
    if base is not None:
        return Path(base) / "atlas_ai" / "nlp" / "model" / "intent_classifier.joblib"
    return DEFAULT_MODEL_PATH


@dataclass(slots=True)
class ServiceContainer:
    """The complete set of collaborators the API layer is served from."""

    settings: ServiceSettings
    settings_service: SettingsService
    downloads: DownloadService
    engines: SettingsDrivenEngines
    guard: ServiceTokenGuard
    shutdown: ShutdownSignal
    ui_access: UiAccess
    uptime_origin: float
    bandwidth_manager: BandwidthManager
    retry_manager: RetryManager
    storage_manager: StorageManager
    verification_manager: VerificationManager
    chunk_manager: ChunkManager
    ai_pipeline: AIPipeline
    tool_registry: ToolRegistry
    bus: MessageBus
    agent_registry: AgentRegistry
    media_library: MediaLibraryService
    thumbnail_service: ThumbnailService
    conversion_queue: ConversionQueue


def build_container(
    settings: ServiceSettings,
    token: str,
    shutdown: ShutdownSignal,
    dep_paths: DependencyPaths | None = None,
) -> ServiceContainer:
    """Build the container from settings, repositories, and use cases."""
    session_factory: sessionmaker[Session] = create_session_factory(settings.database_url)
    settings_service = SettingsService(SqlSettingsRepository(session_factory))
    app_settings = settings_service.current()

    bandwidth_manager = BandwidthManager(
        global_limit_bytes=app_settings.global_speed_limit_bytes,
        per_download_limit_bytes=app_settings.per_download_speed_limit_bytes,
    )
    # Speed limit changes must reach live transfers without a service restart.
    settings_service.add_listener(
        lambda merged: bandwidth_manager.update_limits(
            merged.global_speed_limit_bytes,
            merged.per_download_speed_limit_bytes,
        )
    )
    retry_manager = RetryManager(
        max_retries=app_settings.max_retries,
        session_factory=session_factory,
    )
    storage_manager = StorageManager(
        base_directory=app_settings.download_directory,
        organize_by_category=app_settings.organize_by_category,
    )
    verification_manager = VerificationManager()
    engines = SettingsDrivenEngines(settings_service, dep_paths=dep_paths)

    # The message bus is created before the download service so the service can
    # publish lifecycle events for every transfer it executes.
    dlq_db_path = settings.data_directory / "dlq.db"
    bus = MessageBus(dlq_db_path=dlq_db_path)

    chunk_manager = ChunkManager(
        chunk_count=app_settings.chunk_count,
        bandwidth_manager=bandwidth_manager,
        session_factory=session_factory,
    )
    downloads = DownloadService(
        SqlDownloadRepository(session_factory),
        engines,
        settings_service,
        bandwidth_manager=bandwidth_manager,
        retry_manager=retry_manager,
        storage_manager=storage_manager,
        verification_manager=verification_manager,
        bus=bus,
        chunk_manager=chunk_manager,
        session_factory=session_factory,
    )
    ui_access = UiAccess()

    # The cloud-AI toggle is persisted in the settings store; apply the stored
    # value over the env-derived default unless ATLAS_ENABLE_CLOUD_AI is set
    # explicitly, which keeps deployments in control of the gate.
    if os.environ.get("ATLAS_ENABLE_CLOUD_AI") is None:
        object.__setattr__(settings, "enable_cloud_ai", app_settings.enable_cloud_ai)
    # The BitTorrent seeding toggle follows the same rule: the persisted
    # AppSettings value drives the opt-in unless ATLAS_ENABLE_BT_SEEDING is
    # set explicitly for deployments that need to force the gate.
    if os.environ.get("ATLAS_ENABLE_BT_SEEDING") is None:
        object.__setattr__(settings, "enable_bt_seeding", app_settings.enable_bt_seeding)

    model_path = _bundled_model_path()
    memory_db_path = settings.data_directory / "ai_memory.db"
    knowledge_store = KnowledgeStore()
    tiny_provider: TinyLLMProvider | None = None
    if settings.enable_llm:
        # The Groq key is deliberately NOT handed to the primary provider: it
        # is passed per request to the Tier 3 adapter only, so the cloud-AI
        # toggle can never change drawer replies or the local model path.
        llm_provider: LocalLLMProvider | None = LocalLLMProvider(
            models_dir=settings.data_directory / "models",
            knowledge=knowledge_store,
            enable_bt_seeding=settings.enable_bt_seeding,
        )
        # Tier 2 of the hybrid stack: the tiny Qwen2.5-0.5B model that answers
        # classifier misses without loading Phi-4 Mini. It never replaces the
        # primary model used inside the AI drawer.
        tiny_provider = TinyLLMProvider(
            models_dir=settings.data_directory / "models",
            knowledge=knowledge_store,
            enable_bt_seeding=settings.enable_bt_seeding,
        )
    else:
        import logging as _logging  # noqa: PLC0415
        _logging.getLogger("atlas.service").info(
            "LLM disabled via enable_llm=False; skipping LocalLLMProvider init"
        )
        llm_provider = None
    ai_pipeline = AIPipeline.build(
        model_path=model_path,
        memory_db_path=memory_db_path,
        llm_provider=llm_provider,
        tiny_provider=tiny_provider,
        training_log_path=settings.data_directory / "training_samples.jsonl",
    )

    # --- Media package ---
    media_session_factory = create_session_factory(settings.database_url)
    media_repo = MediaRepository(media_session_factory)
    media_library = MediaLibraryService(media_repo)
    thumbnail_dir = settings.data_directory / "thumbnails"
    thumbnail_service = ThumbnailService(thumbnail_dir)
    conversion_queue = ConversionQueue(
        repository=media_repo,
        library_service=media_library,
    )

    # --- Agent framework ---
    registry = AgentRegistry()
    download_dir = str(app_settings.download_directory)

    download_agent = DownloadAgent(bus=bus, download_service=downloads)
    search_agent = SearchAgent(bus=bus, download_service=downloads)
    if settings.enable_media_agent:
        media_agent: MediaAgent | None = MediaAgent(
            bus=bus,
            library_service=media_library,
            thumbnail_service=thumbnail_service,
            conversion_queue=conversion_queue,
        )
    else:
        media_agent = None
        import logging as _logging  # noqa: PLC0415
        _logging.getLogger("atlas.service").info(
            "MediaAgent disabled via enable_media_agent=False"
        )
    browser_agent = BrowserAgent(bus=bus)
    system_agent = SystemAgent(
        bus=bus,
        registry=registry,
        download_service=downloads,
        download_directory=download_dir,
    )
    if settings.enable_verification_agent:
        verification_agent: VerificationAgent | None = VerificationAgent(
            bus=bus, session_factory=session_factory
        )
    else:
        verification_agent = None
        import logging as _logging  # noqa: PLC0415  # type: ignore[no-redef]
        _logging.getLogger("atlas.service").info(
            "VerificationAgent disabled via enable_verification_agent=False"
        )

    agents_to_register = [download_agent, search_agent, browser_agent, system_agent]
    if media_agent is not None:
        agents_to_register.append(media_agent)
    if verification_agent is not None:
        agents_to_register.append(verification_agent)

    for agent in agents_to_register:
        registry.register(agent)

    # --- LLM tool registry (chat tool-calling) ---
    tool_registry = ToolRegistry(
        downloads=downloads,
        bus=bus,
        media_library=media_library,
        conversion_queue=conversion_queue,
        settings_service=settings_service,
    )

    return ServiceContainer(
        settings=settings,
        settings_service=settings_service,
        downloads=downloads,
        engines=engines,
        guard=ServiceTokenGuard(token, ui_access),
        shutdown=shutdown,
        ui_access=ui_access,
        uptime_origin=time.monotonic(),
        bandwidth_manager=bandwidth_manager,
        retry_manager=retry_manager,
        storage_manager=storage_manager,
        verification_manager=verification_manager,
        chunk_manager=chunk_manager,
        ai_pipeline=ai_pipeline,
        tool_registry=tool_registry,
        bus=bus,
        agent_registry=registry,
        media_library=media_library,
        thumbnail_service=thumbnail_service,
        conversion_queue=conversion_queue,
    )
