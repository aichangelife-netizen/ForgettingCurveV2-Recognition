from collections.abc import Callable
from typing import TypeVar

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.schemas.delayed_recall import (
    DelayedRecallAttemptRequest,
    DelayedRecallAttemptResponse,
    DelayedTestNextItemResponse,
    DelayedTestResultsResponse,
    DelayedTestStateResponse,
)
from app.services.delayed_recall import (
    DelayedRecallServiceError,
    get_delayed_test_progress,
    get_delayed_test_results,
    get_next_delayed_test_item,
    start_delayed_test,
    submit_delayed_recall_attempt,
)

router = APIRouter(prefix="/api", tags=["delayed-recall"])
T = TypeVar("T")


@router.post(
    "/participants/{participant_id}/tasks/{task_id}/delayed-test/start",
    response_model=DelayedTestStateResponse,
)
def start_delayed_test_endpoint(
    participant_id: int,
    task_id: int,
    db: Session = Depends(get_db),
) -> DelayedTestStateResponse:
    return _handle_delayed_recall_error(
        lambda: start_delayed_test(db, participant_id, task_id)
    )


@router.get(
    "/participants/{participant_id}/tasks/{task_id}/delayed-test/progress",
    response_model=DelayedTestStateResponse,
)
def get_delayed_test_progress_endpoint(
    participant_id: int,
    task_id: int,
    db: Session = Depends(get_db),
) -> DelayedTestStateResponse:
    return _handle_delayed_recall_error(
        lambda: get_delayed_test_progress(db, participant_id, task_id)
    )


@router.get(
    "/participants/{participant_id}/tasks/{task_id}/delayed-test/next",
    response_model=DelayedTestNextItemResponse,
)
def get_next_delayed_test_item_endpoint(
    participant_id: int,
    task_id: int,
    db: Session = Depends(get_db),
) -> DelayedTestNextItemResponse:
    return _handle_delayed_recall_error(
        lambda: get_next_delayed_test_item(db, participant_id, task_id)
    )


@router.post(
    "/participants/{participant_id}/tasks/{task_id}/delayed-test/attempts",
    response_model=DelayedRecallAttemptResponse,
)
def submit_delayed_recall_attempt_endpoint(
    participant_id: int,
    task_id: int,
    payload: DelayedRecallAttemptRequest,
    db: Session = Depends(get_db),
) -> DelayedRecallAttemptResponse:
    return _handle_delayed_recall_error(
        lambda: submit_delayed_recall_attempt(
            db,
            participant_id=participant_id,
            task_id=task_id,
            task_item_id=payload.task_item_id,
            user_answer=payload.user_answer,
            response_time_ms=payload.response_time_ms,
        )
    )


@router.get(
    "/participants/{participant_id}/tasks/{task_id}/delayed-test/results",
    response_model=DelayedTestResultsResponse,
)
def get_delayed_test_results_endpoint(
    participant_id: int,
    task_id: int,
    db: Session = Depends(get_db),
) -> DelayedTestResultsResponse:
    return _handle_delayed_recall_error(
        lambda: get_delayed_test_results(db, participant_id, task_id)
    )


def _handle_delayed_recall_error(callback: Callable[[], T]) -> T:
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
    except DelayedRecallServiceError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={
                "error": {
                    "code": exc.code,
                    "message": exc.message,
                }
            },
        ) from exc
