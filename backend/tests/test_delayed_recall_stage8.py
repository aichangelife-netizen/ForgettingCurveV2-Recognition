from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.database import get_db
from app.db.models import (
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
from app.services.recognition import DONT_REMEMBER_RESPONSE, normalize_answer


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


def test_delayed_recall_migration_preserves_stage7_data_and_downgrades(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "delayed-recall.sqlite3"
    engine = create_engine(f"sqlite:///{db_path}")
    alembic_cfg = _alembic_config()

    with engine.begin() as connection:
        alembic_cfg.attributes["connection"] = connection
        command.upgrade(alembic_cfg, "20260802_0006")
        _insert_stage7_waiting_task(connection)
        command.upgrade(alembic_cfg, "head")

        inspector = inspect(connection)
        assert "delayed_recall_attempts" in inspector.get_table_names()
        assert "observations" not in inspector.get_table_names()
        assert "curves" not in inspector.get_table_names()
        assert connection.execute(sa.text("select count(*) from learning_attempts")).scalar() == 2
        item_row = connection.execute(
            sa.text(
                """
                select status, anchor_at, scheduled_at, activation_review_order,
                       activation_confirmed_at
                from experiment_tasks
                join experiment_task_items on experiment_task_items.experiment_task_id = experiment_tasks.id
                where experiment_tasks.id = 1
                """
            )
        ).one()
        assert item_row.status == "waiting"
        assert item_row.anchor_at == "2026-08-02T00:00:00Z"
        assert item_row.scheduled_at == "2026-08-02T00:01:00Z"
        assert item_row.activation_review_order == 1
        assert item_row.activation_confirmed_at == "2026-08-02T00:00:00Z"

        command.downgrade(alembic_cfg, "20260802_0006")
        assert "delayed_recall_attempts" not in inspect(connection).get_table_names()
        assert connection.execute(sa.text("select count(*) from experiment_task_items")).scalar() == 1

    engine.dispose()


def test_start_progress_and_next_are_due_only_deterministic_and_no_feedback(
    client: TestClient, db_session: Session
) -> None:
    participant, tasks = _activated_waiting_experiment(
        client, db_session, items_per_task=2, intervals_seconds=[60]
    )
    task = _make_due(db_session, tasks[0]["id"], retention_seconds=120, lateness_seconds=60)

    progress = client.get(
        f"/api/participants/{participant.id}/tasks/{task.id}/delayed-test/progress"
    )
    start = client.post(
        f"/api/participants/{participant.id}/tasks/{task.id}/delayed-test/start"
    )
    repeated_start = client.post(
        f"/api/participants/{participant.id}/tasks/{task.id}/delayed-test/start"
    )
    first_next = client.get(
        f"/api/participants/{participant.id}/tasks/{task.id}/delayed-test/next"
    )
    resumed_next = client.get(
        f"/api/participants/{participant.id}/tasks/{task.id}/delayed-test/next"
    )

    assert progress.status_code == 200
    assert progress.json()["status"] == "due"
    assert start.status_code == 200
    assert repeated_start.status_code == 200
    assert repeated_start.json()["testing_started_at"] == start.json()["testing_started_at"]
    assert first_next.status_code == 200
    assert resumed_next.json() == first_next.json()
    assert first_next.json()["prompt_sequence_number"] == 1
    assert first_next.json()["total_item_count"] == 4
    assert len(first_next.json()["answer_options"]) == 4
    assert "canonical" not in first_next.text
    assert "correct" not in first_next.text
    assert "target" not in first_next.text
    assert db_session.get(ExperimentTask, task.id).status == "testing"


def test_delayed_attempt_records_server_scored_observation_and_hides_correctness(
    client: TestClient, db_session: Session
) -> None:
    participant, tasks = _activated_waiting_experiment(
        client, db_session, items_per_task=1, intervals_seconds=[60]
    )
    task = _make_due(db_session, tasks[0]["id"], retention_seconds=120, lateness_seconds=60)
    assert client.post(
        f"/api/participants/{participant.id}/tasks/{task.id}/delayed-test/start"
    ).status_code == 200
    next_item = client.get(
        f"/api/participants/{participant.id}/tasks/{task.id}/delayed-test/next"
    ).json()
    item = db_session.get(ExperimentTaskItem, next_item["task_item_id"])
    before = datetime.now(timezone.utc)

    response = client.post(
        f"/api/participants/{participant.id}/tasks/{task.id}/delayed-test/attempts",
        json={
            "task_item_id": item.id,
            "user_answer": f"  {item.canonical_target_text_snapshot.upper()}  ",
            "response_time_ms": 345,
            "is_correct": False,
        },
    )
    duplicate = client.post(
        f"/api/participants/{participant.id}/tasks/{task.id}/delayed-test/attempts",
        json={"task_item_id": item.id, "user_answer": item.canonical_target_text_snapshot},
    )
    after = datetime.now(timezone.utc)

    assert response.status_code == 200
    body = response.json()
    assert body["response_recorded"] is True
    assert body["answered_item_count"] == 1
    assert body["remaining_item_count"] == 3
    assert body["task_status"] == "testing"
    assert body["experiment_status"] == "active"
    assert "is_correct" not in response.text
    assert "canonical" not in response.text
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "delayed_attempt_already_recorded"

    saved = db_session.scalar(select(DelayedRecallAttempt))
    assert saved is not None
    assert before <= _as_aware(saved.attempted_at) <= after
    assert saved.normalized_answer == item.canonical_target_text_snapshot.casefold()
    assert saved.is_correct is True
    assert saved.planned_interval_seconds == 60
    assert 120 <= saved.actual_retention_seconds <= 121
    assert 60 <= saved.lateness_seconds <= 61
    assert saved.is_valid_for_fitting is True
    assert saved.exclusion_reason is None
    assert db_session.get(ExperimentTaskItem, item.id).anchor_at == item.anchor_at


def test_delayed_recognition_accepts_dont_remember_as_incorrect_observation(
    client: TestClient, db_session: Session
) -> None:
    participant, tasks = _activated_waiting_experiment(
        client, db_session, items_per_task=4, intervals_seconds=[60]
    )
    task = _make_due(db_session, tasks[0]["id"], retention_seconds=120, lateness_seconds=60)
    assert client.post(
        f"/api/participants/{participant.id}/tasks/{task.id}/delayed-test/start"
    ).status_code == 200
    next_item = client.get(
        f"/api/participants/{participant.id}/tasks/{task.id}/delayed-test/next"
    ).json()

    response = client.post(
        f"/api/participants/{participant.id}/tasks/{task.id}/delayed-test/attempts",
        json={
            "task_item_id": next_item["task_item_id"],
            "user_answer": DONT_REMEMBER_RESPONSE,
            "response_time_ms": 345,
        },
    )

    assert response.status_code == 200
    assert "is_correct" not in response.text
    saved = db_session.scalar(select(DelayedRecallAttempt))
    assert saved is not None
    assert saved.user_answer == DONT_REMEMBER_RESPONSE
    assert saved.is_correct is False


def test_results_are_aggregate_only_after_completion(
    client: TestClient, db_session: Session
) -> None:
    participant, tasks = _activated_waiting_experiment(
        client, db_session, items_per_task=2, intervals_seconds=[60]
    )
    task = _make_due(db_session, tasks[0]["id"], retention_seconds=120, lateness_seconds=60)
    items = _task_items(db_session, task.id)
    premature = client.get(
        f"/api/participants/{participant.id}/tasks/{task.id}/delayed-test/results"
    )
    assert premature.status_code == 409
    assert premature.json()["error"]["code"] == "delayed_test_not_complete"

    assert client.post(
        f"/api/participants/{participant.id}/tasks/{task.id}/delayed-test/start"
    ).status_code == 200
    first_next = client.get(
        f"/api/participants/{participant.id}/tasks/{task.id}/delayed-test/next"
    ).json()
    first_item = db_session.get(ExperimentTaskItem, first_next["task_item_id"])
    assert client.post(
        f"/api/participants/{participant.id}/tasks/{task.id}/delayed-test/attempts",
        json={
            "task_item_id": first_next["task_item_id"],
            "user_answer": first_item.canonical_target_text_snapshot,
        },
    ).status_code == 200
    partial_results = client.get(
        f"/api/participants/{participant.id}/tasks/{task.id}/delayed-test/results"
    )
    assert partial_results.status_code == 409

    final = None
    while True:
        next_response = client.get(
            f"/api/participants/{participant.id}/tasks/{task.id}/delayed-test/next"
        )
        if next_response.status_code != 200:
            break
        next_body = next_response.json()
        next_item = db_session.get(ExperimentTaskItem, next_body["task_item_id"])
        user_answer = (
            _distractor_from_options(next_body["answer_options"], next_item)
            if final is None
            else next_item.canonical_target_text_snapshot
        )
        final = client.post(
            f"/api/participants/{participant.id}/tasks/{task.id}/delayed-test/attempts",
            json={"task_item_id": next_body["task_item_id"], "user_answer": user_answer},
        )
        if final.json()["task_status"] == "completed":
            break
    results = client.get(
        f"/api/participants/{participant.id}/tasks/{task.id}/delayed-test/results"
    )

    assert final is not None
    assert final.json()["task_status"] == "completed"
    assert results.status_code == 200
    body = results.json()
    assert body["correct_count"] == 3
    assert body["incorrect_count"] == 1
    assert body["accuracy"] == 0.75
    assert body["planned_interval_seconds"] == 60
    assert body["valid_observation_count"] == 4
    assert body["excluded_observation_count"] == 0
    assert body["min_actual_retention_seconds"] <= body["median_actual_retention_seconds"]
    assert body["median_actual_retention_seconds"] <= body["max_actual_retention_seconds"]
    assert "user_answer" not in results.text
    assert "task_item_id" not in results.text
    assert items[0].canonical_target_text_snapshot not in results.text
    assert db_session.get(Experiment, task.experiment_id).status == "completed"


def test_due_or_testing_delayed_task_blocks_starting_ready_learning_task(
    client: TestClient, db_session: Session
) -> None:
    participant, tasks = _activated_waiting_experiment(
        client, db_session, items_per_task=1, intervals_seconds=[60, 600]
    )
    due_task = _make_due(db_session, tasks[0]["id"], retention_seconds=120, lateness_seconds=60)
    ready_task_id = tasks[1]["id"]

    blocked_by_due = client.post(
        f"/api/participants/{participant.id}/tasks/{ready_task_id}/start"
    )
    assert blocked_by_due.status_code == 409
    assert blocked_by_due.json()["error"]["code"] == "delayed_test_requires_attention"

    assert client.post(
        f"/api/participants/{participant.id}/tasks/{due_task.id}/delayed-test/start"
    ).status_code == 200
    blocked_by_testing = client.post(
        f"/api/participants/{participant.id}/tasks/{ready_task_id}/start"
    )
    assert blocked_by_testing.status_code == 409
    assert blocked_by_testing.json()["error"]["code"] == "delayed_test_requires_attention"


def _activated_waiting_experiment(
    client: TestClient,
    db: Session,
    items_per_task: int,
    intervals_seconds: list[int],
) -> tuple[Participant, list[dict]]:
    participant, pair = _seed_dataset(
        db,
        [
            ("house", "casa"),
            ("water", "agua"),
            ("cafe", "cafe"),
            ("cat", "gato"),
            ("tree", "arbol"),
            ("moon", "luna"),
            ("sun", "sol"),
            ("book", "libro"),
            ("school", "escuela"),
            ("bread", "pan"),
        ],
    )
    effective_items_per_task = max(4, items_per_task)
    draft = client.post(
        f"/api/participants/{participant.id}/experiments",
        json={
            "language_pair_id": pair.id,
            "items_per_task": effective_items_per_task,
            "intervals_seconds": intervals_seconds,
            "random_seed": 23,
        },
    )
    assert draft.status_code == 201
    activated = client.post(f"/api/experiments/{draft.json()['id']}/activate")
    assert activated.status_code == 200
    task_id = activated.json()["tasks"][0]["id"]
    assert client.post(f"/api/participants/{participant.id}/tasks/{task_id}/start").status_code == 200
    assert client.post(f"/api/participants/{participant.id}/tasks/{task_id}/learning/begin-check").status_code == 200
    for item_id in [item.id for item in _task_items(db, task_id)]:
        item = db.get(ExperimentTaskItem, item_id)
        target = item.canonical_target_text_snapshot
        for _ in range(2):
            assert client.post(
                f"/api/participants/{participant.id}/tasks/{task_id}/learning/attempts",
                json={"task_item_id": item.id, "user_answer": target},
            ).status_code == 200
    db.expire_all()
    for item in _task_items(db, task_id):
        assert client.post(
            f"/api/participants/{participant.id}/tasks/{task_id}/activation-review/confirm",
            json={"task_item_id": item.id},
        ).status_code == 200
    db.expire_all()
    return participant, activated.json()["tasks"]


def _make_due(
    db: Session,
    task_id: int,
    retention_seconds: int,
    lateness_seconds: int,
) -> ExperimentTask:
    now = datetime.now(timezone.utc)
    anchor_at = now - timedelta(seconds=retention_seconds)
    scheduled_at = now - timedelta(seconds=lateness_seconds)
    task = db.get(ExperimentTask, task_id)
    task.status = TaskStatus.WAITING.value
    task.activated_at = anchor_at
    task.due_at = scheduled_at
    task.testing_started_at = None
    task.completed_at = None
    for item in _task_items(db, task_id):
        item.anchor_at = anchor_at
        item.activation_confirmed_at = anchor_at
        item.scheduled_at = scheduled_at
    db.commit()
    db.expire_all()
    return db.get(ExperimentTask, task_id)


def _seed_dataset(
    db: Session, vocabulary: list[tuple[str, str]]
) -> tuple[Participant, LanguagePair]:
    participant = Participant(participant_code="P-ABCDEFGH", display_name="Hao")
    english = Language(
        language_code="en",
        display_name="English",
        native_name="English",
        is_active=True,
    )
    spanish = Language(
        language_code="es",
        display_name="Spanish",
        native_name="Español",
        is_active=True,
    )
    db.add_all([participant, english, spanish])
    db.commit()
    pair = LanguagePair(
        source_language_id=english.id,
        target_language_id=spanish.id,
        display_name="English to Spanish",
        is_active=True,
    )
    db.add(pair)
    db.commit()
    for source_text, target_text in vocabulary:
        db.add(
            VocabularyItem(
                language_pair_id=pair.id,
                source_text=source_text,
                canonical_target_text=target_text,
                is_active=True,
            )
        )
    db.commit()
    return participant, pair


def _task_items(db: Session, task_id: int) -> list[ExperimentTaskItem]:
    return list(
        db.scalars(
            select(ExperimentTaskItem)
            .where(ExperimentTaskItem.experiment_task_id == task_id)
            .order_by(ExperimentTaskItem.item_order)
        )
    )


def _distractor_from_options(
    answer_options: list[str],
    item: ExperimentTaskItem,
) -> str:
    normalized_correct = normalize_answer(item.canonical_target_text_snapshot)
    return next(
        option
        for option in answer_options
        if normalize_answer(option) != normalized_correct
    )


def _insert_stage7_waiting_task(connection) -> None:
    now = "2026-08-02T00:00:00Z"
    scheduled = "2026-08-02T00:01:00Z"
    connection.execute(
        sa.text(
            """
            insert into participants
                (id, participant_code, display_name, created_at, updated_at)
            values (1, 'P-ABCDEFGH', 'Hao', :now, :now)
            """
        ),
        {"now": now},
    )
    connection.execute(
        sa.text(
            """
            insert into languages
                (id, language_code, display_name, native_name, is_active, created_at, updated_at)
            values
                (1, 'ja', 'Japanese', '日本語', 1, :now, :now),
                (2, 'en', 'English', 'English', 1, :now, :now)
            """
        ),
        {"now": now},
    )
    connection.execute(
        sa.text(
            """
            insert into language_pairs
                (id, source_language_id, target_language_id, display_name, is_active, created_at, updated_at)
            values (1, 1, 2, 'Japanese to English', 1, :now, :now)
            """
        ),
        {"now": now},
    )
    connection.execute(
        sa.text(
            """
            insert into vocabulary_items
                (id, language_pair_id, source_text, canonical_target_text, is_active, created_at, updated_at)
            values (1, 1, '家', 'house', 1, :now, :now)
            """
        ),
        {"now": now},
    )
    connection.execute(
        sa.text(
            """
            insert into experiments
                (id, participant_id, language_pair_id, status, task_count, items_per_task,
                 random_seed, assignment_frozen_at, activated_at, completed_at,
                 cancelled_at, created_at, updated_at)
            values (1, 1, 1, 'active', 1, 1, 11, :now, :now, null, null, :now, :now)
            """
        ),
        {"now": now},
    )
    connection.execute(
        sa.text(
            """
            insert into experiment_tasks
                (id, experiment_id, task_order, interval_seconds, status,
                 started_at, activation_review_started_at, study_completed_at,
                 mastery_check_started_at, activated_at, due_at, testing_started_at,
                 completed_at, created_at, updated_at)
            values (1, 1, 1, 60, 'waiting',
                    :now, :now, :now, :now, :now, :scheduled, null, null, :now, :now)
            """
        ),
        {"now": now, "scheduled": scheduled},
    )
    connection.execute(
        sa.text(
            """
            insert into experiment_task_items
                (id, experiment_id, experiment_task_id, vocabulary_item_id,
                 item_order, source_text_snapshot, canonical_target_text_snapshot,
                 attempt_count, correct_count, consecutive_correct_count,
                 is_mastered, mastered_at, last_attempted_at, anchor_at,
                 scheduled_at, activation_review_order, activation_confirmed_at,
                 created_at, updated_at)
            values (1, 1, 1, 1, 1, '家', 'house',
                    2, 2, 2, 1, :now, :now, :now, :scheduled, 1, :now, :now, :now)
            """
        ),
        {"now": now, "scheduled": scheduled},
    )
    for attempt_id in [1, 2]:
        connection.execute(
            sa.text(
                """
                insert into learning_attempts
                    (id, experiment_id, experiment_task_id, experiment_task_item_id,
                     user_answer, normalized_answer, is_correct, response_time_ms, attempted_at)
                values (:attempt_id, 1, 1, 1, 'house', 'house', 1, null, :now)
                """
            ),
            {"now": now, "attempt_id": attempt_id},
        )


def _alembic_config() -> Config:
    backend_dir = Path(__file__).resolve().parents[1]
    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    return alembic_cfg


def _as_aware(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value
