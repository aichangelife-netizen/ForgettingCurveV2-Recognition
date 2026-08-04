from __future__ import annotations

import csv
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.models import (
    CurveModel,
    CurveModelAttempt,
    CurveObservedPoint,
    DelayedRecallAttempt,
    Experiment,
    ExperimentTask,
    ExperimentTaskItem,
    Language,
    LanguagePair,
    Participant,
    TaskStatus,
    VocabularyItem,
)
from app.scripts.official_experiment_data import (
    OFFICIAL_PAIRS,
    TARGET_ACTIVE_VOCABULARY,
    OfficialDataError,
    deactivate_stage9_smoke_pair,
    find_stage9_smoke_pair,
    populate_official_vocabulary,
    prepare_official_experiment_data,
    read_candidate_csv,
    resolve_pair_by_codes,
)
from app.services.languages import active_vocabulary_count, list_language_pairs


@pytest.fixture()
def db_session() -> Session:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_smoke_cleanup_deactivates_only_stage9_pair_and_preserves_history(
    db_session: Session,
) -> None:
    _seed_official_pairs(db_session)
    official_ja = resolve_pair_by_codes(db_session, "ja", "en")
    smoke = _seed_stage9_smoke_history(db_session)

    first = deactivate_stage9_smoke_pair(db_session)
    second = deactivate_stage9_smoke_pair(db_session)

    assert first.pair_id == smoke.id
    assert first.status == "deactivated"
    assert second.status == "already_inactive"
    assert db_session.get(LanguagePair, smoke.id).is_active is False
    assert db_session.get(LanguagePair, official_ja.id).is_active is True
    assert db_session.scalar(select(Experiment).where(Experiment.language_pair_id == smoke.id))
    assert db_session.scalar(select(CurveModel).where(CurveModel.language_pair_id == smoke.id))
    active_pair_names = {pair.display_name for pair, _ in list_language_pairs(db_session, active=True)}
    assert "Stage9 Japanese to English" not in active_pair_names


def test_population_reaches_100_preserves_existing_and_is_idempotent(
    db_session: Session, tmp_path: Path
) -> None:
    pairs = _seed_official_pairs(db_session)
    smoke = _seed_stage9_smoke_history(db_session)
    existing_item = VocabularyItem(
        language_pair_id=pairs[("fr", "en")].id,
        source_text="déjà",
        canonical_target_text="already",
        is_active=True,
    )
    db_session.add(existing_item)
    db_session.commit()
    _write_candidate_files(tmp_path)

    first = prepare_official_experiment_data(db_session, tmp_path)
    second = prepare_official_experiment_data(db_session, tmp_path)

    assert first.smoke.status == "deactivated"
    assert all(item.active_count_after == TARGET_ACTIVE_VOCABULARY for item in first.vocabulary)
    assert sum(item.inserted_count for item in first.vocabulary) == (6 * 100) - 1
    assert all(item.inserted_count == 0 for item in second.vocabulary)
    assert second.smoke.status == "already_inactive"
    assert db_session.get(VocabularyItem, existing_item.id).is_active is True
    for source_code, target_code, _label, _file_name in OFFICIAL_PAIRS:
        pair = resolve_pair_by_codes(db_session, source_code, target_code)
        assert pair is not None
        assert active_vocabulary_count(db_session, pair.id) == TARGET_ACTIVE_VOCABULARY
    assert active_vocabulary_count(db_session, smoke.id) == 1


def test_population_detects_duplicate_candidates_and_overfull_pairs(
    db_session: Session, tmp_path: Path
) -> None:
    pairs = _seed_official_pairs(db_session)
    _seed_stage9_smoke_history(db_session)
    _write_candidate_files(tmp_path)
    french_file = tmp_path / "french_english_100.csv"
    with french_file.open("a", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["source-0", "target-0"])

    with pytest.raises(OfficialDataError, match="duplicate candidate"):
        populate_official_vocabulary(db_session, tmp_path)

    _write_candidate_files(tmp_path)
    for index in range(101):
        db_session.add(
            VocabularyItem(
                language_pair_id=pairs[("de", "en")].id,
                source_text=f"overfull-{index}",
                canonical_target_text=f"overfull target {index}",
                is_active=True,
            )
        )
    db_session.commit()
    with pytest.raises(OfficialDataError, match="above the target"):
        populate_official_vocabulary(db_session, tmp_path)


def test_population_resolves_pairs_by_codes_not_ids_and_preserves_unicode(
    db_session: Session, tmp_path: Path
) -> None:
    _seed_official_pairs(db_session, start_id_noise=True)
    _seed_stage9_smoke_history(db_session)
    _write_candidate_files(tmp_path, first_source="éclair")

    populate_official_vocabulary(db_session, tmp_path)
    french = resolve_pair_by_codes(db_session, "fr", "en")

    assert french is not None
    assert french.id != 1
    assert db_session.scalar(
        select(VocabularyItem).where(
            VocabularyItem.language_pair_id == french.id,
            VocabularyItem.source_text == "éclair",
            VocabularyItem.canonical_target_text == "target-0",
            VocabularyItem.is_active.is_(True),
        )
    )
    assert read_candidate_csv(tmp_path / "french_english_100.csv")[0][0][0] == "éclair"


def _seed_official_pairs(
    db: Session, start_id_noise: bool = False
) -> dict[tuple[str, str], LanguagePair]:
    if start_id_noise:
        noise_source = Language(language_code="it", display_name="Italian", native_name="Italiano")
        noise_target = Language(language_code="en-GB", display_name="British English", native_name="English")
        db.add_all([noise_source, noise_target])
        db.flush()
        db.add(
            LanguagePair(
                source_language_id=noise_source.id,
                target_language_id=noise_target.id,
                display_name="Noise Pair",
            )
        )
        db.flush()
    languages: dict[str, Language] = {}
    for code, display, native in [
        ("en", "English", "English"),
        ("fr", "French", "Français"),
        ("de", "German", "Deutsch"),
        ("ja", "Japanese", "日本語"),
        ("ko", "Korean", "한국어"),
        ("zh-CN", "Simplified Chinese", "简体中文"),
        ("es", "Spanish", "Español"),
    ]:
        language = Language(language_code=code, display_name=display, native_name=native)
        db.add(language)
        db.flush()
        languages[language.language_code] = language
    pairs: dict[tuple[str, str], LanguagePair] = {}
    for source_code, target_code, label, _file_name in OFFICIAL_PAIRS:
        pair = LanguagePair(
            source_language_id=languages[source_code].id,
            target_language_id=languages[target_code].id,
            display_name=label.replace("→", "to"),
            is_active=True,
        )
        db.add(pair)
        db.flush()
        pairs[(source_code, target_code)] = pair
    db.commit()
    return pairs


def _seed_stage9_smoke_history(db: Session) -> LanguagePair:
    now = datetime(2026, 8, 3, tzinfo=timezone.utc)
    source = Language(
        language_code="stage9-JA-test",
        display_name="Stage9 Japanese",
        native_name="Stage9 Japanese",
    )
    target = Language(
        language_code="stage9-EN-test",
        display_name="Stage9 English",
        native_name="Stage9 English",
    )
    participant = Participant(participant_code="P-STG9SMK33", display_name="Stage 9 Smoke")
    db.add_all([source, target, participant])
    db.flush()
    pair = LanguagePair(
        source_language_id=source.id,
        target_language_id=target.id,
        display_name="Stage9 Japanese to English",
        is_active=True,
    )
    db.add(pair)
    db.flush()
    vocabulary = VocabularyItem(
        language_pair_id=pair.id,
        source_text="smoke-source",
        canonical_target_text="smoke-answer",
    )
    db.add(vocabulary)
    db.flush()
    experiment = Experiment(
        participant_id=participant.id,
        language_pair_id=pair.id,
        status="completed",
        task_count=1,
        items_per_task=1,
        random_seed=9,
        assignment_frozen_at=now,
        completed_at=now,
        created_at=now,
        updated_at=now,
    )
    db.add(experiment)
    db.flush()
    task = ExperimentTask(
        experiment_id=experiment.id,
        task_order=1,
        interval_seconds=60,
        status=TaskStatus.COMPLETED.value,
        completed_at=now,
        created_at=now,
        updated_at=now,
    )
    db.add(task)
    db.flush()
    task_item = ExperimentTaskItem(
        experiment_id=experiment.id,
        experiment_task_id=task.id,
        vocabulary_item_id=vocabulary.id,
        item_order=1,
        source_text_snapshot="smoke-source",
        canonical_target_text_snapshot="smoke-answer",
        attempt_count=1,
        correct_count=1,
        consecutive_correct_count=1,
        is_mastered=True,
        mastered_at=now,
        anchor_at=now,
        scheduled_at=now + timedelta(seconds=60),
        activation_review_order=1,
        activation_confirmed_at=now,
        created_at=now,
        updated_at=now,
    )
    db.add(task_item)
    db.flush()
    attempt = DelayedRecallAttempt(
        experiment_id=experiment.id,
        experiment_task_id=task.id,
        experiment_task_item_id=task_item.id,
        user_answer="smoke-answer",
        normalized_answer="smoke-answer",
        is_correct=True,
        response_time_ms=100,
        attempted_at=now + timedelta(seconds=90),
        actual_retention_seconds=90,
        planned_interval_seconds=60,
        lateness_seconds=30,
        is_valid_for_fitting=True,
        created_at=now,
    )
    db.add(attempt)
    db.flush()
    curve = CurveModel(
        participant_id=participant.id,
        language_pair_id=pair.id,
        trigger_experiment_id=experiment.id,
        version=1,
        model_name="Exponential-power personal forgetting curve",
        initial_retention_b=1.0,
        initial_retention_is_fixed=True,
        time_scale_T_seconds=100.0,
        shape_c=1.0,
        valid_observation_count=1,
        completed_time_point_count=1,
        distinct_planned_interval_count=1,
        negative_log_likelihood=0.1,
        converged=True,
        optimizer_name="test",
        fitted_at=now,
        created_at=now,
    )
    db.add(curve)
    db.flush()
    db.add(
        CurveModelAttempt(
            curve_model_id=curve.id,
            delayed_recall_attempt_id=attempt.id,
            created_at=now,
        )
    )
    db.add(
        CurveObservedPoint(
            curve_model_id=curve.id,
            point_order=1,
            planned_interval_seconds=60,
            representative_actual_retention_seconds=90,
            minimum_actual_retention_seconds=90,
            maximum_actual_retention_seconds=90,
            correct_count=1,
            total_count=1,
            observed_retention_rate=1.0,
            predicted_retention_rate=0.5,
            created_at=now,
        )
    )
    db.commit()
    assert find_stage9_smoke_pair(db).id == pair.id
    return pair


def _write_candidate_files(
    directory: Path, first_source: str = "source-0"
) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    for _source_code, _target_code, _label, file_name in OFFICIAL_PAIRS:
        with (directory / file_name).open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["source_text", "canonical_target_text"])
            for index in range(TARGET_ACTIVE_VOCABULARY):
                source = first_source if file_name == "french_english_100.csv" and index == 0 else f"source-{index}"
                writer.writerow([source, f"target-{index}"])
