"""Service descriptor file used for local IPC discovery."""

from __future__ import annotations

import json
import os
from pathlib import Path

from pydantic import BaseModel, Field


class ServiceDescriptor(BaseModel):
    """What the desktop shell needs in order to reach a running service."""

    port: int = Field(ge=1, le=65535)
    token: str
    pid: int
    started_at: str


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


def remove_descriptor(path: Path) -> None:
    """Drop the descriptor during service shutdown."""
    path.unlink(missing_ok=True)
    path.with_suffix(".tmp").unlink(missing_ok=True)
