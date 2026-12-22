"""Sprint A: add ffmpeg_exit_code and ffmpeg_stderr to conversion_jobs.

Revision ID: 0006_conversion_ffmpeg_fields
Revises: 0005_media_library
Create Date: 2026-12-21
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006_conversion_ffmpeg_fields"
down_revision: str | None = "0005_media_library"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "conversion_jobs",
        sa.Column("ffmpeg_exit_code", sa.Integer(), nullable=True),
    )
    op.add_column(
        "conversion_jobs",
        sa.Column("ffmpeg_stderr", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("conversion_jobs", "ffmpeg_stderr")
    op.drop_column("conversion_jobs", "ffmpeg_exit_code")
