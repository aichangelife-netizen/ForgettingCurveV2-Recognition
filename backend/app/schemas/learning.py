from datetime import datetime

from pydantic import BaseModel

from app.schemas.languages import LanguagePairResponse


class LearningProgressResponse(BaseModel):
    participant_id: int
    experiment_id: int
    task_id: int
    item_count: int
    mastered_item_count: int
    remaining_item_count: int
    total_attempt_count: int
    correct_attempt_count: int
    task_status: str
    started_at: datetime | None
    study_completed_at: datetime | None
    mastery_check_started_at: datetime | None
    activation_review_started_at: datetime | None


class LearningTaskSummaryResponse(BaseModel):
    participant_id: int
    experiment_id: int
    task_id: int
    language_pair: LanguagePairResponse
    task_order: int
    interval_seconds: int
    status: str
    item_count: int
    progress: LearningProgressResponse


class LearningMaterialResponse(BaseModel):
    task_item_id: int
    item_order: int
    source_text_snapshot: str
    canonical_target_text_snapshot: str
    is_mastered: bool


class LearningMaterialsResponse(BaseModel):
    participant_id: int
    experiment_id: int
    task_id: int
    language_pair: LanguagePairResponse
    task_order: int
    interval_seconds: int
    item_count: int
    started_at: datetime | None
    study_completed_at: datetime | None
    mastery_check_started_at: datetime | None
    activation_review_started_at: datetime | None
    materials: list[LearningMaterialResponse]


class LearningNextItemResponse(BaseModel):
    task_item_id: int | None
    item_order: int | None
    source_text: str | None
    answer_options: list[str]
    attempt_count: int | None
    consecutive_correct_count: int | None
    mastery_threshold: int
    progress: LearningProgressResponse


class LearningAttemptRequest(BaseModel):
    task_item_id: int
    user_answer: str
    response_time_ms: int | None = None


class LearningAttemptResponse(BaseModel):
    attempt_id: int
    is_correct: bool
    canonical_target_text: str
    normalized_answer: str
    normalized_canonical_answer: str
    attempt_count: int
    correct_count: int
    consecutive_correct_count: int
    is_mastered: bool
    mastered_at: datetime | None
    mastered_item_count: int
    remaining_item_count: int
    mastery_threshold: int
    task_status: str
    progress: LearningProgressResponse
