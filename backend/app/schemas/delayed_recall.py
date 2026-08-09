from datetime import datetime

from pydantic import BaseModel

from app.schemas.languages import LanguagePairResponse


class DelayedTestStateResponse(BaseModel):
    participant_id: int
    experiment_id: int
    task_id: int
    task_order: int
    status: str
    interval_seconds: int
    total_item_count: int
    answered_item_count: int
    remaining_item_count: int
    testing_started_at: datetime | None
    completed_at: datetime | None


class DelayedTestNextItemResponse(BaseModel):
    task_item_id: int
    item_order: int
    source_text: str
    answer_options: list[str]
    answered_item_count: int
    remaining_item_count: int
    total_item_count: int
    prompt_sequence_number: int


class DelayedRecallAttemptRequest(BaseModel):
    task_item_id: int
    user_answer: str
    response_time_ms: int | None = None


class DelayedRecallAttemptResponse(BaseModel):
    attempt_id: int
    response_recorded: bool
    answered_item_count: int
    remaining_item_count: int
    task_status: str
    task_completed_at: datetime | None
    experiment_status: str
    experiment_completed_at: datetime | None


class DelayedTestResultsResponse(BaseModel):
    participant_id: int
    experiment_id: int
    task_id: int
    task_order: int
    language_pair: LanguagePairResponse
    planned_interval_seconds: int
    total_item_count: int
    correct_count: int
    incorrect_count: int
    accuracy: float
    testing_started_at: datetime | None
    completed_at: datetime
    min_actual_retention_seconds: int
    max_actual_retention_seconds: int
    mean_actual_retention_seconds: float
    median_actual_retention_seconds: float
    mean_lateness_seconds: float
    valid_observation_count: int
    excluded_observation_count: int
