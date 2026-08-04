from __future__ import annotations

import csv
from datetime import datetime, timedelta, timezone
from io import StringIO

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.database import get_db
from app.db.models import (
    CurveModel,
    CurveModelAttempt,
    DelayedRecallAttempt,
    Experiment,
    ExperimentTask,
    ExperimentTaskItem,
    Language,
    LanguagePair,
    LearningAttempt,
    Participant,
    TaskStatus,
    VocabularyItem,
)
from app.main import app
from app.services.research_exports import (
    DELAYED_RECALL_HEADERS,
    LEARNING_ATTEMPT_HEADERS,
    ExportFilter,
    delayed_recall_csv_export,
)
from app.services.research_management import ResearchServiceError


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


@pytest.fixture()
def client(db_session: Session) -> TestClient:
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


def test_delayed_recall_csv_headers_bom_content_type_and_privacy(
    client: TestClient, db_session: Session
) -> None:
    seeded = _seed_export_dataset(db_session)

    response = client.get("/api/research/exports/delayed-recall.csv")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert response.headers["content-disposition"].startswith(
        'attachment; filename="delayed_recall_export_'
    )
    assert response.content.startswith("\ufeff".encode("utf-8"))
    rows = _csv_rows(response)
    assert _csv_headers(response) == DELAYED_RECALL_HEADERS
    assert len(rows) == 2
    assert rows[0]["participant_code"] == "P-EXPORT1"
    assert rows[0]["source_text_snapshot"] == '猫, "quote"\nline'
    assert rows[0]["source_language_name"] == "日本語"
    assert rows[0]["target_language_name"] == "English"
    assert rows[0]["actual_retention_seconds"] == "75"
    assert rows[0]["planned_interval_seconds"] == "60"
    assert rows[0]["lateness_seconds"] == "15"
    assert rows[0]["is_correct"] == "true"
    assert rows[0]["is_valid_for_fitting"] == "true"
    assert rows[0]["curve_model_count_using_attempt"] == "1"
    assert rows[0]["attempted_at"] == "2026-08-03T00:01:15Z"
    assert rows[1]["response_time_ms"] == ""
    assert rows[1]["exclusion_reason"] == "late beyond export fixture"
    assert "canonical_target_text_snapshot" not in _csv_headers(response)
    assert seeded["canonical_target"] not in response.text


def test_delayed_recall_filters_and_valid_only_are_database_scoped(
    client: TestClient, db_session: Session
) -> None:
    seeded = _seed_export_dataset(db_session)

    participant_rows = _csv_rows(
        client.get(
            f"/api/research/exports/delayed-recall.csv?participant_id={seeded['participant_id']}"
        )
    )
    experiment_rows = _csv_rows(
        client.get(
            f"/api/research/exports/delayed-recall.csv?experiment_id={seeded['experiment_id']}"
        )
    )
    pair_rows = _csv_rows(
        client.get(
            f"/api/research/exports/delayed-recall.csv?language_pair_id={seeded['language_pair_id']}"
        )
    )
    valid_rows = _csv_rows(
        client.get("/api/research/exports/delayed-recall.csv?valid_only=true")
    )
    combined_rows = _csv_rows(
        client.get(
            "/api/research/exports/delayed-recall.csv"
            f"?participant_id={seeded['participant_id']}"
            f"&experiment_id={seeded['experiment_id']}"
            f"&language_pair_id={seeded['language_pair_id']}"
            "&valid_only=true"
        )
    )
    unknown_rows = _csv_rows(
        client.get("/api/research/exports/delayed-recall.csv?participant_id=99999")
    )

    assert len(participant_rows) == 2
    assert len(experiment_rows) == 2
    assert len(pair_rows) == 2
    assert len(valid_rows) == 1
    assert len(combined_rows) == 1
    assert unknown_rows == []


def test_delayed_recall_ordering_and_row_limit_error(
    client: TestClient, db_session: Session
) -> None:
    _seed_export_dataset(db_session)

    rows = _csv_rows(client.get("/api/research/exports/delayed-recall.csv"))

    assert [row["item_order"] for row in rows] == ["1", "2"]
    with pytest.raises(ResearchServiceError) as exc_info:
        delayed_recall_csv_export(db_session, ExportFilter(), row_limit=1)
    assert exc_info.value.code == "export_row_limit_exceeded"
    assert exc_info.value.status_code == 413


def test_learning_csv_headers_content_canonical_snapshot_and_filters(
    client: TestClient, db_session: Session
) -> None:
    seeded = _seed_export_dataset(db_session)

    response = client.get("/api/research/exports/learning-attempts.csv")
    rows = _csv_rows(response)
    filtered_rows = _csv_rows(
        client.get(
            "/api/research/exports/learning-attempts.csv"
            f"?participant_id={seeded['participant_id']}"
            f"&experiment_id={seeded['experiment_id']}"
            f"&language_pair_id={seeded['language_pair_id']}"
        )
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert response.headers["content-disposition"].startswith(
        'attachment; filename="learning_attempts_export_'
    )
    assert response.content.startswith("\ufeff".encode("utf-8"))
    assert _csv_headers(response) == LEARNING_ATTEMPT_HEADERS
    assert len(rows) == 2
    assert len(filtered_rows) == 2
    assert rows[0]["source_text_snapshot"] == '猫, "quote"\nline'
    assert rows[0]["canonical_target_text_snapshot"] == seeded["canonical_target"]
    assert rows[0]["user_answer"] == "cat"
    assert rows[0]["is_correct"] == "true"
    assert rows[0]["item_attempt_count_after_attempt_when_available"] == ""
    assert rows[0]["item_correct_count_current"] == "1"
    assert rows[0]["item_consecutive_correct_count_current"] == "1"
    assert rows[0]["item_is_mastered_current"] == "true"
    assert rows[0]["item_mastered_at"] == "2026-08-03T00:00:00Z"
    assert "actual_retention_seconds" not in _csv_headers(response)
    assert _csv_rows(
        client.get("/api/research/exports/learning-attempts.csv?language_pair_id=999")
    ) == []


def test_export_endpoints_do_not_modify_database(
    client: TestClient, db_session: Session
) -> None:
    _seed_export_dataset(db_session)
    before = _row_counts(db_session)

    assert client.get("/api/research/exports/delayed-recall.csv").status_code == 200
    assert client.get("/api/research/exports/learning-attempts.csv").status_code == 200

    assert _row_counts(db_session) == before


def _seed_export_dataset(db: Session) -> dict[str, int | str]:
    now = datetime(2026, 8, 3, tzinfo=timezone.utc)
    participant = Participant(
        participant_code="P-EXPORT1",
        display_name="Export Alias",
        created_at=now,
        updated_at=now,
    )
    source = Language(
        language_code="ja",
        display_name="日本語",
        native_name="日本語",
        created_at=now,
        updated_at=now,
    )
    target = Language(
        language_code="en",
        display_name="English",
        native_name="English",
        created_at=now,
        updated_at=now,
    )
    db.add_all([participant, source, target])
    db.flush()
    pair = LanguagePair(
        source_language_id=source.id,
        target_language_id=target.id,
        display_name="日本語 → English",
        created_at=now,
        updated_at=now,
    )
    db.add(pair)
    db.flush()
    experiment = Experiment(
        participant_id=participant.id,
        language_pair_id=pair.id,
        status="completed",
        task_count=1,
        items_per_task=2,
        random_seed=7,
        assignment_frozen_at=now,
        activated_at=now,
        completed_at=now + timedelta(minutes=10),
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
        activated_at=now,
        due_at=now + timedelta(seconds=60),
        testing_started_at=now + timedelta(seconds=70),
        completed_at=now + timedelta(seconds=90),
        created_at=now,
        updated_at=now,
    )
    db.add(task)
    db.flush()
    canonical_target = 'cat, "chat"\nline'
    attempts: list[DelayedRecallAttempt] = []
    for item_order, source_text, target_text, valid in [
        (1, '猫, "quote"\nline', canonical_target, True),
        (2, "café", "coffee", False),
    ]:
        vocabulary = VocabularyItem(
            language_pair_id=pair.id,
            source_text=source_text,
            canonical_target_text=target_text,
            created_at=now,
            updated_at=now,
        )
        db.add(vocabulary)
        db.flush()
        item = ExperimentTaskItem(
            experiment_id=experiment.id,
            experiment_task_id=task.id,
            vocabulary_item_id=vocabulary.id,
            item_order=item_order,
            source_text_snapshot=source_text,
            canonical_target_text_snapshot=target_text,
            attempt_count=1,
            correct_count=1 if item_order == 1 else 0,
            consecutive_correct_count=1 if item_order == 1 else 0,
            is_mastered=item_order == 1,
            mastered_at=now if item_order == 1 else None,
            last_attempted_at=now,
            anchor_at=now,
            scheduled_at=now + timedelta(seconds=60),
            activation_review_order=item_order,
            activation_confirmed_at=now,
            created_at=now,
            updated_at=now,
        )
        db.add(item)
        db.flush()
        db.add(
            LearningAttempt(
                experiment_id=experiment.id,
                experiment_task_id=task.id,
                experiment_task_item_id=item.id,
                user_answer="cat" if item_order == 1 else "wrong",
                normalized_answer="cat" if item_order == 1 else "wrong",
                is_correct=item_order == 1,
                response_time_ms=101 if item_order == 1 else None,
                attempted_at=now + timedelta(seconds=item_order),
            )
        )
        delayed = DelayedRecallAttempt(
            experiment_id=experiment.id,
            experiment_task_id=task.id,
            experiment_task_item_id=item.id,
            user_answer="cat" if item_order == 1 else "wrong",
            normalized_answer="cat" if item_order == 1 else "wrong",
            is_correct=item_order == 1,
            response_time_ms=201 if item_order == 1 else None,
            attempted_at=now + timedelta(seconds=75 + item_order - 1),
            actual_retention_seconds=75 + item_order - 1,
            planned_interval_seconds=60,
            lateness_seconds=15 + item_order - 1,
            is_valid_for_fitting=valid,
            exclusion_reason=None if valid else "late beyond export fixture",
            created_at=now,
        )
        db.add(delayed)
        db.flush()
        attempts.append(delayed)
    curve = CurveModel(
        participant_id=participant.id,
        language_pair_id=pair.id,
        trigger_experiment_id=experiment.id,
        version=1,
        model_name="Exponential-power personal forgetting curve",
        initial_retention_b=1.0,
        initial_retention_is_fixed=True,
        time_scale_T_seconds=600.0,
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
            delayed_recall_attempt_id=attempts[0].id,
            created_at=now,
        )
    )
    db.commit()
    return {
        "participant_id": participant.id,
        "experiment_id": experiment.id,
        "language_pair_id": pair.id,
        "canonical_target": canonical_target,
    }


def _csv_headers(response) -> list[str]:
    return response.content.decode("utf-8-sig").splitlines()[0].split(",")


def _csv_rows(response) -> list[dict[str, str]]:
    text = response.content.decode("utf-8-sig")
    return list(csv.DictReader(StringIO(text)))


def _row_counts(db: Session) -> dict[str, int]:
    return {
        "participants": db.scalar(select(func.count(Participant.id))) or 0,
        "experiments": db.scalar(select(func.count(Experiment.id))) or 0,
        "tasks": db.scalar(select(func.count(ExperimentTask.id))) or 0,
        "task_items": db.scalar(select(func.count(ExperimentTaskItem.id))) or 0,
        "learning_attempts": db.scalar(select(func.count(LearningAttempt.id))) or 0,
        "delayed_attempts": db.scalar(select(func.count(DelayedRecallAttempt.id))) or 0,
        "curve_models": db.scalar(select(func.count(CurveModel.id))) or 0,
        "curve_model_attempts": db.scalar(select(func.count(CurveModelAttempt.curve_model_id))) or 0,
    }
