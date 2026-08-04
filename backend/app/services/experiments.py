from __future__ import annotations

import random
import secrets
from dataclasses import dataclass
from datetime import datetime
from typing import Iterable

from sqlalchemy import Integer, Select, cast, func, select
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
    VocabularyItem,
    utc_now,
)
from app.schemas.experiments import ExperimentResponse, ExperimentTaskResponse
from app.schemas.languages import LanguagePairResponse, LanguageSummary
from app.services.languages import active_vocabulary_count
from app.services.scheduling import reconcile_experiment_tasks, reconcile_participant_tasks

MAX_TASK_COUNT = 10
MAX_ITEMS_PER_TASK = 100
MAX_INTERVAL_SECONDS = 365 * 24 * 60 * 60
MAX_REQUIRED_VOCABULARY = 1_000


class ExperimentServiceError(Exception):
    def __init__(self, code: str, message: str, status_code: int = 400) -> None:
        self.code = code
        self.message = message
        self.status_code = status_code
        super().__init__(message)


@dataclass(frozen=True)
class ValidatedDesign:
    intervals_seconds: list[int]
    task_count: int
    items_per_task: int
    required_vocabulary_count: int


def create_draft_experiment(
    db: Session,
    participant_id: int,
    language_pair_id: int,
    items_per_task: int,
    intervals_seconds: Iterable[int],
    random_seed: int | None = None,
) -> ExperimentResponse:
    participant = _require_participant(db, participant_id)
    pair = _require_active_language_pair(db, language_pair_id)
    design = validate_design(items_per_task, intervals_seconds)
    availability = active_vocabulary_count(db, language_pair_id)
    if availability < design.required_vocabulary_count:
        raise ExperimentServiceError(
            "insufficient_vocabulary",
            "The selected language pair does not have enough active vocabulary.",
            409,
        )
    _raise_if_nonterminal_exists(db, participant.id)

    seed = validate_or_generate_seed(random_seed)
    ordered_intervals = deterministic_shuffle(design.intervals_seconds, seed, "intervals")
    experiment = Experiment(
        participant_id=participant.id,
        language_pair_id=pair.id,
        status=ExperimentStatus.DRAFT.value,
        task_count=design.task_count,
        items_per_task=design.items_per_task,
        random_seed=seed,
    )
    db.add(experiment)
    db.flush()
    for index, interval_seconds in enumerate(ordered_intervals, start=1):
        db.add(
            ExperimentTask(
                experiment_id=experiment.id,
                task_order=index,
                interval_seconds=interval_seconds,
                status=TaskStatus.LOCKED.value,
            )
        )
    _commit_or_raise(db, "experiment_create_failed")
    return get_experiment_response(db, experiment.id)


def list_participant_experiments(
    db: Session, participant_id: int
) -> list[ExperimentResponse]:
    _require_participant(db, participant_id)
    reconcile_participant_tasks(db, participant_id)
    experiments = list(
        db.scalars(
            _experiment_statement()
            .where(Experiment.participant_id == participant_id)
            .order_by(Experiment.created_at.desc(), Experiment.id.desc())
        )
    )
    return [serialize_experiment(db, experiment) for experiment in experiments]


def get_current_experiment(db: Session, participant_id: int) -> ExperimentResponse:
    _require_participant(db, participant_id)
    reconcile_participant_tasks(db, participant_id)
    experiment = db.scalar(
        _experiment_statement()
        .where(
            Experiment.participant_id == participant_id,
            Experiment.status.in_(
                [ExperimentStatus.DRAFT.value, ExperimentStatus.ACTIVE.value]
            ),
        )
        .order_by(Experiment.created_at.desc(), Experiment.id.desc())
    )
    if experiment is None:
        raise ExperimentServiceError(
            "current_experiment_not_found",
            "No draft or active experiment exists for this participant.",
            404,
        )
    return serialize_experiment(db, experiment)


def get_experiment_response(db: Session, experiment_id: int) -> ExperimentResponse:
    experiment = db.scalar(
        _experiment_statement().where(Experiment.id == experiment_id)
    )
    if experiment is None:
        raise ExperimentServiceError(
            "experiment_not_found",
            "Experiment was not found.",
            404,
        )
    reconcile_experiment_tasks(db, experiment.id)
    experiment = db.scalar(
        _experiment_statement().where(Experiment.id == experiment_id)
    )
    return serialize_experiment(db, experiment)


def activate_experiment(db: Session, experiment_id: int) -> ExperimentResponse:
    experiment = db.scalar(
        _experiment_statement().where(Experiment.id == experiment_id)
    )
    if experiment is None:
        raise ExperimentServiceError("experiment_not_found", "Experiment was not found.", 404)
    if experiment.status != ExperimentStatus.DRAFT.value:
        raise ExperimentServiceError(
            "experiment_not_draft",
            "Only draft experiments can be activated.",
            409,
        )
    if experiment.assignment_frozen_at is not None:
        raise ExperimentServiceError(
            "assignment_already_frozen",
            "Vocabulary assignment has already been frozen.",
            409,
        )
    _require_participant(db, experiment.participant_id)
    _require_active_language_pair(db, experiment.language_pair_id)

    required_count = experiment.task_count * experiment.items_per_task
    vocabulary_ids = active_vocabulary_ids(db, experiment.language_pair_id)
    if len(vocabulary_ids) < required_count:
        raise ExperimentServiceError(
            "insufficient_vocabulary",
            "Active vocabulary became insufficient before activation.",
            409,
        )

    selected_ids = deterministic_shuffle(
        vocabulary_ids, experiment.random_seed, "vocabulary-pool"
    )[:required_count]
    vocabulary_by_id = {
        item.id: item
        for item in db.scalars(
            select(VocabularyItem).where(VocabularyItem.id.in_(selected_ids))
        )
    }
    distributed_ids = deterministic_shuffle(
        selected_ids, experiment.random_seed, "vocabulary-distribution"
    )
    now = utc_now()
    try:
        for task_index, task in enumerate(sorted(experiment.tasks, key=lambda item: item.task_order)):
            start = task_index * experiment.items_per_task
            task_ids = distributed_ids[start : start + experiment.items_per_task]
            task_ids = deterministic_shuffle(
                task_ids,
                experiment.random_seed,
                f"task-{task.task_order}-items",
            )
            task.status = TaskStatus.READY.value if task.task_order == 1 else TaskStatus.LOCKED.value
            for item_order, vocabulary_item_id in enumerate(task_ids, start=1):
                vocabulary_item = vocabulary_by_id[vocabulary_item_id]
                db.add(
                    ExperimentTaskItem(
                        experiment_id=experiment.id,
                        experiment_task_id=task.id,
                        vocabulary_item_id=vocabulary_item_id,
                        item_order=item_order,
                        source_text_snapshot=vocabulary_item.source_text,
                        canonical_target_text_snapshot=(
                            vocabulary_item.canonical_target_text
                        ),
                    )
                )
        experiment.status = ExperimentStatus.ACTIVE.value
        experiment.assignment_frozen_at = now
        experiment.activated_at = now
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ExperimentServiceError(
            "experiment_activation_failed",
            "Experiment activation failed and inserted no partial assignment.",
            409,
        ) from exc
    return get_experiment_response(db, experiment_id)


def cancel_experiment(db: Session, experiment_id: int) -> ExperimentResponse:
    experiment = db.scalar(
        _experiment_statement().where(Experiment.id == experiment_id)
    )
    if experiment is None:
        raise ExperimentServiceError("experiment_not_found", "Experiment was not found.", 404)
    if experiment.status not in {
        ExperimentStatus.DRAFT.value,
        ExperimentStatus.ACTIVE.value,
    }:
        raise ExperimentServiceError(
            "invalid_experiment_transition",
            "Only draft or active experiments can be cancelled.",
            409,
        )
    experiment.status = ExperimentStatus.CANCELLED.value
    experiment.cancelled_at = utc_now()
    _commit_or_raise(db, "experiment_cancel_failed")
    return get_experiment_response(db, experiment_id)


def validate_design(
    items_per_task: int, intervals_seconds: Iterable[int]
) -> ValidatedDesign:
    intervals = list(intervals_seconds)
    if not intervals:
        raise ExperimentServiceError(
            "empty_intervals",
            "At least one retention interval is required.",
        )
    if len(intervals) > MAX_TASK_COUNT:
        raise ExperimentServiceError(
            "task_count_limit_exceeded",
            f"Task count must be between 1 and {MAX_TASK_COUNT}.",
        )
    if items_per_task < 1 or items_per_task > MAX_ITEMS_PER_TASK:
        raise ExperimentServiceError(
            "items_per_task_limit_exceeded",
            f"Items per task must be between 1 and {MAX_ITEMS_PER_TASK}.",
        )
    normalized_intervals: list[int] = []
    for interval in intervals:
        if not isinstance(interval, int) or interval <= 0:
            raise ExperimentServiceError(
                "invalid_interval",
                "Every retention interval must be a positive integer number of seconds.",
            )
        if interval > MAX_INTERVAL_SECONDS:
            raise ExperimentServiceError(
                "interval_limit_exceeded",
                "Retention intervals may not exceed 365 days.",
            )
        normalized_intervals.append(interval)
    if len(set(normalized_intervals)) != len(normalized_intervals):
        raise ExperimentServiceError(
            "duplicate_intervals",
            "Retention intervals must be unique.",
        )
    required = len(normalized_intervals) * items_per_task
    if required > MAX_REQUIRED_VOCABULARY:
        raise ExperimentServiceError(
            "required_vocabulary_limit_exceeded",
            f"Required vocabulary may not exceed {MAX_REQUIRED_VOCABULARY}.",
        )
    return ValidatedDesign(
        intervals_seconds=normalized_intervals,
        task_count=len(normalized_intervals),
        items_per_task=items_per_task,
        required_vocabulary_count=required,
    )


def validate_or_generate_seed(random_seed: int | None) -> int:
    if random_seed is None:
        return secrets.randbelow(2**63 - 1)
    if not isinstance(random_seed, int) or random_seed < 0 or random_seed >= 2**63:
        raise ExperimentServiceError(
            "invalid_random_seed",
            "Random seed must be a non-negative 63-bit integer.",
        )
    return random_seed


def deterministic_shuffle(values: Iterable[int], random_seed: int, namespace: str) -> list[int]:
    shuffled = list(values)
    generator = random.Random(f"{random_seed}:{namespace}")
    generator.shuffle(shuffled)
    return shuffled


def active_vocabulary_ids(db: Session, language_pair_id: int) -> list[int]:
    return list(
        db.scalars(
            select(VocabularyItem.id)
            .where(
                VocabularyItem.language_pair_id == language_pair_id,
                VocabularyItem.is_active.is_(True),
            )
            .order_by(VocabularyItem.id.asc())
        )
    )


def serialize_experiment(db: Session, experiment: Experiment) -> ExperimentResponse:
    task_progress = {
        row.experiment_task_id: row
        for row in db.execute(
            select(
                ExperimentTaskItem.experiment_task_id.label("experiment_task_id"),
                func.count(ExperimentTaskItem.id).label("assigned_count"),
                func.coalesce(
                    func.sum(ExperimentTaskItem.attempt_count),
                    0,
                ).label("attempt_count"),
                func.coalesce(
                    func.sum(ExperimentTaskItem.correct_count),
                    0,
                ).label("correct_count"),
                func.coalesce(
                    func.sum(cast(ExperimentTaskItem.is_mastered, Integer)),
                    0,
                ).label("mastered_count"),
            )
            .where(ExperimentTaskItem.experiment_id == experiment.id)
            .group_by(ExperimentTaskItem.experiment_task_id)
        ).all()
    }
    available_count = active_vocabulary_count(db, experiment.language_pair_id)
    return ExperimentResponse(
        id=experiment.id,
        participant_id=experiment.participant_id,
        language_pair=_serialize_language_pair(experiment.language_pair, available_count),
        status=experiment.status,
        task_count=experiment.task_count,
        items_per_task=experiment.items_per_task,
        required_vocabulary_count=experiment.task_count * experiment.items_per_task,
        available_vocabulary_count=available_count,
        random_seed=experiment.random_seed,
        assignment_frozen_at=experiment.assignment_frozen_at,
        created_at=experiment.created_at,
        activated_at=experiment.activated_at,
        completed_at=experiment.completed_at,
        cancelled_at=experiment.cancelled_at,
        tasks=[
            ExperimentTaskResponse(
                id=task.id,
                task_order=task.task_order,
                interval_seconds=task.interval_seconds,
                status=task.status,
                assigned_item_count=getattr(
                    task_progress.get(task.id), "assigned_count", 0
                ),
                mastered_item_count=int(
                    getattr(task_progress.get(task.id), "mastered_count", 0) or 0
                ),
                remaining_item_count=(
                    getattr(task_progress.get(task.id), "assigned_count", 0)
                    - int(getattr(task_progress.get(task.id), "mastered_count", 0) or 0)
                ),
                total_attempt_count=getattr(
                    task_progress.get(task.id), "attempt_count", 0
                ),
                correct_attempt_count=getattr(
                    task_progress.get(task.id), "correct_count", 0
                ),
                created_at=task.created_at,
                started_at=task.started_at,
                activation_review_started_at=task.activation_review_started_at,
                study_completed_at=task.study_completed_at,
                mastery_check_started_at=task.mastery_check_started_at,
                activated_at=task.activated_at,
                due_at=task.due_at,
                testing_started_at=task.testing_started_at,
                completed_at=task.completed_at,
            )
            for task in sorted(experiment.tasks, key=lambda item: item.task_order)
        ],
    )


def _serialize_language_pair(pair: LanguagePair, vocabulary_count: int) -> LanguagePairResponse:
    return LanguagePairResponse(
        id=pair.id,
        source_language=LanguageSummary.model_validate(pair.source_language),
        target_language=LanguageSummary.model_validate(pair.target_language),
        display_name=pair.display_name,
        is_active=pair.is_active,
        available_vocabulary_count=vocabulary_count,
    )


def _experiment_statement() -> Select[tuple[Experiment]]:
    return select(Experiment).options(
        selectinload(Experiment.language_pair).selectinload(LanguagePair.source_language),
        selectinload(Experiment.language_pair).selectinload(LanguagePair.target_language),
        selectinload(Experiment.tasks),
    )


def _require_participant(db: Session, participant_id: int) -> Participant:
    participant = db.get(Participant, participant_id)
    if participant is None:
        raise ExperimentServiceError("participant_not_found", "Participant was not found.", 404)
    return participant


def _require_active_language_pair(db: Session, language_pair_id: int) -> LanguagePair:
    pair = db.scalar(
        select(LanguagePair)
        .options(
            selectinload(LanguagePair.source_language),
            selectinload(LanguagePair.target_language),
        )
        .where(LanguagePair.id == language_pair_id)
    )
    if pair is None:
        raise ExperimentServiceError(
            "language_pair_not_found", "Language pair was not found.", 404
        )
    if not pair.is_active:
        raise ExperimentServiceError(
            "inactive_language_pair",
            "The selected language pair is inactive.",
            409,
        )
    if not pair.source_language.is_active:
        raise ExperimentServiceError(
            "inactive_source_language",
            "The source language for this pair is inactive.",
            409,
        )
    if not pair.target_language.is_active:
        raise ExperimentServiceError(
            "inactive_target_language",
            "The target language for this pair is inactive.",
            409,
        )
    return pair


def _raise_if_nonterminal_exists(db: Session, participant_id: int) -> None:
    existing = db.scalar(
        select(Experiment).where(
            Experiment.participant_id == participant_id,
            Experiment.status.in_(
                [ExperimentStatus.DRAFT.value, ExperimentStatus.ACTIVE.value]
            ),
        )
    )
    if existing is not None:
        raise ExperimentServiceError(
            "nonterminal_experiment_exists",
            "This participant already has a draft or active experiment.",
            409,
        )


def _commit_or_raise(db: Session, code: str) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ExperimentServiceError(code, "Experiment data could not be saved.", 409) from exc
