from __future__ import annotations

import random
from datetime import datetime, timezone
from statistics import median

from sqlalchemy import Select, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.db.models import (
    DelayedRecallAttempt,
    Experiment,
    ExperimentStatus,
    ExperimentTask,
    ExperimentTaskItem,
    LanguagePair,
    Participant,
    TaskStatus,
    utc_now,
)
from app.schemas.delayed_recall import (
    DelayedRecallAttemptResponse,
    DelayedTestNextItemResponse,
    DelayedTestResultsResponse,
    DelayedTestStateResponse,
)
from app.schemas.languages import LanguagePairResponse, LanguageSummary
from app.services.languages import active_vocabulary_count
from app.services.recognition import (
    DONT_REMEMBER_RESPONSE,
    RecognitionOptionsError,
    normalize_answer,
    recognition_answer_options,
    validate_recognition_answer,
)
from app.services.scheduling import reconcile_participant_tasks


class DelayedRecallServiceError(Exception):
    def __init__(self, code: str, message: str, status_code: int = 400) -> None:
        self.code = code
        self.message = message
        self.status_code = status_code
        super().__init__(message)


def start_delayed_test(
    db: Session, participant_id: int, task_id: int
) -> DelayedTestStateResponse:
    reconcile_participant_tasks(db, participant_id)
    task = _require_task_for_participant(db, participant_id, task_id)

    if task.status == TaskStatus.COMPLETED.value:
        raise DelayedRecallServiceError(
            "delayed_test_already_completed",
            "Delayed test is already complete. View results instead.",
            409,
        )
    if task.status == TaskStatus.TESTING.value:
        return _state_response(db, participant_id, task)

    _require_start_available(db, task)
    task.status = TaskStatus.TESTING.value
    if task.testing_started_at is None:
        task.testing_started_at = utc_now()
    _commit_or_raise(db, "delayed_test_start_failed")
    task = _require_task_for_participant(db, participant_id, task_id)
    return _state_response(db, participant_id, task)


def get_delayed_test_progress(
    db: Session, participant_id: int, task_id: int
) -> DelayedTestStateResponse:
    reconcile_participant_tasks(db, participant_id)
    task = _require_task_for_participant(db, participant_id, task_id)
    if task.status not in {
        TaskStatus.DUE.value,
        TaskStatus.TESTING.value,
        TaskStatus.COMPLETED.value,
    }:
        raise DelayedRecallServiceError(
            "delayed_test_unavailable",
            "Delayed test is not available for this task state.",
            409,
        )
    return _state_response(db, participant_id, task)


def get_next_delayed_test_item(
    db: Session, participant_id: int, task_id: int
) -> DelayedTestNextItemResponse:
    task = _require_task_for_participant(db, participant_id, task_id)
    _require_testing(task)
    ordered_items = _delayed_recall_order(task)
    answered_ids = _answered_item_ids(db, task.id)
    next_item = next((item for item in ordered_items if item.id not in answered_ids), None)
    if next_item is None:
        raise DelayedRecallServiceError(
            "delayed_test_complete",
            "Delayed test has no remaining prompts.",
            409,
        )
    answered_count = len(answered_ids)
    total_count = len(ordered_items)
    return DelayedTestNextItemResponse(
        task_item_id=next_item.id,
        item_order=next_item.item_order,
        source_text=next_item.source_text_snapshot,
        answer_options=_recognition_options_or_raise(
            task,
            next_item,
            sequence=answered_count + 1,
        ),
        answered_item_count=answered_count,
        remaining_item_count=total_count - answered_count,
        total_item_count=total_count,
        prompt_sequence_number=answered_count + 1,
    )


def submit_delayed_recall_attempt(
    db: Session,
    participant_id: int,
    task_id: int,
    task_item_id: int,
    user_answer: str,
    response_time_ms: int | None = None,
) -> DelayedRecallAttemptResponse:
    task = _require_task_for_participant(db, participant_id, task_id)
    _require_testing(task)
    if response_time_ms is not None and response_time_ms < 0:
        raise DelayedRecallServiceError(
            "negative_response_time",
            "Response time must be non-negative.",
        )

    item = _require_task_item(task, task_item_id)
    if _attempt_exists(db, item.id):
        raise DelayedRecallServiceError(
            "delayed_attempt_already_recorded",
            "This delayed-test prompt has already received a response.",
            409,
        )
    ordered_items = _delayed_recall_order(task)
    answered_ids = _answered_item_ids(db, task.id)
    next_item = next((item for item in ordered_items if item.id not in answered_ids), None)
    if next_item is None:
        raise DelayedRecallServiceError(
            "delayed_test_complete",
            "Delayed test has no remaining prompts.",
            409,
        )
    if next_item.id != item.id:
        raise DelayedRecallServiceError(
            "delayed_item_not_current",
            "Delayed-test response does not match the current prompt.",
            409,
        )
    if item.anchor_at is None or item.scheduled_at is None:
        raise DelayedRecallServiceError(
            "item_schedule_missing",
            "Delayed-test item is missing its retention anchor.",
            409,
        )

    answer_options = _recognition_options_or_raise(
        task,
        item,
        sequence=len(answered_ids) + 1,
    )
    normalized_answer = _validate_recognition_answer_or_raise(
        user_answer,
        answer_options,
    )
    now = utc_now()
    anchor_at = _as_aware(item.anchor_at)
    scheduled_at = _as_aware(item.scheduled_at)
    normalized_canonical = normalize_answer(item.canonical_target_text_snapshot)
    attempt = DelayedRecallAttempt(
        experiment_id=task.experiment_id,
        experiment_task_id=task.id,
        experiment_task_item_id=item.id,
        user_answer=user_answer,
        normalized_answer=normalized_answer,
        is_correct=(
            user_answer != DONT_REMEMBER_RESPONSE
            and normalized_answer == normalized_canonical
        ),
        response_time_ms=response_time_ms,
        attempted_at=now,
        actual_retention_seconds=int((now - anchor_at).total_seconds()),
        planned_interval_seconds=task.interval_seconds,
        lateness_seconds=max(0, int((now - scheduled_at).total_seconds())),
        is_valid_for_fitting=True,
        exclusion_reason=None,
        created_at=now,
    )

    if attempt.actual_retention_seconds < 0:
        raise DelayedRecallServiceError(
            "invalid_retention_anchor",
            "Delayed-test item anchor is in the future.",
            409,
        )

    try:
        db.add(attempt)
        db.flush()
        answered_count = _answered_item_count(db, task.id)
        total_count = _assigned_item_count(db, task.id)
        if answered_count == total_count:
            _finalize_task_if_complete(db, task)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise DelayedRecallServiceError(
            "delayed_attempt_failed",
            "Delayed recall attempt could not be saved.",
            409,
        ) from exc

    task = _require_task_for_participant(db, participant_id, task_id)
    answered_count = _answered_item_count(db, task.id)
    total_count = _assigned_item_count(db, task.id)
    return DelayedRecallAttemptResponse(
        attempt_id=attempt.id,
        response_recorded=True,
        answered_item_count=answered_count,
        remaining_item_count=total_count - answered_count,
        task_status=task.status,
        task_completed_at=task.completed_at,
        experiment_status=task.experiment.status,
        experiment_completed_at=task.experiment.completed_at,
    )


def get_delayed_test_results(
    db: Session, participant_id: int, task_id: int
) -> DelayedTestResultsResponse:
    task = _require_task_for_participant(db, participant_id, task_id)
    if task.status != TaskStatus.COMPLETED.value or task.completed_at is None:
        raise DelayedRecallServiceError(
            "delayed_test_not_complete",
            "Delayed-test results are available only after task completion.",
            409,
        )
    attempts = _task_attempts(db, task.id)
    total_count = _assigned_item_count(db, task.id)
    if len(attempts) != total_count or total_count == 0:
        raise DelayedRecallServiceError(
            "delayed_test_incomplete",
            "Delayed-test results are incomplete.",
            409,
        )

    correct_count = sum(1 for attempt in attempts if attempt.is_correct)
    retention_values = [attempt.actual_retention_seconds for attempt in attempts]
    lateness_values = [attempt.lateness_seconds for attempt in attempts]
    valid_count = sum(1 for attempt in attempts if attempt.is_valid_for_fitting)
    excluded_count = len(attempts) - valid_count
    return DelayedTestResultsResponse(
        participant_id=participant_id,
        experiment_id=task.experiment_id,
        task_id=task.id,
        task_order=task.task_order,
        language_pair=_serialize_language_pair(db, task.experiment.language_pair),
        planned_interval_seconds=task.interval_seconds,
        total_item_count=total_count,
        correct_count=correct_count,
        incorrect_count=total_count - correct_count,
        accuracy=correct_count / total_count,
        testing_started_at=task.testing_started_at,
        completed_at=task.completed_at,
        min_actual_retention_seconds=min(retention_values),
        max_actual_retention_seconds=max(retention_values),
        mean_actual_retention_seconds=sum(retention_values) / len(retention_values),
        median_actual_retention_seconds=float(median(retention_values)),
        mean_lateness_seconds=sum(lateness_values) / len(lateness_values),
        valid_observation_count=valid_count,
        excluded_observation_count=excluded_count,
    )


def _task_statement() -> Select[tuple[ExperimentTask]]:
    return (
        select(ExperimentTask)
        .options(
            selectinload(ExperimentTask.task_items),
            selectinload(ExperimentTask.experiment)
            .selectinload(Experiment.language_pair)
            .selectinload(LanguagePair.source_language),
            selectinload(ExperimentTask.experiment)
            .selectinload(Experiment.language_pair)
            .selectinload(LanguagePair.target_language),
            selectinload(ExperimentTask.experiment).selectinload(Experiment.tasks),
        )
        .execution_options(populate_existing=True)
    )


def _require_task_for_participant(
    db: Session, participant_id: int, task_id: int
) -> ExperimentTask:
    participant = db.get(Participant, participant_id)
    if participant is None:
        raise DelayedRecallServiceError(
            "participant_not_found",
            "Participant was not found.",
            404,
        )
    task = db.scalar(_task_statement().where(ExperimentTask.id == task_id))
    if task is None:
        raise DelayedRecallServiceError("task_not_found", "Task was not found.", 404)
    if task.experiment.participant_id != participant_id:
        raise DelayedRecallServiceError(
            "task_wrong_participant",
            "Task belongs to another participant.",
            403,
        )
    return task


def _require_start_available(db: Session, task: ExperimentTask) -> None:
    if task.experiment.status != ExperimentStatus.ACTIVE.value:
        raise DelayedRecallServiceError(
            "experiment_not_active",
            "Only active experiments can run delayed tests.",
            409,
        )
    if task.status != TaskStatus.DUE.value:
        raise DelayedRecallServiceError(
            "delayed_test_not_due",
            "Delayed test can start only after the task is due.",
            409,
        )
    if task.experiment.assignment_frozen_at is None:
        raise DelayedRecallServiceError(
            "assignment_not_frozen",
            "Experiment vocabulary assignment is not frozen.",
            409,
        )
    if _assigned_item_count(db, task.id) != task.experiment.items_per_task:
        raise DelayedRecallServiceError(
            "incomplete_task_assignment",
            "Task does not have the expected assigned item count.",
            409,
        )
    if _answered_item_count(db, task.id) > 0:
        raise DelayedRecallServiceError(
            "delayed_test_already_started",
            "Delayed test already has recorded responses.",
            409,
        )
    if task.due_at is None or utc_now() < _as_aware(task.due_at):
        raise DelayedRecallServiceError(
            "delayed_test_not_due",
            "Delayed test can start only after the task due time.",
            409,
        )
    if any(not item.is_mastered for item in task.task_items):
        raise DelayedRecallServiceError(
            "incomplete_mastery",
            "All assigned items must be mastered before delayed testing.",
            409,
        )
    if any(item.anchor_at is None or item.scheduled_at is None for item in task.task_items):
        raise DelayedRecallServiceError(
            "incomplete_item_schedule",
            "Every delayed-test item must have an anchor and schedule.",
            409,
        )


def _require_testing(task: ExperimentTask) -> None:
    if task.status == TaskStatus.COMPLETED.value:
        raise DelayedRecallServiceError(
            "delayed_test_already_completed",
            "Delayed test is already complete. View results instead.",
            409,
        )
    if task.status != TaskStatus.TESTING.value:
        raise DelayedRecallServiceError(
            "delayed_test_not_testing",
            "Delayed test must be started before responses are accepted.",
            409,
        )


def _require_task_item(task: ExperimentTask, task_item_id: int) -> ExperimentTaskItem:
    same_experiment_item = next(
        (
            item
            for other_task in task.experiment.tasks
            for item in other_task.task_items
            if item.id == task_item_id
        ),
        None,
    )
    if same_experiment_item is not None and same_experiment_item.experiment_task_id != task.id:
        raise DelayedRecallServiceError(
            "item_wrong_task",
            "Delayed-test item belongs to another task.",
            409,
        )
    item = next((candidate for candidate in task.task_items if candidate.id == task_item_id), None)
    if item is None:
        raise DelayedRecallServiceError("item_not_found", "Delayed-test item was not found.", 404)
    return item


def _state_response(
    db: Session, participant_id: int, task: ExperimentTask
) -> DelayedTestStateResponse:
    total_count = _assigned_item_count(db, task.id)
    answered_count = _answered_item_count(db, task.id)
    return DelayedTestStateResponse(
        participant_id=participant_id,
        experiment_id=task.experiment_id,
        task_id=task.id,
        task_order=task.task_order,
        status=task.status,
        interval_seconds=task.interval_seconds,
        total_item_count=total_count,
        answered_item_count=answered_count,
        remaining_item_count=total_count - answered_count,
        testing_started_at=task.testing_started_at,
        completed_at=task.completed_at,
    )


def _delayed_recall_order(task: ExperimentTask) -> list[ExperimentTaskItem]:
    ordered_items = sorted(task.task_items, key=lambda item: item.id)
    rng = random.Random(
        f"{task.experiment.random_seed}:delayed-recall:{task.task_order}:{task.id}"
    )
    rng.shuffle(ordered_items)
    return ordered_items


def _finalize_task_if_complete(db: Session, task: ExperimentTask) -> None:
    total_count = _assigned_item_count(db, task.id)
    answered_count = _answered_item_count(db, task.id)
    distinct_count = _distinct_answered_item_count(db, task.id)
    if total_count == 0 or answered_count != total_count or distinct_count != total_count:
        return

    now = utc_now()
    if task.status != TaskStatus.COMPLETED.value:
        task.status = TaskStatus.COMPLETED.value
    if task.completed_at is None:
        task.completed_at = now

    if all(candidate.status == TaskStatus.COMPLETED.value for candidate in task.experiment.tasks):
        if task.experiment.status != ExperimentStatus.COMPLETED.value:
            task.experiment.status = ExperimentStatus.COMPLETED.value
        if task.experiment.completed_at is None:
            task.experiment.completed_at = now


def _attempt_exists(db: Session, task_item_id: int) -> bool:
    return (
        db.scalar(
            select(func.count(DelayedRecallAttempt.id)).where(
                DelayedRecallAttempt.experiment_task_item_id == task_item_id
            )
        )
        or 0
    ) > 0


def _answered_item_ids(db: Session, task_id: int) -> set[int]:
    return set(
        db.scalars(
            select(DelayedRecallAttempt.experiment_task_item_id).where(
                DelayedRecallAttempt.experiment_task_id == task_id
            )
        )
    )


def _answered_item_count(db: Session, task_id: int) -> int:
    return db.scalar(
        select(func.count(DelayedRecallAttempt.id)).where(
            DelayedRecallAttempt.experiment_task_id == task_id
        )
    ) or 0


def _distinct_answered_item_count(db: Session, task_id: int) -> int:
    return db.scalar(
        select(func.count(func.distinct(DelayedRecallAttempt.experiment_task_item_id))).where(
            DelayedRecallAttempt.experiment_task_id == task_id
        )
    ) or 0


def _assigned_item_count(db: Session, task_id: int) -> int:
    return db.scalar(
        select(func.count(ExperimentTaskItem.id)).where(
            ExperimentTaskItem.experiment_task_id == task_id
        )
    ) or 0


def _recognition_options_or_raise(
    task: ExperimentTask,
    item: ExperimentTaskItem,
    *,
    sequence: int,
) -> list[str]:
    try:
        return recognition_answer_options(
            task,
            item,
            phase="delayed-recognition",
            sequence=sequence,
        )
    except RecognitionOptionsError as exc:
        raise DelayedRecallServiceError(exc.code, exc.message, 409) from exc


def _validate_recognition_answer_or_raise(
    user_answer: str,
    answer_options: list[str],
) -> str:
    try:
        return validate_recognition_answer(user_answer, answer_options)
    except RecognitionOptionsError as exc:
        status_code = 400 if exc.code == "empty_answer" else 409
        raise DelayedRecallServiceError(exc.code, exc.message, status_code) from exc


def _task_attempts(db: Session, task_id: int) -> list[DelayedRecallAttempt]:
    return list(
        db.scalars(
            select(DelayedRecallAttempt)
            .where(DelayedRecallAttempt.experiment_task_id == task_id)
            .order_by(DelayedRecallAttempt.attempted_at, DelayedRecallAttempt.id)
        )
    )


def _serialize_language_pair(db: Session, pair: LanguagePair) -> LanguagePairResponse:
    return LanguagePairResponse(
        id=pair.id,
        source_language=LanguageSummary.model_validate(pair.source_language),
        target_language=LanguageSummary.model_validate(pair.target_language),
        display_name=pair.display_name,
        is_active=pair.is_active,
        available_vocabulary_count=active_vocabulary_count(db, pair.id),
    )


def _as_aware(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def _commit_or_raise(db: Session, code: str) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise DelayedRecallServiceError(code, "Delayed-test data could not be saved.", 409) from exc
