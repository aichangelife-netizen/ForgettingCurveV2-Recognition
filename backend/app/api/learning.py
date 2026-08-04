from collections.abc import Callable
from typing import TypeVar

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.schemas.learning import (
    LearningAttemptRequest,
    LearningAttemptResponse,
    LearningMaterialsResponse,
    LearningNextItemResponse,
    LearningProgressResponse,
    LearningTaskSummaryResponse,
)
from app.services.learning import (
    LearningServiceError,
    begin_mastery_check,
    get_learning_materials,
    get_learning_progress,
    get_next_learning_item,
    start_task,
    submit_learning_attempt,
)

router = APIRouter(prefix="/api", tags=["learning"])
T = TypeVar("T")


@router.post(
    "/participants/{participant_id}/tasks/{task_id}/start",
    response_model=LearningTaskSummaryResponse,
)
def start_task_endpoint(
    participant_id: int,
    task_id: int,
    db: Session = Depends(get_db),
) -> LearningTaskSummaryResponse:
    return _handle_learning_error(lambda: start_task(db, participant_id, task_id))


@router.get(
    "/participants/{participant_id}/tasks/{task_id}/learning/materials",
    response_model=LearningMaterialsResponse,
)
def get_learning_materials_endpoint(
    participant_id: int,
    task_id: int,
    db: Session = Depends(get_db),
) -> LearningMaterialsResponse:
    return _handle_learning_error(
        lambda: get_learning_materials(db, participant_id, task_id)
    )


@router.post(
    "/participants/{participant_id}/tasks/{task_id}/learning/begin-check",
    response_model=LearningTaskSummaryResponse,
)
def begin_mastery_check_endpoint(
    participant_id: int,
    task_id: int,
    db: Session = Depends(get_db),
) -> LearningTaskSummaryResponse:
    return _handle_learning_error(
        lambda: begin_mastery_check(db, participant_id, task_id)
    )


@router.get(
    "/participants/{participant_id}/tasks/{task_id}/learning/progress",
    response_model=LearningProgressResponse,
)
def get_learning_progress_endpoint(
    participant_id: int,
    task_id: int,
    db: Session = Depends(get_db),
) -> LearningProgressResponse:
    return _handle_learning_error(
        lambda: get_learning_progress(db, participant_id, task_id)
    )


@router.get(
    "/participants/{participant_id}/tasks/{task_id}/learning/next",
    response_model=LearningNextItemResponse,
)
def get_next_learning_item_endpoint(
    participant_id: int,
    task_id: int,
    db: Session = Depends(get_db),
) -> LearningNextItemResponse:
    return _handle_learning_error(
        lambda: get_next_learning_item(db, participant_id, task_id)
    )


@router.post(
    "/participants/{participant_id}/tasks/{task_id}/learning/attempts",
    response_model=LearningAttemptResponse,
)
def submit_learning_attempt_endpoint(
    participant_id: int,
    task_id: int,
    payload: LearningAttemptRequest,
    db: Session = Depends(get_db),
) -> LearningAttemptResponse:
    return _handle_learning_error(
        lambda: submit_learning_attempt(
            db,
            participant_id=participant_id,
            task_id=task_id,
            task_item_id=payload.task_item_id,
            user_answer=payload.user_answer,
            response_time_ms=payload.response_time_ms,
        )
    )


def _handle_learning_error(callback: Callable[[], T]) -> T:
    try:
        return callback()
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail={
                "error": {
                    "code": "validation_error",
                    "message": str(exc),
                }
            },
        ) from exc
    except LearningServiceError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={
                "error": {
                    "code": exc.code,
                    "message": exc.message,
                }
            },
        ) from exc
