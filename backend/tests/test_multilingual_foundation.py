from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import String, create_engine, inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.database import get_db
from app.db.models import Language, LanguagePair, VocabularyItem
from app.main import app
from app.services.languages import (
    active_vocabulary_count,
    seed_multilingual_foundation,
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


def test_migration_upgrades_successfully(tmp_path: Path) -> None:
    db_path = tmp_path / "migration-upgrade.sqlite3"
    engine = create_engine(f"sqlite:///{db_path}")
    alembic_cfg = _alembic_config()

    with engine.begin() as connection:
        alembic_cfg.attributes["connection"] = connection
        command.upgrade(alembic_cfg, "head")

        inspector = inspect(connection)
        assert {"languages", "language_pairs", "vocabulary_items"}.issubset(
            set(inspector.get_table_names())
        )

    engine.dispose()


def test_migration_downgrades_successfully(tmp_path: Path) -> None:
    db_path = tmp_path / "migration-downgrade.sqlite3"
    engine = create_engine(f"sqlite:///{db_path}")
    alembic_cfg = _alembic_config()

    with engine.begin() as connection:
        alembic_cfg.attributes["connection"] = connection
        command.upgrade(alembic_cfg, "head")
        command.downgrade(alembic_cfg, "20260802_0001")

        inspector = inspect(connection)
        assert "vocabulary_items" not in inspector.get_table_names()
        assert "language_pairs" not in inspector.get_table_names()
        assert "languages" not in inspector.get_table_names()

    engine.dispose()


def test_languages_store_dynamic_string_codes(db_session: Session) -> None:
    language = Language(
        language_code="ja",
        display_name="Japanese",
        native_name="日本語",
    )
    db_session.add(language)
    db_session.commit()

    assert language.language_code == "ja"
    assert isinstance(Language.__table__.c.language_code.type, String)


def test_zh_cn_is_accepted_as_language_code(db_session: Session) -> None:
    language = Language(
        language_code=" zh-cn ",
        display_name="Simplified Chinese",
        native_name="简体中文",
    )
    db_session.add(language)
    db_session.commit()

    assert language.language_code == "zh-CN"


def test_no_fixed_supported_language_enum_is_required() -> None:
    assert not hasattr(Language, "supported_languages")
    assert isinstance(Language.__table__.c.language_code.type, String)


def test_duplicate_normalized_language_codes_are_rejected(db_session: Session) -> None:
    db_session.add_all(
        [
            Language(language_code="EN", display_name="English", native_name="English"),
            Language(language_code=" en ", display_name="English", native_name="English"),
        ]
    )

    with pytest.raises(IntegrityError):
        db_session.commit()


def test_language_pair_cannot_use_same_source_and_target(db_session: Session) -> None:
    english = _language(db_session, "en", "English", "English")

    db_session.add(
        LanguagePair(
            source_language_id=english.id,
            target_language_id=english.id,
            display_name="English to English",
        )
    )

    with pytest.raises(ValueError):
        db_session.commit()


def test_duplicate_directional_language_pairs_are_rejected(db_session: Session) -> None:
    english = _language(db_session, "en", "English", "English")
    korean = _language(db_session, "ko", "Korean", "한국어")
    db_session.add_all(
        [
            LanguagePair(
                source_language_id=korean.id,
                target_language_id=english.id,
                display_name="Korean to English",
            ),
            LanguagePair(
                source_language_id=korean.id,
                target_language_id=english.id,
                display_name="Korean to English Duplicate",
            ),
        ]
    )

    with pytest.raises(IntegrityError):
        db_session.commit()


def test_reverse_direction_language_pairs_are_allowed(db_session: Session) -> None:
    english = _language(db_session, "en", "English", "English")
    chinese = _language(db_session, "zh-CN", "Simplified Chinese", "简体中文")
    db_session.add_all(
        [
            LanguagePair(
                source_language_id=chinese.id,
                target_language_id=english.id,
                display_name="Simplified Chinese to English",
            ),
            LanguagePair(
                source_language_id=english.id,
                target_language_id=chinese.id,
                display_name="English to Simplified Chinese",
            ),
        ]
    )
    db_session.commit()

    assert db_session.query(LanguagePair).count() == 2


def test_vocabulary_uses_source_and_canonical_target_text(db_session: Session) -> None:
    pair = _language_pair(db_session)
    item = VocabularyItem(
        language_pair_id=pair.id,
        source_text=" 책 ",
        canonical_target_text=" book ",
    )
    db_session.add(item)
    db_session.commit()

    assert item.source_text == "책"
    assert item.canonical_target_text == "book"
    assert not hasattr(item, "korean")
    assert not hasattr(item, "english_answer")


def test_empty_vocabulary_text_is_rejected(db_session: Session) -> None:
    pair = _language_pair(db_session)

    with pytest.raises(ValueError):
        VocabularyItem(
            language_pair_id=pair.id,
            source_text=" ",
            canonical_target_text="book",
        )


def test_vocabulary_may_belong_only_to_existing_language_pair(db_session: Session) -> None:
    db_session.add(
        VocabularyItem(
            language_pair_id=999,
            source_text="책",
            canonical_target_text="book",
        )
    )

    with pytest.raises(IntegrityError):
        db_session.commit()


def test_active_vocabulary_count_excludes_inactive_vocabulary(db_session: Session) -> None:
    pair = _language_pair(db_session)
    db_session.add_all(
        [
            VocabularyItem(
                language_pair_id=pair.id,
                source_text="책",
                canonical_target_text="book",
                is_active=True,
            ),
            VocabularyItem(
                language_pair_id=pair.id,
                source_text="물",
                canonical_target_text="water",
                is_active=False,
            ),
        ]
    )
    db_session.commit()

    assert active_vocabulary_count(db_session, pair.id) == 1


def test_get_languages_active_true_filters_correctly(
    client: TestClient, db_session: Session
) -> None:
    _language(db_session, "en", "English", "English", is_active=True)
    _language(db_session, "la", "Latin", "Latina", is_active=False)

    response = client.get("/api/languages?active=true")

    assert response.status_code == 200
    assert [language["language_code"] for language in response.json()] == ["en"]


def test_get_language_pairs_active_true_filters_correctly(
    client: TestClient, db_session: Session
) -> None:
    active_pair = _language_pair(db_session)
    inactive_source = _language(db_session, "fr", "French", "Français", is_active=False)
    english = db_session.get(Language, active_pair.target_language_id)
    db_session.add(
        LanguagePair(
            source_language_id=inactive_source.id,
            target_language_id=english.id,
            display_name="French to English",
            is_active=True,
        )
    )
    db_session.commit()

    response = client.get("/api/language-pairs?active=true")

    assert response.status_code == 200
    assert [pair["display_name"] for pair in response.json()] == ["Korean to English"]


def test_active_pair_response_includes_nested_languages(
    client: TestClient, db_session: Session
) -> None:
    _language_pair(db_session)

    response = client.get("/api/language-pairs?active=true")

    pair = response.json()[0]
    assert pair["source_language"]["language_code"] == "ko"
    assert pair["target_language"]["language_code"] == "en"


def test_pair_responses_include_available_vocabulary_count(
    client: TestClient, db_session: Session
) -> None:
    pair = _language_pair(db_session)
    db_session.add(
        VocabularyItem(
            language_pair_id=pair.id,
            source_text="책",
            canonical_target_text="book",
        )
    )
    db_session.commit()

    response = client.get(f"/api/language-pairs/{pair.id}")

    assert response.status_code == 200
    assert response.json()["available_vocabulary_count"] == 1


def test_newly_inserted_language_pair_appears_without_source_changes(
    client: TestClient, db_session: Session
) -> None:
    english = _language(db_session, "en", "English", "English")
    japanese = _language(db_session, "ja", "Japanese", "日本語")
    db_session.add(
        LanguagePair(
            source_language_id=japanese.id,
            target_language_id=english.id,
            display_name="Japanese to English",
        )
    )
    db_session.commit()

    response = client.get("/api/language-pairs?active=true")

    assert "Japanese to English" in [
        pair["display_name"] for pair in response.json()
    ]


def test_nonexistent_language_pair_returns_expected_404_structure(
    client: TestClient,
) -> None:
    response = client.get("/api/language-pairs/999")

    assert response.status_code == 404
    assert response.json() == {
        "error": {
            "code": "language_pair_not_found",
            "message": "Language pair 999 was not found.",
        }
    }


def test_seed_process_is_idempotent(db_session: Session) -> None:
    seed_multilingual_foundation(db_session)
    seed_multilingual_foundation(db_session)

    assert db_session.query(Language).count() == 7
    assert db_session.query(LanguagePair).count() == 6


def _language(
    db_session: Session,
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
    db_session.add(language)
    db_session.commit()
    return language


def _language_pair(db_session: Session) -> LanguagePair:
    english = _language(db_session, "en", "English", "English")
    korean = _language(db_session, "ko", "Korean", "한국어")
    pair = LanguagePair(
        source_language_id=korean.id,
        target_language_id=english.id,
        display_name="Korean to English",
    )
    db_session.add(pair)
    db_session.commit()
    return pair


def _alembic_config() -> Config:
    backend_dir = Path(__file__).resolve().parents[1]
    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    return alembic_cfg
