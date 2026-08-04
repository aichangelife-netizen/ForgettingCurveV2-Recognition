from app.db.database import SessionLocal
from app.services.languages import seed_multilingual_foundation


def main() -> None:
    with SessionLocal() as db:
        seed_multilingual_foundation(db)


if __name__ == "__main__":
    main()
