from collections.abc import Callable
from typing import TypeVar

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.schemas.curves import CurveEligibilityResponse, CurveModelResponse
from app.services.curves import (
    CurveServiceError,
    curve_eligibility,
    fit_curve_for_experiment,
    latest_curve,
    list_curves,
    serialize_curve_model,
)

router = APIRouter(prefix="/api", tags=["curves"])
T = TypeVar("T")


@router.post(
    "/participants/{participant_id}/experiments/{experiment_id}/curve-fit",
    response_model=CurveModelResponse,
)
def fit_curve_endpoint(
    participant_id: int,
    experiment_id: int,
    db: Session = Depends(get_db),
) -> CurveModelResponse:
    return _handle_curve_error(
        lambda: fit_curve_for_experiment(db, participant_id, experiment_id)
    )


@router.get(
    "/participants/{participant_id}/experiments/{experiment_id}/curve-eligibility",
    response_model=CurveEligibilityResponse,
)
def curve_eligibility_endpoint(
    participant_id: int,
    experiment_id: int,
    db: Session = Depends(get_db),
) -> CurveEligibilityResponse:
    return _handle_curve_error(
        lambda: curve_eligibility(db, participant_id, experiment_id)
    )


@router.get("/participants/{participant_id}/curves", response_model=list[CurveModelResponse])
def list_curves_endpoint(
    participant_id: int,
    language_pair_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[CurveModelResponse]:
    return _handle_curve_error(
        lambda: list_curves(db, participant_id, language_pair_id)
    )


@router.get(
    "/participants/{participant_id}/curves/latest",
    response_model=CurveModelResponse,
)
def latest_curve_endpoint(
    participant_id: int,
    language_pair_id: int = Query(...),
    db: Session = Depends(get_db),
) -> CurveModelResponse:
    return _handle_curve_error(lambda: latest_curve(db, participant_id, language_pair_id))


@router.get(
    "/participants/{participant_id}/curves/{curve_id}",
    response_model=CurveModelResponse,
)
def curve_detail_endpoint(
    participant_id: int,
    curve_id: int,
    db: Session = Depends(get_db),
) -> CurveModelResponse:
    return _handle_curve_error(
        lambda: serialize_curve_model(db, curve_id, participant_id)
    )


def _handle_curve_error(callback: Callable[[], T]) -> T:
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
    except CurveServiceError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={
                "error": {
                    "code": exc.code,
                    "message": exc.message,
                }
            },
        ) from exc
