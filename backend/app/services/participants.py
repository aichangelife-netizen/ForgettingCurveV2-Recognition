from __future__ import annotations

import re
import secrets

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import Participant

PARTICIPANT_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
PARTICIPANT_CODE_PATTERN = re.compile(r"^P-[ABCDEFGHJKLMNPQRSTUVWXYZ23456789]{8}$")
MAX_DISPLAY_NAME_LENGTH = 120
MAX_CODE_GENERATION_ATTEMPTS = 10


class ParticipantServiceError(Exception):
    def __init__(self, code: str, message: str, status_code: int = 400) -> None:
        self.code = code
        self.message = message
        self.status_code = status_code
        super().__init__(message)


def normalize_display_name(display_name: str) -> str:
    normalized = display_name.strip()
    if not normalized:
        raise ParticipantServiceError(
            "empty_display_name",
            "Display Name is required.",
        )
    if len(normalized) > MAX_DISPLAY_NAME_LENGTH:
        raise ParticipantServiceError(
            "display_name_too_long",
            f"Display Name must be {MAX_DISPLAY_NAME_LENGTH} characters or fewer.",
        )
    return normalized


def generate_participant_code() -> str:
    body = "".join(secrets.choice(PARTICIPANT_CODE_ALPHABET) for _ in range(8))
    return f"P-{body}"


def normalize_participant_code(participant_code: str) -> str:
    normalized = participant_code.strip().upper()
    if not PARTICIPANT_CODE_PATTERN.fullmatch(normalized):
        raise ParticipantServiceError(
            "malformed_participant_code",
            "Use the format P-XXXXXXXX with the approved uppercase code alphabet.",
        )
    return normalized


def create_participant(db: Session, display_name: str) -> Participant:
    normalized_name = normalize_display_name(display_name)

    for _ in range(MAX_CODE_GENERATION_ATTEMPTS):
        participant = Participant(
            participant_code=generate_participant_code(),
            display_name=normalized_name,
        )
        db.add(participant)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            continue
        db.refresh(participant)
        return participant

    raise ParticipantServiceError(
        "participant_code_generation_failed",
        "Could not generate a unique Participant Code. Try again.",
        503,
    )


def resume_participant_by_code(db: Session, participant_code: str) -> Participant:
    normalized_code = normalize_participant_code(participant_code)
    participant = db.scalar(
        select(Participant).where(Participant.participant_code == normalized_code)
    )
    if participant is None:
        raise ParticipantServiceError(
            "participant_not_found",
            "No participant was found for that Participant Code.",
            404,
        )
    return participant


def get_participant(db: Session, participant_id: int) -> Participant:
    participant = db.get(Participant, participant_id)
    if participant is None:
        raise ParticipantServiceError(
            "participant_not_found",
            "Participant was not found.",
            404,
        )
    return participant
