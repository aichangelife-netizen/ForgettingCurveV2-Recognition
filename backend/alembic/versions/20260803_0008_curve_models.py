"""curve models

Revision ID: 20260803_0008
Revises: 20260803_0007
Create Date: 2026-08-03
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20260803_0008"
down_revision: str | None = "20260803_0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "curve_models",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("participant_id", sa.Integer(), nullable=False),
        sa.Column("language_pair_id", sa.Integer(), nullable=False),
        sa.Column("trigger_experiment_id", sa.Integer(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("model_name", sa.String(length=240), nullable=False),
        sa.Column("initial_retention_b", sa.Float(), nullable=False),
        sa.Column("initial_retention_is_fixed", sa.Boolean(), nullable=False),
        sa.Column("time_scale_T_seconds", sa.Float(), nullable=False),
        sa.Column("shape_c", sa.Float(), nullable=False),
        sa.Column("valid_observation_count", sa.Integer(), nullable=False),
        sa.Column("completed_time_point_count", sa.Integer(), nullable=False),
        sa.Column("distinct_planned_interval_count", sa.Integer(), nullable=False),
        sa.Column("negative_log_likelihood", sa.Float(), nullable=False),
        sa.Column("converged", sa.Boolean(), nullable=False),
        sa.Column("optimizer_name", sa.String(length=120), nullable=False),
        sa.Column("fitted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("version > 0", name="ck_curve_models_version_positive"),
        sa.CheckConstraint("initial_retention_b = 1", name="ck_curve_models_b_fixed_one"),
        sa.CheckConstraint("time_scale_T_seconds > 0", name="ck_curve_models_T_positive"),
        sa.CheckConstraint("shape_c > 0", name="ck_curve_models_c_positive"),
        sa.CheckConstraint(
            "valid_observation_count > 0",
            name="ck_curve_models_valid_observations_positive",
        ),
        sa.CheckConstraint(
            "completed_time_point_count > 0",
            name="ck_curve_models_time_points_positive",
        ),
        sa.CheckConstraint(
            "distinct_planned_interval_count > 0",
            name="ck_curve_models_distinct_intervals_positive",
        ),
        sa.ForeignKeyConstraint(["participant_id"], ["participants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["language_pair_id"], ["language_pairs.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["trigger_experiment_id"],
            ["experiments.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "participant_id",
            "language_pair_id",
            "version",
            name="uq_curve_models_participant_pair_version",
        ),
        sa.UniqueConstraint(
            "trigger_experiment_id",
            name="uq_curve_models_trigger_experiment",
        ),
    )
    op.create_index("ix_curve_models_participant_id", "curve_models", ["participant_id"])
    op.create_index("ix_curve_models_language_pair_id", "curve_models", ["language_pair_id"])
    op.create_index(
        "ix_curve_models_participant_pair_version",
        "curve_models",
        ["participant_id", "language_pair_id", "version"],
    )
    op.create_index(
        "ix_curve_models_trigger_experiment_id",
        "curve_models",
        ["trigger_experiment_id"],
    )
    op.create_index("ix_curve_models_fitted_at", "curve_models", ["fitted_at"])

    op.create_table(
        "curve_model_attempts",
        sa.Column("curve_model_id", sa.Integer(), nullable=False),
        sa.Column("delayed_recall_attempt_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["curve_model_id"], ["curve_models.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["delayed_recall_attempt_id"],
            ["delayed_recall_attempts.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("curve_model_id", "delayed_recall_attempt_id"),
    )
    op.create_index(
        "ix_curve_model_attempts_attempt_id",
        "curve_model_attempts",
        ["delayed_recall_attempt_id"],
    )

    op.create_table(
        "curve_observed_points",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("curve_model_id", sa.Integer(), nullable=False),
        sa.Column("point_order", sa.Integer(), nullable=False),
        sa.Column("planned_interval_seconds", sa.Integer(), nullable=False),
        sa.Column("representative_actual_retention_seconds", sa.Integer(), nullable=False),
        sa.Column("minimum_actual_retention_seconds", sa.Integer(), nullable=False),
        sa.Column("maximum_actual_retention_seconds", sa.Integer(), nullable=False),
        sa.Column("correct_count", sa.Integer(), nullable=False),
        sa.Column("total_count", sa.Integer(), nullable=False),
        sa.Column("observed_retention_rate", sa.Float(), nullable=False),
        sa.Column("predicted_retention_rate", sa.Float(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("point_order > 0", name="ck_curve_observed_points_order_positive"),
        sa.CheckConstraint(
            "representative_actual_retention_seconds > 0",
            name="ck_curve_observed_points_representative_positive",
        ),
        sa.CheckConstraint(
            "minimum_actual_retention_seconds > 0",
            name="ck_curve_observed_points_minimum_positive",
        ),
        sa.CheckConstraint(
            "maximum_actual_retention_seconds > 0",
            name="ck_curve_observed_points_maximum_positive",
        ),
        sa.CheckConstraint("total_count > 0", name="ck_curve_observed_points_total_positive"),
        sa.CheckConstraint(
            "correct_count >= 0 and correct_count <= total_count",
            name="ck_curve_observed_points_correct_range",
        ),
        sa.CheckConstraint(
            "observed_retention_rate >= 0 and observed_retention_rate <= 1",
            name="ck_curve_observed_points_observed_rate_range",
        ),
        sa.CheckConstraint(
            "predicted_retention_rate >= 0 and predicted_retention_rate <= 1",
            name="ck_curve_observed_points_predicted_rate_range",
        ),
        sa.ForeignKeyConstraint(["curve_model_id"], ["curve_models.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "curve_model_id",
            "point_order",
            name="uq_curve_observed_points_model_order",
        ),
        sa.UniqueConstraint(
            "curve_model_id",
            "planned_interval_seconds",
            name="uq_curve_observed_points_model_interval",
        ),
    )
    op.create_index(
        "ix_curve_observed_points_curve_model_id",
        "curve_observed_points",
        ["curve_model_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_curve_observed_points_curve_model_id",
        table_name="curve_observed_points",
    )
    op.drop_table("curve_observed_points")

    op.drop_index("ix_curve_model_attempts_attempt_id", table_name="curve_model_attempts")
    op.drop_table("curve_model_attempts")

    op.drop_index("ix_curve_models_fitted_at", table_name="curve_models")
    op.drop_index("ix_curve_models_trigger_experiment_id", table_name="curve_models")
    op.drop_index("ix_curve_models_participant_pair_version", table_name="curve_models")
    op.drop_index("ix_curve_models_language_pair_id", table_name="curve_models")
    op.drop_index("ix_curve_models_participant_id", table_name="curve_models")
    op.drop_table("curve_models")
