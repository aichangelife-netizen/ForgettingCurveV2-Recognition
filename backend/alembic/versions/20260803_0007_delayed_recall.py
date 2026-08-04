"""delayed recall attempts

Revision ID: 20260803_0007
Revises: 20260802_0006
Create Date: 2026-08-03
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20260803_0007"
down_revision: str | None = "20260802_0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "delayed_recall_attempts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("experiment_id", sa.Integer(), nullable=False),
        sa.Column("experiment_task_id", sa.Integer(), nullable=False),
        sa.Column("experiment_task_item_id", sa.Integer(), nullable=False),
        sa.Column("user_answer", sa.Text(), nullable=False),
        sa.Column("normalized_answer", sa.Text(), nullable=False),
        sa.Column("is_correct", sa.Boolean(), nullable=False),
        sa.Column("response_time_ms", sa.Integer(), nullable=True),
        sa.Column("attempted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("actual_retention_seconds", sa.Integer(), nullable=False),
        sa.Column("planned_interval_seconds", sa.Integer(), nullable=False),
        sa.Column("lateness_seconds", sa.Integer(), nullable=False),
        sa.Column("is_valid_for_fitting", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("exclusion_reason", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "length(trim(user_answer)) > 0",
            name="ck_delayed_recall_attempts_user_answer_not_empty",
        ),
        sa.CheckConstraint(
            "length(trim(normalized_answer)) > 0",
            name="ck_delayed_recall_attempts_normalized_answer_not_empty",
        ),
        sa.CheckConstraint(
            "response_time_ms is null or response_time_ms >= 0",
            name="ck_delayed_recall_attempts_response_time_nonnegative",
        ),
        sa.CheckConstraint(
            "actual_retention_seconds >= 0",
            name="ck_delayed_recall_attempts_actual_retention_nonnegative",
        ),
        sa.CheckConstraint(
            "planned_interval_seconds > 0",
            name="ck_delayed_recall_attempts_planned_interval_positive",
        ),
        sa.CheckConstraint(
            "lateness_seconds >= 0",
            name="ck_delayed_recall_attempts_lateness_nonnegative",
        ),
        sa.CheckConstraint(
            "(is_valid_for_fitting = 1 and exclusion_reason is null) or "
            "(is_valid_for_fitting = 0 and exclusion_reason is not null)",
            name="ck_delayed_recall_attempts_exclusion_consistency",
        ),
        sa.ForeignKeyConstraint(["experiment_id"], ["experiments.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["experiment_task_id", "experiment_id"],
            ["experiment_tasks.id", "experiment_tasks.experiment_id"],
            name="fk_delayed_recall_attempts_task_experiment",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["experiment_task_item_id", "experiment_task_id"],
            ["experiment_task_items.id", "experiment_task_items.experiment_task_id"],
            name="fk_delayed_recall_attempts_item_task",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "experiment_task_item_id",
            name="uq_delayed_recall_attempts_task_item",
        ),
    )
    op.create_index(
        "ix_delayed_recall_attempts_experiment_id",
        "delayed_recall_attempts",
        ["experiment_id"],
    )
    op.create_index(
        "ix_delayed_recall_attempts_task_id",
        "delayed_recall_attempts",
        ["experiment_task_id"],
    )
    op.create_index(
        "ix_delayed_recall_attempts_task_item_id",
        "delayed_recall_attempts",
        ["experiment_task_item_id"],
    )
    op.create_index(
        "ix_delayed_recall_attempts_valid_observations",
        "delayed_recall_attempts",
        ["experiment_id", "planned_interval_seconds", "is_valid_for_fitting"],
    )
    op.create_index(
        "ix_delayed_recall_attempts_attempted_at",
        "delayed_recall_attempts",
        ["attempted_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_delayed_recall_attempts_attempted_at", table_name="delayed_recall_attempts")
    op.drop_index(
        "ix_delayed_recall_attempts_valid_observations",
        table_name="delayed_recall_attempts",
    )
    op.drop_index("ix_delayed_recall_attempts_task_item_id", table_name="delayed_recall_attempts")
    op.drop_index("ix_delayed_recall_attempts_task_id", table_name="delayed_recall_attempts")
    op.drop_index("ix_delayed_recall_attempts_experiment_id", table_name="delayed_recall_attempts")
    op.drop_table("delayed_recall_attempts")
