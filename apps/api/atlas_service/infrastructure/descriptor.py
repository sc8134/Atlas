"""Service descriptor file used for local IPC discovery."""

from __future__ import annotations

import json
import os
from pathlib import Path

from pydantic import BaseModel, Field

import atlas_service


class ServiceDescriptor(BaseModel):
    """What a local client needs in order to reach a running service."""

    port: int = Field(ge=1, le=65535)
    token: str
    pid: int
    started_at: str
    version: str = ""


def write_descriptor(path: Path, descriptor: ServiceDescriptor) -> None:
    """Persist the descriptor atomically so readers never see a partial file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(descriptor.model_dump_json(), encoding="utf-8")
    os.replace(temporary, path)


def read_descriptor(path: Path) -> ServiceDescriptor | None:
    """Load the descriptor, returning None when no live service advertised it."""
    if not path.is_file():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    try:
        return ServiceDescriptor.model_validate(payload)
    except ValueError:
        return None


def check_descriptor_version(path: Path) -> bool:
    """Return True if descriptor version matches current app version.

    Logs a warning when a stale descriptor from a different version is found.
    Removes the stale file so the new run writes a fresh one.
    """
    import logging
    logger = logging.getLogger("atlas.service")
    descriptor = read_descriptor(path)
    if descriptor is None:
        return True
    current = atlas_service.__version__
    if descriptor.version and descriptor.version != current:
        logger.warning(
            "Stale service descriptor found (version %s, current %s). Removing.",
            descriptor.version,
            current,
        )
        path.unlink(missing_ok=True)
        return False
    return True


def remove_descriptor(path: Path) -> None:
    """Drop the descriptor during service shutdown."""
    path.unlink(missing_ok=True)
    path.with_suffix(".tmp").unlink(missing_ok=True)
