"""Settings endpoints of the service API."""

from __future__ import annotations

import subprocess
import sys
from typing import TYPE_CHECKING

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
    from atlas_service.domain.ports import EngineGateway


class BrowseFolderResponse(BaseModel):
    """Path selected by the user, or empty string when cancelled."""

    path: str


def settings_router(
    settings_service: SettingsService,
    engines: EngineGateway,
) -> APIRouter:
    """Build the settings router around the settings use cases."""

    router = APIRouter(prefix="/settings", tags=["settings"])

    @router.get("", response_model=SettingsResponse)
    async def read_settings() -> SettingsResponse:
        return settings_response(settings_service.current(), engines.names())

    @router.put("", response_model=SettingsResponse)
    async def update_settings(payload: SettingsUpdateRequest) -> SettingsResponse:
        updated = settings_service.update(settings_update_from_request(payload))
        return settings_response(updated, engines.names())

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
