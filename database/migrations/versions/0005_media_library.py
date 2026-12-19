"""Phase 5: media_items and conversion_jobs tables.

Revision ID: 0005_media_library
Revises: 0004_phase4_agents
Create Date: 2026-12-19
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005_media_library"
down_revision: str | None = "0004_phase4_agents"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "media_items",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("file_path", sa.Text(), nullable=False),
        sa.Column("filename", sa.Text(), nullable=False),
        sa.Column("media_type", sa.String(16), nullable=False),
        sa.Column("file_size_bytes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("download_id", sa.String(36), nullable=True),
        sa.Column("duration_seconds", sa.Float(), nullable=True),
        sa.Column("codec", sa.String(64), nullable=True),
        sa.Column("resolution", sa.String(32), nullable=True),
        sa.Column("bitrate_kbps", sa.Integer(), nullable=True),
        sa.Column("thumbnail_path", sa.Text(), nullable=True),
    )
    op.create_index("ix_media_items_file_path", "media_items", ["file_path"], unique=True)
    op.create_index("ix_media_items_filename", "media_items", ["filename"])
    op.create_index("ix_media_items_media_type", "media_items", ["media_type"])
    op.create_index("ix_media_items_download_id", "media_items", ["download_id"])

    op.create_table(
        "conversion_jobs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("media_item_id", sa.String(36), nullable=False),
        sa.Column("target_format", sa.String(16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("target_resolution", sa.String(32), nullable=True),
        sa.Column("target_bitrate", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(16), nullable=False, server_default="pending"),
        sa.Column("progress_percent", sa.Float(), nullable=False, server_default="0"),
        sa.Column("output_path", sa.Text(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
    )
    op.create_index("ix_conversion_jobs_media_item_id", "conversion_jobs", ["media_item_id"])
    op.create_index("ix_conversion_jobs_status", "conversion_jobs", ["status"])


def downgrade() -> None:
    op.drop_index("ix_conversion_jobs_status", table_name="conversion_jobs")
    op.drop_index("ix_conversion_jobs_media_item_id", table_name="conversion_jobs")
    op.drop_table("conversion_jobs")
    op.drop_index("ix_media_items_download_id", table_name="media_items")
    op.drop_index("ix_media_items_media_type", table_name="media_items")
    op.drop_index("ix_media_items_filename", table_name="media_items")
    op.drop_index("ix_media_items_file_path", table_name="media_items")
    op.drop_table("media_items")
