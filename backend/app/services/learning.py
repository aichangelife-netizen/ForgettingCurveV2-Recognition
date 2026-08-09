from __future__ import annotations

from sqlalchemy import Integer, Select, cast, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.db.models import (
    Experiment,
    ExperimentStatus,
    ExperimentTask,
    ExperimentTaskItem,
    LanguagePair,
    LearningAttempt,
    Participant,
    TaskStatus,
    utc_now,
)
from app.schemas.languages import LanguagePairResponse, LanguageSummary
from app.schemas.learning import (
    LearningAttemptResponse,
    LearningMaterialResponse,
    LearningMaterialsResponse,
    LearningNextItemResponse,
    LearningProgressResponse,
    LearningTaskSummaryResponse,
)
from app.services.languages import active_vocabulary_count
from app.services.recognition import (
    DONT_REMEMBER_RESPONSE,
    RecognitionOptionsError,
    normalize_answer,
    recognition_answer_options,
    validate_recognition_answer,
)
from app.services.scheduling import reconcile_participant_tasks

MASTERY_THRESHOLD = 2
BLOCKING_TASK_STATUSES = {
    TaskStatus.LEARNING.value,
    TaskStatus.ACTIVATION_REVIEW.value,
    TaskStatus.DUE.value,
    TaskStatus.TESTING.value,
}


class LearningServiceError(Exception):
    def __init__(self, code: str, message: str, status_code: int = 400) -> None:
        self.code = code
        self.message = message
        self.status_code = status_code
        super().__init__(message)


def start_task(
    db: Session, participant_id: int, task_id: int
) -> LearningTaskSummaryResponse:
    reconcile_participant_tasks(db, participant_id)
    task = _require_task_for_participant(db, participant_id, task_id)
    _validate_task_can_start(db, task)

    task.status = TaskStatus.LEARNING.value
    if task.started_at is None:
        task.started_at = utc_now()
    _commit_or_raise(db, "task_start_failed")
    return get_learning_task_summary(db, participant_id, task_id)


def get_learning_task_summary(
    db: Session, participant_id: int, task_id: int
) -> LearningTaskSummaryResponse:
    task = _require_task_for_participant(db, participant_id, task_id)
    item_count = _assigned_item_count(db, task.id)
    return LearningTaskSummaryResponse(
        participant_id=participant_id,
        experiment_id=task.experiment_id,
        task_id=task.id,
        language_pair=_serialize_language_pair(db, task.experiment.language_pair),
        task_order=task.task_order,
        interval_seconds=task.interval_seconds,
        status=task.status,
        item_count=item_count,
        progress=_progress_response(db, participant_id, task),
    )


def get_learning_materials(
    db: Session, participant_id: int, task_id: int
) -> LearningMaterialsResponse:
    task = _require_task_for_participant(db, participant_id, task_id)
    _require_learning_visible_state(task)
    materials = [
        LearningMaterialResponse(
            task_item_id=item.id,
            item_order=item.item_order,
            source_text_snapshot=item.source_text_snapshot,
            canonical_target_text_snapshot=item.canonical_target_text_snapshot,
            is_mastered=item.is_mastered,
        )
        for item in sorted(task.task_items, key=lambda item: item.item_order)
    ]
    return LearningMaterialsResponse(
        participant_id=participant_id,
        experiment_id=task.experiment_id,
        task_id=task.id,
        language_pair=_serialize_language_pair(db, task.experiment.language_pair),
        task_order=task.task_order,
        interval_seconds=task.interval_seconds,
        item_count=len(materials),
        started_at=task.started_at,
        study_completed_at=task.study_completed_at,
        mastery_check_started_at=task.mastery_check_started_at,
        activation_review_started_at=task.activation_review_started_at,
        materials=materials,
    )


def begin_mastery_check(
    db: Session, participant_id: int, task_id: int
) -> LearningTaskSummaryResponse:
    task = _require_task_for_participant(db, participant_id, task_id)
    if task.status == TaskStatus.ACTIVATION_REVIEW.value:
        raise LearningServiceError(
            "task_already_in_activation_review",
            "Task learning is already complete.",
            409,
        )
    if task.status != TaskStatus.LEARNING.value:
        raise LearningServiceError(
            "invalid_state_transition",
            "Only learning tasks can begin a mastery check.",
            409,
        )

    now = utc_now()
    if task.study_completed_at is None:
        task.study_completed_at = now
    if task.mastery_check_started_at is None:
        task.mastery_check_started_at = now
    _commit_or_raise(db, "mastery_check_start_failed")
    return get_learning_task_summary(db, participant_id, task_id)


def get_learning_progress(
    db: Session, participant_id: int, task_id: int
) -> LearningProgressResponse:
    task = _require_task_for_participant(db, participant_id, task_id)
    return _progress_response(db, participant_id, task)


def get_next_learning_item(
    db: Session, participant_id: int, task_id: int
) -> LearningNextItemResponse:
    task = _require_task_for_participant(db, participant_id, task_id)
    _require_mastery_available(task)
    next_item = _next_unmastered_item(task)
    if next_item is None:
        if task.status == TaskStatus.LEARNING.value:
            _transition_to_activation_review_if_complete(db, task)
            _commit_or_raise(db, "task_reconcile_failed")
            task = _require_task_for_participant(db, participant_id, task_id)
        return LearningNextItemResponse(
            task_item_id=None,
            item_order=None,
            source_text=None,
            answer_options=[],
            attempt_count=None,
            consecutive_correct_count=None,
            mastery_threshold=MASTERY_THRESHOLD,
            progress=_progress_response(db, participant_id, task),
        )

    return LearningNextItemResponse(
        task_item_id=next_item.id,
        item_order=next_item.item_order,
        source_text=next_item.source_text_snapshot,
        answer_options=_recognition_options_or_raise(
            task,
            next_item,
            sequence=next_item.attempt_count + 1,
        ),
        attempt_count=next_item.attempt_count,
        consecutive_correct_count=next_item.consecutive_correct_count,
        mastery_threshold=MASTERY_THRESHOLD,
        progress=_progress_response(db, participant_id, task),
    )


def submit_learning_attempt(
    db: Session,
    participant_id: int,
    task_id: int,
    task_item_id: int,
    user_answer: str,
    response_time_ms: int | None = None,
) -> LearningAttemptResponse:
    task = _require_task_for_participant(db, participant_id, task_id)
    if task.status == TaskStatus.ACTIVATION_REVIEW.value:
        raise LearningServiceError(
            "task_already_in_activation_review",
            "Task learning is already complete.",
            409,
        )
    _require_mastery_available(task)
    if response_time_ms is not None and response_time_ms < 0:
        raise LearningServiceError(
            "negative_response_time",
            "Response time must be non-negative.",
        )

    item = _require_task_item(task, task_item_id)
    if item.is_mastered:
        raise LearningServiceError(
            "item_already_mastered",
            "Mastered items cannot receive additional learning attempts.",
            409,
        )

    answer_options = _recognition_options_or_raise(
        task,
        item,
        sequence=item.attempt_count + 1,
    )
    normalized_answer = _validate_recognition_answer_or_raise(
        user_answer,
        answer_options,
    )
    now = utc_now()
    normalized_canonical = normalize_answer(item.canonical_target_text_snapshot)
    is_correct = (
        user_answer != DONT_REMEMBER_RESPONSE
        and normalized_answer == normalized_canonical
    )
    attempt = LearningAttempt(
        experiment_id=task.experiment_id,
        experiment_task_id=task.id,
        experiment_task_item_id=item.id,
        user_answer=user_answer,
        normalized_answer=normalized_answer,
        is_correct=is_correct,
        response_time_ms=response_time_ms,
        attempted_at=now,
    )
    try:
        db.add(attempt)
        item.attempt_count += 1
        if is_correct:
            item.correct_count += 1
            item.consecutive_correct_count += 1
        else:
            item.consecutive_correct_count = 0
        item.last_attempted_at = now
        if (
            item.consecutive_correct_count >= MASTERY_THRESHOLD
            and not item.is_mastered
        ):
            item.is_mastered = True
            item.mastered_at = now
        db.flush()
        _transition_to_activation_review_if_complete(db, task)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise LearningServiceError(
            "learning_attempt_failed",
            "Learning attempt could not be saved.",
            409,
        ) from exc

    task = _require_task_for_participant(db, participant_id, task_id)
    item = _require_task_item(task, task_item_id)
    progress = _progress_response(db, participant_id, task)
    return LearningAttemptResponse(
        attempt_id=attempt.id,
        is_correct=is_correct,
        canonical_target_text=item.canonical_target_text_snapshot,
        normalized_answer=normalized_answer,
        normalized_canonical_answer=normalized_canonical,
        attempt_count=item.attempt_count,
        correct_count=item.correct_count,
        consecutive_correct_count=item.consecutive_correct_count,
        is_mastered=item.is_mastered,
        mastered_at=item.mastered_at,
        mastered_item_count=progress.mastered_item_count,
        remaining_item_count=progress.remaining_item_count,
        mastery_threshold=MASTERY_THRESHOLD,
        task_status=task.status,
        progress=progress,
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
        )
        .execution_options(populate_existing=True)
    )


def _require_task_for_participant(
    db: Session, participant_id: int, task_id: int
) -> ExperimentTask:
    participant = db.get(Participant, participant_id)
    if participant is None:
        raise LearningServiceError(
            "participant_not_found",
            "Participant was not found.",
            404,
        )
    task = db.scalar(_task_statement().where(ExperimentTask.id == task_id))
    if task is None:
        raise LearningServiceError("task_not_found", "Task was not found.", 404)
    if task.experiment.participant_id != participant_id:
        raise LearningServiceError(
            "task_wrong_participant",
            "Task belongs to another participant.",
            403,
        )
    return task


def _validate_task_can_start(db: Session, task: ExperimentTask) -> None:
    if task.experiment.status != ExperimentStatus.ACTIVE.value:
        raise LearningServiceError(
            "experiment_not_active",
            "Only active experiments can start learning tasks.",
            409,
        )
    if task.status == TaskStatus.LEARNING.value:
        raise LearningServiceError(
            "task_already_started",
            "Task has already started.",
            409,
        )
    if task.status == TaskStatus.ACTIVATION_REVIEW.value:
        raise LearningServiceError(
            "task_already_in_activation_review",
            "Task learning is already complete.",
            409,
        )
    if task.status != TaskStatus.READY.value:
        raise LearningServiceError(
            "task_not_ready",
            "Only ready tasks can start learning.",
            409,
        )
    if task.experiment.assignment_frozen_at is None:
        raise LearningServiceError(
            "assignment_not_frozen",
            "Experiment vocabulary assignment is not frozen.",
            409,
        )
    if _assigned_item_count(db, task.id) != task.experiment.items_per_task:
        raise LearningServiceError(
            "incomplete_task_assignment",
            "Task does not have the expected assigned item count.",
            409,
        )
    blocking_task = db.scalar(
        select(ExperimentTask).where(
            ExperimentTask.experiment_id == task.experiment_id,
            ExperimentTask.id != task.id,
            ExperimentTask.status.in_(
                {TaskStatus.DUE.value, TaskStatus.TESTING.value}
            ),
        )
    )
    if blocking_task is not None:
        raise LearningServiceError(
            "delayed_test_requires_attention",
            "A delayed test in this experiment must be completed before starting another learning task.",
            409,
        )
    blocking_task = db.scalar(
        select(ExperimentTask).where(
            ExperimentTask.experiment_id == task.experiment_id,
            ExperimentTask.id != task.id,
            ExperimentTask.status.in_(
                {
                    TaskStatus.LEARNING.value,
                    TaskStatus.ACTIVATION_REVIEW.value,
                }
            ),
        )
    )
    if blocking_task is not None:
        raise LearningServiceError(
            "another_task_in_progress",
            "Another task in this experiment is already in progress.",
            409,
        )


def _require_learning_visible_state(task: ExperimentTask) -> None:
    if task.status not in {
        TaskStatus.LEARNING.value,
        TaskStatus.ACTIVATION_REVIEW.value,
    }:
        raise LearningServiceError(
            "invalid_state_transition",
            "Learning materials are available only after a task starts.",
            409,
        )


def _require_mastery_available(task: ExperimentTask) -> None:
    if task.status == TaskStatus.ACTIVATION_REVIEW.value:
        return
    if task.status != TaskStatus.LEARNING.value:
        raise LearningServiceError(
            "invalid_state_transition",
            "Mastery checks are available only during learning.",
            409,
        )
    if task.mastery_check_started_at is None:
        raise LearningServiceError(
            "mastery_check_not_started",
            "Begin the mastery check before submitting attempts.",
            409,
        )


def _require_task_item(
    task: ExperimentTask, task_item_id: int
) -> ExperimentTaskItem:
    for item in task.task_items:
        if item.id == task_item_id:
            return item
    if any(item.id == task_item_id for item in task.experiment.task_items):
        raise LearningServiceError(
            "task_item_wrong_task",
            "Task item belongs to another task.",
            403,
        )
    raise LearningServiceError(
        "task_item_not_found",
        "Task item was not found.",
        404,
    )


def _next_unmastered_item(task: ExperimentTask) -> ExperimentTaskItem | None:
    unmastered_items = [item for item in task.task_items if not item.is_mastered]
    if not unmastered_items:
        return None
    return sorted(
        unmastered_items,
        key=lambda item: (
            item.attempt_count,
            item.last_attempted_at is not None,
            item.last_attempted_at or item.created_at,
            item.item_order,
            item.id,
        ),
    )[0]


def _transition_to_activation_review_if_complete(
    db: Session, task: ExperimentTask
) -> None:
    progress = _progress_counts(db, task.id)
    if (
        task.status == TaskStatus.LEARNING.value
        and progress["item_count"] > 0
        and progress["remaining_item_count"] == 0
    ):
        task.status = TaskStatus.ACTIVATION_REVIEW.value
        if task.activation_review_started_at is None:
            task.activation_review_started_at = utc_now()


def _progress_response(
    db: Session, participant_id: int, task: ExperimentTask
) -> LearningProgressResponse:
    counts = _progress_counts(db, task.id)
    return LearningProgressResponse(
        participant_id=participant_id,
        experiment_id=task.experiment_id,
        task_id=task.id,
        item_count=counts["item_count"],
        mastered_item_count=counts["mastered_item_count"],
        remaining_item_count=counts["remaining_item_count"],
        total_attempt_count=counts["total_attempt_count"],
        correct_attempt_count=counts["correct_attempt_count"],
        task_status=task.status,
        started_at=task.started_at,
        study_completed_at=task.study_completed_at,
        mastery_check_started_at=task.mastery_check_started_at,
        activation_review_started_at=task.activation_review_started_at,
    )


def _progress_counts(db: Session, task_id: int) -> dict[str, int]:
    row = db.execute(
        select(
            func.count(ExperimentTaskItem.id).label("item_count"),
            func.coalesce(func.sum(ExperimentTaskItem.attempt_count), 0).label(
                "total_attempt_count"
            ),
            func.coalesce(func.sum(ExperimentTaskItem.correct_count), 0).label(
                "correct_attempt_count"
            ),
            func.coalesce(
                func.sum(cast(ExperimentTaskItem.is_mastered, Integer)),
                0,
            ).label("mastered_item_count"),
        ).where(ExperimentTaskItem.experiment_task_id == task_id)
    ).one()
    item_count = int(row.item_count)
    mastered_item_count = int(row.mastered_item_count)
    return {
        "item_count": item_count,
        "mastered_item_count": mastered_item_count,
        "remaining_item_count": item_count - mastered_item_count,
        "total_attempt_count": int(row.total_attempt_count),
        "correct_attempt_count": int(row.correct_attempt_count),
    }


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
            phase="mastery",
            sequence=sequence,
        )
    except RecognitionOptionsError as exc:
        raise LearningServiceError(exc.code, exc.message, 409) from exc


def _validate_recognition_answer_or_raise(
    user_answer: str,
    answer_options: list[str],
) -> str:
    try:
        return validate_recognition_answer(user_answer, answer_options)
    except RecognitionOptionsError as exc:
        status_code = 400 if exc.code == "empty_answer" else 409
        raise LearningServiceError(exc.code, exc.message, status_code) from exc


def _serialize_language_pair(db: Session, pair: LanguagePair) -> LanguagePairResponse:
    return LanguagePairResponse(
        id=pair.id,
        source_language=LanguageSummary.model_validate(pair.source_language),
        target_language=LanguageSummary.model_validate(pair.target_language),
        display_name=pair.display_name,
        is_active=pair.is_active,
        available_vocabulary_count=active_vocabulary_count(db, pair.id),
    )


def _commit_or_raise(db: Session, code: str) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise LearningServiceError(code, "Learning data could not be saved.", 409) from exc
