"""Uniform error responses for every failure path of the service."""

from __future__ import annotations

import uuid

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from my_engine.registry import EngineSelectionError

from atlas_service.domain.errors import DiskSpaceError, DomainError, DownloadNotFoundError
from atlas_service.logging_setup import get_logger

logger = get_logger("api")


def install_error_handlers(app: FastAPI) -> None:
    """Attach handlers mapping exceptions to the shared error envelope."""

    @app.exception_handler(DownloadNotFoundError)
    async def download_not_found(_: Request, error: DownloadNotFoundError) -> JSONResponse:
        return _error_response(404, "download_not_found", error.message)

    @app.exception_handler(DiskSpaceError)
    async def disk_space_error(_: Request, error: DiskSpaceError) -> JSONResponse:
        return JSONResponse(
            status_code=507,
            content={"error": error.message},
        )

    @app.exception_handler(EngineSelectionError)
    async def engine_selection_failed(_: Request, error: EngineSelectionError) -> JSONResponse:
        return _error_response(409, "engine_unavailable", error.message)

    @app.exception_handler(DomainError)
    async def domain_failure(_: Request, error: DomainError) -> JSONResponse:
        return _error_response(400, "domain_error", error.message)

    @app.exception_handler(Exception)
    async def unhandled_failure(_: Request, error: Exception) -> JSONResponse:
        correlation_id = uuid.uuid4().hex
        logger.exception("unhandled error %s", correlation_id)
        return _error_response(
            500,
            "internal_error",
            f"unexpected failure, correlation id {correlation_id}",
        )


def _error_response(status_code: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"error": {"code": code, "message": message}},
    )
