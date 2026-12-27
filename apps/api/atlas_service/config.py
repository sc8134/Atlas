"""Runtime configuration for the Atlas background service."""

from __future__ import annotations

import os
import secrets
import sys
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


def default_data_directory() -> Path:
    """Where Atlas keeps its local state, following the platform convention."""
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    return Path(base) / "AtlasAI"


def bundled_migrations_directory() -> Path:
    """Location of the migrations folder inside a frozen service build."""
    base = getattr(sys, "_MEIPASS", None) or Path(sys.executable).resolve().parent
    return Path(base) / "migrations"


def development_migrations_directory() -> Path:
    """Location of the migrations folder in a source checkout."""
    service_package = Path(__file__).resolve().parent
    return service_package.parents[2] / "database" / "migrations"


def bundled_web_directory() -> Path:
    """Location of the built UI bundle inside a frozen service build."""
    base = getattr(sys, "_MEIPASS", None) or Path(sys.executable).resolve().parent
    return Path(base) / "web"


def development_web_directory() -> Path:
    """Location of the built UI bundle in a source checkout."""
    service_package = Path(__file__).resolve().parent
    return service_package.parents[2] / "apps" / "web" / "dist"


def web_directory() -> Path:
    """Built UI bundle location, frozen resource first, checkout second."""
    if getattr(sys, "frozen", False):
        return bundled_web_directory()
    return development_web_directory()


class ServiceSettings(BaseSettings):
    """Environment driven settings, nothing operational is hardcoded."""

    model_config = SettingsConfigDict(env_prefix="ATLAS_")

    data_directory: Path = default_data_directory()
    port: int | None = None
    log_level: str = "INFO"
    service_token: str | None = None
    enable_tray: bool = True
    open_window_on_start: bool = True
    migrations_directory: Path | None = None
    groq_api_key: str | None = None
    # Tier 3 gate: cloud escalation only happens when a Groq key exists AND
    # the user turned the "Use cloud AI for complex queries" toggle on. The
    # default is opt-in so a configured ATLAS_GROQ_API_KEY never starts
    # shipping chat text to the cloud by itself; the persisted toggle (see
    # AppSettings.enable_cloud_ai) overrides this default at startup.
    enable_cloud_ai: bool = False
    # Opt-in BitTorrent seeding of the downloaded AI models: seeded via a
    # detached aria2c process (DHT-only torrent) so other Atlas users can
    # pull the model from peers. Default off; uploading is user bandwidth.
    enable_bt_seeding: bool = False

    # Feature flags
    enable_llm: bool = True
    enable_media_agent: bool = True
    enable_verification_agent: bool = True
    max_concurrent_downloads: int = 4
    max_concurrent_conversions: int = 2
    low_spec_mode: bool = False

    def model_post_init(self, __context: object) -> None:
        """When low_spec_mode is True, reduce resource-intensive defaults."""
        if self.low_spec_mode:
            object.__setattr__(self, "enable_llm", False)
            object.__setattr__(self, "max_concurrent_downloads", 1)
            object.__setattr__(self, "max_concurrent_conversions", 1)

    @property
    def database_url(self) -> str:
        return f"sqlite+pysqlite:///{self.data_directory / 'atlas.db'}"

    @property
    def log_directory(self) -> Path:
        return self.data_directory / "logs"

    @property
    def descriptor_path(self) -> Path:
        return self.data_directory / "service.json"

    @property
    def migrations_path(self) -> Path:
        """Migrations source, explicit path first, then layout aware defaults."""
        if self.migrations_directory is not None:
            return self.migrations_directory
        if getattr(sys, "frozen", False):
            return bundled_migrations_directory()
        return development_migrations_directory()

    @property
    def auth_token(self) -> str:
        return self.service_token or secrets.token_urlsafe(32)

    def ensure_directories(self) -> None:
        """Create the state directories before any component writes into them."""
        self.data_directory.mkdir(parents=True, exist_ok=True)
        self.log_directory.mkdir(parents=True, exist_ok=True)
