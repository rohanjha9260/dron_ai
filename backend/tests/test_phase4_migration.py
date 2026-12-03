"""Automated Phase 4 SQLite-to-PostgreSQL migration tests."""

from __future__ import annotations

import sys
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.db.base import Base  # noqa: E402
from scripts.migration.sqlite_to_postgres import (  # noqa: E402
    migrate_sqlite_to_target,
    verify_migration,
)


def test_sqlite_to_target_migration_and_idempotency(tmp_path: Path) -> None:
    target_db = tmp_path / "migrated_target.db"
    engine = create_engine(f"sqlite:///{target_db}", future=True)
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    source_dbs = [
        REPO_ROOT / "instance" / "dron_ai.db",
        REPO_ROOT / "app" / "instance" / "dron_ai.db",
    ]

    with SessionLocal() as session:
        stats1 = migrate_sqlite_to_target(source_dbs, session)
        assert stats1.users_created >= 5
        assert stats1.academic_records_upserted > 0
        assert stats1.skill_assessments_upserted >= 5
        assert stats1.predictions_created > 0

        counts1 = verify_migration(session)
        assert counts1["users"] == counts1["student_profiles"]
        assert counts1["users"] >= 5
        assert counts1["predictions"] == stats1.predictions_created

        # Re-run to verify idempotency
        stats2 = migrate_sqlite_to_target(source_dbs, session)
        assert stats2.users_created == 0
        assert stats2.predictions_created == 0
        assert stats2.predictions_skipped_existing == counts1["predictions"]

        counts2 = verify_migration(session)
        assert counts2 == counts1


def test_sqlite_migration_dry_run_rolls_back(tmp_path: Path) -> None:
    target_db = tmp_path / "dry_run_target.db"
    engine = create_engine(f"sqlite:///{target_db}", future=True)
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    source_dbs = [REPO_ROOT / "app" / "instance" / "dron_ai.db"]
    with SessionLocal() as session:
        stats = migrate_sqlite_to_target(source_dbs, session, dry_run=True)
        assert stats.users_created > 0
        counts = verify_migration(session)
        assert counts["users"] == 0
        assert counts["predictions"] == 0
