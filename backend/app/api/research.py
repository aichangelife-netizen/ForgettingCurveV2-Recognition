from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile
from sqlalchemy.orm import Session

from app.api.languages import _serialize_language_pair
from app.db.database import get_db
from app.schemas.research import (
    LanguageCreateRequest,
    LanguagePairCreateRequest,
    LanguagePairUpdateRequest,
    LanguageUpdateRequest,
    ResearchLanguagePairResponse,
    ResearchLanguageResponse,
    ResearchExperimentResponse,
    ResearchParticipantCurvesResponse,
    ResearchParticipantDetailResponse,
    ResearchParticipantListResponse,
    VocabularyImportResponse,
    VocabularyItemCreateRequest,
    VocabularyItemResponse,
    VocabularyItemUpdateRequest,
    VocabularyListResponse,
)
from app.services.languages import list_language_pairs, list_languages
from app.services.research_management import (
    MAX_IMPORT_BYTES,
    MAX_IMPORT_ROWS,
    ResearchServiceError,
    create_language,
    create_language_pair,
    create_vocabulary_item,
    import_vocabulary,
    list_vocabulary,
    update_language,
    update_language_pair,
    update_vocabulary_item,
)
from app.services.research_exports import (
    ExportFilter,
    delayed_recall_csv_export,
    learning_attempts_csv_export,
)
from app.services.research_read import (
    list_research_participant_curves,
    get_research_experiment,
    get_research_participant,
    list_research_participants,
)

router = APIRouter(prefix="/api/research", tags=["research-management"])


@router.get("/exports/delayed-recall.csv")
def research_export_delayed_recall(
    participant_id: int | None = None,
    experiment_id: int | None = None,
    language_pair_id: int | None = None,
    valid_only: Annotated[bool, Query()] = False,
    db: Session = Depends(get_db),
) -> Response:
    export = _handle_service_error(
        lambda: delayed_recall_csv_export(
            db,
            ExportFilter(
                participant_id=participant_id,
                experiment_id=experiment_id,
                language_pair_id=language_pair_id,
                valid_only=valid_only,
            ),
        )
    )
    return _csv_response(export.content, export.filename, export.row_count)


@router.get("/exports/learning-attempts.csv")
def research_export_learning_attempts(
    participant_id: int | None = None,
    experiment_id: int | None = None,
    language_pair_id: int | None = None,
    db: Session = Depends(get_db),
) -> Response:
    export = _handle_service_error(
        lambda: learning_attempts_csv_export(
            db,
            ExportFilter(
                participant_id=participant_id,
                experiment_id=experiment_id,
                language_pair_id=language_pair_id,
            ),
        )
    )
    return _csv_response(export.content, export.filename, export.row_count)


@router.get("/participants", response_model=ResearchParticipantListResponse)
def research_list_participants(
    search: str | None = None,
    page: int = 1,
    page_size: int = 25,
    latest_status: str | None = None,
    language_pair_id: int | None = None,
    db: Session = Depends(get_db),
) -> ResearchParticipantListResponse:
    return _handle_service_error(
        lambda: list_research_participants(
            db,
            search=search,
            page=page,
            page_size=page_size,
            latest_status=latest_status,
            language_pair_id=language_pair_id,
        )
    )


@router.get("/participants/{participant_id}", response_model=ResearchParticipantDetailResponse)
def research_get_participant(
    participant_id: int, db: Session = Depends(get_db)
) -> ResearchParticipantDetailResponse:
    return _handle_service_error(lambda: get_research_participant(db, participant_id))


@router.get(
    "/participants/{participant_id}/curves",
    response_model=ResearchParticipantCurvesResponse,
)
def research_list_participant_curves(
    participant_id: int,
    language_pair_id: int | None = None,
    db: Session = Depends(get_db),
) -> ResearchParticipantCurvesResponse:
    return _handle_service_error(
        lambda: list_research_participant_curves(
            db,
            participant_id,
            language_pair_id=language_pair_id,
        )
    )


@router.get("/experiments/{experiment_id}", response_model=ResearchExperimentResponse)
def research_get_experiment(
    experiment_id: int, db: Session = Depends(get_db)
) -> ResearchExperimentResponse:
    return _handle_service_error(lambda: get_research_experiment(db, experiment_id))


@router.get("/languages", response_model=list[ResearchLanguageResponse])
def research_list_languages(db: Session = Depends(get_db)) -> list[ResearchLanguageResponse]:
    return list_languages(db)


@router.post("/languages", response_model=ResearchLanguageResponse, status_code=201)
def research_create_language(
    payload: LanguageCreateRequest, db: Session = Depends(get_db)
) -> ResearchLanguageResponse:
    return _handle_service_error(
        lambda: create_language(
            db,
            payload.language_code,
            payload.display_name,
            payload.native_name,
        )
    )


@router.patch("/languages/{language_id}", response_model=ResearchLanguageResponse)
def research_update_language(
    language_id: int,
    payload: LanguageUpdateRequest,
    db: Session = Depends(get_db),
) -> ResearchLanguageResponse:
    return _handle_service_error(
        lambda: update_language(
            db,
            language_id,
            display_name=payload.display_name,
            native_name=payload.native_name,
            is_active=payload.is_active,
        )
    )


@router.get("/language-pairs", response_model=list[ResearchLanguagePairResponse])
def research_list_language_pairs(
    db: Session = Depends(get_db),
) -> list[ResearchLanguagePairResponse]:
    return [
        _serialize_research_language_pair(pair, count)
        for pair, count in list_language_pairs(db)
    ]


@router.post(
    "/language-pairs", response_model=ResearchLanguagePairResponse, status_code=201
)
def research_create_language_pair(
    payload: LanguagePairCreateRequest,
    db: Session = Depends(get_db),
) -> ResearchLanguagePairResponse:
    pair, count = _handle_service_error(
        lambda: create_language_pair(
            db,
            payload.source_language_id,
            payload.target_language_id,
            payload.display_name,
        )
    )
    return _serialize_research_language_pair(pair, count)


@router.patch("/language-pairs/{language_pair_id}", response_model=ResearchLanguagePairResponse)
def research_update_language_pair(
    language_pair_id: int,
    payload: LanguagePairUpdateRequest,
    db: Session = Depends(get_db),
) -> ResearchLanguagePairResponse:
    pair, count = _handle_service_error(
        lambda: update_language_pair(
            db,
            language_pair_id,
            display_name=payload.display_name,
            is_active=payload.is_active,
        )
    )
    return _serialize_research_language_pair(pair, count)


@router.get("/vocabulary", response_model=VocabularyListResponse)
def research_list_vocabulary(
    language_pair_id: int,
    active: Annotated[bool | None, Query()] = None,
    search: str | None = None,
    page: int = 1,
    page_size: int = 25,
    db: Session = Depends(get_db),
) -> VocabularyListResponse:
    return _handle_service_error(
        lambda: list_vocabulary(
            db,
            language_pair_id=language_pair_id,
            active=active,
            search=search,
            page=page,
            page_size=page_size,
        )
    )


@router.post("/vocabulary", response_model=VocabularyItemResponse, status_code=201)
def research_create_vocabulary_item(
    payload: VocabularyItemCreateRequest,
    db: Session = Depends(get_db),
) -> VocabularyItemResponse:
    return _handle_service_error(
        lambda: create_vocabulary_item(
            db,
            payload.language_pair_id,
            payload.source_text,
            payload.canonical_target_text,
        )
    )


@router.patch("/vocabulary/{vocabulary_item_id}", response_model=VocabularyItemResponse)
def research_update_vocabulary_item(
    vocabulary_item_id: int,
    payload: VocabularyItemUpdateRequest,
    db: Session = Depends(get_db),
) -> VocabularyItemResponse:
    return _handle_service_error(
        lambda: update_vocabulary_item(
            db,
            vocabulary_item_id,
            source_text=payload.source_text,
            canonical_target_text=payload.canonical_target_text,
            is_active=payload.is_active,
        )
    )


@router.post("/vocabulary/import", response_model=VocabularyImportResponse)
async def research_import_vocabulary(
    language_pair_id: Annotated[int, Form()],
    file: Annotated[UploadFile, File()],
    dry_run: Annotated[bool, Form()] = True,
    duplicate_policy: Annotated[Literal["skip", "error"], Form()] = "skip",
    db: Session = Depends(get_db),
) -> VocabularyImportResponse:
    content = await file.read(MAX_IMPORT_BYTES + 1)
    return _handle_service_error(
        lambda: import_vocabulary(
            db,
            language_pair_id=language_pair_id,
            file_name=file.filename or "upload",
            content=content,
            dry_run=dry_run,
            duplicate_policy=duplicate_policy,
        )
    )


def _serialize_research_language_pair(pair, count: int) -> ResearchLanguagePairResponse:
    public_pair = _serialize_language_pair(pair, count)
    return ResearchLanguagePairResponse(
        **public_pair.model_dump(),
        created_at=pair.created_at,
        updated_at=pair.updated_at,
    )


def _csv_response(content: str, filename: str, row_count: int) -> Response:
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Export-Row-Count": str(row_count),
        },
    )


def _handle_service_error(callback):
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
    except ResearchServiceError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={
                "error": {
                    "code": exc.code,
                    "message": exc.message,
                }
            },
        ) from exc
