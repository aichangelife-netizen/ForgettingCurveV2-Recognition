from __future__ import annotations

import sys

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.db.database import SessionLocal
from app.db.models import LanguagePair
from app.scripts.official_experiment_data import (
    OfficialDataError,
    prepare_official_experiment_data,
)
from app.services.languages import active_vocabulary_count


def main() -> int:
    db = SessionLocal()
    try:
        report = prepare_official_experiment_data(db)
        print("Stage 9 smoke pair cleanup")
        print(
            f"- pair_id={report.smoke.pair_id} "
            f"display_name={report.smoke.stored_display_name!r} "
            f"status={report.smoke.status} "
            f"active_vocabulary_count={report.smoke.active_vocabulary_count}"
        )
        print("Official vocabulary population")
        for item in report.vocabulary:
            print(
                f"- {item.pair}: pair_id={item.pair_id}; "
                f"before={item.active_count_before}; "
                f"candidates={item.candidate_row_count}; "
                f"existing_candidates={item.existing_candidate_count}; "
                f"duplicate_candidates={item.duplicate_candidate_count}; "
                f"inserted={item.inserted_count}; "
                f"after={item.active_count_after}; "
                f"status={item.status}"
            )
        print("Language-pair active counts")
        for row in _language_pair_report_rows(db):
            print(
                f"- pair_id={row['pair_id']}; stored_display_name={row['stored_display_name']!r}; "
                f"source={row['source']}; target={row['target']}; "
                f"is_active={row['is_active']}; active_vocabulary_count={row['active_count']}"
            )
        return 0
    except OfficialDataError as exc:
        print(f"Official data preparation failed: {exc}", file=sys.stderr)
        return 1
    finally:
        db.close()


def _language_pair_report_rows(db):
    pairs = db.execute(
        select(LanguagePair)
        .options(
            selectinload(LanguagePair.source_language),
            selectinload(LanguagePair.target_language),
        )
        .order_by(LanguagePair.id.asc())
    ).scalars()
    rows = []
    for pair in pairs:
        rows.append(
            {
                "pair_id": pair.id,
                "stored_display_name": pair.display_name,
                "source": pair.source_language.display_name,
                "target": pair.target_language.display_name,
                "is_active": pair.is_active,
                "active_count": active_vocabulary_count(db, pair.id),
            }
        )
    return rows


if __name__ == "__main__":
    raise SystemExit(main())
