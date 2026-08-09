from datetime import datetime, timedelta, timezone
from pathlib import Path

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
from app.services.scheduling import reconcile_waiting_tasks


def db_session_fixture() -> Session:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = TestingSessionLocal()
    db._stage7_engine = engine  # type: ignore[attr-defined]
    return db


import pytest


@pytest.fixture()
def db_session() -> Session:
    db = db_session_fixture()
    try:
        yield db
    finally:
        engine = db._stage7_engine  # type: ignore[attr-defined]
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


def test_activation_migration_preserves_stage6_data_and_downgrades(tmp_path: Path) -> None:
    db_path = tmp_path / "activation.sqlite3"
    engine = create_engine(f"sqlite:///{db_path}")
    alembic_cfg = _alembic_config()

    with engine.begin() as connection:
        alembic_cfg.attributes["connection"] = connection
        command.upgrade(alembic_cfg, "20260802_0005")
        _insert_stage6_activation_review(connection)
        command.upgrade(alembic_cfg, "head")

        row = connection.execute(
            sa.text(
                """
                select status, anchor_at, scheduled_at, activation_review_order,
                       activation_confirmed_at, source_text_snapshot,
                       canonical_target_text_snapshot, attempt_count,
                       correct_count, consecutive_correct_count, is_mastered
                from experiment_tasks
                join experiment_task_items on experiment_task_items.experiment_task_id = experiment_tasks.id
                where experiment_tasks.id = 1
                """
            )
        ).one()
        assert row.status == "activation_review"
        assert row.anchor_at is None
        assert row.scheduled_at is None
        assert row.activation_review_order is None
        assert row.activation_confirmed_at is None
        assert row.source_text_snapshot == "家"
        assert row.canonical_target_text_snapshot == "house"
        assert row.attempt_count == 2
        assert row.correct_count == 2
        assert row.consecutive_correct_count == 2
        assert row.is_mastered == 1
        assert connection.execute(sa.text("select count(*) from learning_attempts")).scalar() == 2

        command.downgrade(alembic_cfg, "20260802_0005")
        columns = {
            column["name"]
            for column in inspect(connection).get_columns("experiment_task_items")
        }
        assert "anchor_at" not in columns
        assert connection.execute(sa.text("select count(*) from experiments")).scalar() == 1

    engine.dispose()


def test_activation_materials_are_owned_ordered_frozen_and_do_not_anchor(
    client: TestClient, db_session: Session
) -> None:
    participant, tasks = _activation_review_experiment(client, db_session, items_per_task=2)
    other = _participant(db_session, "P-OTHER234", "Other")
    first_task_items = _task_items(db_session, tasks[0]["id"])
    vocabulary_item = db_session.get(VocabularyItem, first_task_items[0].vocabulary_item_id)
    vocabulary_item.source_text = "changed"
    vocabulary_item.canonical_target_text = "changed-target"
    db_session.commit()

    response = client.get(
        f"/api/participants/{participant.id}/tasks/{tasks[0]['id']}/activation-review"
    )
    foreign = client.get(
        f"/api/participants/{other.id}/tasks/{tasks[0]['id']}/activation-review"
    )

    body = response.json()
    assert response.status_code == 200
    assert foreign.status_code == 403
    assert foreign.json()["error"]["code"] == "task_wrong_participant"
    assert [item["item_order"] for item in body["items"]] == [1, 2]
    assert [item["task_item_id"] for item in body["items"]] == [
        item.id for item in first_task_items
    ]
    assert body["anchored_item_count"] == 0
    assert all(item["is_anchored"] is False for item in body["items"])
    assert body["items"][0]["source_text"] == first_task_items[0].source_text_snapshot
    assert body["items"][0]["canonical_target_text"] == first_task_items[0].canonical_target_text_snapshot
    assert "vocabulary_item_id" not in response.text
    assert all(item.anchor_at is None for item in _task_items(db_session, tasks[0]["id"]))


def test_activation_rejects_invalid_states_items_and_response_times(
    client: TestClient, db_session: Session
) -> None:
    participant, tasks = _active_experiment(client, db_session, items_per_task=1)
    ready_item = _task_items(db_session, tasks[0]["id"])[0]
    other_task_item = _task_items(db_session, tasks[1]["id"])[0]
    non_activation = client.get(
        f"/api/participants/{participant.id}/tasks/{tasks[0]['id']}/activation-review"
    )

    task = db_session.get(ExperimentTask, tasks[0]["id"])
    task.status = TaskStatus.ACTIVATION_REVIEW.value
    db_session.commit()
    incomplete_mastery = client.get(
        f"/api/participants/{participant.id}/tasks/{tasks[0]['id']}/activation-review"
    )
    ready_item.is_mastered = True
    ready_item.mastered_at = datetime.now(timezone.utc)
    db_session.commit()
    wrong_task_item = client.post(
        f"/api/participants/{participant.id}/tasks/{tasks[0]['id']}/activation-review/confirm",
        json={"task_item_id": other_task_item.id},
    )
    negative = client.post(
        f"/api/participants/{participant.id}/tasks/{tasks[0]['id']}/activation-review/confirm",
        json={"task_item_id": ready_item.id, "response_time_ms": -1},
    )

    assert non_activation.status_code == 409
    assert non_activation.json()["error"]["code"] == "task_not_in_activation_review"
    assert incomplete_mastery.status_code == 409
    assert incomplete_mastery.json()["error"]["code"] == "incomplete_mastery"
    assert wrong_task_item.status_code == 409
    assert wrong_task_item.json()["error"]["code"] == "item_wrong_task"
    assert negative.status_code == 400
    assert negative.json()["error"]["code"] == "negative_response_time"


def test_confirmation_uses_server_time_schedules_once_and_keeps_intermediate_state(
    client: TestClient, db_session: Session
) -> None:
    participant, tasks = _activation_review_experiment(client, db_session, items_per_task=2)
    item = _task_items(db_session, tasks[0]["id"])[0]
    before = datetime.now(timezone.utc)

    response = client.post(
        f"/api/participants/{participant.id}/tasks/{tasks[0]['id']}/activation-review/confirm",
        json={
            "task_item_id": item.id,
            "response_time_ms": 123,
            "anchor_at": "1999-01-01T00:00:00Z",
        },
    )
    duplicate = client.post(
        f"/api/participants/{participant.id}/tasks/{tasks[0]['id']}/activation-review/confirm",
        json={"task_item_id": item.id},
    )
    after = datetime.now(timezone.utc)

    body = response.json()
    anchor_at = _parse_dt(body["anchor_at"])
    scheduled_at = _parse_dt(body["scheduled_at"])
    assert response.status_code == 200
    assert before <= anchor_at <= after
    assert scheduled_at == anchor_at + timedelta(seconds=tasks[0]["interval_seconds"])
    assert body["anchored_item_count"] == 1
    assert body["remaining_item_count"] == 1
    assert body["task_status"] == "activation_review"
    assert body["task_activated_at"] is None
    assert body["task_due_at"] is None
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "item_already_anchored"
    saved = db_session.get(ExperimentTaskItem, item.id)
    assert saved.activation_review_order == 1
    first_anchor = saved.anchor_at
    assert saved.anchor_at == saved.activation_confirmed_at
    assert db_session.get(ExperimentTask, tasks[0]["id"]).status == "activation_review"
    assert db_session.get(ExperimentTaskItem, item.id).anchor_at == first_anchor


def test_final_confirmation_moves_to_waiting_sets_due_and_unlocks_one_next_task(
    client: TestClient, db_session: Session
) -> None:
    participant, tasks = _activation_review_experiment(client, db_session, items_per_task=2)
    items = _task_items(db_session, tasks[0]["id"])
    first = client.post(
        f"/api/participants/{participant.id}/tasks/{tasks[0]['id']}/activation-review/confirm",
        json={"task_item_id": items[0].id},
    ).json()
    final = client.post(
        f"/api/participants/{participant.id}/tasks/{tasks[0]['id']}/activation-review/confirm",
        json={"task_item_id": items[1].id},
    )
    repeated_final = client.post(
        f"/api/participants/{participant.id}/tasks/{tasks[0]['id']}/activation-review/confirm",
        json={"task_item_id": items[1].id},
    )

    body = final.json()
    task = db_session.get(ExperimentTask, tasks[0]["id"])
    next_task = db_session.get(ExperimentTask, tasks[1]["id"])
    assert final.status_code == 200
    assert body["task_status"] == "waiting"
    assert body["remaining_item_count"] == 0
    assert body["task_activated_at"] is not None
    assert body["task_due_at"] == max(first["scheduled_at"], body["scheduled_at"])
    assert body["next_unlocked_task_id"] == next_task.id
    assert task.status == "waiting"
    assert task.activated_at is not None
    assert task.due_at == max(item.scheduled_at for item in _task_items(db_session, task.id))
    assert next_task.status == "ready"
    assert db_session.get(Experiment, task.experiment_id).status == "active"
    assert db_session.scalar(select(sa.func.count(LearningAttempt.id))) == 4
    assert "observations" not in inspect(db_session.bind).get_table_names()
    assert "curves" not in inspect(db_session.bind).get_table_names()
    assert repeated_final.status_code == 409
    assert repeated_final.json()["error"]["code"] == "task_not_in_activation_review"


def test_final_task_activation_does_not_unlock_another_task(
    client: TestClient, db_session: Session
) -> None:
    participant, tasks = _activation_review_experiment(client, db_session, items_per_task=1)
    first_task = db_session.get(ExperimentTask, tasks[0]["id"])
    second_task = db_session.get(ExperimentTask, tasks[1]["id"])
    first_task.status = TaskStatus.WAITING.value
    first_task.activated_at = datetime.now(timezone.utc)
    first_task.due_at = datetime.now(timezone.utc) + timedelta(seconds=60)
    second_task.status = TaskStatus.ACTIVATION_REVIEW.value
    item = _task_items(db_session, second_task.id)[0]
    item.is_mastered = True
    item.mastered_at = datetime.now(timezone.utc)
    db_session.commit()

    response = client.post(
        f"/api/participants/{participant.id}/tasks/{second_task.id}/activation-review/confirm",
        json={"task_item_id": item.id},
    )

    assert response.status_code == 200
    assert response.json()["task_status"] == "waiting"
    assert response.json()["next_unlocked_task_id"] is None


def test_schedule_and_reconciliation_are_latest_due_based_and_idempotent(
    client: TestClient, db_session: Session
) -> None:
    participant, tasks = _activation_review_experiment(client, db_session, items_per_task=2)
    for item in _task_items(db_session, tasks[0]["id"]):
        assert client.post(
            f"/api/participants/{participant.id}/tasks/{tasks[0]['id']}/activation-review/confirm",
            json={"task_item_id": item.id},
        ).status_code == 200
    task = db_session.get(ExperimentTask, tasks[0]["id"])
    item_schedules = [item.scheduled_at for item in _task_items(db_session, task.id)]
    schedule = client.get(f"/api/participants/{participant.id}/tasks/{task.id}/schedule")
    before_due = client.get(f"/api/participants/{participant.id}/experiments")

    assert schedule.status_code == 200
    assert schedule.json()["status"] == "waiting"
    assert schedule.json()["latest_scheduled_at"] == _iso(max(item_schedules))
    assert schedule.json()["due_at"] == _iso(max(item_schedules))
    assert schedule.json()["delayed_test_available"] is False
    assert before_due.json()[0]["tasks"][0]["status"] == "waiting"

    task.due_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    for item in _task_items(db_session, task.id):
        item.scheduled_at = task.due_at
    db_session.commit()
    assert reconcile_waiting_tasks(db_session) == 1
    assert reconcile_waiting_tasks(db_session) == 0
    due_schedule = client.get(f"/api/participants/{participant.id}/tasks/{task.id}/schedule")
    experiment_detail = client.get(f"/api/experiments/{task.experiment_id}")

    assert due_schedule.json()["status"] == "due"
    assert due_schedule.json()["remaining_seconds"] == 0
    assert due_schedule.json()["delayed_test_available"] is True
    assert experiment_detail.json()["tasks"][0]["status"] == "due"


def _activation_review_experiment(
    client: TestClient, db: Session, items_per_task: int
) -> tuple[Participant, list[dict]]:
    participant, tasks = _active_experiment(client, db, items_per_task)
    task_id = tasks[0]["id"]
    assert client.post(f"/api/participants/{participant.id}/tasks/{task_id}/start").status_code == 200
    now = datetime.now(timezone.utc)
    task = db.get(ExperimentTask, task_id)
    task.study_completed_at = now
    task.mastery_check_started_at = now
    task.activation_review_started_at = now
    task.status = TaskStatus.ACTIVATION_REVIEW.value
    for item in _task_items(db, task_id):
        item.attempt_count = 2
        item.correct_count = 2
        item.consecutive_correct_count = 2
        item.is_mastered = True
        item.mastered_at = now
        item.last_attempted_at = now
        for _ in range(2):
            db.add(
                LearningAttempt(
                    experiment_id=task.experiment_id,
                    experiment_task_id=task.id,
                    experiment_task_item_id=item.id,
                    user_answer=item.canonical_target_text_snapshot,
                    normalized_answer=item.canonical_target_text_snapshot.casefold(),
                    is_correct=True,
                    response_time_ms=None,
                    attempted_at=now,
                )
            )
    db.commit()
    db.expire_all()
    assert db.get(ExperimentTask, task_id).status == "activation_review"
    return participant, tasks


def _active_experiment(
    client: TestClient, db: Session, items_per_task: int
) -> tuple[Participant, list[dict]]:
    participant, pair = _seed_dataset(
        db,
        [
            ("house", "casa"),
            ("water", "agua"),
            ("café", "café"),
            ("cat", "gato"),
            ("tree", "árbol"),
        ],
    )
    draft_response = client.post(
        f"/api/participants/{participant.id}/experiments",
        json={
            "language_pair_id": pair.id,
            "items_per_task": items_per_task,
            "intervals_seconds": [60, 600],
            "random_seed": 22,
        },
    )
    assert draft_response.status_code == 201
    activated = client.post(f"/api/experiments/{draft_response.json()['id']}/activate")
    assert activated.status_code == 200
    return participant, activated.json()["tasks"]


def _seed_dataset(
    db: Session, vocabulary: list[tuple[str, str]]
) -> tuple[Participant, LanguagePair]:
    participant = _participant(db, "P-ABCDEFGH", "Hao")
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
    db.add_all([english, spanish])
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


def _participant(db: Session, code: str, display_name: str) -> Participant:
    participant = Participant(participant_code=code, display_name=display_name)
    db.add(participant)
    db.commit()
    return participant


def _task_items(db: Session, task_id: int) -> list[ExperimentTaskItem]:
    return list(
        db.scalars(
            select(ExperimentTaskItem)
            .where(ExperimentTaskItem.experiment_task_id == task_id)
            .order_by(ExperimentTaskItem.item_order)
        )
    )


def _insert_stage6_activation_review(connection) -> None:
    now = "2026-08-02T00:00:00Z"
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
            values (1, 1, 1, 60, 'activation_review',
                    :now, :now, :now, :now, null, null, null, null, :now, :now)
            """
        ),
        {"now": now},
    )
    connection.execute(
        sa.text(
            """
            insert into experiment_task_items
                (id, experiment_id, experiment_task_id, vocabulary_item_id,
                 item_order, source_text_snapshot, canonical_target_text_snapshot,
                 attempt_count, correct_count, consecutive_correct_count,
                 is_mastered, mastered_at, last_attempted_at, created_at, updated_at)
            values (1, 1, 1, 1, 1, '家', 'house', 2, 2, 2, 1, :now, :now, :now, :now)
            """
        ),
        {"now": now},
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


def _parse_dt(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed


def _iso(value: datetime) -> str:
    return value.isoformat()
