from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.database import get_db
from app.db.models import Participant
from app.main import app
from app.services import participants as participant_service
from app.services.participants import (
    PARTICIPANT_CODE_ALPHABET,
    create_participant,
    normalize_display_name,
)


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


def test_participant_migration_upgrades_successfully(tmp_path: Path) -> None:
    db_path = tmp_path / "participant-upgrade.sqlite3"
    engine = create_engine(f"sqlite:///{db_path}")
    alembic_cfg = _alembic_config()

    with engine.begin() as connection:
        alembic_cfg.attributes["connection"] = connection
        command.upgrade(alembic_cfg, "head")

        inspector = inspect(connection)
        assert "participants" in inspector.get_table_names()
        indexes = {index["name"] for index in inspector.get_indexes("participants")}
        assert "ix_participants_participant_code" in indexes
        assert "ix_participants_display_name" in indexes

    engine.dispose()


def test_participant_migration_downgrades_successfully_in_isolation(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "participant-downgrade.sqlite3"
    engine = create_engine(f"sqlite:///{db_path}")
    alembic_cfg = _alembic_config()

    with engine.begin() as connection:
        alembic_cfg.attributes["connection"] = connection
        command.upgrade(alembic_cfg, "head")
        command.downgrade(alembic_cfg, "20260802_0002")

        inspector = inspect(connection)
        tables = set(inspector.get_table_names())
        assert "participants" not in tables
        assert {"languages", "language_pairs", "vocabulary_items"}.issubset(tables)

    engine.dispose()


def test_participant_can_be_created(client: TestClient) -> None:
    response = client.post("/api/participants", json={"display_name": "Hao"})

    assert response.status_code == 201
    data = response.json()
    assert data["id"] == 1
    assert data["display_name"] == "Hao"
    assert data["participant_code"].startswith("P-")


def test_display_name_is_trimmed(client: TestClient) -> None:
    response = client.post("/api/participants", json={"display_name": "  Hao  "})

    assert response.status_code == 201
    assert response.json()["display_name"] == "Hao"


def test_empty_display_name_is_rejected(client: TestClient) -> None:
    response = client.post("/api/participants", json={"display_name": "   "})

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "empty_display_name"


def test_display_name_does_not_need_to_be_unique(client: TestClient) -> None:
    first = client.post("/api/participants", json={"display_name": "Hao"})
    second = client.post("/api/participants", json={"display_name": "Hao"})

    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["participant_code"] != second.json()["participant_code"]


def test_generated_code_matches_required_format(client: TestClient) -> None:
    response = client.post("/api/participants", json={"display_name": "Hao"})
    code = response.json()["participant_code"]

    assert len(code) == 10
    assert code[:2] == "P-"
    assert all(character in PARTICIPANT_CODE_ALPHABET for character in code[2:])


def test_generated_code_excludes_ambiguous_characters(client: TestClient) -> None:
    response = client.post("/api/participants", json={"display_name": "Hao"})
    code = response.json()["participant_code"]

    assert not {"I", "O", "0", "1"}.intersection(set(code))


def test_participant_codes_are_unique(client: TestClient) -> None:
    codes = {
        client.post("/api/participants", json={"display_name": f"Hao {index}"}).json()[
            "participant_code"
        ]
        for index in range(25)
    }

    assert len(codes) == 25


def test_participant_code_database_uniqueness(db_session: Session) -> None:
    db_session.add_all(
        [
            Participant(participant_code="P-ABCDEFGH", display_name="One"),
            Participant(participant_code="P-ABCDEFGH", display_name="Two"),
        ]
    )

    with pytest.raises(IntegrityError):
        db_session.commit()


def test_collision_retry_succeeds_when_code_generation_is_mocked(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_session.add(Participant(participant_code="P-ABCDEFGH", display_name="Existing"))
    db_session.commit()
    codes = iter(["P-ABCDEFGH", "P-BCDEFGHJ"])
    monkeypatch.setattr(
        participant_service,
        "generate_participant_code",
        lambda: next(codes),
    )

    participant = create_participant(db_session, "Hao")

    assert participant.participant_code == "P-BCDEFGHJ"


def test_participant_code_is_immutable_through_available_apis(
    client: TestClient,
) -> None:
    created = client.post("/api/participants", json={"display_name": "Hao"}).json()

    response = client.patch(
        f"/api/participants/{created['id']}",
        json={"participant_code": "P-BCDEFGHJ"},
    )

    assert response.status_code == 405


def test_resume_normalizes_lowercase_input(client: TestClient) -> None:
    created = client.post("/api/participants", json={"display_name": "Hao"}).json()

    response = client.post(
        "/api/participant-sessions/resume",
        json={"participant_code": created["participant_code"].lower()},
    )

    assert response.status_code == 200
    assert response.json()["id"] == created["id"]


def test_resume_trims_whitespace(client: TestClient) -> None:
    created = client.post("/api/participants", json={"display_name": "Hao"}).json()

    response = client.post(
        "/api/participant-sessions/resume",
        json={"participant_code": f"  {created['participant_code']}  "},
    )

    assert response.status_code == 200
    assert response.json()["id"] == created["id"]


def test_malformed_code_returns_validation_error(client: TestClient) -> None:
    response = client.post(
        "/api/participant-sessions/resume",
        json={"participant_code": "P-IO010101"},
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "malformed_participant_code"


def test_unknown_valid_code_returns_structured_404(client: TestClient) -> None:
    response = client.post(
        "/api/participant-sessions/resume",
        json={"participant_code": "P-ABCDEFGH"},
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "participant_not_found"


def test_resume_returns_the_correct_participant(client: TestClient) -> None:
    first = client.post("/api/participants", json={"display_name": "Hao"}).json()
    second = client.post("/api/participants", json={"display_name": "Mina"}).json()

    response = client.post(
        "/api/participant-sessions/resume",
        json={"participant_code": second["participant_code"]},
    )

    assert response.status_code == 200
    assert response.json()["id"] == second["id"]
    assert response.json()["id"] != first["id"]


def test_get_participant_returns_the_correct_participant(client: TestClient) -> None:
    created = client.post("/api/participants", json={"display_name": "Hao"}).json()

    response = client.get(f"/api/participants/{created['id']}")

    assert response.status_code == 200
    assert response.json()["participant_code"] == created["participant_code"]


def test_get_unknown_participant_returns_404(client: TestClient) -> None:
    response = client.get("/api/participants/999")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "participant_not_found"


def test_display_name_max_length_is_enforced() -> None:
    with pytest.raises(participant_service.ParticipantServiceError):
        normalize_display_name("A" * 121)


def _alembic_config() -> Config:
    project_root = Path(__file__).resolve().parents[1]
    config = Config(project_root / "alembic.ini")
    config.set_main_option("script_location", str(project_root / "alembic"))
    return config
