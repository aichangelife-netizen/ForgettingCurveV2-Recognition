from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, inspect, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.database import get_db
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
from app.main import app
from app.services import curves as curve_service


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


def test_curve_migration_preserves_stage8_data_and_downgrades(tmp_path: Path) -> None:
    db_path = tmp_path / "curves.sqlite3"
    engine = create_engine(f"sqlite:///{db_path}")
    alembic_cfg = _alembic_config()

    with engine.begin() as connection:
        alembic_cfg.attributes["connection"] = connection
        command.upgrade(alembic_cfg, "20260803_0007")
        _insert_stage8_attempt(connection)
        command.upgrade(alembic_cfg, "head")

        inspector = inspect(connection)
        assert {
            "curve_models",
            "curve_model_attempts",
            "curve_observed_points",
        }.issubset(set(inspector.get_table_names()))
        assert connection.execute(sa.text("select count(*) from delayed_recall_attempts")).scalar() == 1
        assert connection.execute(sa.text("select user_answer from delayed_recall_attempts")).scalar() == "house"

        command.downgrade(alembic_cfg, "20260803_0007")
        tables = set(inspect(connection).get_table_names())
        assert "curve_models" not in tables
        assert "delayed_recall_attempts" in tables
        assert connection.execute(sa.text("select count(*) from delayed_recall_attempts")).scalar() == 1

    engine.dispose()


def test_curve_eligibility_reasons_for_insufficient_and_degenerate_data(
    client: TestClient, db_session: Session
) -> None:
    participant, pair = _seed_pair(db_session)
    few = _completed_experiment(db_session, participant, pair, [60, 120, 240, 480])
    all_correct_participant, all_correct_pair = _seed_pair(
        db_session,
        code="P-CURVE112",
        display_name="Correct",
        language_codes=("fr", "en"),
    )
    all_correct = _completed_experiment(
        db_session,
        all_correct_participant,
        all_correct_pair,
        [60, 120, 240, 480, 960],
        outcomes=[True, True, True, True, True],
        code_suffix="B",
    )
    db_session.commit()

    few_response = client.get(
        f"/api/participants/{participant.id}/experiments/{few.id}/curve-eligibility"
    )
    correct_response = client.get(
        f"/api/participants/{all_correct_participant.id}/experiments/{all_correct.id}/curve-eligibility"
    )

    assert few_response.status_code == 200
    assert few_response.json()["eligible"] is False
    assert few_response.json()["completed_time_point_count"] == 4
    assert "At least 5 completed time points" in " ".join(few_response.json()["reasons"])
    assert correct_response.status_code == 200
    assert correct_response.json()["eligible"] is False
    assert "incorrect observation" in " ".join(correct_response.json()["reasons"])


def test_incomplete_invalid_and_nonpositive_attempts_are_handled(
    client: TestClient, db_session: Session
) -> None:
    participant, pair = _seed_pair(db_session)
    incomplete = _completed_experiment(db_session, participant, pair, [60, 120, 240, 480, 960])
    first_attempt = db_session.scalar(
        select(DelayedRecallAttempt).where(
            DelayedRecallAttempt.experiment_id == incomplete.id
        )
    )
    db_session.delete(first_attempt)
    db_session.commit()

    incomplete_response = client.get(
        f"/api/participants/{participant.id}/experiments/{incomplete.id}/curve-eligibility"
    )
    assert incomplete_response.json()["eligible"] is False
    assert "complete delayed attempt set" in " ".join(incomplete_response.json()["reasons"])

    other_participant, other_pair = _seed_pair(db_session, code="P-CURVE222", language_codes=("fr", "en"))
    invalid = _completed_experiment(
        db_session,
        other_participant,
        other_pair,
        [60, 120, 240, 480, 960],
        items_per_task=2,
        outcomes=[True, True],
        invalid_second_item=True,
    )
    invalid_response = client.get(
        f"/api/participants/{other_participant.id}/experiments/{invalid.id}/curve-eligibility"
    )
    assert invalid_response.json()["eligible"] is False
    assert invalid_response.json()["valid_observation_count"] == 5
    assert "incorrect observation" in " ".join(invalid_response.json()["reasons"])

    third_participant, third_pair = _seed_pair(db_session, code="P-CURVE333", language_codes=("de", "en"))
    zero = _completed_experiment(db_session, third_participant, third_pair, [60, 120, 240, 480, 960])
    attempt = db_session.scalar(
        select(DelayedRecallAttempt).where(DelayedRecallAttempt.experiment_id == zero.id)
    )
    attempt.actual_retention_seconds = 0
    db_session.commit()
    zero_response = client.get(
        f"/api/participants/{third_participant.id}/experiments/{zero.id}/curve-eligibility"
    )
    assert zero_response.json()["eligible"] is False
    assert "non-positive actual retention" in " ".join(zero_response.json()["reasons"])


def test_eligible_fit_persists_model_membership_points_and_hides_answers(
    client: TestClient, db_session: Session
) -> None:
    participant, pair = _seed_pair(db_session)
    experiment = _completed_experiment(
        db_session,
        participant,
        pair,
        [60, 120, 240, 480, 960],
        outcomes=[True, True, False, True, False],
        actual_multiplier=2,
    )

    fit = client.post(
        f"/api/participants/{participant.id}/experiments/{experiment.id}/curve-fit"
    )
    repeated = client.post(
        f"/api/participants/{participant.id}/experiments/{experiment.id}/curve-fit"
    )
    detail = client.get(f"/api/participants/{participant.id}/curves/{fit.json()['id']}")

    assert fit.status_code == 200
    body = fit.json()
    assert repeated.status_code == 200
    assert repeated.json()["id"] == body["id"]
    assert body["version"] == 1
    assert body["formula"] == "R(t) = exp[-(t/T)^c]"
    assert body["initial_retention_b"] == 1
    assert body["initial_retention_is_fixed"] is True
    assert body["time_scale_T_seconds"] > 0
    assert body["shape_c"] > 0
    assert body["converged"] is True
    assert body["valid_observation_count"] == 5
    assert body["completed_time_point_count"] == 5
    assert len(body["observed_points"]) == 5
    assert db_session.scalar(select(func.count(CurveModelAttempt.curve_model_id))) == 5
    assert db_session.scalar(select(func.count(CurveObservedPoint.id))) == 5
    first_point = db_session.scalar(
        select(CurveObservedPoint).order_by(CurveObservedPoint.point_order)
    )
    expected = curve_service.predict_retention(
        first_point.representative_actual_retention_seconds,
        body["time_scale_T_seconds"],
        body["shape_c"],
    )
    assert first_point.predicted_retention_rate == pytest.approx(expected)
    assert detail.status_code == 200
    assert "user_answer" not in detail.text
    assert "canonical" not in detail.text
    assert "is_correct" not in detail.text
    assert "target-" not in detail.text


def test_versions_latest_and_scope_by_participant_and_directional_pair(
    client: TestClient, db_session: Session
) -> None:
    participant, pair = _seed_pair(db_session)
    first = _completed_experiment(db_session, participant, pair, [60, 120, 240, 480, 960])
    assert client.post(
        f"/api/participants/{participant.id}/experiments/{first.id}/curve-fit"
    ).json()["version"] == 1
    second = _completed_experiment(
        db_session,
        participant,
        pair,
        [1920],
        outcomes=[False],
        code_suffix="B",
        completed_offset_days=1,
    )
    version_two = client.post(
        f"/api/participants/{participant.id}/experiments/{second.id}/curve-fit"
    )
    assert version_two.status_code == 200
    assert version_two.json()["version"] == 2

    other_participant, same_pair = _seed_pair(db_session, code="P-CURVE444")
    other_experiment = _completed_experiment(db_session, other_participant, same_pair, [60, 120, 240, 480, 960])
    other_curve = client.post(
        f"/api/participants/{other_participant.id}/experiments/{other_experiment.id}/curve-fit"
    )
    assert other_curve.json()["version"] == 1

    reverse_participant, reverse_pair = _seed_pair(
        db_session,
        code="P-CURVE555",
        display_name="Reverse",
        language_codes=("en", "ja"),
    )
    reverse_experiment = _completed_experiment(db_session, reverse_participant, reverse_pair, [60, 120, 240, 480, 960])
    reverse_curve = client.post(
        f"/api/participants/{reverse_participant.id}/experiments/{reverse_experiment.id}/curve-fit"
    )
    assert reverse_curve.json()["language_pair"]["display_name"] == "English to Japanese"

    latest = client.get(
        f"/api/participants/{participant.id}/curves/latest?language_pair_id={pair.id}"
    )
    list_response = client.get(f"/api/participants/{participant.id}/curves")

    assert latest.json()["version"] == 2
    assert [curve["version"] for curve in list_response.json()[:2]] == [2, 1]
    assert client.get(f"/api/participants/{other_participant.id}/curves/{version_two.json()['id']}").status_code == 403


def test_incomplete_experiment_and_optimizer_failures_create_no_rows(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    participant, pair = _seed_pair(db_session)
    experiment = _completed_experiment(db_session, participant, pair, [60, 120, 240, 480, 960])
    experiment.status = "active"
    db_session.commit()
    incomplete = client.post(
        f"/api/participants/{participant.id}/experiments/{experiment.id}/curve-fit"
    )
    assert incomplete.status_code == 409
    assert incomplete.json()["error"]["code"] == "experiment_not_completed"

    experiment.status = "completed"
    db_session.commit()
    monkeypatch.setattr(
        curve_service,
        "fit_exponential_power",
        lambda observations: curve_service.FitResult(
            time_scale_T_seconds=float("nan"),
            shape_c=1.0,
            negative_log_likelihood=1.0,
            converged=True,
        ),
    )
    invalid = client.post(
        f"/api/participants/{participant.id}/experiments/{experiment.id}/curve-fit"
    )
    assert invalid.status_code == 409
    assert invalid.json()["error"]["code"] == "curve_fit_invalid_result"
    assert db_session.scalar(select(func.count(CurveModel.id))) == 0


def _seed_pair(
    db: Session,
    code: str = "P-CURVE111",
    display_name: str = "Hao",
    language_codes: tuple[str, str] = ("ja", "en"),
) -> tuple[Participant, LanguagePair]:
    participant = Participant(participant_code=code, display_name=display_name)
    db.add(participant)
    db.commit()
    source = _get_or_create_language(db, language_codes[0])
    target = _get_or_create_language(db, language_codes[1])
    pair = db.scalar(
        select(LanguagePair).where(
            LanguagePair.source_language_id == source.id,
            LanguagePair.target_language_id == target.id,
        )
    )
    if pair is None:
        pair = LanguagePair(
            source_language_id=source.id,
            target_language_id=target.id,
            display_name=f"{source.display_name} to {target.display_name}",
            is_active=True,
        )
        db.add(pair)
        db.commit()
    return participant, pair


def _get_or_create_language(db: Session, code: str) -> Language:
    existing = db.scalar(select(Language).where(Language.language_code == code))
    if existing is not None:
        return existing
    language = Language(
        language_code=code,
        display_name=_language_name(code),
        native_name=_language_name(code),
        is_active=True,
    )
    db.add(language)
    db.commit()
    return language


def _completed_experiment(
    db: Session,
    participant: Participant,
    pair: LanguagePair,
    intervals: list[int],
    outcomes: list[bool] | None = None,
    items_per_task: int = 1,
    invalid_second_item: bool = False,
    actual_multiplier: int = 1,
    code_suffix: str = "A",
    completed_offset_days: int = 0,
) -> Experiment:
    outcomes = outcomes or [True, False, True, False, True]
    now = datetime(2026, 8, 3, tzinfo=timezone.utc) + timedelta(days=completed_offset_days)
    experiment = Experiment(
        participant_id=participant.id,
        language_pair_id=pair.id,
        status="completed",
        task_count=len(intervals),
        items_per_task=items_per_task,
        random_seed=42,
        assignment_frozen_at=now,
        activated_at=now,
        completed_at=now + timedelta(minutes=10),
        created_at=now,
        updated_at=now,
    )
    db.add(experiment)
    db.flush()
    vocabulary_counter = 1
    for task_order, interval in enumerate(intervals, start=1):
        task = ExperimentTask(
            experiment_id=experiment.id,
            task_order=task_order,
            interval_seconds=interval,
            status=TaskStatus.COMPLETED.value,
            completed_at=now + timedelta(minutes=task_order),
            created_at=now,
            updated_at=now,
        )
        db.add(task)
        db.flush()
        for item_order in range(1, items_per_task + 1):
            vocab = VocabularyItem(
                language_pair_id=pair.id,
                source_text=f"source-{participant.id}-{code_suffix}-{task_order}-{item_order}",
                canonical_target_text=f"target-{participant.id}-{code_suffix}-{task_order}-{item_order}",
                is_active=True,
            )
            db.add(vocab)
            db.flush()
            item = ExperimentTaskItem(
                experiment_id=experiment.id,
                experiment_task_id=task.id,
                vocabulary_item_id=vocab.id,
                item_order=item_order,
                source_text_snapshot=vocab.source_text,
                canonical_target_text_snapshot=vocab.canonical_target_text,
                attempt_count=2,
                correct_count=2,
                consecutive_correct_count=2,
                is_mastered=True,
                mastered_at=now,
                anchor_at=now,
                scheduled_at=now + timedelta(seconds=interval),
                activation_review_order=item_order,
                activation_confirmed_at=now,
                created_at=now,
                updated_at=now,
            )
            db.add(item)
            db.flush()
            outcome = outcomes[(task_order - 1) % len(outcomes)]
            valid = not (invalid_second_item and item_order == 2)
            db.add(
                DelayedRecallAttempt(
                    experiment_id=experiment.id,
                    experiment_task_id=task.id,
                    experiment_task_item_id=item.id,
                    user_answer="answer",
                    normalized_answer="answer",
                    is_correct=outcome,
                    response_time_ms=100,
                    attempted_at=now + timedelta(seconds=interval * actual_multiplier),
                    actual_retention_seconds=interval * actual_multiplier,
                    planned_interval_seconds=interval,
                    lateness_seconds=max(0, interval * actual_multiplier - interval),
                    is_valid_for_fitting=valid,
                    exclusion_reason=None if valid else "manual exclusion",
                    created_at=now,
                )
            )
            vocabulary_counter += 1
    db.commit()
    return experiment


def _language_name(code: str) -> str:
    return {
        "ja": "Japanese",
        "en": "English",
        "fr": "French",
        "de": "German",
    }.get(code, code)


def _insert_stage8_attempt(connection) -> None:
    now = "2026-08-02T00:00:00Z"
    connection.execute(sa.text("insert into participants (id, participant_code, display_name, created_at, updated_at) values (1, 'P-ABCDEFGH', 'Hao', :now, :now)"), {"now": now})
    connection.execute(sa.text("insert into languages (id, language_code, display_name, native_name, is_active, created_at, updated_at) values (1, 'ja', 'Japanese', 'Japanese', 1, :now, :now), (2, 'en', 'English', 'English', 1, :now, :now)"), {"now": now})
    connection.execute(sa.text("insert into language_pairs (id, source_language_id, target_language_id, display_name, is_active, created_at, updated_at) values (1, 1, 2, 'Japanese to English', 1, :now, :now)"), {"now": now})
    connection.execute(sa.text("insert into vocabulary_items (id, language_pair_id, source_text, canonical_target_text, is_active, created_at, updated_at) values (1, 1, '家', 'house', 1, :now, :now)"), {"now": now})
    connection.execute(sa.text("insert into experiments (id, participant_id, language_pair_id, status, task_count, items_per_task, random_seed, assignment_frozen_at, activated_at, completed_at, cancelled_at, created_at, updated_at) values (1, 1, 1, 'completed', 1, 1, 11, :now, :now, :now, null, :now, :now)"), {"now": now})
    connection.execute(sa.text("insert into experiment_tasks (id, experiment_id, task_order, interval_seconds, status, started_at, activation_review_started_at, study_completed_at, mastery_check_started_at, activated_at, due_at, testing_started_at, completed_at, created_at, updated_at) values (1, 1, 1, 60, 'completed', :now, :now, :now, :now, :now, :now, :now, :now, :now, :now)"), {"now": now})
    connection.execute(sa.text("insert into experiment_task_items (id, experiment_id, experiment_task_id, vocabulary_item_id, item_order, source_text_snapshot, canonical_target_text_snapshot, attempt_count, correct_count, consecutive_correct_count, is_mastered, mastered_at, last_attempted_at, anchor_at, scheduled_at, activation_review_order, activation_confirmed_at, created_at, updated_at) values (1, 1, 1, 1, 1, '家', 'house', 2, 2, 2, 1, :now, :now, :now, :now, 1, :now, :now, :now)"), {"now": now})
    connection.execute(sa.text("insert into delayed_recall_attempts (id, experiment_id, experiment_task_id, experiment_task_item_id, user_answer, normalized_answer, is_correct, response_time_ms, attempted_at, actual_retention_seconds, planned_interval_seconds, lateness_seconds, is_valid_for_fitting, exclusion_reason, created_at) values (1, 1, 1, 1, 'house', 'house', 1, 100, :now, 60, 60, 0, 1, null, :now)"), {"now": now})


def _alembic_config() -> Config:
    backend_dir = Path(__file__).resolve().parents[1]
    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    return alembic_cfg
