from __future__ import annotations

import csv
import io
import json
from dataclasses import dataclass
from typing import Any, Literal

from sqlalchemy import Select, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.db.models import Language, LanguagePair, VocabularyItem, normalize_language_code
from app.schemas.research import (
    VocabularyImportError,
    VocabularyImportPreviewRow,
    VocabularyImportResponse,
)
from app.services.languages import active_vocabulary_count

MAX_IMPORT_BYTES = 1_000_000
MAX_IMPORT_ROWS = 1_000
MAX_PAGE_SIZE = 100


class ResearchServiceError(Exception):
    def __init__(self, code: str, message: str, status_code: int = 400) -> None:
        self.code = code
        self.message = message
        self.status_code = status_code
        super().__init__(message)


@dataclass(frozen=True)
class ParsedImportRow:
    row_number: int
    source_text: str
    canonical_target_text: str
    is_active: bool


def create_language(
    db: Session, language_code: str, display_name: str, native_name: str
) -> Language:
    normalized_code = normalize_language_code(language_code)
    if db.scalar(select(Language).where(Language.language_code == normalized_code)):
        raise ResearchServiceError(
            "language_code_conflict",
            f"Language code {normalized_code} already exists.",
            409,
        )
    language = Language(
        language_code=language_code,
        display_name=display_name,
        native_name=native_name,
        is_active=True,
    )
    db.add(language)
    _commit_or_raise(db, "language_create_failed")
    db.refresh(language)
    return language


def update_language(
    db: Session,
    language_id: int,
    display_name: str | None = None,
    native_name: str | None = None,
    is_active: bool | None = None,
) -> Language:
    language = db.get(Language, language_id)
    if language is None:
        raise ResearchServiceError("language_not_found", "Language was not found.", 404)
    if display_name is not None:
        language.display_name = display_name
    if native_name is not None:
        language.native_name = native_name
    if is_active is not None:
        language.is_active = is_active
    _commit_or_raise(db, "language_update_failed")
    db.refresh(language)
    return language


def create_language_pair(
    db: Session,
    source_language_id: int,
    target_language_id: int,
    display_name: str | None = None,
) -> tuple[LanguagePair, int]:
    if source_language_id == target_language_id:
        raise ResearchServiceError(
            "same_source_target",
            "Source and target languages must differ.",
        )
    source = db.get(Language, source_language_id)
    target = db.get(Language, target_language_id)
    if source is None or target is None:
        raise ResearchServiceError(
            "language_not_found",
            "Source and target languages must both exist.",
            404,
        )
    if not source.is_active or not target.is_active:
        raise ResearchServiceError(
            "inactive_language",
            "Source and target languages must be active when creating a new pair.",
        )
    existing = db.scalar(
        select(LanguagePair).where(
            LanguagePair.source_language_id == source_language_id,
            LanguagePair.target_language_id == target_language_id,
        )
    )
    if existing is not None:
        raise ResearchServiceError(
            "language_pair_conflict",
            "That directional language pair already exists.",
            409,
        )
    pair = LanguagePair(
        source_language_id=source_language_id,
        target_language_id=target_language_id,
        display_name=(display_name or "").strip()
        or f"{source.display_name} → {target.display_name}",
        is_active=True,
    )
    db.add(pair)
    _commit_or_raise(db, "language_pair_create_failed")
    db.refresh(pair)
    _load_pair_relationships(db, pair)
    return pair, active_vocabulary_count(db, pair.id)


def update_language_pair(
    db: Session,
    language_pair_id: int,
    display_name: str | None = None,
    is_active: bool | None = None,
) -> tuple[LanguagePair, int]:
    pair = db.get(LanguagePair, language_pair_id)
    if pair is None:
        raise ResearchServiceError(
            "language_pair_not_found", "Language pair was not found.", 404
        )
    if display_name is not None:
        pair.display_name = display_name
    if is_active is not None:
        pair.is_active = is_active
    _commit_or_raise(db, "language_pair_update_failed")
    db.refresh(pair)
    _load_pair_relationships(db, pair)
    return pair, active_vocabulary_count(db, pair.id)


def list_vocabulary(
    db: Session,
    language_pair_id: int,
    active: bool | None = None,
    search: str | None = None,
    page: int = 1,
    page_size: int = 25,
) -> dict[str, Any]:
    _require_language_pair(db, language_pair_id)
    if page < 1:
        raise ResearchServiceError("invalid_page", "Page must be positive.")
    if page_size < 1 or page_size > MAX_PAGE_SIZE:
        raise ResearchServiceError(
            "invalid_page_size", f"Page size must be between 1 and {MAX_PAGE_SIZE}."
        )

    statement = select(VocabularyItem).where(
        VocabularyItem.language_pair_id == language_pair_id
    )
    statement = _apply_vocabulary_filters(statement, active=active, search=search)

    total_count = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    active_count = _vocabulary_status_count(db, language_pair_id, True, search)
    inactive_count = _vocabulary_status_count(db, language_pair_id, False, search)
    items = list(
        db.scalars(
            statement.order_by(VocabularyItem.id.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    return {
        "items": items,
        "page": page,
        "page_size": page_size,
        "total_count": total_count,
        "active_count": active_count,
        "inactive_count": inactive_count,
    }


def create_vocabulary_item(
    db: Session,
    language_pair_id: int,
    source_text: str,
    canonical_target_text: str,
) -> VocabularyItem:
    _require_language_pair(db, language_pair_id)
    _raise_if_active_duplicate(db, language_pair_id, source_text, canonical_target_text)
    item = VocabularyItem(
        language_pair_id=language_pair_id,
        source_text=source_text,
        canonical_target_text=canonical_target_text,
        is_active=True,
    )
    db.add(item)
    _commit_or_raise(db, "vocabulary_create_failed")
    db.refresh(item)
    return item


def update_vocabulary_item(
    db: Session,
    vocabulary_item_id: int,
    source_text: str | None = None,
    canonical_target_text: str | None = None,
    is_active: bool | None = None,
) -> VocabularyItem:
    item = db.get(VocabularyItem, vocabulary_item_id)
    if item is None:
        raise ResearchServiceError("vocabulary_not_found", "Vocabulary item was not found.", 404)
    next_source = item.source_text if source_text is None else source_text.strip()
    next_target = (
        item.canonical_target_text
        if canonical_target_text is None
        else canonical_target_text.strip()
    )
    next_active = item.is_active if is_active is None else is_active
    if not next_source:
        raise ResearchServiceError("empty_source_text", "Source text is required.")
    if not next_target:
        raise ResearchServiceError(
            "empty_canonical_target_text", "Canonical target text is required."
        )
    if next_active:
        duplicate = db.scalar(
            select(VocabularyItem).where(
                VocabularyItem.language_pair_id == item.language_pair_id,
                VocabularyItem.source_text == next_source,
                VocabularyItem.canonical_target_text == next_target,
                VocabularyItem.is_active.is_(True),
                VocabularyItem.id != item.id,
            )
        )
        if duplicate is not None:
            raise ResearchServiceError(
                "active_vocabulary_conflict",
                "An active duplicate already exists for this language pair.",
                409,
            )
    item.source_text = next_source
    item.canonical_target_text = next_target
    item.is_active = next_active
    _commit_or_raise(db, "vocabulary_update_failed")
    db.refresh(item)
    return item


def import_vocabulary(
    db: Session,
    language_pair_id: int,
    file_name: str,
    content: bytes,
    dry_run: bool,
    duplicate_policy: Literal["skip", "error"],
) -> VocabularyImportResponse:
    _require_language_pair(db, language_pair_id)
    rows, parse_errors = parse_import_content(file_name, content)
    validation_errors, preview_rows = validate_import_rows(
        db, language_pair_id, rows, duplicate_policy
    )
    errors = [*parse_errors, *validation_errors]
    blocking_errors = bool(errors)
    inserted_rows = 0
    skipped_duplicate_rows = sum(
        1 for row in preview_rows if row.action == "skip_duplicate"
    )

    if not dry_run and not blocking_errors:
        for row in preview_rows:
            if row.action == "skip_duplicate":
                continue
            db.add(
                VocabularyItem(
                    language_pair_id=language_pair_id,
                    source_text=row.source_text,
                    canonical_target_text=row.canonical_target_text,
                    is_active=row.is_active,
                )
            )
            inserted_rows += 1
        try:
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            raise ResearchServiceError(
                "import_conflict",
                "The import conflicted with existing vocabulary and inserted nothing.",
                409,
            ) from exc

    if dry_run or blocking_errors:
        db.rollback()

    error_row_numbers = {error.row_number for error in errors}
    return VocabularyImportResponse(
        language_pair_id=language_pair_id,
        file_name=file_name,
        dry_run=dry_run,
        total_rows=len(rows) + len([e for e in parse_errors if e.row_number > 0]),
        valid_rows=len(preview_rows),
        inserted_rows=inserted_rows,
        skipped_duplicate_rows=skipped_duplicate_rows,
        error_rows=len(error_row_numbers),
        errors=errors,
        preview_rows=preview_rows[:25],
    )


def parse_import_content(
    file_name: str, content: bytes
) -> tuple[list[ParsedImportRow], list[VocabularyImportError]]:
    if len(content) > MAX_IMPORT_BYTES:
        return [], [
            VocabularyImportError(
                row_number=0,
                field=None,
                error_code="file_too_large",
                message=f"Import file must be at most {MAX_IMPORT_BYTES} bytes.",
            )
        ]
    lower_name = file_name.lower()
    if lower_name.endswith(".csv"):
        return _parse_csv(content)
    if lower_name.endswith(".json"):
        return _parse_json(content)
    return [], [
        VocabularyImportError(
            row_number=0,
            field=None,
            error_code="unsupported_file_format",
            message="Only UTF-8 CSV and JSON files are supported.",
        )
    ]


def validate_import_rows(
    db: Session,
    language_pair_id: int,
    rows: list[ParsedImportRow],
    duplicate_policy: Literal["skip", "error"],
) -> tuple[list[VocabularyImportError], list[VocabularyImportPreviewRow]]:
    errors: list[VocabularyImportError] = []
    preview_rows: list[VocabularyImportPreviewRow] = []
    seen_in_file: set[tuple[str, str]] = set()

    for row in rows:
        key = (row.source_text, row.canonical_target_text)
        if key in seen_in_file:
            errors.append(
                VocabularyImportError(
                    row_number=row.row_number,
                    field=None,
                    error_code="duplicate_in_file",
                    message="Duplicate row appears more than once in this file.",
                )
            )
            continue
        seen_in_file.add(key)

        duplicate = _active_duplicate(
            db, language_pair_id, row.source_text, row.canonical_target_text
        )
        if duplicate is not None:
            if duplicate_policy == "error":
                errors.append(
                    VocabularyImportError(
                        row_number=row.row_number,
                        field=None,
                        error_code="duplicate_existing_active",
                        message="An active duplicate already exists.",
                    )
                )
            else:
                preview_rows.append(
                    VocabularyImportPreviewRow(
                        row_number=row.row_number,
                        source_text=row.source_text,
                        canonical_target_text=row.canonical_target_text,
                        is_active=row.is_active,
                        action="skip_duplicate",
                    )
                )
            continue

        preview_rows.append(
            VocabularyImportPreviewRow(
                row_number=row.row_number,
                source_text=row.source_text,
                canonical_target_text=row.canonical_target_text,
                is_active=row.is_active,
                action="insert",
            )
        )
    return errors, preview_rows


def _parse_csv(content: bytes) -> tuple[list[ParsedImportRow], list[VocabularyImportError]]:
    text = content.decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))
    required_headers = {"source_text", "canonical_target_text"}
    if not reader.fieldnames or not required_headers.issubset(set(reader.fieldnames)):
        return [], [
            VocabularyImportError(
                row_number=1,
                field=None,
                error_code="missing_required_headers",
                message="CSV must include source_text and canonical_target_text headers.",
            )
        ]
    rows: list[ParsedImportRow] = []
    errors: list[VocabularyImportError] = []
    for row_number, row in enumerate(reader, start=2):
        if not row or all(not (value or "").strip() for value in row.values()):
            continue
        _append_parsed_row(rows, errors, row_number, row)
        if len(rows) > MAX_IMPORT_ROWS:
            errors.append(
                VocabularyImportError(
                    row_number=row_number,
                    field=None,
                    error_code="too_many_rows",
                    message=f"Import files may contain at most {MAX_IMPORT_ROWS} rows.",
                )
            )
            break
    return rows, errors


def _parse_json(content: bytes) -> tuple[list[ParsedImportRow], list[VocabularyImportError]]:
    try:
        payload = json.loads(content.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return [], [
            VocabularyImportError(
                row_number=1,
                field=None,
                error_code="malformed_json",
                message="JSON import file could not be parsed.",
            )
        ]
    items = payload.get("items") if isinstance(payload, dict) else payload
    if not isinstance(items, list):
        return [], [
            VocabularyImportError(
                row_number=1,
                field=None,
                error_code="invalid_json_shape",
                message="JSON must be an array or an object with an items array.",
            )
        ]
    rows: list[ParsedImportRow] = []
    errors: list[VocabularyImportError] = []
    for index, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            errors.append(
                VocabularyImportError(
                    row_number=index,
                    field=None,
                    error_code="invalid_json_row",
                    message="Each JSON item must be an object.",
                )
            )
            continue
        _append_parsed_row(rows, errors, index, item)
        if len(rows) > MAX_IMPORT_ROWS:
            errors.append(
                VocabularyImportError(
                    row_number=index,
                    field=None,
                    error_code="too_many_rows",
                    message=f"Import files may contain at most {MAX_IMPORT_ROWS} rows.",
                )
            )
            break
    return rows, errors


def _append_parsed_row(
    rows: list[ParsedImportRow],
    errors: list[VocabularyImportError],
    row_number: int,
    row: dict[str, Any],
) -> None:
    source_text = str(row.get("source_text") or "").strip()
    target_text = str(row.get("canonical_target_text") or "").strip()
    if not source_text:
        errors.append(
            VocabularyImportError(
                row_number=row_number,
                field="source_text",
                error_code="empty_source_text",
                message="Source text is required.",
            )
        )
    if not target_text:
        errors.append(
            VocabularyImportError(
                row_number=row_number,
                field="canonical_target_text",
                error_code="empty_canonical_target_text",
                message="Canonical target text is required.",
            )
        )
    if not source_text or not target_text:
        return
    is_active_raw = row.get("is_active", True)
    is_active = (
        is_active_raw
        if isinstance(is_active_raw, bool)
        else str(is_active_raw).strip().lower() not in {"false", "0", "no"}
    )
    rows.append(
        ParsedImportRow(
            row_number=row_number,
            source_text=source_text,
            canonical_target_text=target_text,
            is_active=is_active,
        )
    )


def _apply_vocabulary_filters(
    statement: Select[tuple[VocabularyItem]],
    active: bool | None,
    search: str | None,
) -> Select[tuple[VocabularyItem]]:
    if active is not None:
        statement = statement.where(VocabularyItem.is_active.is_(active))
    normalized_search = (search or "").strip()
    if normalized_search:
        like = f"%{normalized_search}%"
        statement = statement.where(
            or_(
                VocabularyItem.source_text.like(like),
                VocabularyItem.canonical_target_text.like(like),
            )
        )
    return statement


def _vocabulary_status_count(
    db: Session, language_pair_id: int, active: bool, search: str | None
) -> int:
    statement = select(func.count(VocabularyItem.id)).where(
        VocabularyItem.language_pair_id == language_pair_id,
        VocabularyItem.is_active.is_(active),
    )
    normalized_search = (search or "").strip()
    if normalized_search:
        like = f"%{normalized_search}%"
        statement = statement.where(
            or_(
                VocabularyItem.source_text.like(like),
                VocabularyItem.canonical_target_text.like(like),
            )
        )
    return db.scalar(statement) or 0


def _require_language_pair(db: Session, language_pair_id: int) -> LanguagePair:
    pair = db.get(LanguagePair, language_pair_id)
    if pair is None:
        raise ResearchServiceError(
            "language_pair_not_found", "Language pair was not found.", 404
        )
    return pair


def _raise_if_active_duplicate(
    db: Session, language_pair_id: int, source_text: str, canonical_target_text: str
) -> None:
    if _active_duplicate(db, language_pair_id, source_text.strip(), canonical_target_text.strip()):
        raise ResearchServiceError(
            "active_vocabulary_conflict",
            "An active duplicate already exists for this language pair.",
            409,
        )


def _active_duplicate(
    db: Session, language_pair_id: int, source_text: str, canonical_target_text: str
) -> VocabularyItem | None:
    return db.scalar(
        select(VocabularyItem).where(
            VocabularyItem.language_pair_id == language_pair_id,
            VocabularyItem.source_text == source_text.strip(),
            VocabularyItem.canonical_target_text == canonical_target_text.strip(),
            VocabularyItem.is_active.is_(True),
        )
    )


def _load_pair_relationships(db: Session, pair: LanguagePair) -> None:
    db.scalar(
        select(LanguagePair)
        .options(
            selectinload(LanguagePair.source_language),
            selectinload(LanguagePair.target_language),
        )
        .where(LanguagePair.id == pair.id)
    )


def _commit_or_raise(db: Session, code: str) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ResearchServiceError(code, "Database constraint rejected the request.", 409) from exc
