import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.database import get_db
from app.db.models import Language, LanguagePair, VocabularyItem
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


def test_researcher_can_create_dynamic_languages(client: TestClient) -> None:
    ja = _create_language(client, "ja", "Japanese", "日本語")
    zh_tw = _create_language(client, "zh-TW", "Traditional Chinese", "繁體中文")

    assert ja["language_code"] == "ja"
    assert zh_tw["language_code"] == "zh-TW"


def test_duplicate_normalized_language_code_returns_conflict(client: TestClient) -> None:
    _create_language(client, "ja", "Japanese", "日本語")

    response = client.post(
        "/api/research/languages",
        json={
            "language_code": " JA ",
            "display_name": "Japanese",
            "native_name": "日本語",
        },
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "language_code_conflict"


def test_language_code_cannot_be_changed_through_patch(client: TestClient) -> None:
    language = _create_language(client, "ja", "Japanese", "日本語")

    response = client.patch(
        f"/api/research/languages/{language['id']}",
        json={"language_code": "jp", "display_name": "Japanese Updated"},
    )

    assert response.status_code == 200
    assert response.json()["language_code"] == "ja"
    assert response.json()["display_name"] == "Japanese Updated"


def test_language_names_and_active_state_can_be_changed(client: TestClient) -> None:
    language = _create_language(client, "ja", "Japanese", "日本語")

    deactivated = client.patch(
        f"/api/research/languages/{language['id']}",
        json={"display_name": "Japanese Language", "native_name": "日本語 updated", "is_active": False},
    ).json()
    reactivated = client.patch(
        f"/api/research/languages/{language['id']}",
        json={"is_active": True},
    ).json()

    assert deactivated["display_name"] == "Japanese Language"
    assert deactivated["native_name"] == "日本語 updated"
    assert deactivated["is_active"] is False
    assert reactivated["is_active"] is True


def test_language_pair_creation_and_direction_rules(client: TestClient) -> None:
    en = _create_language(client, "en", "English", "English")
    ja = _create_language(client, "ja", "Japanese", "日本語")

    pair = _create_pair(client, ja["id"], en["id"])
    reverse = _create_pair(client, en["id"], ja["id"])
    same = client.post(
        "/api/research/language-pairs",
        json={"source_language_id": ja["id"], "target_language_id": ja["id"]},
    )
    duplicate = client.post(
        "/api/research/language-pairs",
        json={"source_language_id": ja["id"], "target_language_id": en["id"]},
    )

    assert pair["display_name"] == "Japanese → English"
    assert reverse["display_name"] == "English → Japanese"
    assert same.status_code == 400
    assert duplicate.status_code == 409


def test_pair_source_target_are_immutable_but_display_and_active_can_change(
    client: TestClient,
) -> None:
    en = _create_language(client, "en", "English", "English")
    ja = _create_language(client, "ja", "Japanese", "日本語")
    pair = _create_pair(client, ja["id"], en["id"])

    response = client.patch(
        f"/api/research/language-pairs/{pair['id']}",
        json={"source_language_id": en["id"], "display_name": "Japanese to English", "is_active": False},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["source_language"]["language_code"] == "ja"
    assert body["display_name"] == "Japanese to English"
    assert body["is_active"] is False


def test_vocabulary_listing_filters_searches_and_paginates(client: TestClient) -> None:
    pair = _seed_pair(client)
    other_pair = _seed_pair(client, source_code="fr", source_name="French", native="Français")
    _create_vocab(client, pair["id"], "猫", "cat")
    _create_vocab(client, pair["id"], "犬", "dog")
    _create_vocab(client, other_pair["id"], "chat", "cat")

    by_source = client.get(f"/api/research/vocabulary?language_pair_id={pair['id']}&search=猫")
    by_target = client.get(f"/api/research/vocabulary?language_pair_id={pair['id']}&search=dog")
    paged = client.get(f"/api/research/vocabulary?language_pair_id={pair['id']}&page=2&page_size=1")

    assert by_source.json()["total_count"] == 1
    assert by_target.json()["items"][0]["canonical_target_text"] == "dog"
    assert paged.json()["page"] == 2
    assert paged.json()["page_size"] == 1
    assert paged.json()["total_count"] == 2


def test_vocabulary_create_duplicate_correct_and_activation(client: TestClient) -> None:
    pair = _seed_pair(client)
    item = _create_vocab(client, pair["id"], "猫", "cat")
    duplicate = client.post(
        "/api/research/vocabulary",
        json={"language_pair_id": pair["id"], "source_text": "猫", "canonical_target_text": "cat"},
    )
    corrected = client.patch(
        f"/api/research/vocabulary/{item['id']}",
        json={"source_text": "ねこ", "canonical_target_text": "cat"},
    )
    deactivated = client.patch(
        f"/api/research/vocabulary/{item['id']}",
        json={"is_active": False},
    )
    reactivated = client.patch(
        f"/api/research/vocabulary/{item['id']}",
        json={"is_active": True},
    )

    assert duplicate.status_code == 409
    assert corrected.json()["source_text"] == "ねこ"
    assert deactivated.json()["is_active"] is False
    assert reactivated.json()["is_active"] is True


def test_csv_dry_run_inserts_nothing_and_valid_csv_imports(client: TestClient) -> None:
    pair = _seed_pair(client)
    csv_body = "source_text,canonical_target_text\n猫,cat\n犬,dog\n"

    preview = _import(client, pair["id"], "sample.csv", csv_body.encode(), dry_run=True)
    after_preview = client.get(f"/api/research/vocabulary?language_pair_id={pair['id']}")
    executed = _import(client, pair["id"], "sample.csv", csv_body.encode(), dry_run=False)
    after_execute = client.get(f"/api/research/vocabulary?language_pair_id={pair['id']}")

    assert preview["valid_rows"] == 2
    assert preview["inserted_rows"] == 0
    assert after_preview.json()["total_count"] == 0
    assert executed["inserted_rows"] == 2
    assert after_execute.json()["total_count"] == 2


def test_utf8_bom_csv_and_json_import_shapes(client: TestClient) -> None:
    pair = _seed_pair(client)
    bom_csv = "\ufeffsource_text,canonical_target_text\n家,house\n".encode("utf-8")
    json_array = json.dumps([{"source_text": "水", "canonical_target_text": "water"}]).encode()
    json_object = json.dumps(
        {"items": [{"source_text": "火", "canonical_target_text": "fire"}]}
    ).encode()

    assert _import(client, pair["id"], "bom.csv", bom_csv, dry_run=False)["inserted_rows"] == 1
    assert _import(client, pair["id"], "array.json", json_array, dry_run=False)["inserted_rows"] == 1
    assert _import(client, pair["id"], "object.json", json_object, dry_run=False)["inserted_rows"] == 1


def test_import_validation_errors_and_transactional_safety(client: TestClient) -> None:
    pair = _seed_pair(client)
    missing_headers = _import(client, pair["id"], "bad.csv", b"source,target\nx,y\n", dry_run=True)
    empty_text = _import(
        client,
        pair["id"],
        "empty.csv",
        b"source_text,canonical_target_text\n,apple\nvalid,row\n",
        dry_run=False,
    )
    count = client.get(f"/api/research/vocabulary?language_pair_id={pair['id']}").json()

    assert missing_headers["errors"][0]["error_code"] == "missing_required_headers"
    assert empty_text["error_rows"] == 1
    assert empty_text["inserted_rows"] == 0
    assert count["total_count"] == 0


def test_duplicate_import_policies_and_active_count(client: TestClient) -> None:
    pair = _seed_pair(client)
    _create_vocab(client, pair["id"], "猫", "cat")

    skip = _import(
        client,
        pair["id"],
        "dupes.csv",
        b"source_text,canonical_target_text\n\xE7\x8C\xAB,cat\n\xe7\x8a\xac,dog\n",
        dry_run=False,
        duplicate_policy="skip",
    )
    error = _import(
        client,
        pair["id"],
        "dupes.csv",
        "source_text,canonical_target_text\n鳥,bird\n鳥,bird\n".encode(),
        dry_run=False,
        duplicate_policy="error",
    )
    public_pair = client.get(f"/api/language-pairs/{pair['id']}").json()
    first_item = client.get(f"/api/research/vocabulary?language_pair_id={pair['id']}").json()["items"][0]
    client.patch(f"/api/research/vocabulary/{first_item['id']}", json={"is_active": False})
    public_after_deactivate = client.get(f"/api/language-pairs/{pair['id']}").json()

    assert skip["inserted_rows"] == 1
    assert skip["skipped_duplicate_rows"] == 1
    assert error["inserted_rows"] == 0
    assert error["errors"][0]["error_code"] == "duplicate_in_file"
    assert public_pair["available_vocabulary_count"] == 2
    assert public_after_deactivate["available_vocabulary_count"] == 1


def test_public_active_pair_behavior_with_inactive_records(client: TestClient) -> None:
    pair = _seed_pair(client)
    assert client.get("/api/language-pairs?active=true").json()[0]["id"] == pair["id"]

    client.patch(f"/api/research/language-pairs/{pair['id']}", json={"is_active": False})
    assert client.get("/api/language-pairs?active=true").json() == []
    assert client.get("/api/research/language-pairs").json()[0]["id"] == pair["id"]

    client.patch(f"/api/research/language-pairs/{pair['id']}", json={"is_active": True})
    source_id = pair["source_language"]["id"]
    client.patch(f"/api/research/languages/{source_id}", json={"is_active": False})
    assert client.get("/api/language-pairs?active=true").json() == []


def _create_language(client: TestClient, code: str, name: str, native: str) -> dict:
    response = client.post(
        "/api/research/languages",
        json={"language_code": code, "display_name": name, "native_name": native},
    )
    if response.status_code == 409:
        for language in client.get("/api/research/languages").json():
            if language["language_code"] == code:
                return language
    assert response.status_code == 201
    return response.json()


def _create_pair(client: TestClient, source_id: int, target_id: int) -> dict:
    response = client.post(
        "/api/research/language-pairs",
        json={"source_language_id": source_id, "target_language_id": target_id},
    )
    assert response.status_code == 201
    return response.json()


def _seed_pair(
    client: TestClient,
    source_code: str = "ja",
    source_name: str = "Japanese",
    native: str = "日本語",
) -> dict:
    en = _create_language(client, "en", "English", "English")
    source = _create_language(client, source_code, source_name, native)
    return _create_pair(client, source["id"], en["id"])


def _create_vocab(client: TestClient, pair_id: int, source: str, target: str) -> dict:
    response = client.post(
        "/api/research/vocabulary",
        json={
            "language_pair_id": pair_id,
            "source_text": source,
            "canonical_target_text": target,
        },
    )
    assert response.status_code == 201
    return response.json()


def _import(
    client: TestClient,
    pair_id: int,
    name: str,
    content: bytes,
    dry_run: bool,
    duplicate_policy: str = "skip",
) -> dict:
    response = client.post(
        "/api/research/vocabulary/import",
        data={
            "language_pair_id": str(pair_id),
            "dry_run": str(dry_run).lower(),
            "duplicate_policy": duplicate_policy,
        },
        files={"file": (name, content)},
    )
    assert response.status_code == 200
    return response.json()
