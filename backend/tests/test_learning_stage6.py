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


def test_learning_migration_backfills_snapshots_and_downgrades(tmp_path: Path) -> None:
    db_path = tmp_path / "learning.sqlite3"
    engine = create_engine(f"sqlite:///{db_path}")
    alembic_cfg = _alembic_config()

    with engine.begin() as connection:
        alembic_cfg.attributes["connection"] = connection
        command.upgrade(alembic_cfg, "20260802_0004")
        _insert_stage5_assignment(connection)
        command.upgrade(alembic_cfg, "head")

        row = connection.execute(
            sa.text(
                """
                select source_text_snapshot, canonical_target_text_snapshot,
                       attempt_count, correct_count, consecutive_correct_count,
                       is_mastered
                from experiment_task_items
                where id = 1
                """
            )
        ).one()
        assert row.source_text_snapshot == "家"
        assert row.canonical_target_text_snapshot == "house"
        assert row.attempt_count == 0
        assert row.correct_count == 0
        assert row.consecutive_correct_count == 0
        assert row.is_mastered == 0
        assert "learning_attempts" in inspect(connection).get_table_names()

        command.downgrade(alembic_cfg, "20260802_0004")
        inspector = inspect(connection)
        assert "learning_attempts" not in inspector.get_table_names()
        item_columns = {
            column["name"]
            for column in inspector.get_columns("experiment_task_items")
        }
        assert "source_text_snapshot" not in item_columns
        assert connection.execute(sa.text("select count(*) from experiments")).scalar() == 1

    engine.dispose()


def test_new_activation_stores_snapshots_and_ignores_later_vocabulary_edits(
    client: TestClient, db_session: Session
) -> None:
    participant, _pair, tasks = _active_experiment(client, db_session, items_per_task=1)
    item = _task_items(db_session, tasks[0]["id"])[0]
    original_source = item.source_text_snapshot
    original_target = item.canonical_target_text_snapshot
    vocabulary_item = db_session.get(VocabularyItem, item.vocabulary_item_id)
    vocabulary_item.source_text = "changed-source"
    vocabulary_item.canonical_target_text = "changed-target"
    db_session.commit()

    assert client.post(f"/api/participants/{participant.id}/tasks/{tasks[0]['id']}/start").status_code == 200
    materials = client.get(
        f"/api/participants/{participant.id}/tasks/{tasks[0]['id']}/learning/materials"
    )

    assert materials.status_code == 200
    assert materials.json()["materials"][0]["source_text_snapshot"] == original_source
    assert (
        materials.json()["materials"][0]["canonical_target_text_snapshot"]
        == original_target
    )
    assert "vocabulary_item_id" not in materials.text


def test_ready_task_can_start_once_and_parallel_or_foreign_tasks_cannot_start(
    client: TestClient, db_session: Session
) -> None:
    participant, _pair, tasks = _active_experiment(client, db_session, items_per_task=1)
    other = _participant(db_session, "P-OTHER234", "Other")

    started = client.post(f"/api/participants/{participant.id}/tasks/{tasks[0]['id']}/start")
    repeated = client.post(f"/api/participants/{participant.id}/tasks/{tasks[0]['id']}/start")
    parallel = client.post(f"/api/participants/{participant.id}/tasks/{tasks[1]['id']}/start")
    foreign = client.post(f"/api/participants/{other.id}/tasks/{tasks[0]['id']}/start")

    assert started.status_code == 200
    assert started.json()["status"] == "learning"
    started_at = db_session.get(ExperimentTask, tasks[0]["id"]).started_at
    assert started_at is not None
    assert repeated.status_code == 409
    assert repeated.json()["error"]["code"] == "task_already_started"
    assert db_session.get(ExperimentTask, tasks[0]["id"]).started_at == started_at
    assert parallel.status_code == 409
    assert parallel.json()["error"]["code"] == "another_task_in_progress"
    assert foreign.status_code == 403
    assert foreign.json()["error"]["code"] == "task_wrong_participant"


def test_incomplete_assignment_prevents_start(
    client: TestClient, db_session: Session
) -> None:
    participant, _pair, tasks = _active_experiment(client, db_session, items_per_task=2)
    db_session.delete(_task_items(db_session, tasks[0]["id"])[0])
    db_session.commit()

    response = client.post(f"/api/participants/{participant.id}/tasks/{tasks[0]['id']}/start")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "incomplete_task_assignment"


def test_materials_are_current_task_snapshots_ordered_without_other_task_items(
    client: TestClient, db_session: Session
) -> None:
    participant, _pair, tasks = _active_experiment(client, db_session, items_per_task=2)
    assert client.post(f"/api/participants/{participant.id}/tasks/{tasks[0]['id']}/start").status_code == 200

    response = client.get(
        f"/api/participants/{participant.id}/tasks/{tasks[0]['id']}/learning/materials"
    )

    body = response.json()
    assert response.status_code == 200
    assert [item["item_order"] for item in body["materials"]] == [1, 2]
    assert {item["source_text_snapshot"] for item in body["materials"]}.issubset(
        {
            "house",
            "water",
            "café",
            "cat",
            "tree",
            "moon",
            "sun",
            "book",
            "school",
            "bread",
        }
    )
    locked_task_sources = {
        item.source_text_snapshot for item in _task_items(db_session, tasks[1]["id"])
    }
    assert locked_task_sources.isdisjoint(
        {item["source_text_snapshot"] for item in body["materials"]}
    )
    assert "vocabulary_item_id" not in response.text


def test_begin_check_is_idempotent_and_attempts_before_it_are_rejected(
    client: TestClient, db_session: Session
) -> None:
    participant, _pair, tasks = _active_experiment(client, db_session, items_per_task=1)
    task_id = tasks[0]["id"]
    item = _task_items(db_session, task_id)[0]
    item_id = item.id
    target = item.canonical_target_text_snapshot
    target = _task_items(db_session, task_id)[0].canonical_target_text_snapshot
    assert client.post(f"/api/participants/{participant.id}/tasks/{task_id}/start").status_code == 200

    rejected = client.post(
        f"/api/participants/{participant.id}/tasks/{task_id}/learning/attempts",
        json={"task_item_id": item_id, "user_answer": "casa"},
    )
    first_begin = client.post(
        f"/api/participants/{participant.id}/tasks/{task_id}/learning/begin-check"
    )
    first_timestamps = (
        first_begin.json()["progress"]["study_completed_at"],
        first_begin.json()["progress"]["mastery_check_started_at"],
    )
    second_begin = client.post(
        f"/api/participants/{participant.id}/tasks/{task_id}/learning/begin-check"
    )

    assert rejected.status_code == 409
    assert rejected.json()["error"]["code"] == "mastery_check_not_started"
    assert first_begin.status_code == 200
    assert second_begin.status_code == 200
    assert (
        second_begin.json()["progress"]["study_completed_at"],
        second_begin.json()["progress"]["mastery_check_started_at"],
    ) == first_timestamps


def test_balanced_next_item_selection_and_progress_are_deterministic(
    client: TestClient, db_session: Session
) -> None:
    participant, _pair, tasks = _active_experiment(client, db_session, items_per_task=4)
    task_id = tasks[0]["id"]
    assert client.post(f"/api/participants/{participant.id}/tasks/{task_id}/start").status_code == 200
    assert client.post(f"/api/participants/{participant.id}/tasks/{task_id}/learning/begin-check").status_code == 200
    first_next = client.get(f"/api/participants/{participant.id}/tasks/{task_id}/learning/next").json()
    first_item = db_session.get(ExperimentTaskItem, first_next["task_item_id"])
    wrong_answer = _distractor_from_options(first_next["answer_options"], first_item)
    wrong = client.post(
        f"/api/participants/{participant.id}/tasks/{task_id}/learning/attempts",
        json={"task_item_id": first_next["task_item_id"], "user_answer": wrong_answer},
    )
    second_next = client.get(f"/api/participants/{participant.id}/tasks/{task_id}/learning/next").json()

    assert wrong.status_code == 200
    assert wrong.json()["is_correct"] is False
    assert wrong.json()["consecutive_correct_count"] == 0
    assert len(first_next["answer_options"]) == 4
    assert first_item.canonical_target_text_snapshot in first_next["answer_options"]
    assert second_next["task_item_id"] != first_next["task_item_id"]
    assert second_next["progress"]["remaining_item_count"] == 4


@pytest.mark.parametrize(
    ("canonical", "answer", "expected"),
    [
        ("house", " House ", True),
        ("red  house", "RED house", True),
        ("café", "cafe\u0301", True),
        ("café", "cafe", False),
        ("猫", "猫", True),
    ],
)
def test_multilingual_answer_normalization(
    client: TestClient,
    db_session: Session,
    canonical: str,
    answer: str,
    expected: bool,
) -> None:
    vocabulary = [
        ("prompt", canonical),
        ("distractor-1", "alpha"),
        ("distractor-2", "beta"),
        ("distractor-3", "cafe" if normalize_answer(canonical) != "cafe" else "gamma"),
    ]
    participant, pair = _seed_dataset(db_session, vocabulary)
    draft = client.post(
        f"/api/participants/{participant.id}/experiments",
        json={
            "language_pair_id": pair.id,
            "items_per_task": 4,
            "intervals_seconds": [60],
            "random_seed": 4,
        },
    ).json()
    client.post(f"/api/experiments/{draft['id']}/activate")
    task_id = draft["tasks"][0]["id"]
    client.post(f"/api/participants/{participant.id}/tasks/{task_id}/start")
    client.post(f"/api/participants/{participant.id}/tasks/{task_id}/learning/begin-check")
    item_id = _item_by_target(db_session, task_id, canonical).id

    response = client.post(
        f"/api/participants/{participant.id}/tasks/{task_id}/learning/attempts",
        json={"task_item_id": item_id, "user_answer": answer, "response_time_ms": 12},
    )

    assert response.status_code == 200
    assert response.json()["is_correct"] is expected


def test_invalid_attempts_are_rejected_without_partial_rows(
    client: TestClient, db_session: Session
) -> None:
    participant, _pair, tasks = _active_experiment(client, db_session, items_per_task=4)
    task_id = tasks[0]["id"]
    item = _task_items(db_session, task_id)[0]
    item_id = item.id
    target = item.canonical_target_text_snapshot
    client.post(f"/api/participants/{participant.id}/tasks/{task_id}/start")
    client.post(f"/api/participants/{participant.id}/tasks/{task_id}/learning/begin-check")

    empty = client.post(
        f"/api/participants/{participant.id}/tasks/{task_id}/learning/attempts",
        json={"task_item_id": item_id, "user_answer": "   "},
    )
    negative = client.post(
        f"/api/participants/{participant.id}/tasks/{task_id}/learning/attempts",
        json={"task_item_id": item_id, "user_answer": "casa", "response_time_ms": -1},
    )

    assert empty.status_code == 400
    assert empty.json()["error"]["code"] == "empty_answer"
    assert negative.status_code == 400
    assert negative.json()["error"]["code"] == "negative_response_time"
    assert db_session.scalar(select(func.count(LearningAttempt.id))) == 0
    item = db_session.get(ExperimentTaskItem, item_id)
    assert item.attempt_count == 0
    assert item.correct_count == 0


def test_two_consecutive_correct_master_item_and_final_task_transition(
    client: TestClient, db_session: Session
) -> None:
    participant, _pair, tasks = _active_experiment(client, db_session, items_per_task=4)
    task_id = tasks[0]["id"]
    first_item = _task_items(db_session, task_id)[0]
    item_id = first_item.id
    target = first_item.canonical_target_text_snapshot
    client.post(f"/api/participants/{participant.id}/tasks/{task_id}/start")
    client.post(f"/api/participants/{participant.id}/tasks/{task_id}/learning/begin-check")
    first = client.post(
        f"/api/participants/{participant.id}/tasks/{task_id}/learning/attempts",
        json={"task_item_id": item_id, "user_answer": target},
    )
    second = client.post(
        f"/api/participants/{participant.id}/tasks/{task_id}/learning/attempts",
        json={"task_item_id": item_id, "user_answer": target.upper()},
    )
    for item in _task_items(db_session, task_id)[1:]:
        _master_item(client, participant.id, task_id, item)
    extra = client.post(
        f"/api/participants/{participant.id}/tasks/{task_id}/learning/attempts",
        json={"task_item_id": item_id, "user_answer": "casa"},
    )
    task = db_session.get(ExperimentTask, task_id)
    next_task = db_session.get(ExperimentTask, tasks[1]["id"])

    assert first.json()["is_mastered"] is False
    assert first.json()["consecutive_correct_count"] == 1
    assert second.status_code == 200
    assert second.json()["is_mastered"] is True
    assert second.json()["consecutive_correct_count"] == 2
    assert task.status == TaskStatus.ACTIVATION_REVIEW.value
    assert task.activation_review_started_at is not None
    assert task.due_at is None
    assert next_task.status == TaskStatus.READY.value
    assert next_task.due_at is None
    assert extra.status_code == 409
    assert extra.json()["error"]["code"] == "task_already_in_activation_review"


def test_incorrect_and_dont_remember_interrupt_mastery_streak(
    client: TestClient, db_session: Session
) -> None:
    participant, _pair, tasks = _active_experiment(client, db_session, items_per_task=4)
    task_id = tasks[0]["id"]
    item = _task_items(db_session, task_id)[0]
    item_id = item.id
    target = item.canonical_target_text_snapshot
    client.post(f"/api/participants/{participant.id}/tasks/{task_id}/start")
    client.post(f"/api/participants/{participant.id}/tasks/{task_id}/learning/begin-check")
    first_next = client.get(f"/api/participants/{participant.id}/tasks/{task_id}/learning/next").json()
    wrong_answer = _distractor_from_options(first_next["answer_options"], item)

    for answer in [target, wrong_answer, target, DONT_REMEMBER_RESPONSE, target, target]:
        response = client.post(
            f"/api/participants/{participant.id}/tasks/{task_id}/learning/attempts",
            json={"task_item_id": item_id, "user_answer": answer},
        )

    body = response.json()
    assert body["attempt_count"] == 6
    assert body["correct_count"] == 4
    assert body["consecutive_correct_count"] == 2
    assert body["is_mastered"] is True
    assert db_session.scalar(select(func.count(LearningAttempt.id))) == 6


def test_task_item_from_another_task_is_rejected(
    client: TestClient, db_session: Session
) -> None:
    participant, _pair, tasks = _active_experiment(client, db_session, items_per_task=1)
    task_id = tasks[0]["id"]
    other_item_id = _task_items(db_session, tasks[1]["id"])[0].id
    client.post(f"/api/participants/{participant.id}/tasks/{task_id}/start")
    client.post(f"/api/participants/{participant.id}/tasks/{task_id}/learning/begin-check")

    response = client.post(
        f"/api/participants/{participant.id}/tasks/{task_id}/learning/attempts",
        json={"task_item_id": other_item_id, "user_answer": "casa"},
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "task_item_wrong_task"


def _active_experiment(
    client: TestClient, db: Session, items_per_task: int
) -> tuple[Participant, LanguagePair, list[dict]]:
    participant, pair = _seed_dataset(
        db,
        [
            ("house", "casa"),
            ("water", "agua"),
            ("café", "café"),
            ("cat", "gato"),
            ("tree", "árbol"),
            ("moon", "luna"),
            ("sun", "sol"),
            ("book", "libro"),
            ("school", "escuela"),
            ("bread", "pan"),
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
    return participant, pair, activated.json()["tasks"]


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


def _item_by_target(
    db: Session, task_id: int, canonical_target: str
) -> ExperimentTaskItem:
    normalized_target = normalize_answer(canonical_target)
    return next(
        item
        for item in _task_items(db, task_id)
        if normalize_answer(item.canonical_target_text_snapshot) == normalized_target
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


def _master_item(
    client: TestClient,
    participant_id: int,
    task_id: int,
    item: ExperimentTaskItem,
) -> None:
    for _ in range(2):
        response = client.post(
            f"/api/participants/{participant_id}/tasks/{task_id}/learning/attempts",
            json={
                "task_item_id": item.id,
                "user_answer": item.canonical_target_text_snapshot,
            },
        )
        assert response.status_code == 200


def _insert_stage5_assignment(connection) -> None:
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
                 started_at, activation_review_started_at, activated_at, due_at,
                 testing_started_at, completed_at, created_at, updated_at)
            values (1, 1, 1, 60, 'ready', null, null, null, null, null, null, :now, :now)
            """
        ),
        {"now": now},
    )
    connection.execute(
        sa.text(
            """
            insert into experiment_task_items
                (id, experiment_id, experiment_task_id, vocabulary_item_id,
                 item_order, created_at, updated_at)
            values (1, 1, 1, 1, 1, :now, :now)
            """
        ),
        {"now": now},
    )


def _alembic_config() -> Config:
    backend_dir = Path(__file__).resolve().parents[1]
    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    return alembic_cfg
