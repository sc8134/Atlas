"""Serving of the built web UI bundle from the service origin."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from atlas_service.config import web_directory
from atlas_service.logging_setup import get_logger

logger = get_logger("web")

UI_PREFIX = "/ui"


def install_web_app(app: FastAPI, directory: Path | None = None) -> None:
    """Mount the built UI at /ui and redirect / to /ui when the bundle exists."""
    resolved = directory if directory is not None else web_directory()
    if not (resolved / "index.html").is_file():
        logger.warning(
            "web ui bundle not found at %s, serving the json api only", resolved
        )
        return

    @app.get("/", include_in_schema=False)
    async def root_redirect() -> RedirectResponse:
        return RedirectResponse(UI_PREFIX, status_code=302)

    app.mount(UI_PREFIX, StaticFiles(directory=resolved, html=True), name="web")
    logger.info("web ui bundle mounted at %s from %s", UI_PREFIX, resolved)
