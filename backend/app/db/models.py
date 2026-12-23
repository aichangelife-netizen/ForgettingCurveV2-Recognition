from datetime import datetime, timezone
from enum import StrEnum

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    ForeignKey,
    Float,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    event,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from app.db.base import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def normalize_language_code(value: str) -> str:
    stripped = value.strip()
    parts = stripped.split("-")

    if len(parts) == 1:
        return parts[0].lower()

    primary = parts[0].lower()
    normalized_parts = [primary]
    for part in parts[1:]:
        normalized_parts.append(part.upper() if len(part) == 2 else part)
    return "-".join(normalized_parts)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )


class ExperimentStatus(StrEnum):
    DRAFT = "draft"
    ACTIVE = "active"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class TaskStatus(StrEnum):
    LOCKED = "locked"
    READY = "ready"
    LEARNING = "learning"
    ACTIVATION_REVIEW = "activation_review"
    WAITING = "waiting"
    DUE = "due"
    TESTING = "testing"
    COMPLETED = "completed"


EXPERIMENT_STATUS_VALUES = tuple(status.value for status in ExperimentStatus)
TASK_STATUS_VALUES = tuple(status.value for status in TaskStatus)


class Language(TimestampMixin, Base):
    __tablename__ = "languages"
    __table_args__ = (
        CheckConstraint("length(trim(language_code)) > 0", name="ck_languages_code_not_empty"),
        CheckConstraint("length(trim(display_name)) > 0", name="ck_languages_display_name_not_empty"),
        CheckConstraint("length(trim(native_name)) > 0", name="ck_languages_native_name_not_empty"),
        Index("ix_languages_language_code", "language_code"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    language_code: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    native_name: Mapped[str] = mapped_column(String(120), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    source_language_pairs: Mapped[list["LanguagePair"]] = relationship(
        back_populates="source_language",
        foreign_keys="LanguagePair.source_language_id",
    )
    target_language_pairs: Mapped[list["LanguagePair"]] = relationship(
        back_populates="target_language",
        foreign_keys="LanguagePair.target_language_id",
    )

    @validates("language_code")
    def validate_language_code(self, key: str, value: str) -> str:
        normalized = normalize_language_code(value)
        if not normalized:
            raise ValueError("language_code is required")
        return normalized

    @validates("display_name", "native_name")
    def validate_language_name(self, key: str, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError(f"{key} is required")
        return stripped


class Participant(TimestampMixin, Base):
    __tablename__ = "participants"
    __table_args__ = (
        CheckConstraint(
            "length(trim(display_name)) > 0",
            name="ck_participants_display_name_not_empty",
        ),
        Index("ix_participants_participant_code", "participant_code"),
        Index("ix_participants_display_name", "display_name"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    participant_code: Mapped[str] = mapped_column(String(10), nullable=False, unique=True)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    experiments: Mapped[list["Experiment"]] = relationship(back_populates="participant")

    @validates("participant_code")
    def validate_participant_code(self, key: str, value: str) -> str:
        stripped = value.strip().upper()
        if not stripped:
            raise ValueError("participant_code is required")
        return stripped

    @validates("display_name")
    def validate_participant_display_name(self, key: str, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("display_name is required")
        return stripped


class LanguagePair(TimestampMixin, Base):
    __tablename__ = "language_pairs"
    __table_args__ = (
        CheckConstraint(
            "source_language_id <> target_language_id",
            name="ck_language_pairs_source_target_distinct",
        ),
        UniqueConstraint(
            "source_language_id",
            "target_language_id",
            name="uq_language_pairs_source_target",
        ),
        CheckConstraint("length(trim(display_name)) > 0", name="ck_language_pairs_display_name_not_empty"),
        Index("ix_language_pairs_source_language_id", "source_language_id"),
        Index("ix_language_pairs_target_language_id", "target_language_id"),
        Index("ix_language_pairs_source_target", "source_language_id", "target_language_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_language_id: Mapped[int] = mapped_column(
        ForeignKey("languages.id", ondelete="RESTRICT"), nullable=False
    )
    target_language_id: Mapped[int] = mapped_column(
        ForeignKey("languages.id", ondelete="RESTRICT"), nullable=False
    )
    display_name: Mapped[str] = mapped_column(String(240), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    source_language: Mapped[Language] = relationship(
        back_populates="source_language_pairs",
        foreign_keys=[source_language_id],
    )
    target_language: Mapped[Language] = relationship(
        back_populates="target_language_pairs",
        foreign_keys=[target_language_id],
    )
    vocabulary_items: Mapped[list["VocabularyItem"]] = relationship(
        back_populates="language_pair"
    )
    experiments: Mapped[list["Experiment"]] = relationship(back_populates="language_pair")

    @validates("display_name")
    def validate_display_name(self, key: str, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("display_name is required")
        return stripped


class VocabularyItem(TimestampMixin, Base):
    __tablename__ = "vocabulary_items"
    __table_args__ = (
        CheckConstraint("length(trim(source_text)) > 0", name="ck_vocabulary_items_source_text_not_empty"),
        CheckConstraint(
            "length(trim(canonical_target_text)) > 0",
            name="ck_vocabulary_items_canonical_target_text_not_empty",
        ),
        Index("ix_vocabulary_items_language_pair_id", "language_pair_id"),
        Index("ix_vocabulary_items_language_pair_active", "language_pair_id", "is_active"),
        Index(
            "uq_vocabulary_items_active_exact_text",
            "language_pair_id",
            "source_text",
            "canonical_target_text",
            unique=True,
            sqlite_where=text("is_active = 1"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    language_pair_id: Mapped[int] = mapped_column(
        ForeignKey("language_pairs.id", ondelete="RESTRICT"), nullable=False
    )
    source_text: Mapped[str] = mapped_column(Text, nullable=False)
    canonical_target_text: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    language_pair: Mapped[LanguagePair] = relationship(back_populates="vocabulary_items")
    experiment_task_items: Mapped[list["ExperimentTaskItem"]] = relationship(
        back_populates="vocabulary_item"
    )

    @validates("source_text", "canonical_target_text")
    def validate_text(self, key: str, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError(f"{key} is required")
        return stripped


class Experiment(TimestampMixin, Base):
    __tablename__ = "experiments"
    __table_args__ = (
        CheckConstraint(
            f"status in {EXPERIMENT_STATUS_VALUES}",
            name="ck_experiments_status_valid",
        ),
        CheckConstraint("task_count > 0", name="ck_experiments_task_count_positive"),
        CheckConstraint("items_per_task > 0", name="ck_experiments_items_per_task_positive"),
        Index("ix_experiments_participant_id", "participant_id"),
        Index("ix_experiments_language_pair_id", "language_pair_id"),
        Index("ix_experiments_status", "status"),
        Index("ix_experiments_participant_created", "participant_id", "created_at"),
        Index(
            "uq_experiments_one_nonterminal_per_participant",
            "participant_id",
            unique=True,
            sqlite_where=text("status in ('draft', 'active')"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    participant_id: Mapped[int] = mapped_column(
        ForeignKey("participants.id", ondelete="RESTRICT"), nullable=False
    )
    language_pair_id: Mapped[int] = mapped_column(
        ForeignKey("language_pairs.id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    task_count: Mapped[int] = mapped_column(Integer, nullable=False)
    items_per_task: Mapped[int] = mapped_column(Integer, nullable=False)
    random_seed: Mapped[int] = mapped_column(Integer, nullable=False)
    assignment_frozen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    participant: Mapped[Participant] = relationship(back_populates="experiments")
    language_pair: Mapped[LanguagePair] = relationship(back_populates="experiments")
    tasks: Mapped[list["ExperimentTask"]] = relationship(
        back_populates="experiment",
        order_by="ExperimentTask.task_order",
    )
    task_items: Mapped[list["ExperimentTaskItem"]] = relationship(
        back_populates="experiment",
        overlaps="experiment_task,task_items",
    )

    @validates("status")
    def validate_status(self, key: str, value: str) -> str:
        if value not in EXPERIMENT_STATUS_VALUES:
            raise ValueError("invalid experiment status")
        return value


class ExperimentTask(TimestampMixin, Base):
    __tablename__ = "experiment_tasks"
    __table_args__ = (
        CheckConstraint("task_order > 0", name="ck_experiment_tasks_task_order_positive"),
        CheckConstraint("interval_seconds > 0", name="ck_experiment_tasks_interval_positive"),
        CheckConstraint(
            f"status in {TASK_STATUS_VALUES}",
            name="ck_experiment_tasks_status_valid",
        ),
        UniqueConstraint("experiment_id", "task_order", name="uq_experiment_tasks_order"),
        UniqueConstraint(
            "experiment_id",
            "interval_seconds",
            name="uq_experiment_tasks_interval",
        ),
        UniqueConstraint("id", "experiment_id", name="uq_experiment_tasks_id_experiment"),
        Index("ix_experiment_tasks_experiment_id", "experiment_id"),
        Index("ix_experiment_tasks_status", "status"),
        Index("ix_experiment_tasks_status_due", "status", "due_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    experiment_id: Mapped[int] = mapped_column(
        ForeignKey("experiments.id", ondelete="RESTRICT"), nullable=False
    )
    task_order: Mapped[int] = mapped_column(Integer, nullable=False)
    interval_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    activation_review_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    study_completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    mastery_check_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    testing_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    experiment: Mapped[Experiment] = relationship(back_populates="tasks")
    task_items: Mapped[list["ExperimentTaskItem"]] = relationship(
        back_populates="experiment_task",
        order_by="ExperimentTaskItem.item_order",
        overlaps="experiment,task_items",
    )

    @validates("status")
    def validate_status(self, key: str, value: str) -> str:
        if value not in TASK_STATUS_VALUES:
            raise ValueError("invalid task status")
        return value


class ExperimentTaskItem(TimestampMixin, Base):
    __tablename__ = "experiment_task_items"
    __table_args__ = (
        CheckConstraint("item_order > 0", name="ck_experiment_task_items_order_positive"),
        UniqueConstraint(
            "experiment_id",
            "vocabulary_item_id",
            name="uq_experiment_task_items_experiment_vocabulary",
        ),
        UniqueConstraint(
            "experiment_task_id",
            "vocabulary_item_id",
            name="uq_experiment_task_items_task_vocabulary",
        ),
        UniqueConstraint(
            "experiment_task_id",
            "item_order",
            name="uq_experiment_task_items_task_order",
        ),
        UniqueConstraint(
            "id",
            "experiment_task_id",
            name="uq_experiment_task_items_id_task",
        ),
        CheckConstraint(
            "length(trim(source_text_snapshot)) > 0",
            name="ck_experiment_task_items_source_snapshot_not_empty",
        ),
        CheckConstraint(
            "length(trim(canonical_target_text_snapshot)) > 0",
            name="ck_experiment_task_items_target_snapshot_not_empty",
        ),
        CheckConstraint("attempt_count >= 0", name="ck_experiment_task_items_attempt_nonnegative"),
        CheckConstraint("correct_count >= 0", name="ck_experiment_task_items_correct_nonnegative"),
        CheckConstraint(
            "consecutive_correct_count >= 0",
            name="ck_experiment_task_items_consecutive_nonnegative",
        ),
        CheckConstraint(
            "correct_count <= attempt_count",
            name="ck_experiment_task_items_correct_lte_attempt",
        ),
        CheckConstraint(
            "(is_mastered = 1 and mastered_at is not null) or "
            "(is_mastered = 0 and mastered_at is null)",
            name="ck_experiment_task_items_mastered_timestamp",
        ),
        CheckConstraint(
            "(anchor_at is null and scheduled_at is null and "
            "activation_confirmed_at is null and activation_review_order is null) or "
            "(anchor_at is not null and scheduled_at is not null and "
            "activation_confirmed_at is not null and activation_review_order is not null)",
            name="ck_experiment_task_items_anchor_fields_together",
        ),
        CheckConstraint(
            "activation_review_order is null or activation_review_order > 0",
            name="ck_experiment_task_items_activation_order_positive",
        ),
        CheckConstraint(
            "anchor_at is null or anchor_at = activation_confirmed_at",
            name="ck_experiment_task_items_anchor_confirm_same_event",
        ),
        Index(
            "uq_experiment_task_items_task_activation_order",
            "experiment_task_id",
            "activation_review_order",
            unique=True,
        ),
        Index("ix_experiment_task_items_task_anchor", "experiment_task_id", "anchor_at"),
        Index("ix_experiment_task_items_task_scheduled", "experiment_task_id", "scheduled_at"),
        ForeignKeyConstraint(
            ["experiment_task_id", "experiment_id"],
            ["experiment_tasks.id", "experiment_tasks.experiment_id"],
            ondelete="RESTRICT",
            name="fk_experiment_task_items_task_experiment",
        ),
        Index("ix_experiment_task_items_experiment_id", "experiment_id"),
        Index("ix_experiment_task_items_task_id", "experiment_task_id"),
        Index("ix_experiment_task_items_vocabulary_id", "vocabulary_item_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    experiment_id: Mapped[int] = mapped_column(
        ForeignKey("experiments.id", ondelete="RESTRICT"), nullable=False
    )
    experiment_task_id: Mapped[int] = mapped_column(Integer, nullable=False)
    vocabulary_item_id: Mapped[int] = mapped_column(
        ForeignKey("vocabulary_items.id", ondelete="RESTRICT"), nullable=False
    )
    item_order: Mapped[int] = mapped_column(Integer, nullable=False)
    source_text_snapshot: Mapped[str] = mapped_column(Text, nullable=False)
    canonical_target_text_snapshot: Mapped[str] = mapped_column(Text, nullable=False)
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    correct_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    consecutive_correct_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )
    is_mastered: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    mastered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_attempted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    anchor_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    activation_review_order: Mapped[int | None] = mapped_column(Integer)
    activation_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    experiment: Mapped[Experiment] = relationship(
        back_populates="task_items",
        overlaps="experiment_task,task_items",
    )
    experiment_task: Mapped[ExperimentTask] = relationship(
        back_populates="task_items",
        overlaps="experiment,task_items",
    )
    vocabulary_item: Mapped[VocabularyItem] = relationship(back_populates="experiment_task_items")
    learning_attempts: Mapped[list["LearningAttempt"]] = relationship(
        back_populates="experiment_task_item"
    )
    delayed_recall_attempt: Mapped["DelayedRecallAttempt | None"] = relationship(
        back_populates="experiment_task_item"
    )

    @validates("source_text_snapshot", "canonical_target_text_snapshot")
    def validate_snapshot_text(self, key: str, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError(f"{key} is required")
        return stripped


class LearningAttempt(Base):
    __tablename__ = "learning_attempts"
    __table_args__ = (
        CheckConstraint(
            "length(trim(user_answer)) > 0",
            name="ck_learning_attempts_user_answer_not_empty",
        ),
        CheckConstraint(
            "length(trim(normalized_answer)) > 0",
            name="ck_learning_attempts_normalized_answer_not_empty",
        ),
        CheckConstraint(
            "response_time_ms is null or response_time_ms >= 0",
            name="ck_learning_attempts_response_time_nonnegative",
        ),
        ForeignKeyConstraint(["experiment_id"], ["experiments.id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(
            ["experiment_task_id", "experiment_id"],
            ["experiment_tasks.id", "experiment_tasks.experiment_id"],
            ondelete="RESTRICT",
            name="fk_learning_attempts_task_experiment",
        ),
        ForeignKeyConstraint(
            ["experiment_task_item_id", "experiment_task_id"],
            ["experiment_task_items.id", "experiment_task_items.experiment_task_id"],
            ondelete="RESTRICT",
            name="fk_learning_attempts_item_task",
        ),
        Index("ix_learning_attempts_experiment_id", "experiment_id"),
        Index("ix_learning_attempts_task_id", "experiment_task_id"),
        Index("ix_learning_attempts_task_item_id", "experiment_task_item_id"),
        Index(
            "ix_learning_attempts_task_item_attempted",
            "experiment_task_item_id",
            "attempted_at",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    experiment_id: Mapped[int] = mapped_column(Integer, nullable=False)
    experiment_task_id: Mapped[int] = mapped_column(Integer, nullable=False)
    experiment_task_item_id: Mapped[int] = mapped_column(Integer, nullable=False)
    user_answer: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_answer: Mapped[str] = mapped_column(Text, nullable=False)
    is_correct: Mapped[bool] = mapped_column(Boolean, nullable=False)
    response_time_ms: Mapped[int | None] = mapped_column(Integer)
    attempted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    experiment_task_item: Mapped[ExperimentTaskItem] = relationship(
        back_populates="learning_attempts",
        overlaps="experiment,experiment_task,task_items",
    )


class DelayedRecallAttempt(Base):
    __tablename__ = "delayed_recall_attempts"
    __table_args__ = (
        CheckConstraint(
            "length(trim(user_answer)) > 0",
            name="ck_delayed_recall_attempts_user_answer_not_empty",
        ),
        CheckConstraint(
            "length(trim(normalized_answer)) > 0",
            name="ck_delayed_recall_attempts_normalized_answer_not_empty",
        ),
        CheckConstraint(
            "response_time_ms is null or response_time_ms >= 0",
            name="ck_delayed_recall_attempts_response_time_nonnegative",
        ),
        CheckConstraint(
            "actual_retention_seconds >= 0",
            name="ck_delayed_recall_attempts_actual_retention_nonnegative",
        ),
        CheckConstraint(
            "planned_interval_seconds > 0",
            name="ck_delayed_recall_attempts_planned_interval_positive",
        ),
        CheckConstraint(
            "lateness_seconds >= 0",
            name="ck_delayed_recall_attempts_lateness_nonnegative",
        ),
        CheckConstraint(
            "(is_valid_for_fitting = 1 and exclusion_reason is null) or "
            "(is_valid_for_fitting = 0 and exclusion_reason is not null)",
            name="ck_delayed_recall_attempts_exclusion_consistency",
        ),
        ForeignKeyConstraint(["experiment_id"], ["experiments.id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(
            ["experiment_task_id", "experiment_id"],
            ["experiment_tasks.id", "experiment_tasks.experiment_id"],
            ondelete="RESTRICT",
            name="fk_delayed_recall_attempts_task_experiment",
        ),
        ForeignKeyConstraint(
            ["experiment_task_item_id", "experiment_task_id"],
            ["experiment_task_items.id", "experiment_task_items.experiment_task_id"],
            ondelete="RESTRICT",
            name="fk_delayed_recall_attempts_item_task",
        ),
        UniqueConstraint(
            "experiment_task_item_id",
            name="uq_delayed_recall_attempts_task_item",
        ),
        Index("ix_delayed_recall_attempts_experiment_id", "experiment_id"),
        Index("ix_delayed_recall_attempts_task_id", "experiment_task_id"),
        Index("ix_delayed_recall_attempts_task_item_id", "experiment_task_item_id"),
        Index(
            "ix_delayed_recall_attempts_valid_observations",
            "experiment_id",
            "planned_interval_seconds",
            "is_valid_for_fitting",
        ),
        Index("ix_delayed_recall_attempts_attempted_at", "attempted_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    experiment_id: Mapped[int] = mapped_column(Integer, nullable=False)
    experiment_task_id: Mapped[int] = mapped_column(Integer, nullable=False)
    experiment_task_item_id: Mapped[int] = mapped_column(Integer, nullable=False)
    user_answer: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_answer: Mapped[str] = mapped_column(Text, nullable=False)
    is_correct: Mapped[bool] = mapped_column(Boolean, nullable=False)
    response_time_ms: Mapped[int | None] = mapped_column(Integer)
    attempted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    actual_retention_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    planned_interval_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    lateness_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    is_valid_for_fitting: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    exclusion_reason: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    experiment_task_item: Mapped[ExperimentTaskItem] = relationship(
        back_populates="delayed_recall_attempt",
        overlaps="experiment,experiment_task,task_items",
    )


class CurveModel(Base):
    __tablename__ = "curve_models"
    __table_args__ = (
        CheckConstraint("version > 0", name="ck_curve_models_version_positive"),
        CheckConstraint("initial_retention_b = 1", name="ck_curve_models_b_fixed_one"),
        CheckConstraint("time_scale_T_seconds > 0", name="ck_curve_models_T_positive"),
        CheckConstraint("shape_c > 0", name="ck_curve_models_c_positive"),
        CheckConstraint(
            "valid_observation_count > 0",
            name="ck_curve_models_valid_observations_positive",
        ),
        CheckConstraint(
            "completed_time_point_count > 0",
            name="ck_curve_models_time_points_positive",
        ),
        CheckConstraint(
            "distinct_planned_interval_count > 0",
            name="ck_curve_models_distinct_intervals_positive",
        ),
        UniqueConstraint(
            "participant_id",
            "language_pair_id",
            "version",
            name="uq_curve_models_participant_pair_version",
        ),
        UniqueConstraint(
            "trigger_experiment_id",
            name="uq_curve_models_trigger_experiment",
        ),
        ForeignKeyConstraint(["participant_id"], ["participants.id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(["language_pair_id"], ["language_pairs.id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(
            ["trigger_experiment_id"],
            ["experiments.id"],
            ondelete="RESTRICT",
        ),
        Index("ix_curve_models_participant_id", "participant_id"),
        Index("ix_curve_models_language_pair_id", "language_pair_id"),
        Index(
            "ix_curve_models_participant_pair_version",
            "participant_id",
            "language_pair_id",
            "version",
        ),
        Index("ix_curve_models_trigger_experiment_id", "trigger_experiment_id"),
        Index("ix_curve_models_fitted_at", "fitted_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    participant_id: Mapped[int] = mapped_column(Integer, nullable=False)
    language_pair_id: Mapped[int] = mapped_column(Integer, nullable=False)
    trigger_experiment_id: Mapped[int] = mapped_column(Integer, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    model_name: Mapped[str] = mapped_column(String(240), nullable=False)
    initial_retention_b: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    initial_retention_is_fixed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    time_scale_T_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    shape_c: Mapped[float] = mapped_column(Float, nullable=False)
    valid_observation_count: Mapped[int] = mapped_column(Integer, nullable=False)
    completed_time_point_count: Mapped[int] = mapped_column(Integer, nullable=False)
    distinct_planned_interval_count: Mapped[int] = mapped_column(Integer, nullable=False)
    negative_log_likelihood: Mapped[float] = mapped_column(Float, nullable=False)
    converged: Mapped[bool] = mapped_column(Boolean, nullable=False)
    optimizer_name: Mapped[str] = mapped_column(String(120), nullable=False)
    fitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    observed_points: Mapped[list["CurveObservedPoint"]] = relationship(
        back_populates="curve_model",
        order_by="CurveObservedPoint.point_order",
    )


class CurveModelAttempt(Base):
    __tablename__ = "curve_model_attempts"
    __table_args__ = (
        ForeignKeyConstraint(
            ["curve_model_id"],
            ["curve_models.id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["delayed_recall_attempt_id"],
            ["delayed_recall_attempts.id"],
            ondelete="RESTRICT",
        ),
        Index("ix_curve_model_attempts_attempt_id", "delayed_recall_attempt_id"),
    )

    curve_model_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    delayed_recall_attempt_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class CurveObservedPoint(Base):
    __tablename__ = "curve_observed_points"
    __table_args__ = (
        CheckConstraint("point_order > 0", name="ck_curve_observed_points_order_positive"),
        CheckConstraint(
            "representative_actual_retention_seconds > 0",
            name="ck_curve_observed_points_representative_positive",
        ),
        CheckConstraint(
            "minimum_actual_retention_seconds > 0",
            name="ck_curve_observed_points_minimum_positive",
        ),
        CheckConstraint(
            "maximum_actual_retention_seconds > 0",
            name="ck_curve_observed_points_maximum_positive",
        ),
        CheckConstraint("total_count > 0", name="ck_curve_observed_points_total_positive"),
        CheckConstraint(
            "correct_count >= 0 and correct_count <= total_count",
            name="ck_curve_observed_points_correct_range",
        ),
        CheckConstraint(
            "observed_retention_rate >= 0 and observed_retention_rate <= 1",
            name="ck_curve_observed_points_observed_rate_range",
        ),
        CheckConstraint(
            "predicted_retention_rate >= 0 and predicted_retention_rate <= 1",
            name="ck_curve_observed_points_predicted_rate_range",
        ),
        UniqueConstraint(
            "curve_model_id",
            "point_order",
            name="uq_curve_observed_points_model_order",
        ),
        UniqueConstraint(
            "curve_model_id",
            "planned_interval_seconds",
            name="uq_curve_observed_points_model_interval",
        ),
        ForeignKeyConstraint(["curve_model_id"], ["curve_models.id"], ondelete="RESTRICT"),
        Index("ix_curve_observed_points_curve_model_id", "curve_model_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    curve_model_id: Mapped[int] = mapped_column(Integer, nullable=False)
    point_order: Mapped[int] = mapped_column(Integer, nullable=False)
    planned_interval_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    representative_actual_retention_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    minimum_actual_retention_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    maximum_actual_retention_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    correct_count: Mapped[int] = mapped_column(Integer, nullable=False)
    total_count: Mapped[int] = mapped_column(Integer, nullable=False)
    observed_retention_rate: Mapped[float] = mapped_column(Float, nullable=False)
    predicted_retention_rate: Mapped[float] = mapped_column(Float, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    curve_model: Mapped[CurveModel] = relationship(back_populates="observed_points")


@event.listens_for(LanguagePair, "before_insert")
@event.listens_for(LanguagePair, "before_update")
def validate_language_pair_direction(mapper, connection, target: LanguagePair) -> None:
    if target.source_language_id == target.target_language_id:
        raise ValueError("source_language_id and target_language_id must differ")
