from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import datetime, timezone
from io import StringIO
from typing import Any, Iterable

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.db.models import (
    CurveModelAttempt,
    DelayedRecallAttempt,
    Experiment,
    ExperimentTask,
    ExperimentTaskItem,
    Language,
    LanguagePair,
    LearningAttempt,
    Participant,
)
from app.services.research_management import ResearchServiceError

EXPORT_ROW_LIMIT = 100_000
CSV_BOM = "\ufeff"

DELAYED_RECALL_HEADERS = [
    "participant_id",
    "participant_code",
    "participant_display_name",
    "experiment_id",
    "experiment_status",
    "language_pair_id",
    "language_pair_display_name",
    "source_language_code",
    "source_language_name",
    "target_language_code",
    "target_language_name",
    "task_id",
    "task_order",
    "task_status",
    "planned_interval_seconds",
    "task_activated_at",
    "task_due_at",
    "task_testing_started_at",
    "task_completed_at",
    "experiment_task_item_id",
    "item_order",
    "source_text_snapshot",
    "user_answer",
    "normalized_answer",
    "is_correct",
    "anchor_at",
    "scheduled_at",
    "attempted_at",
    "actual_retention_seconds",
    "lateness_seconds",
    "response_time_ms",
    "is_valid_for_fitting",
    "exclusion_reason",
    "curve_model_count_using_attempt",
]

LEARNING_ATTEMPT_HEADERS = [
    "participant_id",
    "participant_code",
    "participant_display_name",
    "experiment_id",
    "experiment_status",
    "language_pair_id",
    "language_pair_display_name",
    "source_language_code",
    "source_language_name",
    "target_language_code",
    "target_language_name",
    "task_id",
    "task_order",
    "task_status",
    "experiment_task_item_id",
    "item_order",
    "source_text_snapshot",
    "canonical_target_text_snapshot",
    "user_answer",
    "normalized_answer",
    "is_correct",
    "attempted_at",
    "response_time_ms",
    "item_attempt_count_after_attempt_when_available",
    "item_correct_count_current",
    "item_consecutive_correct_count_current",
    "item_is_mastered_current",
    "item_mastered_at",
]


@dataclass(frozen=True)
class ExportFilter:
    participant_id: int | None = None
    experiment_id: int | None = None
    language_pair_id: int | None = None
    valid_only: bool = False


@dataclass(frozen=True)
class CsvExport:
    content: str
    filename: str
    row_count: int


def delayed_recall_csv_export(
    db: Session,
    filters: ExportFilter,
    row_limit: int = EXPORT_ROW_LIMIT,
) -> CsvExport:
    statement = _delayed_recall_statement(filters)
    row_count = _count_rows(db, statement)
    _enforce_row_limit(row_count, row_limit)
    rows = db.execute(statement).all()
    return CsvExport(
        content=_csv_content(DELAYED_RECALL_HEADERS, (_delayed_row(row) for row in rows)),
        filename=_filename("delayed_recall_export"),
        row_count=row_count,
    )


def learning_attempts_csv_export(
    db: Session,
    filters: ExportFilter,
    row_limit: int = EXPORT_ROW_LIMIT,
) -> CsvExport:
    statement = _learning_attempt_statement(filters)
    row_count = _count_rows(db, statement)
    _enforce_row_limit(row_count, row_limit)
    rows = db.execute(statement).all()
    return CsvExport(
        content=_csv_content(LEARNING_ATTEMPT_HEADERS, (_learning_row(row) for row in rows)),
        filename=_filename("learning_attempts_export"),
        row_count=row_count,
    )


def _delayed_recall_statement(filters: ExportFilter) -> Select[tuple[Any, ...]]:
    source_language = Language.__table__.alias("source_language")
    target_language = Language.__table__.alias("target_language")
    curve_count = (
        select(func.count(CurveModelAttempt.curve_model_id))
        .where(CurveModelAttempt.delayed_recall_attempt_id == DelayedRecallAttempt.id)
        .correlate(DelayedRecallAttempt)
        .scalar_subquery()
    )
    statement = (
        select(
            Participant.id.label("participant_id"),
            Participant.participant_code,
            Participant.display_name.label("participant_display_name"),
            Experiment.id.label("experiment_id"),
            Experiment.status.label("experiment_status"),
            LanguagePair.id.label("language_pair_id"),
            LanguagePair.display_name.label("language_pair_display_name"),
            source_language.c.language_code.label("source_language_code"),
            source_language.c.display_name.label("source_language_name"),
            target_language.c.language_code.label("target_language_code"),
            target_language.c.display_name.label("target_language_name"),
            ExperimentTask.id.label("task_id"),
            ExperimentTask.task_order,
            ExperimentTask.status.label("task_status"),
            DelayedRecallAttempt.planned_interval_seconds,
            ExperimentTask.activated_at.label("task_activated_at"),
            ExperimentTask.due_at.label("task_due_at"),
            ExperimentTask.testing_started_at.label("task_testing_started_at"),
            ExperimentTask.completed_at.label("task_completed_at"),
            ExperimentTaskItem.id.label("experiment_task_item_id"),
            ExperimentTaskItem.item_order,
            ExperimentTaskItem.source_text_snapshot,
            DelayedRecallAttempt.user_answer,
            DelayedRecallAttempt.normalized_answer,
            DelayedRecallAttempt.is_correct,
            ExperimentTaskItem.anchor_at,
            ExperimentTaskItem.scheduled_at,
            DelayedRecallAttempt.attempted_at,
            DelayedRecallAttempt.actual_retention_seconds,
            DelayedRecallAttempt.lateness_seconds,
            DelayedRecallAttempt.response_time_ms,
            DelayedRecallAttempt.is_valid_for_fitting,
            DelayedRecallAttempt.exclusion_reason,
            curve_count.label("curve_model_count_using_attempt"),
            DelayedRecallAttempt.id.label("attempt_id"),
        )
        .select_from(DelayedRecallAttempt)
        .join(ExperimentTaskItem, DelayedRecallAttempt.experiment_task_item_id == ExperimentTaskItem.id)
        .join(ExperimentTask, DelayedRecallAttempt.experiment_task_id == ExperimentTask.id)
        .join(Experiment, DelayedRecallAttempt.experiment_id == Experiment.id)
        .join(Participant, Experiment.participant_id == Participant.id)
        .join(LanguagePair, Experiment.language_pair_id == LanguagePair.id)
        .join(source_language, LanguagePair.source_language_id == source_language.c.id)
        .join(target_language, LanguagePair.target_language_id == target_language.c.id)
    )
    statement = _apply_common_filters(statement, filters)
    if filters.valid_only:
        statement = statement.where(DelayedRecallAttempt.is_valid_for_fitting.is_(True))
    return statement.order_by(
        Participant.id.asc(),
        Experiment.id.asc(),
        ExperimentTask.task_order.asc(),
        ExperimentTaskItem.item_order.asc(),
        DelayedRecallAttempt.attempted_at.asc(),
        DelayedRecallAttempt.id.asc(),
    )


def _learning_attempt_statement(filters: ExportFilter) -> Select[tuple[Any, ...]]:
    source_language = Language.__table__.alias("source_language")
    target_language = Language.__table__.alias("target_language")
    statement = (
        select(
            Participant.id.label("participant_id"),
            Participant.participant_code,
            Participant.display_name.label("participant_display_name"),
            Experiment.id.label("experiment_id"),
            Experiment.status.label("experiment_status"),
            LanguagePair.id.label("language_pair_id"),
            LanguagePair.display_name.label("language_pair_display_name"),
            source_language.c.language_code.label("source_language_code"),
            source_language.c.display_name.label("source_language_name"),
            target_language.c.language_code.label("target_language_code"),
            target_language.c.display_name.label("target_language_name"),
            ExperimentTask.id.label("task_id"),
            ExperimentTask.task_order,
            ExperimentTask.status.label("task_status"),
            ExperimentTaskItem.id.label("experiment_task_item_id"),
            ExperimentTaskItem.item_order,
            ExperimentTaskItem.source_text_snapshot,
            ExperimentTaskItem.canonical_target_text_snapshot,
            LearningAttempt.user_answer,
            LearningAttempt.normalized_answer,
            LearningAttempt.is_correct,
            LearningAttempt.attempted_at,
            LearningAttempt.response_time_ms,
            ExperimentTaskItem.attempt_count.label("item_attempt_count_current"),
            ExperimentTaskItem.correct_count.label("item_correct_count_current"),
            ExperimentTaskItem.consecutive_correct_count.label("item_consecutive_correct_count_current"),
            ExperimentTaskItem.is_mastered.label("item_is_mastered_current"),
            ExperimentTaskItem.mastered_at.label("item_mastered_at"),
            LearningAttempt.id.label("attempt_id"),
        )
        .select_from(LearningAttempt)
        .join(ExperimentTaskItem, LearningAttempt.experiment_task_item_id == ExperimentTaskItem.id)
        .join(ExperimentTask, LearningAttempt.experiment_task_id == ExperimentTask.id)
        .join(Experiment, LearningAttempt.experiment_id == Experiment.id)
        .join(Participant, Experiment.participant_id == Participant.id)
        .join(LanguagePair, Experiment.language_pair_id == LanguagePair.id)
        .join(source_language, LanguagePair.source_language_id == source_language.c.id)
        .join(target_language, LanguagePair.target_language_id == target_language.c.id)
    )
    return _apply_common_filters(statement, filters).order_by(
        Participant.id.asc(),
        Experiment.id.asc(),
        ExperimentTask.task_order.asc(),
        ExperimentTaskItem.item_order.asc(),
        LearningAttempt.attempted_at.asc(),
        LearningAttempt.id.asc(),
    )


def _apply_common_filters(
    statement: Select[tuple[Any, ...]], filters: ExportFilter
) -> Select[tuple[Any, ...]]:
    if filters.participant_id is not None:
        statement = statement.where(Participant.id == filters.participant_id)
    if filters.experiment_id is not None:
        statement = statement.where(Experiment.id == filters.experiment_id)
    if filters.language_pair_id is not None:
        statement = statement.where(LanguagePair.id == filters.language_pair_id)
    return statement


def _count_rows(db: Session, statement: Select[tuple[Any, ...]]) -> int:
    count_statement = select(func.count()).select_from(
        statement.order_by(None).subquery()
    )
    return db.scalar(count_statement) or 0


def _enforce_row_limit(row_count: int, row_limit: int) -> None:
    if row_count > row_limit:
        raise ResearchServiceError(
            "export_row_limit_exceeded",
            f"Export contains {row_count} rows, above the local safety limit of {row_limit}. Apply filters before exporting.",
            413,
        )


def _csv_content(headers: list[str], rows: Iterable[dict[str, Any]]) -> str:
    output = StringIO()
    output.write(CSV_BOM)
    writer = csv.DictWriter(output, fieldnames=headers, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow({header: _csv_value(row.get(header)) for header in headers})
    return output.getvalue()


def _delayed_row(row: Any) -> dict[str, Any]:
    mapping = row._mapping
    return {header: mapping[header] for header in DELAYED_RECALL_HEADERS}


def _learning_row(row: Any) -> dict[str, Any]:
    mapping = row._mapping
    values = {header: mapping[header] for header in LEARNING_ATTEMPT_HEADERS if header in mapping}
    values["item_attempt_count_after_attempt_when_available"] = ""
    return values


def _csv_value(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, datetime):
        return _iso_datetime(value)
    return str(value)


def _iso_datetime(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _filename(prefix: str) -> str:
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f'{prefix}_{timestamp}.csv'
