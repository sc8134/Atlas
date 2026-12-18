"""Phase 4: verification_results table for the Verification Agent.

Revision ID: 0004_phase4_agents
Revises: 0003_chunk_state
Create Date: 2026-12-17
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_phase4_agents"
down_revision: str | None = "0003_chunk_state"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "verification_results",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("download_id", sa.String(36), nullable=False),
        sa.Column("file_path", sa.Text(), nullable=False),
        sa.Column("passed", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False, server_default=""),
        sa.Column("md5", sa.String(32), nullable=False, server_default=""),
        sa.Column("file_size", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("format_detected", sa.String(32), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_verification_results_download_id", "verification_results", ["download_id"])


def downgrade() -> None:
    op.drop_index("ix_verification_results_download_id", table_name="verification_results")
    op.drop_table("verification_results")
