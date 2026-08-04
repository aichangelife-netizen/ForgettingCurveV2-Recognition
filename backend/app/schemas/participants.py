from datetime import datetime

from pydantic import BaseModel, ConfigDict


class ParticipantCreate(BaseModel):
    display_name: str


class ParticipantResumeRequest(BaseModel):
    participant_code: str


class ParticipantResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    participant_code: str
    display_name: str
    created_at: datetime
    updated_at: datetime
