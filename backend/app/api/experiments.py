from collections.abc import Callable
from typing import TypeVar

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.schemas.experiments import ExperimentCreateRequest, ExperimentResponse
from app.services.experiments import (
    ExperimentServiceError,
    activate_experiment,
    cancel_experiment,
    create_draft_experiment,
    get_current_experiment,
    get_experiment_response,
    list_participant_experiments,
)

router = APIRouter(prefix="/api", tags=["experiments"])
T = TypeVar("T")


@router.post(
    "/participants/{participant_id}/experiments",
    response_model=ExperimentResponse,
    status_code=201,
)
def create_participant_experiment(
    participant_id: int,
    payload: ExperimentCreateRequest,
    db: Session = Depends(get_db),
) -> ExperimentResponse:
    return _handle_experiment_error(
        lambda: create_draft_experiment(
            db,
            participant_id=participant_id,
            language_pair_id=payload.language_pair_id,
            items_per_task=payload.items_per_task,
            intervals_seconds=payload.intervals_seconds,
            random_seed=payload.random_seed,
        )
    )


@router.get(
    "/participants/{participant_id}/experiments",
    response_model=list[ExperimentResponse],
)
def list_experiments_for_participant(
    participant_id: int,
    db: Session = Depends(get_db),
) -> list[ExperimentResponse]:
    return _handle_experiment_error(
        lambda: list_participant_experiments(db, participant_id)
    )


@router.get(
    "/participants/{participant_id}/experiments/current",
    response_model=ExperimentResponse,
)
def get_current_experiment_for_participant(
    participant_id: int,
    db: Session = Depends(get_db),
) -> ExperimentResponse:
    return _handle_experiment_error(lambda: get_current_experiment(db, participant_id))


@router.get("/experiments/{experiment_id}", response_model=ExperimentResponse)
def get_experiment(
    experiment_id: int,
    db: Session = Depends(get_db),
) -> ExperimentResponse:
    return _handle_experiment_error(lambda: get_experiment_response(db, experiment_id))


@router.post("/experiments/{experiment_id}/activate", response_model=ExperimentResponse)
def activate_experiment_endpoint(
    experiment_id: int,
    db: Session = Depends(get_db),
) -> ExperimentResponse:
    return _handle_experiment_error(lambda: activate_experiment(db, experiment_id))


@router.post("/experiments/{experiment_id}/cancel", response_model=ExperimentResponse)
def cancel_experiment_endpoint(
    experiment_id: int,
    db: Session = Depends(get_db),
) -> ExperimentResponse:
    return _handle_experiment_error(lambda: cancel_experiment(db, experiment_id))


def _handle_experiment_error(callback: Callable[[], T]) -> T:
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
    except ExperimentServiceError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={
                "error": {
                    "code": exc.code,
                    "message": exc.message,
                }
            },
        ) from exc
