from __future__ import annotations

from collections import defaultdict
from statistics import mean, median

from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.db.models import (
    CurveModel,
    DelayedRecallAttempt,
    Experiment,
    ExperimentStatus,
    ExperimentTask,
    ExperimentTaskItem,
    LanguagePair,
    Participant,
    TaskStatus,
)
from app.schemas.curves import CurveEligibilityResponse
from app.schemas.languages import LanguagePairResponse, LanguageSummary
from app.schemas.research import (
    ResearchCurveSummaryResponse,
    ResearchExperimentAggregateResponse,
    ResearchExperimentParticipantResponse,
    ResearchExperimentResponse,
    ResearchExperimentSummaryResponse,
    ResearchParticipantAggregateResponse,
    ResearchParticipantCurvesResponse,
    ResearchParticipantDetailResponse,
    ResearchParticipantIdentityResponse,
    ResearchParticipantListResponse,
    ResearchParticipantSummaryResponse,
    ResearchStatsResponse,
    ResearchTaskSummaryResponse,
)
from app.services.curves import (
    CurveServiceError,
    REQUIRED_TIME_POINTS,
    curve_eligibility,
    serialize_curve_model,
)
from app.services.languages import active_vocabulary_count
from app.services.research_management import ResearchServiceError

MAX_RESEARCH_PAGE_SIZE = 100


def list_research_participants(
    db: Session,
    search: str | None = None,
    page: int = 1,
    page_size: int = 25,
    latest_status: str | None = None,
    language_pair_id: int | None = None,
) -> ResearchParticipantListResponse:
    if page < 1:
        raise ResearchServiceError("invalid_page", "Page must be positive.")
    if page_size < 1 or page_size > MAX_RESEARCH_PAGE_SIZE:
        raise ResearchServiceError(
            "invalid_page_size",
            f"Page size must be between 1 and {MAX_RESEARCH_PAGE_SIZE}.",
        )
    valid_statuses = {status.value for status in ExperimentStatus}
    if latest_status is not None and latest_status not in valid_statuses:
        raise ResearchServiceError("invalid_status", "Latest status filter is invalid.")

    statement = select(Participant)
    statement = _apply_participant_search(statement, search)
    if language_pair_id is not None:
        statement = statement.where(
            Participant.id.in_(
                select(Experiment.participant_id).where(
                    Experiment.language_pair_id == language_pair_id
                )
            )
        )

    all_ids = list(db.scalars(statement.order_by(Participant.id.asc()).with_only_columns(Participant.id)))
    if latest_status:
        filtered_ids = []
        for participant_id in all_ids:
            latest = _latest_experiment_for_participant(db, participant_id)
            if latest is not None and latest.status == latest_status:
                filtered_ids.append(participant_id)
        all_ids = filtered_ids
    total_count = len(all_ids)
    page_ids = all_ids[(page - 1) * page_size : page * page_size]
    participants = _participants_by_ids(db, page_ids)
    curves_by_participant = _curves_by_participant(db, page_ids)

    return ResearchParticipantListResponse(
        items=[
            _participant_summary_response(
                db,
                participant,
                curves_by_participant.get(participant.id, []),
            )
            for participant in participants
        ],
        page=page,
        page_size=page_size,
        total_count=total_count,
    )


def get_research_participant(
    db: Session, participant_id: int
) -> ResearchParticipantDetailResponse:
    participant = _require_participant(db, participant_id)
    curves = _curves_for_participant(db, participant_id)
    experiments = sorted(
        participant.experiments,
        key=lambda item: (item.created_at, item.id),
        reverse=True,
    )
    return ResearchParticipantDetailResponse(
        participant=_participant_identity(participant),
        summary=_participant_aggregate_response(db, participant, curves),
        experiments=[
            _experiment_summary_response(db, experiment, curves)
            for experiment in experiments
        ],
        curves=[_curve_summary_response(db, curve) for curve in curves],
    )


def list_research_participant_curves(
    db: Session, participant_id: int, language_pair_id: int | None = None
) -> ResearchParticipantCurvesResponse:
    participant = _require_participant(db, participant_id)
    curves = _curves_for_participant(db, participant_id, language_pair_id)
    return ResearchParticipantCurvesResponse(
        participant=_participant_identity(participant),
        curves=[_curve_summary_response(db, curve) for curve in curves],
    )


def get_research_experiment(db: Session, experiment_id: int) -> ResearchExperimentResponse:
    experiment = db.scalar(_experiment_statement().where(Experiment.id == experiment_id))
    if experiment is None:
        raise ResearchServiceError("experiment_not_found", "Experiment was not found.", 404)
    curves = _curves_for_participant(db, experiment.participant_id)
    curve = next(
        (item for item in curves if item.trigger_experiment_id == experiment.id),
        None,
    )
    task_summaries = [_task_summary(task) for task in experiment.tasks]
    delayed_attempts = _delayed_attempts_for_experiment(experiment)
    valid_attempts = [attempt for attempt in delayed_attempts if attempt.is_valid_for_fitting]
    correct_count = sum(1 for attempt in delayed_attempts if attempt.is_correct)
    incorrect_count = len(delayed_attempts) - correct_count
    eligibility = None
    if curve is None:
        eligibility = _experiment_curve_eligibility(db, experiment)

    return ResearchExperimentResponse(
        id=experiment.id,
        participant=ResearchExperimentParticipantResponse(
            id=experiment.participant.id,
            display_name=experiment.participant.display_name,
            participant_code=experiment.participant.participant_code,
        ),
        language_pair=_serialize_language_pair(db, experiment.language_pair),
        status=experiment.status,
        task_count=experiment.task_count,
        items_per_task=experiment.items_per_task,
        required_vocabulary_count=experiment.task_count * experiment.items_per_task,
        random_seed=experiment.random_seed,
        assignment_frozen_at=experiment.assignment_frozen_at,
        created_at=experiment.created_at,
        activated_at=experiment.activated_at,
        completed_at=experiment.completed_at,
        cancelled_at=experiment.cancelled_at,
        summary=ResearchExperimentAggregateResponse(
            completed_task_count=sum(
                1 for task in experiment.tasks if task.status == TaskStatus.COMPLETED.value
            ),
            learning_attempt_count=sum(_learning_count(task) for task in experiment.tasks),
            delayed_recall_attempt_count=len(delayed_attempts),
            valid_observation_count=len(valid_attempts),
            excluded_observation_count=len(delayed_attempts) - len(valid_attempts),
            correct_delayed_recall_count=correct_count,
            incorrect_delayed_recall_count=incorrect_count,
            delayed_recall_accuracy=_accuracy(correct_count, len(delayed_attempts)),
            **_stats(valid_attempts).model_dump(),
        ),
        tasks=task_summaries,
        curve=serialize_curve_model(db, curve.id, experiment.participant_id) if curve else None,
        eligibility=eligibility,
    )


def _apply_participant_search(
    statement: Select[tuple[Participant]], search: str | None
) -> Select[tuple[Participant]]:
    query = (search or "").strip()
    if not query:
        return statement
    conditions = [
        func.lower(Participant.display_name).like(f"%{query.lower()}%"),
        func.lower(Participant.participant_code).like(f"%{query.lower()}%"),
    ]
    if query.isdecimal():
        conditions.append(Participant.id == int(query))
    return statement.where(or_(*conditions))


def _participants_by_ids(db: Session, ids: list[int]) -> list[Participant]:
    if not ids:
        return []
    participants = list(
        db.scalars(_participant_statement().where(Participant.id.in_(ids)))
    )
    by_id = {participant.id: participant for participant in participants}
    return [by_id[participant_id] for participant_id in ids if participant_id in by_id]


def _participant_statement() -> Select[tuple[Participant]]:
    return select(Participant).options(
        selectinload(Participant.experiments)
        .selectinload(Experiment.language_pair)
        .selectinload(LanguagePair.source_language),
        selectinload(Participant.experiments)
        .selectinload(Experiment.language_pair)
        .selectinload(LanguagePair.target_language),
        selectinload(Participant.experiments)
        .selectinload(Experiment.tasks)
        .selectinload(ExperimentTask.task_items)
        .selectinload(ExperimentTaskItem.learning_attempts),
        selectinload(Participant.experiments)
        .selectinload(Experiment.tasks)
        .selectinload(ExperimentTask.task_items)
        .selectinload(ExperimentTaskItem.delayed_recall_attempt),
    )


def _experiment_statement() -> Select[tuple[Experiment]]:
    return select(Experiment).options(
        selectinload(Experiment.participant),
        selectinload(Experiment.language_pair).selectinload(LanguagePair.source_language),
        selectinload(Experiment.language_pair).selectinload(LanguagePair.target_language),
        selectinload(Experiment.tasks)
        .selectinload(ExperimentTask.task_items)
        .selectinload(ExperimentTaskItem.learning_attempts),
        selectinload(Experiment.tasks)
        .selectinload(ExperimentTask.task_items)
        .selectinload(ExperimentTaskItem.delayed_recall_attempt),
    )


def _curves_by_participant(db: Session, participant_ids: list[int]) -> dict[int, list[CurveModel]]:
    grouped: dict[int, list[CurveModel]] = defaultdict(list)
    if not participant_ids:
        return grouped
    curves = list(
        db.scalars(
            select(CurveModel)
            .where(CurveModel.participant_id.in_(participant_ids))
            .options(selectinload(CurveModel.observed_points))
            .order_by(CurveModel.fitted_at.desc(), CurveModel.version.desc(), CurveModel.id.desc())
        )
    )
    for curve in curves:
        grouped[curve.participant_id].append(curve)
    return grouped


def _curves_for_participant(
    db: Session, participant_id: int, language_pair_id: int | None = None
) -> list[CurveModel]:
    statement = (
        select(CurveModel)
        .where(CurveModel.participant_id == participant_id)
        .options(selectinload(CurveModel.observed_points))
    )
    if language_pair_id is not None:
        statement = statement.where(CurveModel.language_pair_id == language_pair_id)
    return list(
        db.scalars(
            statement.order_by(
                CurveModel.fitted_at.desc(),
                CurveModel.version.desc(),
                CurveModel.id.desc(),
            )
        )
    )


def _participant_summary_response(
    db: Session, participant: Participant, curves: list[CurveModel]
) -> ResearchParticipantSummaryResponse:
    experiments = participant.experiments
    latest_experiment = _latest_experiment(experiments)
    latest_curve = curves[0] if curves else None
    return ResearchParticipantSummaryResponse(
        id=participant.id,
        display_name=participant.display_name,
        participant_code=participant.participant_code,
        created_at=participant.created_at,
        experiment_count=len(experiments),
        completed_experiment_count=_experiment_status_count(experiments, ExperimentStatus.COMPLETED.value),
        active_experiment_count=_experiment_status_count(experiments, ExperimentStatus.ACTIVE.value),
        cancelled_experiment_count=_experiment_status_count(experiments, ExperimentStatus.CANCELLED.value),
        language_pairs=_language_pairs_for_records(db, experiments, curves),
        latest_experiment_id=latest_experiment.id if latest_experiment else None,
        latest_experiment_status=latest_experiment.status if latest_experiment else None,
        latest_experiment_created_at=latest_experiment.created_at if latest_experiment else None,
        completed_task_count=_completed_task_count(experiments),
        total_task_count=sum(len(experiment.tasks) for experiment in experiments),
        curve_count=len(curves),
        latest_curve_id=latest_curve.id if latest_curve else None,
        latest_curve_version=latest_curve.version if latest_curve else None,
        latest_curve_fitted_at=latest_curve.fitted_at if latest_curve else None,
    )


def _participant_aggregate_response(
    db: Session, participant: Participant, curves: list[CurveModel]
) -> ResearchParticipantAggregateResponse:
    experiments = participant.experiments
    latest = _latest_experiment(experiments)
    delayed_attempts = [
        attempt
        for experiment in experiments
        for attempt in _delayed_attempts_for_experiment(experiment)
    ]
    return ResearchParticipantAggregateResponse(
        experiment_count=len(experiments),
        completed_experiment_count=_experiment_status_count(experiments, ExperimentStatus.COMPLETED.value),
        active_experiment_count=_experiment_status_count(experiments, ExperimentStatus.ACTIVE.value),
        cancelled_experiment_count=_experiment_status_count(experiments, ExperimentStatus.CANCELLED.value),
        total_task_count=sum(len(experiment.tasks) for experiment in experiments),
        completed_task_count=_completed_task_count(experiments),
        learning_attempt_count=sum(
            _learning_count(task)
            for experiment in experiments
            for task in experiment.tasks
        ),
        delayed_recall_attempt_count=len(delayed_attempts),
        valid_delayed_observation_count=sum(
            1 for attempt in delayed_attempts if attempt.is_valid_for_fitting
        ),
        curve_count=len(curves),
        language_pairs=_language_pairs_for_records(db, experiments, curves),
        latest_status=latest.status if latest else None,
    )


def _experiment_summary_response(
    db: Session, experiment: Experiment, curves: list[CurveModel]
) -> ResearchExperimentSummaryResponse:
    curve = next(
        (item for item in curves if item.trigger_experiment_id == experiment.id),
        None,
    )
    delayed_attempts = _delayed_attempts_for_experiment(experiment)
    correct_count = sum(1 for attempt in delayed_attempts if attempt.is_correct)
    return ResearchExperimentSummaryResponse(
        id=experiment.id,
        language_pair=_serialize_language_pair(db, experiment.language_pair),
        status=experiment.status,
        task_count=experiment.task_count,
        items_per_task=experiment.items_per_task,
        completed_task_count=sum(
            1 for task in experiment.tasks if task.status == TaskStatus.COMPLETED.value
        ),
        active_or_pending_task_count=sum(
            1 for task in experiment.tasks if task.status != TaskStatus.COMPLETED.value
        ),
        required_vocabulary_count=experiment.task_count * experiment.items_per_task,
        learning_attempt_count=sum(_learning_count(task) for task in experiment.tasks),
        delayed_recall_attempt_count=len(delayed_attempts),
        valid_observation_count=sum(
            1 for attempt in delayed_attempts if attempt.is_valid_for_fitting
        ),
        correct_delayed_recall_count=correct_count,
        delayed_recall_accuracy=_accuracy(correct_count, len(delayed_attempts)),
        created_at=experiment.created_at,
        activated_at=experiment.activated_at,
        completed_at=experiment.completed_at,
        cancelled_at=experiment.cancelled_at,
        latest_curve_id=curve.id if curve else None,
        latest_curve_version=curve.version if curve else None,
    )


def _task_summary(task: ExperimentTask) -> ResearchTaskSummaryResponse:
    delayed_attempts = _delayed_attempts_for_task(task)
    valid_attempts = [attempt for attempt in delayed_attempts if attempt.is_valid_for_fitting]
    correct_count = sum(1 for attempt in delayed_attempts if attempt.is_correct)
    items = task.task_items
    anchored = [item for item in items if item.anchor_at is not None]
    scheduled = [item for item in items if item.scheduled_at is not None]
    stats = _stats(valid_attempts).model_dump()
    return ResearchTaskSummaryResponse(
        id=task.id,
        task_order=task.task_order,
        interval_seconds=task.interval_seconds,
        status=task.status,
        assigned_item_count=len(items),
        mastered_item_count=sum(1 for item in items if item.is_mastered),
        anchored_item_count=len(anchored),
        learning_attempt_count=_learning_count(task),
        delayed_recall_attempt_count=len(delayed_attempts),
        correct_delayed_recall_count=correct_count,
        incorrect_delayed_recall_count=len(delayed_attempts) - correct_count,
        accuracy=(
            _accuracy(correct_count, len(delayed_attempts))
            if task.status == TaskStatus.COMPLETED.value
            else None
        ),
        started_at=task.started_at,
        mastery_check_started_at=task.mastery_check_started_at,
        activation_review_started_at=task.activation_review_started_at,
        activated_at=task.activated_at,
        due_at=task.due_at,
        testing_started_at=task.testing_started_at,
        completed_at=task.completed_at,
        earliest_anchor_at=min((item.anchor_at for item in anchored), default=None),
        latest_anchor_at=max((item.anchor_at for item in anchored), default=None),
        earliest_scheduled_at=min((item.scheduled_at for item in scheduled), default=None),
        latest_scheduled_at=max((item.scheduled_at for item in scheduled), default=None),
        valid_observation_count=len(valid_attempts),
        excluded_observation_count=len(delayed_attempts) - len(valid_attempts),
        **stats,
    )


def _experiment_curve_eligibility(
    db: Session, experiment: Experiment
) -> CurveEligibilityResponse:
    if experiment.status == ExperimentStatus.COMPLETED.value:
        try:
            return curve_eligibility(db, experiment.participant_id, experiment.id)
        except CurveServiceError as exc:
            if exc.status_code != 409:
                raise ResearchServiceError(exc.code, exc.message, exc.status_code) from exc

    delayed_attempts = _delayed_attempts_for_experiment(experiment)
    valid_attempts = [attempt for attempt in delayed_attempts if attempt.is_valid_for_fitting]
    completed_time_points = sum(
        1 for task in experiment.tasks if task.status == TaskStatus.COMPLETED.value
    )
    distinct_intervals = {
        attempt.planned_interval_seconds for attempt in valid_attempts
    }
    reasons = ["Only completed experiments can trigger curve fitting."]
    if completed_time_points < REQUIRED_TIME_POINTS:
        reasons.append(
            f"At least {REQUIRED_TIME_POINTS} completed time points are required; {completed_time_points} available."
        )
    return CurveEligibilityResponse(
        eligible=False,
        completed_time_point_count=completed_time_points,
        required_time_point_count=REQUIRED_TIME_POINTS,
        distinct_interval_count=len(distinct_intervals),
        valid_observation_count=len(valid_attempts),
        correct_observation_count=sum(1 for attempt in valid_attempts if attempt.is_correct),
        incorrect_observation_count=sum(1 for attempt in valid_attempts if not attempt.is_correct),
        reasons=reasons,
        existing_curve_id=None,
    )


def _curve_summary_response(db: Session, curve: CurveModel) -> ResearchCurveSummaryResponse:
    pair = db.get(LanguagePair, curve.language_pair_id)
    if pair is None:
        raise ResearchServiceError(
            "language_pair_not_found",
            "Curve language pair was not found.",
            404,
        )
    return ResearchCurveSummaryResponse(
        id=curve.id,
        language_pair=_serialize_language_pair(db, pair),
        version=curve.version,
        trigger_experiment_id=curve.trigger_experiment_id,
        initial_retention_b=curve.initial_retention_b,
        initial_retention_is_fixed=curve.initial_retention_is_fixed,
        time_scale_T_seconds=curve.time_scale_T_seconds,
        shape_c=curve.shape_c,
        valid_observation_count=curve.valid_observation_count,
        completed_time_point_count=curve.completed_time_point_count,
        negative_log_likelihood=curve.negative_log_likelihood,
        converged=curve.converged,
        fitted_at=curve.fitted_at,
    )


def _language_pairs_for_records(
    db: Session, experiments: list[Experiment], curves: list[CurveModel]
) -> list[LanguagePairResponse]:
    pairs: dict[int, LanguagePair] = {}
    for experiment in experiments:
        pairs[experiment.language_pair_id] = experiment.language_pair
    curve_pair_ids = {curve.language_pair_id for curve in curves if curve.language_pair_id not in pairs}
    if curve_pair_ids:
        for pair in db.scalars(
            select(LanguagePair)
            .where(LanguagePair.id.in_(curve_pair_ids))
            .options(
                selectinload(LanguagePair.source_language),
                selectinload(LanguagePair.target_language),
            )
        ):
            pairs[pair.id] = pair
    return [
        _serialize_language_pair(db, pair)
        for pair in sorted(pairs.values(), key=lambda item: item.display_name)
    ]


def _serialize_language_pair(db: Session, pair: LanguagePair) -> LanguagePairResponse:
    return LanguagePairResponse(
        id=pair.id,
        source_language=LanguageSummary.model_validate(pair.source_language),
        target_language=LanguageSummary.model_validate(pair.target_language),
        display_name=pair.display_name,
        is_active=pair.is_active,
        available_vocabulary_count=active_vocabulary_count(db, pair.id),
    )


def _participant_identity(participant: Participant) -> ResearchParticipantIdentityResponse:
    return ResearchParticipantIdentityResponse(
        id=participant.id,
        display_name=participant.display_name,
        participant_code=participant.participant_code,
        created_at=participant.created_at,
        updated_at=participant.updated_at,
    )


def _latest_experiment_for_participant(db: Session, participant_id: int) -> Experiment | None:
    return db.scalar(
        select(Experiment)
        .where(Experiment.participant_id == participant_id)
        .order_by(Experiment.created_at.desc(), Experiment.id.desc())
        .limit(1)
    )


def _latest_experiment(experiments: list[Experiment]) -> Experiment | None:
    return max(experiments, key=lambda item: (item.created_at, item.id), default=None)


def _completed_task_count(experiments: list[Experiment]) -> int:
    return sum(
        1
        for experiment in experiments
        for task in experiment.tasks
        if task.status == TaskStatus.COMPLETED.value
    )


def _experiment_status_count(experiments: list[Experiment], status: str) -> int:
    return sum(1 for experiment in experiments if experiment.status == status)


def _learning_count(task: ExperimentTask) -> int:
    return sum(len(item.learning_attempts) for item in task.task_items)


def _delayed_attempts_for_task(task: ExperimentTask) -> list[DelayedRecallAttempt]:
    return [
        item.delayed_recall_attempt
        for item in task.task_items
        if item.delayed_recall_attempt is not None
    ]


def _delayed_attempts_for_experiment(experiment: Experiment) -> list[DelayedRecallAttempt]:
    return [
        attempt
        for task in experiment.tasks
        for attempt in _delayed_attempts_for_task(task)
    ]


def _stats(attempts: list[DelayedRecallAttempt]) -> ResearchStatsResponse:
    if not attempts:
        return ResearchStatsResponse(
            minimum_actual_retention_seconds=None,
            maximum_actual_retention_seconds=None,
            mean_actual_retention_seconds=None,
            median_actual_retention_seconds=None,
            mean_lateness_seconds=None,
        )
    actual = [attempt.actual_retention_seconds for attempt in attempts]
    lateness = [attempt.lateness_seconds for attempt in attempts]
    return ResearchStatsResponse(
        minimum_actual_retention_seconds=min(actual),
        maximum_actual_retention_seconds=max(actual),
        mean_actual_retention_seconds=mean(actual),
        median_actual_retention_seconds=median(actual),
        mean_lateness_seconds=mean(lateness),
    )


def _accuracy(correct_count: int, total_count: int) -> float | None:
    if total_count == 0:
        return None
    return correct_count / total_count


def _require_participant(db: Session, participant_id: int) -> Participant:
    participant = db.scalar(_participant_statement().where(Participant.id == participant_id))
    if participant is None:
        raise ResearchServiceError("participant_not_found", "Participant was not found.", 404)
    return participant
