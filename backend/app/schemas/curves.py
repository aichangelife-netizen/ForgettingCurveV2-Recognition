from datetime import datetime

from pydantic import BaseModel

from app.schemas.languages import LanguagePairResponse


class ParticipantSummary(BaseModel):
    id: int
    participant_code: str
    display_name: str


class TriggerExperimentSummary(BaseModel):
    id: int
    completed_at: datetime | None
    status: str


class CurveObservedPointResponse(BaseModel):
    id: int
    point_order: int
    planned_interval_seconds: int
    representative_actual_retention_seconds: int
    minimum_actual_retention_seconds: int
    maximum_actual_retention_seconds: int
    correct_count: int
    total_count: int
    observed_retention_rate: float
    predicted_retention_rate: float


class CurveModelResponse(BaseModel):
    id: int
    participant: ParticipantSummary
    language_pair: LanguagePairResponse
    trigger_experiment: TriggerExperimentSummary
    version: int
    model_name: str
    formula: str
    initial_retention_b: float
    initial_retention_is_fixed: bool
    time_scale_T_seconds: float
    shape_c: float
    valid_observation_count: int
    completed_time_point_count: int
    distinct_planned_interval_count: int
    negative_log_likelihood: float
    converged: bool
    optimizer_name: str
    fitted_at: datetime
    observed_points: list[CurveObservedPointResponse]


class CurveEligibilityResponse(BaseModel):
    eligible: bool
    completed_time_point_count: int
    required_time_point_count: int
    distinct_interval_count: int
    valid_observation_count: int
    correct_observation_count: int
    incorrect_observation_count: int
    reasons: list[str]
    existing_curve_id: int | None = None
