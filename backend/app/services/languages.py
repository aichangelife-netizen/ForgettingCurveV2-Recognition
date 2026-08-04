from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session, selectinload

from app.db.models import Language, LanguagePair, VocabularyItem, normalize_language_code


def list_languages(db: Session, active: bool | None = None) -> list[Language]:
    statement = select(Language)
    if active is not None:
        statement = statement.where(Language.is_active.is_(active))

    return list(
        db.scalars(statement.order_by(Language.display_name.asc(), Language.id.asc()))
    )


def active_vocabulary_count(db: Session, language_pair_id: int) -> int:
    statement = select(func.count(VocabularyItem.id)).where(
        VocabularyItem.language_pair_id == language_pair_id,
        VocabularyItem.is_active.is_(True),
    )
    return db.scalar(statement) or 0


def list_language_pairs(
    db: Session, active: bool | None = None
) -> list[tuple[LanguagePair, int]]:
    statement = _language_pair_base_statement()

    if active is True:
        statement = statement.where(
            LanguagePair.is_active.is_(True),
            LanguagePair.source_language.has(Language.is_active.is_(True)),
            LanguagePair.target_language.has(Language.is_active.is_(True)),
        )
    elif active is False:
        statement = statement.where(LanguagePair.is_active.is_(False))

    pairs = list(
        db.scalars(statement.order_by(LanguagePair.display_name.asc(), LanguagePair.id.asc()))
    )
    return [(pair, active_vocabulary_count(db, pair.id)) for pair in pairs]


def get_language_pair(
    db: Session, language_pair_id: int
) -> tuple[LanguagePair, int] | None:
    pair = db.scalar(
        _language_pair_base_statement().where(LanguagePair.id == language_pair_id)
    )
    if pair is None:
        return None

    return pair, active_vocabulary_count(db, pair.id)


def seed_multilingual_foundation(db: Session) -> None:
    languages = [
        ("en", "English", "English"),
        ("ja", "Japanese", "日本語"),
        ("ko", "Korean", "한국어"),
        ("de", "German", "Deutsch"),
        ("fr", "French", "Français"),
        ("es", "Spanish", "Español"),
        ("zh-CN", "Simplified Chinese", "简体中文"),
    ]

    language_by_code: dict[str, Language] = {}
    for language_code, display_name, native_name in languages:
        normalized_code = normalize_language_code(language_code)
        language = db.scalar(
            select(Language).where(Language.language_code == normalized_code)
        )
        if language is None:
            language = Language(
                language_code=language_code,
                display_name=display_name,
                native_name=native_name,
                is_active=True,
            )
            db.add(language)
            db.flush()
        else:
            language.display_name = display_name
            language.native_name = native_name
            language.is_active = True
        language_by_code[normalized_code] = language

    pairs = [
        ("ko", "en", "Korean to English"),
        ("de", "en", "German to English"),
        ("fr", "en", "French to English"),
        ("ja", "en", "Japanese → English"),
        ("es", "en", "Spanish to English"),
        ("zh-CN", "en", "Simplified Chinese to English"),
    ]

    for source_code, target_code, display_name in pairs:
        source = language_by_code[normalize_language_code(source_code)]
        target = language_by_code[normalize_language_code(target_code)]
        pair = db.scalar(
            select(LanguagePair).where(
                LanguagePair.source_language_id == source.id,
                LanguagePair.target_language_id == target.id,
            )
        )
        if pair is None:
            db.add(
                LanguagePair(
                    source_language_id=source.id,
                    target_language_id=target.id,
                    display_name=display_name,
                    is_active=True,
                )
            )
        else:
            pair.display_name = display_name
            pair.is_active = True

    db.commit()


def _language_pair_base_statement() -> Select[tuple[LanguagePair]]:
    return select(LanguagePair).options(
        selectinload(LanguagePair.source_language),
        selectinload(LanguagePair.target_language),
    )
