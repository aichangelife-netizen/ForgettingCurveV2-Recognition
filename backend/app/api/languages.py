from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.schemas.languages import LanguagePairResponse, LanguageResponse
from app.services.languages import (
    get_language_pair,
    list_language_pairs,
    list_languages,
)

router = APIRouter(prefix="/api", tags=["languages"])


@router.get("/languages", response_model=list[LanguageResponse])
def get_languages(
    active: Annotated[bool | None, Query()] = None,
    db: Session = Depends(get_db),
) -> list[LanguageResponse]:
    return list_languages(db, active=active)


@router.get("/language-pairs", response_model=list[LanguagePairResponse])
def get_language_pairs(
    active: Annotated[bool | None, Query()] = None,
    db: Session = Depends(get_db),
) -> list[LanguagePairResponse]:
    return [
        _serialize_language_pair(pair, vocabulary_count)
        for pair, vocabulary_count in list_language_pairs(db, active=active)
    ]


@router.get("/language-pairs/{language_pair_id}", response_model=LanguagePairResponse)
def get_language_pair_by_id(
    language_pair_id: int,
    db: Session = Depends(get_db),
) -> LanguagePairResponse:
    result = get_language_pair(db, language_pair_id)
    if result is None:
        raise HTTPException(
            status_code=404,
            detail={
                "error": {
                    "code": "language_pair_not_found",
                    "message": f"Language pair {language_pair_id} was not found.",
                }
            },
        )

    pair, vocabulary_count = result
    return _serialize_language_pair(pair, vocabulary_count)


def _serialize_language_pair(pair, vocabulary_count: int) -> LanguagePairResponse:
    return LanguagePairResponse(
        id=pair.id,
        source_language=pair.source_language,
        target_language=pair.target_language,
        display_name=pair.display_name,
        is_active=pair.is_active,
        available_vocabulary_count=vocabulary_count,
    )
