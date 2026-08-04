"""group learning

Revision ID: 20260802_0005
Revises: 20260802_0004
Create Date: 2026-08-02
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20260802_0005"
down_revision: str | None = "20260802_0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "experiment_tasks",
        sa.Column("study_completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "experiment_tasks",
        sa.Column("mastery_check_started_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.add_column(
        "experiment_task_items",
        sa.Column("source_text_snapshot", sa.Text(), nullable=True),
    )
    op.add_column(
        "experiment_task_items",
        sa.Column("canonical_target_text_snapshot", sa.Text(), nullable=True),
    )
    op.add_column(
        "experiment_task_items",
        sa.Column(
            "attempt_count",
            sa.Integer(),
            server_default="0",
            nullable=False,
        ),
    )
    op.add_column(
        "experiment_task_items",
        sa.Column(
            "correct_count",
            sa.Integer(),
            server_default="0",
            nullable=False,
        ),
    )
    op.add_column(
        "experiment_task_items",
        sa.Column(
            "consecutive_correct_count",
            sa.Integer(),
            server_default="0",
            nullable=False,
        ),
    )
    op.add_column(
        "experiment_task_items",
        sa.Column(
            "is_mastered",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
    )
    op.add_column(
        "experiment_task_items",
        sa.Column("mastered_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "experiment_task_items",
        sa.Column("last_attempted_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.execute(
        """
        update experiment_task_items
        set
            source_text_snapshot = (
                select vocabulary_items.source_text
                from vocabulary_items
                where vocabulary_items.id = experiment_task_items.vocabulary_item_id
            ),
            canonical_target_text_snapshot = (
                select vocabulary_items.canonical_target_text
                from vocabulary_items
                where vocabulary_items.id = experiment_task_items.vocabulary_item_id
            )
        """
    )

    with op.batch_alter_table("experiment_task_items") as batch_op:
        batch_op.alter_column(
            "source_text_snapshot",
            existing_type=sa.Text(),
            nullable=False,
        )
        batch_op.alter_column(
            "canonical_target_text_snapshot",
            existing_type=sa.Text(),
            nullable=False,
        )
        batch_op.create_unique_constraint(
            "uq_experiment_task_items_id_task",
            ["id", "experiment_task_id"],
        )
        batch_op.create_check_constraint(
            "ck_experiment_task_items_source_snapshot_not_empty",
            "length(trim(source_text_snapshot)) > 0",
        )
        batch_op.create_check_constraint(
            "ck_experiment_task_items_target_snapshot_not_empty",
            "length(trim(canonical_target_text_snapshot)) > 0",
        )
        batch_op.create_check_constraint(
            "ck_experiment_task_items_attempt_nonnegative",
            "attempt_count >= 0",
        )
        batch_op.create_check_constraint(
            "ck_experiment_task_items_correct_nonnegative",
            "correct_count >= 0",
        )
        batch_op.create_check_constraint(
            "ck_experiment_task_items_consecutive_nonnegative",
            "consecutive_correct_count >= 0",
        )
        batch_op.create_check_constraint(
            "ck_experiment_task_items_correct_lte_attempt",
            "correct_count <= attempt_count",
        )
        batch_op.create_check_constraint(
            "ck_experiment_task_items_mastered_timestamp",
            "(is_mastered = 1 and mastered_at is not null) or "
            "(is_mastered = 0 and mastered_at is null)",
        )

    op.create_table(
        "learning_attempts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("experiment_id", sa.Integer(), nullable=False),
        sa.Column("experiment_task_id", sa.Integer(), nullable=False),
        sa.Column("experiment_task_item_id", sa.Integer(), nullable=False),
        sa.Column("user_answer", sa.Text(), nullable=False),
        sa.Column("normalized_answer", sa.Text(), nullable=False),
        sa.Column("is_correct", sa.Boolean(), nullable=False),
        sa.Column("response_time_ms", sa.Integer(), nullable=True),
        sa.Column("attempted_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "length(trim(user_answer)) > 0",
            name="ck_learning_attempts_user_answer_not_empty",
        ),
        sa.CheckConstraint(
            "length(trim(normalized_answer)) > 0",
            name="ck_learning_attempts_normalized_answer_not_empty",
        ),
        sa.CheckConstraint(
            "response_time_ms is null or response_time_ms >= 0",
            name="ck_learning_attempts_response_time_nonnegative",
        ),
        sa.ForeignKeyConstraint(["experiment_id"], ["experiments.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["experiment_task_id", "experiment_id"],
            ["experiment_tasks.id", "experiment_tasks.experiment_id"],
            ondelete="RESTRICT",
            name="fk_learning_attempts_task_experiment",
        ),
        sa.ForeignKeyConstraint(
            ["experiment_task_item_id", "experiment_task_id"],
            ["experiment_task_items.id", "experiment_task_items.experiment_task_id"],
            ondelete="RESTRICT",
            name="fk_learning_attempts_item_task",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_learning_attempts_experiment_id", "learning_attempts", ["experiment_id"])
    op.create_index("ix_learning_attempts_task_id", "learning_attempts", ["experiment_task_id"])
    op.create_index(
        "ix_learning_attempts_task_item_id",
        "learning_attempts",
        ["experiment_task_item_id"],
    )
    op.create_index(
        "ix_learning_attempts_task_item_attempted",
        "learning_attempts",
        ["experiment_task_item_id", "attempted_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_learning_attempts_task_item_attempted", table_name="learning_attempts")
    op.drop_index("ix_learning_attempts_task_item_id", table_name="learning_attempts")
    op.drop_index("ix_learning_attempts_task_id", table_name="learning_attempts")
    op.drop_index("ix_learning_attempts_experiment_id", table_name="learning_attempts")
    op.drop_table("learning_attempts")

    with op.batch_alter_table("experiment_task_items") as batch_op:
        batch_op.drop_constraint(
            "ck_experiment_task_items_mastered_timestamp",
            type_="check",
        )
        batch_op.drop_constraint(
            "ck_experiment_task_items_correct_lte_attempt",
            type_="check",
        )
        batch_op.drop_constraint(
            "ck_experiment_task_items_consecutive_nonnegative",
            type_="check",
        )
        batch_op.drop_constraint(
            "ck_experiment_task_items_correct_nonnegative",
            type_="check",
        )
        batch_op.drop_constraint(
            "ck_experiment_task_items_attempt_nonnegative",
            type_="check",
        )
        batch_op.drop_constraint(
            "ck_experiment_task_items_target_snapshot_not_empty",
            type_="check",
        )
        batch_op.drop_constraint(
            "ck_experiment_task_items_source_snapshot_not_empty",
            type_="check",
        )
        batch_op.drop_constraint(
            "uq_experiment_task_items_id_task",
            type_="unique",
        )
        batch_op.drop_column("last_attempted_at")
        batch_op.drop_column("mastered_at")
        batch_op.drop_column("is_mastered")
        batch_op.drop_column("consecutive_correct_count")
        batch_op.drop_column("correct_count")
        batch_op.drop_column("attempt_count")
        batch_op.drop_column("canonical_target_text_snapshot")
        batch_op.drop_column("source_text_snapshot")

    op.drop_column("experiment_tasks", "mastery_check_started_at")
    op.drop_column("experiment_tasks", "study_completed_at")
