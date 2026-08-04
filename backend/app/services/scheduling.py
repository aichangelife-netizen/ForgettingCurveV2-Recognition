from __future__ import annotations

from datetime import datetime, timezone, timedelta

from sqlalchemy import Select, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.db.models import (
    Experiment,
    ExperimentStatus,
    ExperimentTask,
    ExperimentTaskItem,
    LanguagePair,
    Participant,
    TaskStatus,
    utc_now,
)
from app.schemas.activation import (
    ActivationConfirmResponse,
    ActivationReviewItemResponse,
    ActivationReviewResponse,
    TaskScheduleResponse,
)
from app.schemas.languages import LanguagePairResponse, LanguageSummary
from app.services.languages import active_vocabulary_count


class SchedulingServiceError(Exception):
    def __init__(self, code: str, message: str, status_code: int = 400) -> None:
        self.code = code
        self.message = message
        self.status_code = status_code
        super().__init__(message)


def reconcile_waiting_tasks(db: Session, now: datetime | None = None) -> int:
    current_time = now or utc_now()
    tasks = list(
        db.scalars(
            select(ExperimentTask).where(
                ExperimentTask.status == TaskStatus.WAITING.value,
                ExperimentTask.due_at.is_not(None),
                ExperimentTask.due_at <= current_time,
            )
        )
    )
    for task in tasks:
        task.status = TaskStatus.DUE.value
    if tasks:
        db.commit()
    return len(tasks)


def reconcile_experiment_tasks(db: Session, experiment_id: int) -> int:
    current_time = utc_now()
    tasks = list(
        db.scalars(
            select(ExperimentTask).where(
                ExperimentTask.experiment_id == experiment_id,
                ExperimentTask.status == TaskStatus.WAITING.value,
                ExperimentTask.due_at.is_not(None),
                ExperimentTask.due_at <= current_time,
            )
        )
    )
    for task in tasks:
        task.status = TaskStatus.DUE.value
    if tasks:
        db.commit()
    return len(tasks)


def reconcile_participant_tasks(db: Session, participant_id: int) -> int:
    _require_participant(db, participant_id)
    current_time = utc_now()
    tasks = list(
        db.scalars(
            select(ExperimentTask)
            .join(Experiment)
            .where(
                Experiment.participant_id == participant_id,
                ExperimentTask.status == TaskStatus.WAITING.value,
                ExperimentTask.due_at.is_not(None),
                ExperimentTask.due_at <= current_time,
            )
        )
    )
    for task in tasks:
        task.status = TaskStatus.DUE.value
    if tasks:
        db.commit()
    return len(tasks)


def get_activation_review(
    db: Session, participant_id: int, task_id: int
) -> ActivationReviewResponse:
    reconcile_participant_tasks(db, participant_id)
    task = _require_task_for_participant(db, participant_id, task_id)
    _require_activation_review_available(db, task)
    return _activation_review_response(db, participant_id, task)


def confirm_activation_review_item(
    db: Session,
    participant_id: int,
    task_id: int,
    task_item_id: int,
    response_time_ms: int | None = None,
) -> ActivationConfirmResponse:
    if response_time_ms is not None and response_time_ms < 0:
        raise SchedulingServiceError(
            "negative_response_time",
            "Response time must be non-negative.",
        )

    task = _require_task_for_participant(db, participant_id, task_id)
    _require_activation_review_available(db, task)
    item = _require_task_item(task, task_item_id)
    if item.anchor_at is not None:
        raise SchedulingServiceError(
            "item_already_anchored",
            "This activation-review item has already been confirmed.",
            409,
        )

    now = utc_now()
    scheduled_at = now + timedelta(seconds=task.interval_seconds)
    review_order = _next_activation_review_order(task)
    next_unlocked_task_id: int | None = None
    try:
        item.anchor_at = now
        item.activation_confirmed_at = now
        item.scheduled_at = scheduled_at
        item.activation_review_order = review_order
        db.flush()

        anchored_count = _anchored_item_count(task)
        total_count = len(task.task_items)
        if anchored_count == total_count:
            _finalize_activation_review(task)
            next_task = _next_task(task)
            if next_task is not None and next_task.status == TaskStatus.LOCKED.value:
                next_task.status = TaskStatus.READY.value
                next_unlocked_task_id = next_task.id
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise SchedulingServiceError(
            "activation_confirmation_failed",
            "Activation review confirmation could not be saved.",
            409,
        ) from exc

    task = _require_task_for_participant(db, participant_id, task_id)
    item = _require_task_item(task, task_item_id)
    anchored_count = _anchored_item_count(task)
    return ActivationConfirmResponse(
        task_item_id=item.id,
        anchor_at=item.anchor_at,
        scheduled_at=item.scheduled_at,
        anchored_item_count=anchored_count,
        remaining_item_count=len(task.task_items) - anchored_count,
        task_status=task.status,
        task_activated_at=task.activated_at,
        task_due_at=task.due_at,
        next_unlocked_task_id=next_unlocked_task_id,
    )


def get_task_schedule(
    db: Session, participant_id: int, task_id: int
) -> TaskScheduleResponse:
    reconcile_participant_tasks(db, participant_id)
    task = _require_task_for_participant(db, participant_id, task_id)
    if task.status not in {
        TaskStatus.WAITING.value,
        TaskStatus.DUE.value,
        TaskStatus.ACTIVATION_REVIEW.value,
        TaskStatus.TESTING.value,
        TaskStatus.COMPLETED.value,
    }:
        raise SchedulingServiceError(
            "schedule_unavailable",
            "Task schedule is not available for this task state.",
            409,
        )
    anchors = [item.anchor_at for item in task.task_items if item.anchor_at is not None]
    scheduled = [
        item.scheduled_at for item in task.task_items if item.scheduled_at is not None
    ]
    remaining_seconds = 0
    if task.due_at is not None and task.status == TaskStatus.WAITING.value:
        remaining_seconds = max(
            0,
            int((_as_aware(task.due_at) - utc_now()).total_seconds()),
        )
    return TaskScheduleResponse(
        participant_id=participant_id,
        experiment_id=task.experiment_id,
        task_id=task.id,
        language_pair=_serialize_language_pair(db, task.experiment.language_pair),
        task_order=task.task_order,
        status=task.status,
        interval_seconds=task.interval_seconds,
        activated_at=task.activated_at,
        due_at=task.due_at,
        remaining_seconds=remaining_seconds,
        total_item_count=len(task.task_items),
        earliest_anchor_at=min(anchors) if anchors else None,
        latest_anchor_at=max(anchors) if anchors else None,
        earliest_scheduled_at=min(scheduled) if scheduled else None,
        latest_scheduled_at=max(scheduled) if scheduled else None,
        delayed_test_available=task.status == TaskStatus.DUE.value,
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
            selectinload(ExperimentTask.experiment)
            .selectinload(Experiment.tasks)
            .selectinload(ExperimentTask.task_items),
        )
        .execution_options(populate_existing=True)
    )


def _require_participant(db: Session, participant_id: int) -> Participant:
    participant = db.get(Participant, participant_id)
    if participant is None:
        raise SchedulingServiceError(
            "participant_not_found",
            "Participant was not found.",
            404,
        )
    return participant


def _require_task_for_participant(
    db: Session, participant_id: int, task_id: int
) -> ExperimentTask:
    _require_participant(db, participant_id)
    task = db.scalar(_task_statement().where(ExperimentTask.id == task_id))
    if task is None:
        raise SchedulingServiceError("task_not_found", "Task was not found.", 404)
    if task.experiment.participant_id != participant_id:
        raise SchedulingServiceError(
            "task_wrong_participant",
            "Task belongs to another participant.",
            403,
        )
    return task


def _require_activation_review_available(db: Session, task: ExperimentTask) -> None:
    if task.experiment.status != ExperimentStatus.ACTIVE.value:
        raise SchedulingServiceError(
            "experiment_not_active",
            "Only active experiments can run activation review.",
            409,
        )
    if task.status != TaskStatus.ACTIVATION_REVIEW.value:
        raise SchedulingServiceError(
            "task_not_in_activation_review",
            "Task is not in activation review.",
            409,
        )
    if task.experiment.assignment_frozen_at is None:
        raise SchedulingServiceError(
            "assignment_not_frozen",
            "Experiment vocabulary assignment is not frozen.",
            409,
        )
    if len(task.task_items) != task.experiment.items_per_task:
        raise SchedulingServiceError(
            "incomplete_task_assignment",
            "Task does not have the expected assigned item count.",
            409,
        )
    if _mastered_item_count(task) != len(task.task_items):
        raise SchedulingServiceError(
            "incomplete_mastery",
            "All assigned items must be mastered before activation review.",
            409,
        )
    if _assigned_item_count(db, task.id) != task.experiment.items_per_task:
        raise SchedulingServiceError(
            "incomplete_task_assignment",
            "Task does not have the expected assigned item count.",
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
        raise SchedulingServiceError(
            "item_wrong_task",
            "Activation-review item belongs to another task.",
            409,
        )
    item = next((candidate for candidate in task.task_items if candidate.id == task_item_id), None)
    if item is None:
        raise SchedulingServiceError(
            "item_not_found",
            "Activation-review item was not found.",
            404,
        )
    return item


def _activation_review_response(
    db: Session, participant_id: int, task: ExperimentTask
) -> ActivationReviewResponse:
    ordered_items = _ordered_items(task)
    anchored_count = sum(1 for item in ordered_items if item.anchor_at is not None)
    return ActivationReviewResponse(
        participant_id=participant_id,
        experiment_id=task.experiment_id,
        task_id=task.id,
        language_pair=_serialize_language_pair(db, task.experiment.language_pair),
        task_order=task.task_order,
        interval_seconds=task.interval_seconds,
        status=task.status,
        total_item_count=len(ordered_items),
        anchored_item_count=anchored_count,
        remaining_item_count=len(ordered_items) - anchored_count,
        activation_review_started_at=task.activation_review_started_at,
        activated_at=task.activated_at,
        due_at=task.due_at,
        items=[
            ActivationReviewItemResponse(
                task_item_id=item.id,
                item_order=item.item_order,
                source_text=item.source_text_snapshot,
                canonical_target_text=item.canonical_target_text_snapshot,
                is_anchored=item.anchor_at is not None,
                anchor_at=item.anchor_at,
                scheduled_at=item.scheduled_at,
            )
            for item in ordered_items
        ],
    )


def _finalize_activation_review(task: ExperimentTask) -> None:
    scheduled_values = [
        item.scheduled_at for item in task.task_items if item.scheduled_at is not None
    ]
    if len(scheduled_values) != len(task.task_items):
        raise SchedulingServiceError(
            "invalid_task_transition",
            "Task cannot be activated until every item has a schedule.",
            409,
        )
    if task.activated_at is None:
        task.activated_at = max(
            (item.anchor_at for item in task.task_items if item.anchor_at is not None),
            key=_as_aware,
        )
    task.due_at = max(scheduled_values, key=_as_aware)
    task.status = TaskStatus.WAITING.value


def _next_task(task: ExperimentTask) -> ExperimentTask | None:
    for candidate in sorted(task.experiment.tasks, key=lambda item: item.task_order):
        if candidate.task_order > task.task_order:
            return candidate
    return None


def _next_activation_review_order(task: ExperimentTask) -> int:
    existing = [
        item.activation_review_order
        for item in task.task_items
        if item.activation_review_order is not None
    ]
    return (max(existing) if existing else 0) + 1


def _ordered_items(task: ExperimentTask) -> list[ExperimentTaskItem]:
    return sorted(task.task_items, key=lambda item: (item.item_order, item.id))


def _anchored_item_count(task: ExperimentTask) -> int:
    return sum(1 for item in task.task_items if item.anchor_at is not None)


def _mastered_item_count(task: ExperimentTask) -> int:
    return sum(1 for item in task.task_items if item.is_mastered)


def _assigned_item_count(db: Session, task_id: int) -> int:
    return db.scalar(
        select(func.count(ExperimentTaskItem.id)).where(
            ExperimentTaskItem.experiment_task_id == task_id
        )
    ) or 0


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
