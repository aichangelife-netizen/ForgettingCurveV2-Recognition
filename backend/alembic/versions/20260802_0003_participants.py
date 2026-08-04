"""participants

Revision ID: 20260802_0003
Revises: 20260802_0002
Create Date: 2026-08-02
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20260802_0003"
down_revision: str | None = "20260802_0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "participants",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("participant_code", sa.String(length=10), nullable=False),
        sa.Column("display_name", sa.String(length=120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "length(trim(display_name)) > 0",
            name="ck_participants_display_name_not_empty",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("participant_code"),
    )
    op.create_index(
        "ix_participants_participant_code",
        "participants",
        ["participant_code"],
    )
    op.create_index("ix_participants_display_name", "participants", ["display_name"])


def downgrade() -> None:
    op.drop_index("ix_participants_display_name", table_name="participants")
    op.drop_index("ix_participants_participant_code", table_name="participants")
    op.drop_table("participants")
