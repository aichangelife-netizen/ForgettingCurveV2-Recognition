from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass
from statistics import median

from sqlalchemy import Select, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.db.models import (
    CurveModel,
    CurveModelAttempt,
    CurveObservedPoint,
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
from app.schemas.curves import (
    CurveEligibilityResponse,
    CurveModelResponse,
    CurveObservedPointResponse,
    ParticipantSummary,
    TriggerExperimentSummary,
)
from app.schemas.languages import LanguagePairResponse, LanguageSummary
from app.services.languages import active_vocabulary_count

REQUIRED_TIME_POINTS = 5
FORMULA = "R(t) = exp[-(t/T)^c]"
OPTIMIZER_NAME = "bounded-coordinate-golden-log-parameters"
EPSILON = 1e-12


class CurveServiceError(Exception):
    def __init__(self, code: str, message: str, status_code: int = 400) -> None:
        self.code = code
        self.message = message
        self.status_code = status_code
        super().__init__(message)


@dataclass(frozen=True)
class FitObservation:
    attempt_id: int
    planned_interval_seconds: int
    actual_retention_seconds: int
    is_correct: bool


@dataclass(frozen=True)
class EligibilityDataset:
    participant: Participant
    trigger_experiment: Experiment
    observations: list[FitObservation]
    completed_time_point_count: int
    distinct_interval_count: int
    correct_count: int
    incorrect_count: int
    reasons: list[str]
    existing_curve: CurveModel | None

    @property
    def eligible(self) -> bool:
        return not self.reasons


@dataclass(frozen=True)
class FitResult:
    time_scale_T_seconds: float
    shape_c: float
    negative_log_likelihood: float
    converged: bool


def fit_curve_for_experiment(
    db: Session, participant_id: int, experiment_id: int
) -> CurveModelResponse:
    dataset = _eligibility_dataset(db, participant_id, experiment_id)
    if dataset.existing_curve is not None:
        return serialize_curve_model(db, dataset.existing_curve.id, participant_id)
    if not dataset.eligible:
        raise CurveServiceError(
            "insufficient_curve_data",
            "; ".join(dataset.reasons),
            409,
        )

    fit = fit_exponential_power(dataset.observations)
    if not fit.converged:
        raise CurveServiceError(
            "curve_fit_not_converged",
            "Curve optimizer did not converge; no model was saved.",
            409,
        )
    if not all(
        math.isfinite(value) and value > 0
        for value in [fit.time_scale_T_seconds, fit.shape_c]
    ) or not math.isfinite(fit.negative_log_likelihood):
        raise CurveServiceError(
            "curve_fit_invalid_result",
            "Curve optimizer returned invalid parameters; no model was saved.",
            409,
        )

    next_version = _next_version(
        db,
        dataset.trigger_experiment.participant_id,
        dataset.trigger_experiment.language_pair_id,
    )
    now = utc_now()
    model = CurveModel(
        participant_id=dataset.trigger_experiment.participant_id,
        language_pair_id=dataset.trigger_experiment.language_pair_id,
        trigger_experiment_id=dataset.trigger_experiment.id,
        version=next_version,
        model_name=(
            f"{dataset.participant.display_name} · "
            f"{dataset.trigger_experiment.language_pair.display_name} · "
            f"Personal Curve V{next_version}"
        ),
        initial_retention_b=1.0,
        initial_retention_is_fixed=True,
        time_scale_T_seconds=fit.time_scale_T_seconds,
        shape_c=fit.shape_c,
        valid_observation_count=len(dataset.observations),
        completed_time_point_count=dataset.completed_time_point_count,
        distinct_planned_interval_count=dataset.distinct_interval_count,
        negative_log_likelihood=fit.negative_log_likelihood,
        converged=fit.converged,
        optimizer_name=OPTIMIZER_NAME,
        fitted_at=now,
        created_at=now,
    )
    try:
        db.add(model)
        db.flush()
        for observation in sorted(dataset.observations, key=lambda item: item.attempt_id):
            db.add(
                CurveModelAttempt(
                    curve_model_id=model.id,
                    delayed_recall_attempt_id=observation.attempt_id,
                    created_at=now,
                )
            )
        for point in _observed_points(dataset.observations, fit, model.id, now):
            db.add(point)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        existing = db.scalar(
            select(CurveModel).where(
                CurveModel.trigger_experiment_id == dataset.trigger_experiment.id
            )
        )
        if existing is not None:
            return serialize_curve_model(db, existing.id, participant_id)
        raise CurveServiceError(
            "curve_fit_save_failed",
            "Curve model could not be saved.",
            409,
        ) from exc

    return serialize_curve_model(db, model.id, participant_id)


def curve_eligibility(
    db: Session, participant_id: int, experiment_id: int
) -> CurveEligibilityResponse:
    dataset = _eligibility_dataset(db, participant_id, experiment_id)
    return CurveEligibilityResponse(
        eligible=dataset.eligible,
        completed_time_point_count=dataset.completed_time_point_count,
        required_time_point_count=REQUIRED_TIME_POINTS,
        distinct_interval_count=dataset.distinct_interval_count,
        valid_observation_count=len(dataset.observations),
        correct_observation_count=dataset.correct_count,
        incorrect_observation_count=dataset.incorrect_count,
        reasons=dataset.reasons,
        existing_curve_id=dataset.existing_curve.id if dataset.existing_curve else None,
    )


def list_curves(
    db: Session, participant_id: int, language_pair_id: int | None = None
) -> list[CurveModelResponse]:
    _require_participant(db, participant_id)
    statement = _curve_statement().where(CurveModel.participant_id == participant_id)
    if language_pair_id is not None:
        statement = statement.where(CurveModel.language_pair_id == language_pair_id)
    curves = list(
        db.scalars(
            statement.order_by(
                CurveModel.fitted_at.desc(),
                CurveModel.version.desc(),
                CurveModel.id.desc(),
            )
        )
    )
    return [_curve_response(db, curve) for curve in curves]


def latest_curve(
    db: Session, participant_id: int, language_pair_id: int
) -> CurveModelResponse:
    _require_participant(db, participant_id)
    curve = db.scalar(
        _curve_statement()
        .where(
            CurveModel.participant_id == participant_id,
            CurveModel.language_pair_id == language_pair_id,
        )
        .order_by(CurveModel.version.desc(), CurveModel.id.desc())
    )
    if curve is None:
        raise CurveServiceError("curve_not_found", "No curve exists for this language pair.", 404)
    return _curve_response(db, curve)


def serialize_curve_model(
    db: Session, curve_id: int, participant_id: int
) -> CurveModelResponse:
    _require_participant(db, participant_id)
    curve = db.scalar(_curve_statement().where(CurveModel.id == curve_id))
    if curve is None:
        raise CurveServiceError("curve_not_found", "Curve was not found.", 404)
    if curve.participant_id != participant_id:
        raise CurveServiceError(
            "curve_wrong_participant",
            "Curve belongs to another participant.",
            403,
        )
    return _curve_response(db, curve)


def fit_exponential_power(observations: list[FitObservation]) -> FitResult:
    if not observations:
        raise CurveServiceError("empty_fit_dataset", "No observations are available.", 409)
    times = [float(observation.actual_retention_seconds) for observation in observations]
    outcomes = [1.0 if observation.is_correct else 0.0 for observation in observations]
    if any(time <= 0 or not math.isfinite(time) for time in times):
        raise CurveServiceError(
            "nonpositive_actual_retention",
            "Actual retention seconds must be positive for fitting.",
            409,
        )

    min_time = min(times)
    max_time = max(times)
    lower_log_T = math.log(max(min_time / 100.0, 1e-3))
    upper_log_T = math.log(max(max_time * 100.0, 1.0))
    lower_log_c = math.log(0.05)
    upper_log_c = math.log(8.0)
    initial = [math.log(max(median(times), 1.0)), math.log(1.0)]
    initial[0] = min(max(initial[0], lower_log_T), upper_log_T)

    def objective(log_T: float, log_c: float) -> float:
        return _negative_log_likelihood(times, outcomes, log_T, log_c)

    current = initial
    current_value = objective(current[0], current[1])
    if not math.isfinite(current_value):
        raise CurveServiceError(
            "curve_fit_invalid_objective",
            "Curve objective was not finite.",
            409,
        )

    bounds = [(lower_log_T, upper_log_T), (lower_log_c, upper_log_c)]
    converged = False
    for _iteration in range(80):
        previous_value = current_value
        for axis in [0, 1]:
            current[axis], current_value = _golden_section_axis(
                objective,
                current,
                axis,
                bounds[axis][0],
                bounds[axis][1],
            )
        if abs(previous_value - current_value) <= 1e-8 * max(1.0, abs(previous_value)):
            converged = True
            break

    T = math.exp(current[0])
    c = math.exp(current[1])
    return FitResult(
        time_scale_T_seconds=T,
        shape_c=c,
        negative_log_likelihood=current_value,
        converged=converged,
    )


def predict_retention(actual_retention_seconds: float, T: float, c: float) -> float:
    if actual_retention_seconds <= 0 or T <= 0 or c <= 0:
        return 0.0
    exponent = c * (math.log(actual_retention_seconds) - math.log(T))
    if exponent > 700:
        return 0.0
    value = math.exp(-math.exp(exponent))
    return min(1.0, max(0.0, value))


def _negative_log_likelihood(
    times: list[float], outcomes: list[float], log_T: float, log_c: float
) -> float:
    T = math.exp(log_T)
    c = math.exp(log_c)
    total = 0.0
    for time, outcome in zip(times, outcomes):
        probability = predict_retention(time, T, c)
        clamped = min(1 - EPSILON, max(EPSILON, probability))
        total -= outcome * math.log(clamped) + (1 - outcome) * math.log(1 - clamped)
    return total


def _golden_section_axis(
    objective,
    point: list[float],
    axis: int,
    lower: float,
    upper: float,
) -> tuple[float, float]:
    phi = (1 + math.sqrt(5)) / 2
    inv_phi = 1 / phi
    left = lower
    right = upper

    def value_at(candidate: float) -> float:
        trial = [point[0], point[1]]
        trial[axis] = candidate
        return objective(trial[0], trial[1])

    x1 = right - inv_phi * (right - left)
    x2 = left + inv_phi * (right - left)
    f1 = value_at(x1)
    f2 = value_at(x2)
    for _ in range(72):
        if f1 > f2:
            left = x1
            x1 = x2
            f1 = f2
            x2 = left + inv_phi * (right - left)
            f2 = value_at(x2)
        else:
            right = x2
            x2 = x1
            f2 = f1
            x1 = right - inv_phi * (right - left)
            f1 = value_at(x1)
    candidate = (left + right) / 2
    value = value_at(candidate)
    return candidate, value


def _eligibility_dataset(
    db: Session, participant_id: int, experiment_id: int
) -> EligibilityDataset:
    participant = _require_participant(db, participant_id)
    trigger = db.scalar(
        select(Experiment)
        .options(
            selectinload(Experiment.language_pair).selectinload(LanguagePair.source_language),
            selectinload(Experiment.language_pair).selectinload(LanguagePair.target_language),
        )
        .where(Experiment.id == experiment_id)
    )
    if trigger is None:
        raise CurveServiceError("experiment_not_found", "Experiment was not found.", 404)
    if trigger.participant_id != participant_id:
        raise CurveServiceError(
            "experiment_wrong_participant",
            "Experiment belongs to another participant.",
            403,
        )
    if trigger.status != ExperimentStatus.COMPLETED.value:
        raise CurveServiceError(
            "experiment_not_completed",
            "Only completed experiments can trigger curve fitting.",
            409,
        )

    existing_curve = db.scalar(
        select(CurveModel).where(CurveModel.trigger_experiment_id == trigger.id)
    )
    completed_experiments = _completed_experiments_through_trigger(db, trigger)
    observations: list[FitObservation] = []
    time_points = 0
    intervals: set[int] = set()
    reasons: list[str] = []

    for experiment in completed_experiments:
        for task in sorted(experiment.tasks, key=lambda item: item.task_order):
            if task.status != TaskStatus.COMPLETED.value:
                reasons.append(f"Task {task.id} is not completed.")
                continue
            assigned_count = len(task.task_items)
            attempts = _attempts_for_task(db, task.id)
            if assigned_count == 0 or len(attempts) != assigned_count:
                reasons.append(f"Task {task.id} does not have a complete delayed attempt set.")
                continue
            if len({attempt.experiment_task_item_id for attempt in attempts}) != assigned_count:
                reasons.append(f"Task {task.id} delayed attempts are not one per item.")
                continue
            valid_attempts = [attempt for attempt in attempts if attempt.is_valid_for_fitting]
            if not valid_attempts:
                reasons.append(f"Task {task.id} has no valid fitting observations.")
                continue
            if any(attempt.actual_retention_seconds <= 0 for attempt in valid_attempts):
                reasons.append(f"Task {task.id} has non-positive actual retention.")
                continue
            time_points += 1
            intervals.add(task.interval_seconds)
            observations.extend(
                FitObservation(
                    attempt_id=attempt.id,
                    planned_interval_seconds=attempt.planned_interval_seconds,
                    actual_retention_seconds=attempt.actual_retention_seconds,
                    is_correct=attempt.is_correct,
                )
                for attempt in valid_attempts
            )

    correct_count = sum(1 for observation in observations if observation.is_correct)
    incorrect_count = len(observations) - correct_count
    if time_points < REQUIRED_TIME_POINTS:
        reasons.append(
            f"At least {REQUIRED_TIME_POINTS} completed time points are required; {time_points} available."
        )
    if len(intervals) < REQUIRED_TIME_POINTS:
        reasons.append(
            f"At least {REQUIRED_TIME_POINTS} distinct planned intervals are required; {len(intervals)} available."
        )
    if observations and correct_count == 0:
        reasons.append("At least one correct observation is required.")
    if observations and incorrect_count == 0:
        reasons.append("At least one incorrect observation is required.")
    if not observations:
        reasons.append("At least one valid observation is required.")

    return EligibilityDataset(
        participant=participant,
        trigger_experiment=trigger,
        observations=observations,
        completed_time_point_count=time_points,
        distinct_interval_count=len(intervals),
        correct_count=correct_count,
        incorrect_count=incorrect_count,
        reasons=reasons,
        existing_curve=existing_curve,
    )


def _completed_experiments_through_trigger(
    db: Session, trigger: Experiment
) -> list[Experiment]:
    completed_at = trigger.completed_at or trigger.created_at
    return list(
        db.scalars(
            select(Experiment)
            .options(
                selectinload(Experiment.tasks).selectinload(ExperimentTask.task_items),
                selectinload(Experiment.language_pair).selectinload(LanguagePair.source_language),
                selectinload(Experiment.language_pair).selectinload(LanguagePair.target_language),
            )
            .where(
                Experiment.participant_id == trigger.participant_id,
                Experiment.language_pair_id == trigger.language_pair_id,
                Experiment.status == ExperimentStatus.COMPLETED.value,
                Experiment.completed_at.is_not(None),
                Experiment.completed_at <= completed_at,
            )
            .order_by(Experiment.completed_at.asc(), Experiment.id.asc())
        )
    )


def _attempts_for_task(db: Session, task_id: int) -> list[DelayedRecallAttempt]:
    return list(
        db.scalars(
            select(DelayedRecallAttempt)
            .where(DelayedRecallAttempt.experiment_task_id == task_id)
            .order_by(DelayedRecallAttempt.id.asc())
        )
    )


def _observed_points(
    observations: list[FitObservation],
    fit: FitResult,
    curve_model_id: int,
    created_at,
) -> list[CurveObservedPoint]:
    grouped: dict[int, list[FitObservation]] = defaultdict(list)
    for observation in observations:
        grouped[observation.planned_interval_seconds].append(observation)
    point_records = []
    for planned_interval, group in grouped.items():
        actual_values = sorted(item.actual_retention_seconds for item in group)
        representative = int(round(median(actual_values)))
        correct = sum(1 for item in group if item.is_correct)
        total = len(group)
        point_records.append(
            {
                "planned_interval_seconds": planned_interval,
                "representative_actual_retention_seconds": representative,
                "minimum_actual_retention_seconds": min(actual_values),
                "maximum_actual_retention_seconds": max(actual_values),
                "correct_count": correct,
                "total_count": total,
                "observed_retention_rate": correct / total,
                "predicted_retention_rate": predict_retention(
                    representative,
                    fit.time_scale_T_seconds,
                    fit.shape_c,
                ),
            }
        )
    point_records.sort(key=lambda item: item["representative_actual_retention_seconds"])
    return [
        CurveObservedPoint(
            curve_model_id=curve_model_id,
            point_order=index,
            created_at=created_at,
            **point,
        )
        for index, point in enumerate(point_records, start=1)
    ]


def _next_version(db: Session, participant_id: int, language_pair_id: int) -> int:
    current = db.scalar(
        select(func.max(CurveModel.version)).where(
            CurveModel.participant_id == participant_id,
            CurveModel.language_pair_id == language_pair_id,
        )
    )
    return int(current or 0) + 1


def _curve_statement() -> Select[tuple[CurveModel]]:
    return (
        select(CurveModel)
        .options(
            selectinload(CurveModel.observed_points),
        )
        .execution_options(populate_existing=True)
    )


def _curve_response(db: Session, curve: CurveModel) -> CurveModelResponse:
    participant = db.get(Participant, curve.participant_id)
    pair = db.scalar(
        select(LanguagePair)
        .options(
            selectinload(LanguagePair.source_language),
            selectinload(LanguagePair.target_language),
        )
        .where(LanguagePair.id == curve.language_pair_id)
    )
    trigger = db.get(Experiment, curve.trigger_experiment_id)
    if participant is None or pair is None or trigger is None:
        raise CurveServiceError(
            "curve_reference_missing",
            "Curve references could not be loaded.",
            409,
        )
    return CurveModelResponse(
        id=curve.id,
        participant=ParticipantSummary(
            id=participant.id,
            participant_code=participant.participant_code,
            display_name=participant.display_name,
        ),
        language_pair=_serialize_language_pair(db, pair),
        trigger_experiment=TriggerExperimentSummary(
            id=trigger.id,
            completed_at=trigger.completed_at,
            status=trigger.status,
        ),
        version=curve.version,
        model_name=curve.model_name,
        formula=FORMULA,
        initial_retention_b=curve.initial_retention_b,
        initial_retention_is_fixed=curve.initial_retention_is_fixed,
        time_scale_T_seconds=curve.time_scale_T_seconds,
        shape_c=curve.shape_c,
        valid_observation_count=curve.valid_observation_count,
        completed_time_point_count=curve.completed_time_point_count,
        distinct_planned_interval_count=curve.distinct_planned_interval_count,
        negative_log_likelihood=curve.negative_log_likelihood,
        converged=curve.converged,
        optimizer_name=curve.optimizer_name,
        fitted_at=curve.fitted_at,
        observed_points=[
            CurveObservedPointResponse(
                id=point.id,
                point_order=point.point_order,
                planned_interval_seconds=point.planned_interval_seconds,
                representative_actual_retention_seconds=(
                    point.representative_actual_retention_seconds
                ),
                minimum_actual_retention_seconds=point.minimum_actual_retention_seconds,
                maximum_actual_retention_seconds=point.maximum_actual_retention_seconds,
                correct_count=point.correct_count,
                total_count=point.total_count,
                observed_retention_rate=point.observed_retention_rate,
                predicted_retention_rate=point.predicted_retention_rate,
            )
            for point in sorted(curve.observed_points, key=lambda item: item.point_order)
        ],
    )


def _require_participant(db: Session, participant_id: int) -> Participant:
    participant = db.get(Participant, participant_id)
    if participant is None:
        raise CurveServiceError("participant_not_found", "Participant was not found.", 404)
    return participant


def _serialize_language_pair(db: Session, pair: LanguagePair) -> LanguagePairResponse:
    return LanguagePairResponse(
        id=pair.id,
        source_language=LanguageSummary.model_validate(pair.source_language),
        target_language=LanguageSummary.model_validate(pair.target_language),
        display_name=pair.display_name,
        is_active=pair.is_active,
        available_vocabulary_count=active_vocabulary_count(db, pair.id),
    )
