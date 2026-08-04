from datetime import datetime

from pydantic import BaseModel

from app.schemas.languages import LanguagePairResponse


class ExperimentCreateRequest(BaseModel):
    language_pair_id: int
    items_per_task: int
    intervals_seconds: list[int]
    random_seed: int | None = None


class ExperimentTaskResponse(BaseModel):
    id: int
    task_order: int
    interval_seconds: int
    status: str
    assigned_item_count: int
    mastered_item_count: int = 0
    remaining_item_count: int = 0
    total_attempt_count: int = 0
    correct_attempt_count: int = 0
    created_at: datetime
    started_at: datetime | None = None
    activation_review_started_at: datetime | None = None
    study_completed_at: datetime | None = None
    mastery_check_started_at: datetime | None = None
    activated_at: datetime | None = None
    due_at: datetime | None = None
    testing_started_at: datetime | None = None
    completed_at: datetime | None = None


class ExperimentResponse(BaseModel):
    id: int
    participant_id: int
    language_pair: LanguagePairResponse
    status: str
    task_count: int
    items_per_task: int
    required_vocabulary_count: int
    available_vocabulary_count: int
    random_seed: int
    assignment_frozen_at: datetime | None = None
    created_at: datetime
    activated_at: datetime | None = None
    completed_at: datetime | None = None
    cancelled_at: datetime | None = None
    tasks: list[ExperimentTaskResponse]
