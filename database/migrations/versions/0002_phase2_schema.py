"""Phase 2 schema: chunk state, retry history, bandwidth metrics, storage metadata.

Revision ID: 0002_phase2
Revises: 0001_initial
Create Date: 2025-09-13
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002_phase2"
down_revision: str | None = "0001_initial"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("downloads") as batch_op:
        batch_op.add_column(
            sa.Column("speed_bytes_per_second", sa.Float(), nullable=False, server_default="0.0")
        )
        batch_op.add_column(sa.Column("eta_seconds", sa.Float(), nullable=True))
        batch_op.add_column(sa.Column("checksum_sha256", sa.String(64), nullable=True))
        batch_op.add_column(sa.Column("checksum_md5", sa.String(32), nullable=True))
        batch_op.add_column(sa.Column("format_option", sa.String(64), nullable=True))

    op.create_table(
        "retry_attempts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("download_id", sa.String(36), nullable=False),
        sa.Column("attempt_number", sa.Integer(), nullable=False),
        sa.Column("error", sa.Text(), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_retry_attempts_download_id", "retry_attempts", ["download_id"])

    op.create_table(
        "bandwidth_samples",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("download_id", sa.String(36), nullable=False),
        sa.Column("bytes_per_second", sa.Float(), nullable=False),
        sa.Column("sampled_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_bandwidth_samples_download_id", "bandwidth_samples", ["download_id"])


def downgrade() -> None:
    op.drop_index("ix_bandwidth_samples_download_id", table_name="bandwidth_samples")
    op.drop_table("bandwidth_samples")
    op.drop_index("ix_retry_attempts_download_id", table_name="retry_attempts")
    op.drop_table("retry_attempts")
    with op.batch_alter_table("downloads") as batch_op:
        batch_op.drop_column("format_option")
        batch_op.drop_column("checksum_md5")
        batch_op.drop_column("checksum_sha256")
        batch_op.drop_column("eta_seconds")
        batch_op.drop_column("speed_bytes_per_second")
