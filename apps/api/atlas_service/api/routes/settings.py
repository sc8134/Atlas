"""Settings endpoints of the service API."""

from __future__ import annotations

import os
import subprocess
import sys
from typing import TYPE_CHECKING, Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from atlas_service.api.schemas import (
    SettingsResponse,
    SettingsUpdateRequest,
    settings_response,
    settings_update_from_request,
)

if TYPE_CHECKING:
    from atlas_service.application.settings_service import SettingsService
    from atlas_service.config import ServiceSettings
    from atlas_service.domain.ports import EngineGateway


class BrowseFolderResponse(BaseModel):
    """Path selected by the user, or empty string when cancelled."""

    path: str


class FeatureFlagsResponse(BaseModel):
    """Current feature-flag snapshot."""

    enable_llm: bool
    enable_media_agent: bool
    enable_verification_agent: bool
    enable_cloud_ai: bool
    enable_bt_seeding: bool
    groq_key_available: bool
    max_concurrent_downloads: int
    max_concurrent_conversions: int
    low_spec_mode: bool
    # Magnet URI of the generated model swarm, exposed so the user can share
    # it with another Atlas install (the DHT-only seed has no tracker to
    # discover it from).  None until a torrent has been generated.
    bt_seed_magnet: str | None = None


class FeatureFlagsPatch(BaseModel):
    """Partial feature-flag update body for PATCH /settings."""

    enable_llm: bool | None = None
    enable_media_agent: bool | None = None
    enable_verification_agent: bool | None = None
    enable_cloud_ai: bool | None = None
    enable_bt_seeding: bool | None = None
    max_concurrent_downloads: int | None = None
    max_concurrent_conversions: int | None = None
    low_spec_mode: bool | None = None


# Runtime AI toggles that mirror the persisted value onto ServiceSettings,
# mapped to the env var that, when set, keeps the deployment gate authoritative
# instead of letting an unrelated settings write override it mid-run.
_RUNTIME_AI_FLAG_ENV: dict[str, str] = {
    "enable_cloud_ai": "ATLAS_ENABLE_CLOUD_AI",
    "enable_bt_seeding": "ATLAS_ENABLE_BT_SEEDING",
}


def _sync_runtime_ai_toggles(
    service_settings: ServiceSettings | None,
    app_settings: Any,
    ai_pipeline: Any | None,
    touched: set[str] | None = None,
) -> None:
    """Mirror persisted AI toggles onto the running process and seed on enable.

    ``touched`` restricts the mirror to flags the request actually carried;
    ``None`` (a full PUT) mirrors every AI toggle.  A flag whose env override
    is set is never mirrored, so a deployment gate like
    ``ATLAS_ENABLE_BT_SEEDING`` stays authoritative until the next restart.
    """
    if service_settings is not None:
        for flag_name, env_name in _RUNTIME_AI_FLAG_ENV.items():
            if touched is not None and flag_name not in touched:
                continue
            if os.environ.get(env_name) is not None:
                continue
            object.__setattr__(
                service_settings,
                flag_name,
                getattr(app_settings, flag_name),
            )
    if ai_pipeline is None:
        return
    if os.environ.get("ATLAS_ENABLE_BT_SEEDING") is not None:
        return
    # Turning seeding on takes effect immediately for models already on disk,
    # and turning it off stops the running seeder; later downloads pick the
    # toggle up from the providers themselves.
    if app_settings.enable_bt_seeding:
        ai_pipeline.start_bt_seeding()
    else:
        ai_pipeline.stop_bt_seeding()


def _pipeline_magnet(ai_pipeline: Any | None) -> str | None:
    """Magnet of the pipeline's generated model swarm; None when unavailable."""
    if ai_pipeline is None:
        return None
    try:
        return ai_pipeline.bt_seed_magnet()
    except Exception:  # pragma: no cover - status payloads never raise
        return None


def settings_router(
    settings_service: SettingsService,
    engines: EngineGateway,
    service_settings: ServiceSettings | None = None,
    ai_pipeline: Any | None = None,
) -> APIRouter:
    """Build the settings router around the settings use cases."""

    router = APIRouter(prefix="/settings", tags=["settings"])

    @router.get("", response_model=SettingsResponse)
    async def read_settings() -> SettingsResponse:
        return settings_response(settings_service.current(), engines.names())

    @router.put("", response_model=SettingsResponse)
    async def update_settings(payload: SettingsUpdateRequest) -> SettingsResponse:
        updated = settings_service.update(settings_update_from_request(payload))
        # PUT must apply the persisted AI toggles to the running process just
        # like PATCH does, so the flags take effect without a restart.
        _sync_runtime_ai_toggles(service_settings, updated, ai_pipeline)
        return settings_response(updated, engines.names())

    @router.patch("", response_model=SettingsResponse)
    async def patch_settings(payload: FeatureFlagsPatch) -> SettingsResponse:
        """Partially update settings including feature flags."""
        from atlas_service.domain.settings import SettingsUpdate  # noqa: PLC0415

        patch_data = payload.model_dump(exclude_unset=True)
        # Only pass fields that belong to SettingsUpdate; the rest go to service_settings
        settings_fields = {
            "max_concurrent_downloads",
            "enable_cloud_ai",
            "enable_bt_seeding",
        }
        # Flags this request actually touched; unrelated PATCHes must not
        # mirror (and possibly override) AI toggles the request never named.
        touched_ai_flags = {
            key for key in _RUNTIME_AI_FLAG_ENV if key in patch_data
        }
        settings_update_kwargs: dict[str, object] = {}
        for key in list(patch_data.keys()):
            if key in settings_fields:
                settings_update_kwargs[key] = patch_data.pop(key)

        if settings_update_kwargs:
            settings_service.update(
                SettingsUpdate(**settings_update_kwargs)  # type: ignore[arg-type]
            )

        # Remaining feature flags live on the service_settings object for the
        # running process (a full restart picks them up from env vars).
        if service_settings is not None:
            for key, value in patch_data.items():
                if hasattr(service_settings, key):
                    object.__setattr__(service_settings, key, value)

        # The AI toggles are persisted in the settings store, so mirror the
        # stored values onto the runtime settings object and start or stop
        # seeding right away when the user just flipped the opt-in.
        _sync_runtime_ai_toggles(
            service_settings,
            settings_service.current(),
            ai_pipeline,
            touched=touched_ai_flags,
        )

        return settings_response(settings_service.current(), engines.names())

    @router.get("/features", response_model=FeatureFlagsResponse)
    async def read_feature_flags() -> FeatureFlagsResponse:
        """Return current feature flag values."""
        cfg = service_settings
        return FeatureFlagsResponse(
            enable_llm=cfg.enable_llm if cfg else True,
            enable_media_agent=cfg.enable_media_agent if cfg else True,
            enable_verification_agent=cfg.enable_verification_agent if cfg else True,
            enable_cloud_ai=cfg.enable_cloud_ai if cfg else False,
            enable_bt_seeding=cfg.enable_bt_seeding if cfg else False,
            groq_key_available=bool(cfg.groq_api_key) if cfg else False,
            max_concurrent_downloads=cfg.max_concurrent_downloads if cfg else 4,
            max_concurrent_conversions=cfg.max_concurrent_conversions if cfg else 2,
            low_spec_mode=cfg.low_spec_mode if cfg else False,
            bt_seed_magnet=(
                _pipeline_magnet(ai_pipeline) if ai_pipeline is not None else None
            ),
        )

    @router.post("/browse-folder", response_model=BrowseFolderResponse)
    async def browse_folder() -> BrowseFolderResponse:
        """Open a native Windows folder picker and return the selected path.

        Runs only on Windows. Returns an empty string when the dialog is
        cancelled or the platform is not supported.
        """
        if sys.platform != "win32":
            raise HTTPException(status_code=400, detail="Folder browser only available on Windows")
        try:
            ps_script = (
                "Add-Type -AssemblyName System.Windows.Forms; "
                "$f = New-Object System.Windows.Forms.FolderBrowserDialog; "
                "$f.Description = 'Select download folder'; "
                "$result = $f.ShowDialog(); "
                "if ($result -eq 'OK') { Write-Output $f.SelectedPath }"
            )
            result = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
                capture_output=True,
                text=True,
                timeout=120,
            )
            selected = result.stdout.strip()
            return BrowseFolderResponse(path=selected)
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"Folder browser failed: {exc}") from exc

    return router
