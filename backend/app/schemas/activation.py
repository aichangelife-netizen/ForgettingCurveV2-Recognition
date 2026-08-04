from datetime import datetime

from pydantic import BaseModel

from app.schemas.languages import LanguagePairResponse


class ActivationReviewItemResponse(BaseModel):
    task_item_id: int
    item_order: int
    source_text: str
    canonical_target_text: str
    is_anchored: bool
    anchor_at: datetime | None
    scheduled_at: datetime | None


class ActivationReviewResponse(BaseModel):
    participant_id: int
    experiment_id: int
    task_id: int
    language_pair: LanguagePairResponse
    task_order: int
    interval_seconds: int
    status: str
    total_item_count: int
    anchored_item_count: int
    remaining_item_count: int
    activation_review_started_at: datetime | None
    activated_at: datetime | None
    due_at: datetime | None
    items: list[ActivationReviewItemResponse]


class ActivationConfirmRequest(BaseModel):
    task_item_id: int
    response_time_ms: int | None = None


class ActivationConfirmResponse(BaseModel):
    task_item_id: int
    anchor_at: datetime
    scheduled_at: datetime
    anchored_item_count: int
    remaining_item_count: int
    task_status: str
    task_activated_at: datetime | None
    task_due_at: datetime | None
    next_unlocked_task_id: int | None = None


class TaskScheduleResponse(BaseModel):
    participant_id: int
    experiment_id: int
    task_id: int
    language_pair: LanguagePairResponse
    task_order: int
    status: str
    interval_seconds: int
    activated_at: datetime | None
    due_at: datetime | None
    remaining_seconds: int
    total_item_count: int
    earliest_anchor_at: datetime | None
    latest_anchor_at: datetime | None
    earliest_scheduled_at: datetime | None
    latest_scheduled_at: datetime | None
    delayed_test_available: bool
