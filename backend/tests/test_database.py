from sqlalchemy import text

from app.db.database import BACKEND_DIR, DATABASE_PATH, engine


def test_database_path_is_backend_relative() -> None:
    assert DATABASE_PATH == BACKEND_DIR / "forgetting_curve_v2.sqlite3"


def test_sqlite_foreign_keys_are_enabled() -> None:
    with engine.connect() as connection:
        enabled = connection.execute(text("PRAGMA foreign_keys")).scalar_one()

    assert enabled == 1
