from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, inspect, select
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
    Participant,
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


def test_experiment_migration_upgrades_and_downgrades(tmp_path: Path) -> None:
    db_path = tmp_path / "experiments.sqlite3"
    engine = create_engine(f"sqlite:///{db_path}")
    alembic_cfg = _alembic_config()

    with engine.begin() as connection:
        alembic_cfg.attributes["connection"] = connection
        command.upgrade(alembic_cfg, "head")
        inspector = inspect(connection)

        assert {
            "experiments",
            "experiment_tasks",
            "experiment_task_items",
        }.issubset(set(inspector.get_table_names()))
        experiment_indexes = {
            index["name"] for index in inspector.get_indexes("experiments")
        }
        assert "uq_experiments_one_nonterminal_per_participant" in experiment_indexes
        task_uniques = {
            constraint["name"]
            for constraint in inspector.get_unique_constraints("experiment_tasks")
        }
        assert "uq_experiment_tasks_id_experiment" in task_uniques

        command.downgrade(alembic_cfg, "20260802_0003")
        inspector = inspect(connection)
        tables = set(inspector.get_table_names())
        assert "experiments" not in tables
        assert {"languages", "language_pairs", "vocabulary_items"}.issubset(tables)

    engine.dispose()


def test_create_draft_experiment_randomizes_tasks_without_items(
    client: TestClient, db_session: Session
) -> None:
    participant, pair = _seed_dataset(db_session, vocabulary_count=8)

    response = client.post(
        f"/api/participants/{participant.id}/experiments",
        json={
            "language_pair_id": pair.id,
            "items_per_task": 2,
            "intervals_seconds": [60, 3600, 86400],
            "random_seed": 42,
        },
    )

    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "draft"
    assert body["task_count"] == 3
    assert body["required_vocabulary_count"] == 6
    assert {task["status"] for task in body["tasks"]} == {"locked"}
    assert [task["interval_seconds"] for task in body["tasks"]] != [60, 3600, 86400]
    assert all(task["assigned_item_count"] == 0 for task in body["tasks"])
    assert db_session.scalar(select(func.count(ExperimentTaskItem.id))) == 0
    assert "source-1" not in response.text
    assert "target-1" not in response.text


@pytest.mark.parametrize(
    ("payload", "code"),
    [
        (
            {"items_per_task": 1, "intervals_seconds": []},
            "empty_intervals",
        ),
        (
            {"items_per_task": 101, "intervals_seconds": [60]},
            "items_per_task_limit_exceeded",
        ),
        (
            {"items_per_task": 1, "intervals_seconds": [60, 60]},
            "duplicate_intervals",
        ),
        (
            {"items_per_task": 1, "intervals_seconds": [0]},
            "invalid_interval",
        ),
        (
            {"items_per_task": 1, "intervals_seconds": [365 * 24 * 60 * 60 + 1]},
            "interval_limit_exceeded",
        ),
        (
            {"items_per_task": 1, "intervals_seconds": list(range(1, 12))},
            "task_count_limit_exceeded",
        ),
    ],
)
def test_draft_design_validation(
    client: TestClient, db_session: Session, payload: dict, code: str
) -> None:
    participant, pair = _seed_dataset(db_session, vocabulary_count=20)
    payload = {"language_pair_id": pair.id, **payload}

    response = client.post(
        f"/api/participants/{participant.id}/experiments",
        json=payload,
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == code


def test_create_draft_rejects_insufficient_active_vocabulary(
    client: TestClient, db_session: Session
) -> None:
    participant, pair = _seed_dataset(db_session, vocabulary_count=2, inactive_count=5)

    response = client.post(
        f"/api/participants/{participant.id}/experiments",
        json={
            "language_pair_id": pair.id,
            "items_per_task": 2,
            "intervals_seconds": [60, 3600],
            "random_seed": 7,
        },
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "insufficient_vocabulary"


def test_only_one_nonterminal_experiment_per_participant(
    client: TestClient, db_session: Session
) -> None:
    participant, pair = _seed_dataset(db_session, vocabulary_count=8)
    payload = {
        "language_pair_id": pair.id,
        "items_per_task": 1,
        "intervals_seconds": [60, 3600],
        "random_seed": 8,
    }

    first = client.post(f"/api/participants/{participant.id}/experiments", json=payload)
    blocked = client.post(f"/api/participants/{participant.id}/experiments", json=payload)
    cancelled = client.post(f"/api/experiments/{first.json()['id']}/cancel")
    second = client.post(f"/api/participants/{participant.id}/experiments", json=payload)

    assert first.status_code == 201
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "nonterminal_experiment_exists"
    assert cancelled.status_code == 200
    assert second.status_code == 201


def test_activation_freezes_assignments_and_hides_vocabulary_contents(
    client: TestClient, db_session: Session
) -> None:
    participant, pair = _seed_dataset(db_session, vocabulary_count=12)
    draft = _create_draft(client, participant.id, pair.id, items_per_task=2)

    response = client.post(f"/api/experiments/{draft['id']}/activate")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "active"
    assert body["assignment_frozen_at"] is not None
    assert [task["status"] for task in body["tasks"]] == ["ready", "locked", "locked"]
    assert [task["assigned_item_count"] for task in body["tasks"]] == [2, 2, 2]
    assert db_session.scalar(select(func.count(ExperimentTaskItem.id))) == 6
    assert "source-1" not in response.text
    assert "target-1" not in response.text
    assert "vocabulary_item_id" not in response.text


def test_repeated_activation_is_rejected_without_duplicate_items(
    client: TestClient, db_session: Session
) -> None:
    participant, pair = _seed_dataset(db_session, vocabulary_count=8)
    draft = _create_draft(client, participant.id, pair.id, items_per_task=2)
    assert client.post(f"/api/experiments/{draft['id']}/activate").status_code == 200

    second = client.post(f"/api/experiments/{draft['id']}/activate")

    assert second.status_code == 409
    assert second.json()["error"]["code"] == "experiment_not_draft"
    assert db_session.scalar(select(func.count(ExperimentTaskItem.id))) == 6


def test_activation_rechecks_active_vocabulary_and_inserts_no_partial_rows(
    client: TestClient, db_session: Session
) -> None:
    participant, pair = _seed_dataset(db_session, vocabulary_count=6)
    draft = _create_draft(client, participant.id, pair.id, items_per_task=2)
    db_session.query(VocabularyItem).filter(
        VocabularyItem.language_pair_id == pair.id
    ).update({"is_active": False})
    db_session.commit()

    response = client.post(f"/api/experiments/{draft['id']}/activate")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "insufficient_vocabulary"
    assert db_session.scalar(select(func.count(ExperimentTaskItem.id))) == 0
    assert db_session.get(Experiment, draft["id"]).status == "draft"


def test_activation_rechecks_pair_and_language_activity(
    client: TestClient, db_session: Session
) -> None:
    participant, pair = _seed_dataset(db_session, vocabulary_count=6)
    draft = _create_draft(client, participant.id, pair.id, items_per_task=2)
    pair.source_language.is_active = False
    db_session.commit()

    response = client.post(f"/api/experiments/{draft['id']}/activate")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "inactive_source_language"
    assert db_session.scalar(select(func.count(ExperimentTaskItem.id))) == 0


def test_assignment_is_deterministic_for_same_seed_and_vocabulary(
    client: TestClient, db_session: Session
) -> None:
    participant_one, pair = _seed_dataset(db_session, vocabulary_count=15)
    participant_two = _participant(db_session, "P-TWOSEED", "Second")

    first = _create_draft(client, participant_one.id, pair.id, items_per_task=2, seed=123)
    second = _create_draft(client, participant_two.id, pair.id, items_per_task=2, seed=123)
    assert client.post(f"/api/experiments/{first['id']}/activate").status_code == 200
    assert client.post(f"/api/experiments/{second['id']}/activate").status_code == 200

    assert _assignment_signature(db_session, first["id"]) == _assignment_signature(
        db_session, second["id"]
    )


def test_current_endpoint_and_list_endpoint(
    client: TestClient, db_session: Session
) -> None:
    participant, pair = _seed_dataset(db_session, vocabulary_count=8)
    empty = client.get(f"/api/participants/{participant.id}/experiments/current")
    draft = _create_draft(client, participant.id, pair.id)

    current = client.get(f"/api/participants/{participant.id}/experiments/current")
    history = client.get(f"/api/participants/{participant.id}/experiments")

    assert empty.status_code == 404
    assert empty.json()["error"]["code"] == "current_experiment_not_found"
    assert current.status_code == 200
    assert current.json()["id"] == draft["id"]
    assert history.status_code == 200
    assert [experiment["id"] for experiment in history.json()] == [draft["id"]]


def test_cancelling_active_experiment_preserves_frozen_items(
    client: TestClient, db_session: Session
) -> None:
    participant, pair = _seed_dataset(db_session, vocabulary_count=8)
    draft = _create_draft(client, participant.id, pair.id, items_per_task=2)
    assert client.post(f"/api/experiments/{draft['id']}/activate").status_code == 200

    cancelled = client.post(f"/api/experiments/{draft['id']}/cancel")
    second_cancel = client.post(f"/api/experiments/{draft['id']}/cancel")

    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"
    assert cancelled.json()["cancelled_at"] is not None
    assert second_cancel.status_code == 409
    assert second_cancel.json()["error"]["code"] == "invalid_experiment_transition"
    assert db_session.scalar(select(func.count(ExperimentTaskItem.id))) == 6


def test_experiment_not_found_returns_structured_error(client: TestClient) -> None:
    response = client.get("/api/experiments/999")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "experiment_not_found"


def _seed_dataset(
    db: Session, vocabulary_count: int, inactive_count: int = 0
) -> tuple[Participant, LanguagePair]:
    participant = _participant(db, "P-ABCDEFGH", "Hao")
    english = _language(db, "en", "English", "English")
    japanese = _language(db, "ja", "Japanese", "日本語")
    pair = LanguagePair(
        source_language_id=japanese.id,
        target_language_id=english.id,
        display_name="Japanese to English",
        is_active=True,
    )
    db.add(pair)
    db.commit()
    for index in range(1, vocabulary_count + 1):
        db.add(
            VocabularyItem(
                language_pair_id=pair.id,
                source_text=f"source-{index}",
                canonical_target_text=f"target-{index}",
                is_active=True,
            )
        )
    for index in range(1, inactive_count + 1):
        db.add(
            VocabularyItem(
                language_pair_id=pair.id,
                source_text=f"inactive-source-{index}",
                canonical_target_text=f"inactive-target-{index}",
                is_active=False,
            )
        )
    db.commit()
    return participant, pair


def _participant(db: Session, code: str, display_name: str) -> Participant:
    participant = Participant(participant_code=code, display_name=display_name)
    db.add(participant)
    db.commit()
    return participant


def _language(
    db: Session,
    code: str,
    display_name: str,
    native_name: str,
    is_active: bool = True,
) -> Language:
    language = Language(
        language_code=code,
        display_name=display_name,
        native_name=native_name,
        is_active=is_active,
    )
    db.add(language)
    db.commit()
    return language


def _create_draft(
    client: TestClient,
    participant_id: int,
    language_pair_id: int,
    items_per_task: int = 1,
    seed: int = 42,
) -> dict:
    response = client.post(
        f"/api/participants/{participant_id}/experiments",
        json={
            "language_pair_id": language_pair_id,
            "items_per_task": items_per_task,
            "intervals_seconds": [60, 3600, 86400],
            "random_seed": seed,
        },
    )
    assert response.status_code == 201
    return response.json()


def _assignment_signature(db: Session, experiment_id: int) -> list[tuple[int, int, int, int]]:
    return list(
        db.execute(
            select(
                ExperimentTask.task_order,
                ExperimentTask.interval_seconds,
                ExperimentTaskItem.item_order,
                ExperimentTaskItem.vocabulary_item_id,
            )
            .join(
                ExperimentTaskItem,
                ExperimentTaskItem.experiment_task_id == ExperimentTask.id,
            )
            .where(ExperimentTask.experiment_id == experiment_id)
            .order_by(ExperimentTask.task_order, ExperimentTaskItem.item_order)
        )
    )


def _alembic_config() -> Config:
    backend_dir = Path(__file__).resolve().parents[1]
    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    return alembic_cfg
