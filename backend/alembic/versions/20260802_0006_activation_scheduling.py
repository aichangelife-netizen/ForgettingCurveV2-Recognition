"""activation scheduling

Revision ID: 20260802_0006
Revises: 20260802_0005
Create Date: 2026-08-02
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20260802_0006"
down_revision: str | None = "20260802_0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "experiment_task_items",
        sa.Column("anchor_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "experiment_task_items",
        sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "experiment_task_items",
        sa.Column("activation_review_order", sa.Integer(), nullable=True),
    )
    op.add_column(
        "experiment_task_items",
        sa.Column("activation_confirmed_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.create_index(
        "uq_experiment_task_items_task_activation_order",
        "experiment_task_items",
        ["experiment_task_id", "activation_review_order"],
        unique=True,
    )

    op.create_index(
        "ix_experiment_task_items_task_anchor",
        "experiment_task_items",
        ["experiment_task_id", "anchor_at"],
    )
    op.create_index(
        "ix_experiment_task_items_task_scheduled",
        "experiment_task_items",
        ["experiment_task_id", "scheduled_at"],
    )
    op.create_index(
        "ix_experiment_tasks_status_due",
        "experiment_tasks",
        ["status", "due_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_experiment_tasks_status_due", table_name="experiment_tasks")
    op.drop_index("ix_experiment_task_items_task_scheduled", table_name="experiment_task_items")
    op.drop_index("ix_experiment_task_items_task_anchor", table_name="experiment_task_items")
    op.drop_index(
        "uq_experiment_task_items_task_activation_order",
        table_name="experiment_task_items",
    )

    op.drop_column("experiment_task_items", "activation_confirmed_at")
    op.drop_column("experiment_task_items", "activation_review_order")
    op.drop_column("experiment_task_items", "scheduled_at")
    op.drop_column("experiment_task_items", "anchor_at")
