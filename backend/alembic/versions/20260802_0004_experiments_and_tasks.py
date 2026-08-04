"""experiments and tasks

Revision ID: 20260802_0004
Revises: 20260802_0003
Create Date: 2026-08-02
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20260802_0004"
down_revision: str | None = "20260802_0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "experiments",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("participant_id", sa.Integer(), nullable=False),
        sa.Column("language_pair_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("task_count", sa.Integer(), nullable=False),
        sa.Column("items_per_task", sa.Integer(), nullable=False),
        sa.Column("random_seed", sa.Integer(), nullable=False),
        sa.Column("assignment_frozen_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("activated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status in ('draft', 'active', 'completed', 'cancelled')",
            name="ck_experiments_status_valid",
        ),
        sa.CheckConstraint("task_count > 0", name="ck_experiments_task_count_positive"),
        sa.CheckConstraint(
            "items_per_task > 0",
            name="ck_experiments_items_per_task_positive",
        ),
        sa.ForeignKeyConstraint(["participant_id"], ["participants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["language_pair_id"], ["language_pairs.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_experiments_participant_id", "experiments", ["participant_id"])
    op.create_index("ix_experiments_language_pair_id", "experiments", ["language_pair_id"])
    op.create_index("ix_experiments_status", "experiments", ["status"])
    op.create_index(
        "ix_experiments_participant_created",
        "experiments",
        ["participant_id", "created_at"],
    )
    op.create_index(
        "uq_experiments_one_nonterminal_per_participant",
        "experiments",
        ["participant_id"],
        unique=True,
        sqlite_where=sa.text("status in ('draft', 'active')"),
    )

    op.create_table(
        "experiment_tasks",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("experiment_id", sa.Integer(), nullable=False),
        sa.Column("task_order", sa.Integer(), nullable=False),
        sa.Column("interval_seconds", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("activation_review_started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("activated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("testing_started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("task_order > 0", name="ck_experiment_tasks_task_order_positive"),
        sa.CheckConstraint("interval_seconds > 0", name="ck_experiment_tasks_interval_positive"),
        sa.CheckConstraint(
            "status in ('locked', 'ready', 'learning', 'activation_review', 'waiting', 'due', 'testing', 'completed')",
            name="ck_experiment_tasks_status_valid",
        ),
        sa.ForeignKeyConstraint(["experiment_id"], ["experiments.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("experiment_id", "task_order", name="uq_experiment_tasks_order"),
        sa.UniqueConstraint(
            "experiment_id",
            "interval_seconds",
            name="uq_experiment_tasks_interval",
        ),
        sa.UniqueConstraint("id", "experiment_id", name="uq_experiment_tasks_id_experiment"),
    )
    op.create_index("ix_experiment_tasks_experiment_id", "experiment_tasks", ["experiment_id"])
    op.create_index("ix_experiment_tasks_status", "experiment_tasks", ["status"])

    op.create_table(
        "experiment_task_items",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("experiment_id", sa.Integer(), nullable=False),
        sa.Column("experiment_task_id", sa.Integer(), nullable=False),
        sa.Column("vocabulary_item_id", sa.Integer(), nullable=False),
        sa.Column("item_order", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("item_order > 0", name="ck_experiment_task_items_order_positive"),
        sa.ForeignKeyConstraint(["experiment_id"], ["experiments.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["vocabulary_item_id"], ["vocabulary_items.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["experiment_task_id", "experiment_id"],
            ["experiment_tasks.id", "experiment_tasks.experiment_id"],
            ondelete="RESTRICT",
            name="fk_experiment_task_items_task_experiment",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "experiment_id",
            "vocabulary_item_id",
            name="uq_experiment_task_items_experiment_vocabulary",
        ),
        sa.UniqueConstraint(
            "experiment_task_id",
            "vocabulary_item_id",
            name="uq_experiment_task_items_task_vocabulary",
        ),
        sa.UniqueConstraint(
            "experiment_task_id",
            "item_order",
            name="uq_experiment_task_items_task_order",
        ),
    )
    op.create_index(
        "ix_experiment_task_items_experiment_id",
        "experiment_task_items",
        ["experiment_id"],
    )
    op.create_index(
        "ix_experiment_task_items_task_id",
        "experiment_task_items",
        ["experiment_task_id"],
    )
    op.create_index(
        "ix_experiment_task_items_vocabulary_id",
        "experiment_task_items",
        ["vocabulary_item_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_experiment_task_items_vocabulary_id", table_name="experiment_task_items")
    op.drop_index("ix_experiment_task_items_task_id", table_name="experiment_task_items")
    op.drop_index("ix_experiment_task_items_experiment_id", table_name="experiment_task_items")
    op.drop_table("experiment_task_items")

    op.drop_index("ix_experiment_tasks_status", table_name="experiment_tasks")
    op.drop_index("ix_experiment_tasks_experiment_id", table_name="experiment_tasks")
    op.drop_table("experiment_tasks")

    op.drop_index("uq_experiments_one_nonterminal_per_participant", table_name="experiments")
    op.drop_index("ix_experiments_participant_created", table_name="experiments")
    op.drop_index("ix_experiments_status", table_name="experiments")
    op.drop_index("ix_experiments_language_pair_id", table_name="experiments")
    op.drop_index("ix_experiments_participant_id", table_name="experiments")
    op.drop_table("experiments")
