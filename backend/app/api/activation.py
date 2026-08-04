from collections.abc import Callable
from typing import TypeVar

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.schemas.activation import (
    ActivationConfirmRequest,
    ActivationConfirmResponse,
    ActivationReviewResponse,
    TaskScheduleResponse,
)
from app.services.scheduling import (
    SchedulingServiceError,
    confirm_activation_review_item,
    get_activation_review,
    get_task_schedule,
)

router = APIRouter(prefix="/api", tags=["activation"])
T = TypeVar("T")


@router.get(
    "/participants/{participant_id}/tasks/{task_id}/activation-review",
    response_model=ActivationReviewResponse,
)
def get_activation_review_endpoint(
    participant_id: int,
    task_id: int,
    db: Session = Depends(get_db),
) -> ActivationReviewResponse:
    return _handle_scheduling_error(
        lambda: get_activation_review(db, participant_id, task_id)
    )


@router.post(
    "/participants/{participant_id}/tasks/{task_id}/activation-review/confirm",
    response_model=ActivationConfirmResponse,
)
def confirm_activation_review_item_endpoint(
    participant_id: int,
    task_id: int,
    payload: ActivationConfirmRequest,
    db: Session = Depends(get_db),
) -> ActivationConfirmResponse:
    return _handle_scheduling_error(
        lambda: confirm_activation_review_item(
            db,
            participant_id=participant_id,
            task_id=task_id,
            task_item_id=payload.task_item_id,
            response_time_ms=payload.response_time_ms,
        )
    )


@router.get(
    "/participants/{participant_id}/tasks/{task_id}/schedule",
    response_model=TaskScheduleResponse,
)
def get_task_schedule_endpoint(
    participant_id: int,
    task_id: int,
    db: Session = Depends(get_db),
) -> TaskScheduleResponse:
    return _handle_scheduling_error(lambda: get_task_schedule(db, participant_id, task_id))


def _handle_scheduling_error(callback: Callable[[], T]) -> T:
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
    except SchedulingServiceError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={
                "error": {
                    "code": exc.code,
                    "message": exc.message,
                }
            },
        ) from exc
