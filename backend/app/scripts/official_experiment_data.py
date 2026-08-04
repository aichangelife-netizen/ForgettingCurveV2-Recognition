from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.db.models import (
    CurveModel,
    Experiment,
    Language,
    LanguagePair,
    Participant,
    VocabularyItem,
    normalize_language_code,
)
from app.services.languages import active_vocabulary_count

TARGET_ACTIVE_VOCABULARY = 100
VOCABULARY_DIR = Path(__file__).resolve().parents[2] / "data" / "vocabulary"

OFFICIAL_PAIRS = [
    ("fr", "en", "French → English", "french_english_100.csv"),
    ("de", "en", "German → English", "german_english_100.csv"),
    ("ja", "en", "Japanese → English", "japanese_english_100.csv"),
    ("ko", "en", "Korean → English", "korean_english_100.csv"),
    ("zh-CN", "en", "Simplified Chinese → English", "simplified_chinese_english_100.csv"),
    ("es", "en", "Spanish → English", "spanish_english_100.csv"),
]


class OfficialDataError(Exception):
    pass


@dataclass(frozen=True)
class SmokeCleanupReport:
    pair_id: int | None
    stored_display_name: str | None
    was_active: bool
    is_active_after: bool | None
    active_vocabulary_count: int
    status: str


@dataclass(frozen=True)
class VocabularyPopulationReport:
    pair_id: int
    pair: str
    stored_display_name: str
    active_count_before: int
    candidate_row_count: int
    existing_candidate_count: int
    duplicate_candidate_count: int
    inserted_count: int
    active_count_after: int
    status: str


@dataclass(frozen=True)
class PreparationReport:
    smoke: SmokeCleanupReport
    vocabulary: list[VocabularyPopulationReport]


def prepare_official_experiment_data(
    db: Session, vocabulary_dir: Path = VOCABULARY_DIR
) -> PreparationReport:
    smoke_report = deactivate_stage9_smoke_pair(db)
    vocabulary_reports = populate_official_vocabulary(db, vocabulary_dir)
    return PreparationReport(smoke=smoke_report, vocabulary=vocabulary_reports)


def deactivate_stage9_smoke_pair(db: Session) -> SmokeCleanupReport:
    pair = find_stage9_smoke_pair(db)
    if pair is None:
        return SmokeCleanupReport(
            pair_id=None,
            stored_display_name=None,
            was_active=False,
            is_active_after=None,
            active_vocabulary_count=0,
            status="not_found",
        )
    before_active = pair.is_active
    active_count = active_vocabulary_count(db, pair.id)
    if pair.is_active:
        pair.is_active = False
        db.commit()
        db.refresh(pair)
        status = "deactivated"
    else:
        db.rollback()
        status = "already_inactive"
    return SmokeCleanupReport(
        pair_id=pair.id,
        stored_display_name=pair.display_name,
        was_active=before_active,
        is_active_after=pair.is_active,
        active_vocabulary_count=active_count,
        status=status,
    )


def populate_official_vocabulary(
    db: Session, vocabulary_dir: Path = VOCABULARY_DIR
) -> list[VocabularyPopulationReport]:
    reports: list[VocabularyPopulationReport] = []
    for source_code, target_code, label, file_name in OFFICIAL_PAIRS:
        pair = resolve_pair_by_codes(db, source_code, target_code)
        if pair is None:
            raise OfficialDataError(f"Official language pair {label} was not found.")
        if not pair.is_active:
            raise OfficialDataError(f"Official language pair {label} is inactive.")

        before_count = active_vocabulary_count(db, pair.id)
        if before_count > TARGET_ACTIVE_VOCABULARY:
            raise OfficialDataError(
                f"{label} has {before_count} active items, above the target of {TARGET_ACTIVE_VOCABULARY}."
            )

        candidates, duplicate_count = read_candidate_csv(vocabulary_dir / file_name)
        active_keys = active_vocabulary_keys(db, pair.id)
        existing_candidate_count = sum(1 for candidate in candidates if candidate in active_keys)
        inserted_count = 0

        try:
            for source_text, canonical_target_text in candidates:
                if before_count + inserted_count >= TARGET_ACTIVE_VOCABULARY:
                    break
                if (source_text, canonical_target_text) in active_keys:
                    continue
                db.add(
                    VocabularyItem(
                        language_pair_id=pair.id,
                        source_text=source_text,
                        canonical_target_text=canonical_target_text,
                        is_active=True,
                    )
                )
                active_keys.add((source_text, canonical_target_text))
                inserted_count += 1
            db.commit()
        except Exception:
            db.rollback()
            raise

        after_count = active_vocabulary_count(db, pair.id)
        if after_count != TARGET_ACTIVE_VOCABULARY:
            raise OfficialDataError(
                f"{label} ended with {after_count} active items instead of {TARGET_ACTIVE_VOCABULARY}."
            )
        reports.append(
            VocabularyPopulationReport(
                pair_id=pair.id,
                pair=label,
                stored_display_name=pair.display_name,
                active_count_before=before_count,
                candidate_row_count=len(candidates),
                existing_candidate_count=existing_candidate_count,
                duplicate_candidate_count=duplicate_count,
                inserted_count=inserted_count,
                active_count_after=after_count,
                status="ready" if inserted_count == 0 else "populated",
            )
        )
    return reports


def find_stage9_smoke_pair(db: Session) -> LanguagePair | None:
    return db.scalar(
        select(LanguagePair)
        .options(
            selectinload(LanguagePair.source_language),
            selectinload(LanguagePair.target_language),
        )
        .where(
            LanguagePair.display_name == "Stage9 Japanese to English",
            LanguagePair.source_language.has(Language.language_code.like("stage9-JA-%")),
            LanguagePair.target_language.has(Language.language_code.like("stage9-EN-%")),
            LanguagePair.id.in_(select(Experiment.language_pair_id)),
            LanguagePair.id.in_(select(CurveModel.language_pair_id)),
        )
    )


def resolve_pair_by_codes(
    db: Session, source_code: str, target_code: str
) -> LanguagePair | None:
    source = db.scalar(
        select(Language).where(
            Language.language_code == normalize_language_code(source_code)
        )
    )
    target = db.scalar(
        select(Language).where(
            Language.language_code == normalize_language_code(target_code)
        )
    )
    if source is None or target is None:
        return None
    return db.scalar(
        select(LanguagePair)
        .options(
            selectinload(LanguagePair.source_language),
            selectinload(LanguagePair.target_language),
        )
        .where(
            LanguagePair.source_language_id == source.id,
            LanguagePair.target_language_id == target.id,
        )
    )


def read_candidate_csv(path: Path) -> tuple[list[tuple[str, str]], int]:
    if not path.exists():
        raise OfficialDataError(f"Vocabulary CSV is missing: {path}")
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != ["source_text", "canonical_target_text"]:
            raise OfficialDataError(
                f"{path.name} must use source_text,canonical_target_text headers."
            )
        candidates: list[tuple[str, str]] = []
        seen: set[tuple[str, str]] = set()
        duplicate_count = 0
        for row_number, row in enumerate(reader, start=2):
            source_text = (row.get("source_text") or "").strip()
            canonical_target_text = (row.get("canonical_target_text") or "").strip()
            if not source_text or not canonical_target_text:
                raise OfficialDataError(f"{path.name} has an empty field on row {row_number}.")
            key = (source_text, canonical_target_text)
            if key in seen:
                duplicate_count += 1
                continue
            seen.add(key)
            candidates.append(key)
    if duplicate_count:
        raise OfficialDataError(
            f"{path.name} contains {duplicate_count} duplicate candidate row(s)."
        )
    if len(candidates) < TARGET_ACTIVE_VOCABULARY:
        raise OfficialDataError(
            f"{path.name} has only {len(candidates)} candidates; {TARGET_ACTIVE_VOCABULARY} are required."
        )
    return candidates, duplicate_count


def active_vocabulary_keys(db: Session, language_pair_id: int) -> set[tuple[str, str]]:
    rows = db.execute(
        select(VocabularyItem.source_text, VocabularyItem.canonical_target_text).where(
            VocabularyItem.language_pair_id == language_pair_id,
            VocabularyItem.is_active.is_(True),
        )
    )
    return {(source, target) for source, target in rows}


def pair_count_rows(db: Session) -> list[dict[str, object]]:
    rows = db.execute(
        select(
            LanguagePair.id,
            LanguagePair.display_name,
            Language.language_code,
            Language.display_name,
            LanguagePair.is_active,
        )
    )
    # Kept for import stability; the command uses a richer explicit query.
    return [dict(row._mapping) for row in rows]


def historical_stage9_counts(db: Session, pair_id: int) -> dict[str, int]:
    participant_ids = select(Experiment.participant_id).where(
        Experiment.language_pair_id == pair_id
    )
    return {
        "participants": db.scalar(
            select(func.count(Participant.id)).where(Participant.id.in_(participant_ids))
        )
        or 0,
        "experiments": db.scalar(
            select(func.count(Experiment.id)).where(Experiment.language_pair_id == pair_id)
        )
        or 0,
        "curves": db.scalar(
            select(func.count(CurveModel.id)).where(CurveModel.language_pair_id == pair_id)
        )
        or 0,
    }
