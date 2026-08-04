from collections.abc import Callable
from typing import TypeVar

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.schemas.participants import (
    ParticipantCreate,
    ParticipantResponse,
    ParticipantResumeRequest,
)
from app.services.participants import (
    ParticipantServiceError,
    create_participant,
    get_participant,
    resume_participant_by_code,
)

router = APIRouter(prefix="/api", tags=["participants"])
T = TypeVar("T")


@router.post("/participants", response_model=ParticipantResponse, status_code=201)
def create_participant_endpoint(
    payload: ParticipantCreate,
    db: Session = Depends(get_db),
) -> ParticipantResponse:
    return _handle_participant_error(
        lambda: create_participant(db, payload.display_name)
    )


@router.post("/participant-sessions/resume", response_model=ParticipantResponse)
def resume_participant_endpoint(
    payload: ParticipantResumeRequest,
    db: Session = Depends(get_db),
) -> ParticipantResponse:
    return _handle_participant_error(
        lambda: resume_participant_by_code(db, payload.participant_code)
    )


@router.get("/participants/{participant_id}", response_model=ParticipantResponse)
def get_participant_endpoint(
    participant_id: int,
    db: Session = Depends(get_db),
) -> ParticipantResponse:
    return _handle_participant_error(lambda: get_participant(db, participant_id))


def _handle_participant_error(callback: Callable[[], T]) -> T:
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
    except ParticipantServiceError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={
                "error": {
                    "code": exc.code,
                    "message": exc.message,
                }
            },
        ) from exc
