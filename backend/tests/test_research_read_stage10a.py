from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.database import get_db
from app.db.models import (
    CurveModel,
    CurveObservedPoint,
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


def test_participant_list_search_pagination_counts_and_latest_curve(
    client: TestClient, db_session: Session
) -> None:
    alpha, beta, _gamma, alpha_completed, _alpha_active, _beta_completed = _seed_research_dataset(db_session)
    curve = client.post(
        f"/api/participants/{alpha.id}/experiments/{alpha_completed.id}/curve-fit"
    ).json()

    first_page = client.get("/api/research/participants?page=1&page_size=1")
    second_page = client.get("/api/research/participants?page=2&page_size=1")
    by_id = client.get(f"/api/research/participants?search={alpha.id}")
    by_name = client.get("/api/research/participants?search=alpha")
    by_code = client.get("/api/research/participants?search=p-alpha111")

    assert first_page.status_code == 200
    assert first_page.json()["page"] == 1
    assert first_page.json()["page_size"] == 1
    assert first_page.json()["total_count"] == 3
    assert second_page.json()["items"][0]["id"] == beta.id
    assert by_id.json()["items"][0]["id"] == alpha.id
    assert by_name.json()["items"][0]["display_name"] == "Alpha Research"
    assert by_code.json()["items"][0]["participant_code"] == "P-ALPHA111"

    alpha_summary = by_id.json()["items"][0]
    assert alpha_summary["experiment_count"] == 2
    assert alpha_summary["completed_experiment_count"] == 1
    assert alpha_summary["active_experiment_count"] == 1
    assert alpha_summary["completed_task_count"] == 5
    assert alpha_summary["total_task_count"] == 7
    assert {pair["display_name"] for pair in alpha_summary["language_pairs"]} == {
        "Japanese to English",
        "German to English",
    }
    assert alpha_summary["curve_count"] == 1
    assert alpha_summary["latest_curve_id"] == curve["id"]
    assert alpha_summary["latest_curve_version"] == 1


def test_participant_detail_is_scoped_and_groups_directional_curves(
    client: TestClient, db_session: Session
) -> None:
    alpha, beta, _gamma, alpha_completed, _alpha_active, beta_completed = _seed_research_dataset(db_session)
    alpha_curve = client.post(
        f"/api/participants/{alpha.id}/experiments/{alpha_completed.id}/curve-fit"
    ).json()
    beta_curve = client.post(
        f"/api/participants/{beta.id}/experiments/{beta_completed.id}/curve-fit"
    ).json()

    response = client.get(f"/api/research/participants/{alpha.id}")
    missing = client.get("/api/research/participants/99999")

    assert response.status_code == 200
    body = response.json()
    assert body["participant"]["id"] == alpha.id
    assert {experiment["id"] for experiment in body["experiments"]} == {
        alpha_completed.id,
        _alpha_active.id,
    }
    assert beta_completed.id not in {experiment["id"] for experiment in body["experiments"]}
    assert body["summary"]["learning_attempt_count"] == 10
    assert body["summary"]["delayed_recall_attempt_count"] == 10
    assert body["summary"]["valid_delayed_observation_count"] == 9
    assert body["summary"]["curve_count"] == 1
    assert [curve["id"] for curve in body["curves"]] == [alpha_curve["id"]]
    assert beta_curve["id"] not in [curve["id"] for curve in body["curves"]]
    assert body["curves"][0]["language_pair"]["display_name"] == "Japanese to English"
    assert beta_curve["language_pair"]["display_name"] == "English to Japanese"
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "participant_not_found"


def test_experiment_detail_aggregates_tasks_stats_curve_and_privacy(
    client: TestClient, db_session: Session
) -> None:
    alpha, _beta, _gamma, alpha_completed, alpha_active, _beta_completed = _seed_research_dataset(db_session)
    curve = client.post(
        f"/api/participants/{alpha.id}/experiments/{alpha_completed.id}/curve-fit"
    ).json()

    completed = client.get(f"/api/research/experiments/{alpha_completed.id}")
    active = client.get(f"/api/research/experiments/{alpha_active.id}")
    missing = client.get("/api/research/experiments/99999")

    assert completed.status_code == 200
    body = completed.json()
    assert [task["task_order"] for task in body["tasks"]] == [1, 2, 3, 4, 5]
    assert body["summary"]["learning_attempt_count"] == 10
    assert body["summary"]["delayed_recall_attempt_count"] == 10
    assert body["summary"]["valid_observation_count"] == 9
    assert body["summary"]["excluded_observation_count"] == 1
    assert body["summary"]["delayed_recall_accuracy"] == pytest.approx(0.5)
    assert body["summary"]["minimum_actual_retention_seconds"] == 61
    assert body["summary"]["maximum_actual_retention_seconds"] == 965
    assert body["summary"]["mean_lateness_seconds"] == pytest.approx(2.7777777778)
    assert body["tasks"][0]["accuracy"] == 0.5
    assert body["tasks"][0]["learning_attempt_count"] == 2
    assert body["tasks"][0]["delayed_recall_attempt_count"] == 2
    assert body["tasks"][4]["valid_observation_count"] == 1
    assert body["tasks"][4]["excluded_observation_count"] == 1
    assert body["curve"]["id"] == curve["id"]
    assert body["curve"]["observed_points"] == curve["observed_points"]
    assert "user_answer" not in completed.text
    assert "canonical_target_text" not in completed.text
    assert "target-" not in completed.text
    assert "vocabulary_item_id" not in completed.text

    assert active.status_code == 200
    assert active.json()["curve"] is None
    assert active.json()["eligibility"]["eligible"] is False
    assert "Only completed experiments" in " ".join(active.json()["eligibility"]["reasons"])
    assert active.json()["tasks"][0]["accuracy"] is None
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "experiment_not_found"


def test_research_get_endpoints_do_not_modify_database(
    client: TestClient, db_session: Session
) -> None:
    alpha, _beta, _gamma, alpha_completed, _alpha_active, _beta_completed = _seed_research_dataset(db_session)
    client.post(f"/api/participants/{alpha.id}/experiments/{alpha_completed.id}/curve-fit")
    before = _row_counts(db_session)

    assert client.get("/api/research/participants").status_code == 200
    assert client.get(f"/api/research/participants/{alpha.id}").status_code == 200
    assert client.get(f"/api/research/participants/{alpha.id}/curves").status_code == 200
    assert client.get(f"/api/research/experiments/{alpha_completed.id}").status_code == 200

    assert _row_counts(db_session) == before


def _seed_research_dataset(
    db: Session,
) -> tuple[Participant, Participant, Participant, Experiment, Experiment, Experiment]:
    alpha = Participant(participant_code="P-ALPHA111", display_name="Alpha Research")
    beta = Participant(participant_code="P-BETA222", display_name="Beta Case")
    gamma = Participant(participant_code="P-GAMMA333", display_name="Gamma Empty")
    db.add_all([alpha, beta, gamma])
    db.commit()
    ja_en = _pair(db, "ja", "en")
    de_en = _pair(db, "de", "en")
    en_ja = _pair(db, "en", "ja")
    alpha_completed = _completed_experiment(db, alpha, ja_en)
    alpha_active = _active_experiment(db, alpha, de_en)
    beta_completed = _completed_experiment(db, beta, en_ja, answer_prefix="beta")
    return alpha, beta, gamma, alpha_completed, alpha_active, beta_completed


def _completed_experiment(
    db: Session,
    participant: Participant,
    pair: LanguagePair,
    answer_prefix: str = "alpha",
) -> Experiment:
    now = datetime(2026, 8, 3, tzinfo=timezone.utc)
    intervals = [60, 120, 240, 480, 960]
    experiment = Experiment(
        participant_id=participant.id,
        language_pair_id=pair.id,
        status="completed",
        task_count=5,
        items_per_task=2,
        random_seed=42,
        assignment_frozen_at=now,
        activated_at=now,
        completed_at=now + timedelta(hours=1),
        created_at=now,
        updated_at=now,
    )
    db.add(experiment)
    db.flush()
    for task_order, interval in enumerate(intervals, start=1):
        task = ExperimentTask(
            experiment_id=experiment.id,
            task_order=task_order,
            interval_seconds=interval,
            status=TaskStatus.COMPLETED.value,
            started_at=now,
            activation_review_started_at=now,
            mastery_check_started_at=now,
            activated_at=now,
            due_at=now + timedelta(seconds=interval),
            testing_started_at=now + timedelta(seconds=interval + task_order),
            completed_at=now + timedelta(seconds=interval + task_order + 30),
            created_at=now,
            updated_at=now,
        )
        db.add(task)
        db.flush()
        for item_order in [1, 2]:
            item = _task_item(db, experiment, task, pair, task_order, item_order, now)
            is_valid = not (task_order == 5 and item_order == 2)
            is_correct = item_order == 1
            db.add(
                LearningAttempt(
                    experiment_id=experiment.id,
                    experiment_task_id=task.id,
                    experiment_task_item_id=item.id,
                    user_answer=f"{answer_prefix}-learning-answer",
                    normalized_answer=f"{answer_prefix}-learning-answer",
                    is_correct=True,
                    response_time_ms=120,
                    attempted_at=now,
                )
            )
            db.add(
                DelayedRecallAttempt(
                    experiment_id=experiment.id,
                    experiment_task_id=task.id,
                    experiment_task_item_id=item.id,
                    user_answer=f"{answer_prefix}-delayed-answer",
                    normalized_answer=f"{answer_prefix}-delayed-answer",
                    is_correct=is_correct,
                    response_time_ms=180,
                    attempted_at=now + timedelta(seconds=interval + task_order),
                    actual_retention_seconds=interval + task_order,
                    planned_interval_seconds=interval,
                    lateness_seconds=task_order,
                    is_valid_for_fitting=is_valid,
                    exclusion_reason=None if is_valid else "manual exclusion",
                    created_at=now,
                )
            )
    db.commit()
    return experiment


def _active_experiment(
    db: Session, participant: Participant, pair: LanguagePair
) -> Experiment:
    now = datetime(2026, 8, 4, tzinfo=timezone.utc)
    experiment = Experiment(
        participant_id=participant.id,
        language_pair_id=pair.id,
        status="active",
        task_count=2,
        items_per_task=1,
        random_seed=12,
        assignment_frozen_at=now,
        activated_at=now,
        created_at=now,
        updated_at=now,
    )
    db.add(experiment)
    db.flush()
    for task_order, status in [(1, TaskStatus.READY.value), (2, TaskStatus.DUE.value)]:
        task = ExperimentTask(
            experiment_id=experiment.id,
            task_order=task_order,
            interval_seconds=60 * task_order,
            status=status,
            due_at=now + timedelta(minutes=task_order),
            created_at=now,
            updated_at=now,
        )
        db.add(task)
        db.flush()
        _task_item(db, experiment, task, pair, task_order, 1, now, mastered=False)
    db.commit()
    return experiment


def _task_item(
    db: Session,
    experiment: Experiment,
    task: ExperimentTask,
    pair: LanguagePair,
    task_order: int,
    item_order: int,
    now: datetime,
    mastered: bool = True,
) -> ExperimentTaskItem:
    vocabulary = VocabularyItem(
        language_pair_id=pair.id,
        source_text=f"source-{experiment.participant_id}-{task_order}-{item_order}",
        canonical_target_text=f"target-{experiment.participant_id}-{task_order}-{item_order}",
        is_active=True,
    )
    db.add(vocabulary)
    db.flush()
    item = ExperimentTaskItem(
        experiment_id=experiment.id,
        experiment_task_id=task.id,
        vocabulary_item_id=vocabulary.id,
        item_order=item_order,
        source_text_snapshot=vocabulary.source_text,
        canonical_target_text_snapshot=vocabulary.canonical_target_text,
        attempt_count=1 if mastered else 0,
        correct_count=1 if mastered else 0,
        consecutive_correct_count=1 if mastered else 0,
        is_mastered=mastered,
        mastered_at=now if mastered else None,
        anchor_at=now if mastered else None,
        scheduled_at=(now + timedelta(seconds=task.interval_seconds)) if mastered else None,
        activation_review_order=item_order if mastered else None,
        activation_confirmed_at=now if mastered else None,
        created_at=now,
        updated_at=now,
    )
    db.add(item)
    db.flush()
    return item


def _pair(db: Session, source_code: str, target_code: str) -> LanguagePair:
    source = _language(db, source_code)
    target = _language(db, target_code)
    existing = db.scalar(
        select(LanguagePair).where(
            LanguagePair.source_language_id == source.id,
            LanguagePair.target_language_id == target.id,
        )
    )
    if existing is not None:
        return existing
    pair = LanguagePair(
        source_language_id=source.id,
        target_language_id=target.id,
        display_name=f"{source.display_name} to {target.display_name}",
        is_active=True,
    )
    db.add(pair)
    db.commit()
    return pair


def _language(db: Session, code: str) -> Language:
    existing = db.scalar(select(Language).where(Language.language_code == code))
    if existing is not None:
        return existing
    language = Language(
        language_code=code,
        display_name={
            "ja": "Japanese",
            "en": "English",
            "de": "German",
        }[code],
        native_name={
            "ja": "Japanese",
            "en": "English",
            "de": "German",
        }[code],
        is_active=True,
    )
    db.add(language)
    db.commit()
    return language


def _row_counts(db: Session) -> dict[str, int]:
    return {
        "participants": db.scalar(select(func.count(Participant.id))) or 0,
        "experiments": db.scalar(select(func.count(Experiment.id))) or 0,
        "tasks": db.scalar(select(func.count(ExperimentTask.id))) or 0,
        "task_items": db.scalar(select(func.count(ExperimentTaskItem.id))) or 0,
        "learning_attempts": db.scalar(select(func.count(LearningAttempt.id))) or 0,
        "delayed_attempts": db.scalar(select(func.count(DelayedRecallAttempt.id))) or 0,
        "curves": db.scalar(select(func.count(CurveModel.id))) or 0,
        "observed_points": db.scalar(select(func.count(CurveObservedPoint.id))) or 0,
    }
