from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.curves import CurveEligibilityResponse, CurveModelResponse
from app.schemas.languages import LanguagePairResponse, LanguageResponse


class LanguageCreateRequest(BaseModel):
    language_code: str
    display_name: str
    native_name: str


class LanguageUpdateRequest(BaseModel):
    display_name: str | None = None
    native_name: str | None = None
    is_active: bool | None = None


class ResearchLanguageResponse(LanguageResponse):
    created_at: datetime
    updated_at: datetime


class LanguagePairCreateRequest(BaseModel):
    source_language_id: int
    target_language_id: int
    display_name: str | None = None


class LanguagePairUpdateRequest(BaseModel):
    display_name: str | None = None
    is_active: bool | None = None


class ResearchLanguagePairResponse(LanguagePairResponse):
    created_at: datetime
    updated_at: datetime


class VocabularyItemCreateRequest(BaseModel):
    language_pair_id: int
    source_text: str
    canonical_target_text: str


class VocabularyItemUpdateRequest(BaseModel):
    source_text: str | None = None
    canonical_target_text: str | None = None
    is_active: bool | None = None


class VocabularyItemResponse(BaseModel):
    id: int
    language_pair_id: int
    source_text: str
    canonical_target_text: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class VocabularyListResponse(BaseModel):
    items: list[VocabularyItemResponse]
    page: int
    page_size: int
    total_count: int
    active_count: int
    inactive_count: int


class VocabularyImportError(BaseModel):
    row_number: int
    field: str | None = None
    error_code: str
    message: str


class VocabularyImportPreviewRow(BaseModel):
    row_number: int
    source_text: str
    canonical_target_text: str
    is_active: bool
    action: Literal["insert", "skip_duplicate"]


class VocabularyImportResponse(BaseModel):
    language_pair_id: int
    file_name: str
    dry_run: bool
    total_rows: int
    valid_rows: int
    inserted_rows: int
    skipped_duplicate_rows: int
    error_rows: int
    errors: list[VocabularyImportError]
    preview_rows: list[VocabularyImportPreviewRow]


class ApiMessageResponse(BaseModel):
    message: str


class ResearchParticipantSummaryResponse(BaseModel):
    id: int
    display_name: str
    participant_code: str
    created_at: datetime
    experiment_count: int
    completed_experiment_count: int
    active_experiment_count: int
    cancelled_experiment_count: int
    language_pairs: list[LanguagePairResponse]
    latest_experiment_id: int | None
    latest_experiment_status: str | None
    latest_experiment_created_at: datetime | None
    completed_task_count: int
    total_task_count: int
    curve_count: int
    latest_curve_id: int | None
    latest_curve_version: int | None
    latest_curve_fitted_at: datetime | None


class ResearchParticipantListResponse(BaseModel):
    items: list[ResearchParticipantSummaryResponse]
    page: int
    page_size: int
    total_count: int


class ResearchParticipantIdentityResponse(BaseModel):
    id: int
    display_name: str
    participant_code: str
    created_at: datetime
    updated_at: datetime


class ResearchParticipantAggregateResponse(BaseModel):
    experiment_count: int
    completed_experiment_count: int
    active_experiment_count: int
    cancelled_experiment_count: int
    total_task_count: int
    completed_task_count: int
    learning_attempt_count: int
    delayed_recall_attempt_count: int
    valid_delayed_observation_count: int
    curve_count: int
    language_pairs: list[LanguagePairResponse]
    latest_status: str | None


class ResearchCurveSummaryResponse(BaseModel):
    id: int
    language_pair: LanguagePairResponse
    version: int
    trigger_experiment_id: int
    initial_retention_b: float
    initial_retention_is_fixed: bool
    time_scale_T_seconds: float
    shape_c: float
    valid_observation_count: int
    completed_time_point_count: int
    negative_log_likelihood: float
    converged: bool
    fitted_at: datetime


class ResearchExperimentSummaryResponse(BaseModel):
    id: int
    language_pair: LanguagePairResponse
    status: str
    task_count: int
    items_per_task: int
    completed_task_count: int
    active_or_pending_task_count: int
    required_vocabulary_count: int
    learning_attempt_count: int
    delayed_recall_attempt_count: int
    valid_observation_count: int
    correct_delayed_recall_count: int
    delayed_recall_accuracy: float | None
    created_at: datetime
    activated_at: datetime | None
    completed_at: datetime | None
    cancelled_at: datetime | None
    latest_curve_id: int | None
    latest_curve_version: int | None


class ResearchParticipantDetailResponse(BaseModel):
    participant: ResearchParticipantIdentityResponse
    summary: ResearchParticipantAggregateResponse
    experiments: list[ResearchExperimentSummaryResponse]
    curves: list[ResearchCurveSummaryResponse]


class ResearchParticipantCurvesResponse(BaseModel):
    participant: ResearchParticipantIdentityResponse
    curves: list[ResearchCurveSummaryResponse]


class ResearchStatsResponse(BaseModel):
    minimum_actual_retention_seconds: int | None
    maximum_actual_retention_seconds: int | None
    mean_actual_retention_seconds: float | None
    median_actual_retention_seconds: float | None
    mean_lateness_seconds: float | None


class ResearchExperimentAggregateResponse(ResearchStatsResponse):
    completed_task_count: int
    learning_attempt_count: int
    delayed_recall_attempt_count: int
    valid_observation_count: int
    excluded_observation_count: int
    correct_delayed_recall_count: int
    incorrect_delayed_recall_count: int
    delayed_recall_accuracy: float | None


class ResearchTaskSummaryResponse(ResearchStatsResponse):
    id: int
    task_order: int
    interval_seconds: int
    status: str
    assigned_item_count: int
    mastered_item_count: int
    anchored_item_count: int
    learning_attempt_count: int
    delayed_recall_attempt_count: int
    correct_delayed_recall_count: int
    incorrect_delayed_recall_count: int
    accuracy: float | None
    started_at: datetime | None
    mastery_check_started_at: datetime | None
    activation_review_started_at: datetime | None
    activated_at: datetime | None
    due_at: datetime | None
    testing_started_at: datetime | None
    completed_at: datetime | None
    earliest_anchor_at: datetime | None
    latest_anchor_at: datetime | None
    earliest_scheduled_at: datetime | None
    latest_scheduled_at: datetime | None
    valid_observation_count: int
    excluded_observation_count: int


class ResearchExperimentParticipantResponse(BaseModel):
    id: int
    display_name: str
    participant_code: str


class ResearchExperimentResponse(BaseModel):
    id: int
    participant: ResearchExperimentParticipantResponse
    language_pair: LanguagePairResponse
    status: str
    task_count: int
    items_per_task: int
    required_vocabulary_count: int
    random_seed: int
    assignment_frozen_at: datetime | None
    created_at: datetime
    activated_at: datetime | None
    completed_at: datetime | None
    cancelled_at: datetime | None
    summary: ResearchExperimentAggregateResponse
    tasks: list[ResearchTaskSummaryResponse]
    curve: CurveModelResponse | None
    eligibility: CurveEligibilityResponse | None
