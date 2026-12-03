"""Idempotent SQLite-to-PostgreSQL data migration for Dron-AI Phase 4.

Merges unique student records, academic history, platform links, skill vectors,
and ML predictions from legacy SQLite databases (`instance/dron_ai.db` and
`app/instance/dron_ai.db`) into the normalized SQLAlchemy 2.0 schema.
"""

from __future__ import annotations

import argparse
import json
import logging
import math
import sqlite3
import sys
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings  # noqa: E402
from app.models import (  # noqa: E402
    AcademicRecord,
    PlatformAccount,
    PlatformMetric,
    Prediction,
    PredictionExplanation,
    Role,
    SkillAssessment,
    StudentProfile,
    User,
    UserRole,
)

logger = logging.getLogger("dron_ai.migration")


@dataclass
class MigrationStats:
    """Summary counters for a migration run."""

    users_created: int = 0
    users_updated: int = 0
    academic_records_upserted: int = 0
    platform_accounts_upserted: int = 0
    skill_assessments_upserted: int = 0
    platform_metrics_upserted: int = 0
    predictions_created: int = 0
    predictions_skipped_existing: int = 0
    source_dbs_processed: list[str] = field(default_factory=list)


def _finite_float(value: Any, default: float = 0.0) -> float:
    if value is None:
        return default
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return default
    return parsed if math.isfinite(parsed) else default
def _parse_dt(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value if value.tzinfo is not None else value.replace(tzinfo=UTC)
    if isinstance(value, str) and value.strip():
        raw = value.strip().replace("Z", "+00:00")
        try:
            dt = datetime.fromisoformat(raw)
            return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)
        except ValueError:
            pass
    return datetime.now(UTC)


def _parse_json_dict(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            return {}
    return {}


def _ensure_student_role(session: Session) -> Role:
    role = session.scalar(select(Role).where(Role.name == "student"))
    if role is None:
        role = Role(name="student", description="Default student role")
        session.add(role)
        session.flush()
    return role


def migrate_sqlite_to_target(
    source_db_paths: list[Path],
    session: Session,
    *,
    dry_run: bool = False,
) -> MigrationStats:
    """Migrate and deduplicate records from legacy SQLite DBs into `session`."""
    stats = MigrationStats()
    # Map (str(db_path), old_student_id) -> User.id
    student_id_map: dict[tuple[str, int], uuid.UUID] = {}
    # Track newest user timestamp per normalized email for source-duplicate resolution
    email_latest_ts: dict[str, datetime] = {}
    created_in_run: set[str] = set()

    try:
        student_role = _ensure_student_role(session)

        for db_path in source_db_paths:
            if not db_path.exists():
                logger.warning("Skipping missing SQLite database: %s", db_path)
                continue

            stats.source_dbs_processed.append(str(db_path))
            conn = sqlite3.connect(str(db_path))
            conn.row_factory = sqlite3.Row
            try:
                # 1. Users + Profiles
                for row in conn.execute("SELECT * FROM users_master").fetchall():
                    email = str(row["email"]).strip().lower()
                    if not email:
                        continue
                    updated_at = _parse_dt(row["updated_at"] or row["created_at"])
                    user = session.scalar(select(User).where(User.email == email))
                    if user is None:
                        user = User(
                            email=email,
                            password_hash=str(row["password_hash"]),
                            is_active=True,
                            is_verified=True,
                            is_guest=False,
                        )
                        session.add(user)
                        session.flush()
                        session.add(UserRole(user_id=user.id, role_id=student_role.id))
                        profile = StudentProfile(
                            user_id=user.id,
                            full_name=str(row["full_name"]).strip() or email.split("@")[0],
                            cohort_year=row["cohort_year"],
                            academic_branch=row["academic_branch"],
                        )
                        session.add(profile)
                        session.flush()
                        stats.users_created += 1
                        created_in_run.add(email)
                        email_latest_ts[email] = updated_at
                    else:
                        has_role = session.scalar(
                            select(UserRole).where(
                                UserRole.user_id == user.id,
                                UserRole.role_id == student_role.id,
                            )
                        )
                        if has_role is None:
                            session.add(UserRole(user_id=user.id, role_id=student_role.id))
                        profile = session.scalar(
                            select(StudentProfile).where(StudentProfile.user_id == user.id)
                        )
                        if profile is None:
                            profile = StudentProfile(
                                user_id=user.id,
                                full_name=str(row["full_name"]).strip() or email.split("@")[0],
                                cohort_year=row["cohort_year"],
                                academic_branch=row["academic_branch"],
                            )
                            session.add(profile)
                            session.flush()
                        elif email in created_in_run:
                            prev_ts = email_latest_ts[email]
                            if updated_at >= prev_ts:
                                user.password_hash = str(row["password_hash"])
                                profile.full_name = (
                                    str(row["full_name"]).strip() or profile.full_name
                                )
                                profile.cohort_year = row["cohort_year"]
                                profile.academic_branch = row["academic_branch"]
                                email_latest_ts[email] = updated_at
                                stats.users_updated += 1

                    student_id_map[(str(db_path), int(row["student_id"]))] = user.id

                # 2. Academic History
                for row in conn.execute("SELECT * FROM academic_history").fetchall():
                    user_id = student_id_map.get((str(db_path), int(row["student_id"])))
                    if user_id is None:
                        continue
                    semester = int(row["semester"])
                    cgpa = _finite_float(row["cgpa"])
                    attendance_pct = _finite_float(row["attendance_pct"])
                    active_backlogs = int(row["active_backlogs"] or 0)
                    rec = session.scalar(
                        select(AcademicRecord).where(
                            AcademicRecord.student_id == user_id,
                            AcademicRecord.semester == semester,
                        )
                    )
                    if rec is None:
                        rec = AcademicRecord(
                            student_id=user_id,
                            semester=semester,
                            cgpa=cgpa,
                            attendance_pct=attendance_pct,
                            active_backlogs=active_backlogs,
                        )
                        session.add(rec)
                    else:
                        rec.cgpa = cgpa
                        rec.attendance_pct = attendance_pct
                        rec.active_backlogs = active_backlogs
                    stats.academic_records_upserted += 1

                # 3. Platform Links -> PlatformAccount
                for row in conn.execute("SELECT * FROM platform_links").fetchall():
                    user_id = student_id_map.get((str(db_path), int(row["student_id"])))
                    if user_id is None:
                        continue
                    last_synced = _parse_dt(row["last_synced"]) if row["last_synced"] else None
                    gh = (row["github_username"] or "").strip() or None
                    lc = (row["leetcode_username"] or "").strip() or None
                    li = (row["linkedin_url"] or "").strip() or None
                    if not any((gh, lc, li)):
                        continue
                    acct = session.scalar(
                        select(PlatformAccount).where(PlatformAccount.student_id == user_id)
                    )
                    if acct is None:
                        acct = PlatformAccount(
                            student_id=user_id,
                            github_username=gh,
                            leetcode_username=lc,
                            linkedin_url=li,
                            last_synced_at=last_synced,
                        )
                        session.add(acct)
                    else:
                        if gh is not None:
                            acct.github_username = gh
                        if lc is not None:
                            acct.leetcode_username = lc
                        if li is not None:
                            acct.linkedin_url = li
                        if last_synced is not None:
                            acct.last_synced_at = last_synced
                    stats.platform_accounts_upserted += 1

                # 4. Skill Vectors -> SkillAssessment + PlatformMetric
                for row in conn.execute("SELECT * FROM skill_vectors").fetchall():
                    user_id = student_id_map.get((str(db_path), int(row["student_id"])))
                    if user_id is None:
                        continue
                    total_commits = int(row["total_commits"] or 0)
                    problems_solved = int(row["problems_solved"] or 0)
                    contest_rating = _finite_float(row["contest_rating"])
                    dsa_score = _finite_float(row["dsa_score"])
                    python_prof = _finite_float(row["python_prof"])
                    cpp_prof = _finite_float(row["cpp_prof"])
                    aiml_knowledge = _finite_float(row["aiml_knowledge"])
                    communication_score = _finite_float(row["communication_score"])

                    skill = session.scalar(
                        select(SkillAssessment).where(SkillAssessment.student_id == user_id)
                    )
                    if skill is None:
                        skill = SkillAssessment(
                            student_id=user_id,
                            dsa_score=dsa_score,
                            python_prof=python_prof,
                            cpp_prof=cpp_prof,
                            aiml_knowledge=aiml_knowledge,
                            total_commits=total_commits,
                            problems_solved=problems_solved,
                            contest_rating=contest_rating,
                            project_count=int(row["project_count"] or 0),
                            communication_score=communication_score,
                            internship_exp=int(row["internship_exp"] or 0),
                        )
                        session.add(skill)
                    else:
                        skill.dsa_score = dsa_score
                        skill.python_prof = python_prof
                        skill.cpp_prof = cpp_prof
                        skill.aiml_knowledge = aiml_knowledge
                        skill.total_commits = total_commits
                        skill.problems_solved = problems_solved
                        skill.contest_rating = contest_rating
                        skill.project_count = int(row["project_count"] or 0)
                        skill.communication_score = communication_score
                        skill.internship_exp = int(row["internship_exp"] or 0)
                    stats.skill_assessments_upserted += 1

                    for provider, fields in (
                        ("github", {"total_commits": total_commits}),
                        (
                            "leetcode",
                            {
                                "problems_solved": problems_solved,
                                "contest_rating": contest_rating,
                            },
                        ),
                    ):
                        metric = session.scalar(
                            select(PlatformMetric).where(
                                PlatformMetric.student_id == user_id,
                                PlatformMetric.provider == provider,
                            )
                        )
                        if metric is None:
                            metric = PlatformMetric(
                                student_id=user_id,
                                provider=provider,
                                status="available",
                                **fields,
                            )
                            session.add(metric)
                        else:
                            for k, v in fields.items():
                                setattr(metric, k, v)
                        stats.platform_metrics_upserted += 1

                # 5. ML Predictions -> Prediction + PredictionExplanation
                for row in conn.execute("SELECT * FROM ml_predictions").fetchall():
                    user_id = student_id_map.get((str(db_path), int(row["student_id"])))
                    if user_id is None or row["placement_probability"] is None:
                        continue
                    prob = _finite_float(row["placement_probability"])
                    tier = str(row["readiness_tier"] or "Needs Improvement")
                    created_at = _parse_dt(row["created_at"])
                    feat_imp = _parse_json_dict(row["feature_importance"])

                    existing = session.scalar(
                        select(Prediction).where(
                            Prediction.student_id == user_id,
                            Prediction.placement_probability == prob,
                            Prediction.created_at == created_at,
                        )
                    )
                    if existing is not None:
                        if feat_imp:
                            has_exp = session.scalar(
                                select(PredictionExplanation.id).where(
                                    PredictionExplanation.prediction_id == existing.id
                                )
                            )
                            if has_exp is None:
                                session.add(
                                    PredictionExplanation(
                                        prediction_id=existing.id,
                                        method="feature_importance",
                                        shap_values_json=feat_imp,
                                        top_factors_json=list(feat_imp.keys())[:3],
                                    )
                                )
                        stats.predictions_skipped_existing += 1
                        continue

                    pred = Prediction(
                        student_id=user_id,
                        model_version="xgboost-v1-migrated",
                        placement_probability=prob,
                        readiness_tier=tier,
                        feature_vector_json=[],
                        created_at=created_at,
                    )
                    session.add(pred)
                    session.flush()

                    if feat_imp:
                        session.add(
                            PredictionExplanation(
                                prediction_id=pred.id,
                                method="feature_importance",
                                shap_values_json=feat_imp,
                                top_factors_json=list(feat_imp.keys())[:3],
                            )
                        )
                    stats.predictions_created += 1

                session.flush()
            finally:
                conn.close()

        if dry_run:
            session.rollback()
        else:
            session.commit()
    except Exception:
        session.rollback()
        raise

    return stats


def verify_migration(session: Session) -> dict[str, int]:
    """Verify row counts and foreign-key integrity after migration."""
    counts = {
        "users": int(session.scalar(select(func.count(User.id))) or 0),
        "student_profiles": int(session.scalar(select(func.count(StudentProfile.id))) or 0),
        "academic_records": int(session.scalar(select(func.count(AcademicRecord.id))) or 0),
        "platform_accounts": int(session.scalar(select(func.count(PlatformAccount.id))) or 0),
        "skill_assessments": int(session.scalar(select(func.count(SkillAssessment.id))) or 0),
        "platform_metrics": int(session.scalar(select(func.count(PlatformMetric.id))) or 0),
        "predictions": int(session.scalar(select(func.count(Prediction.id))) or 0),
        "prediction_explanations": int(
            session.scalar(select(func.count(PredictionExplanation.id))) or 0
        ),
    }

    orphan_profiles = int(
        session.scalar(
            select(func.count(StudentProfile.id)).where(
                ~StudentProfile.user_id.in_(select(User.id))
            )
        )
        or 0
    )
    orphan_academics = int(
        session.scalar(
            select(func.count(AcademicRecord.id)).where(
                ~AcademicRecord.student_id.in_(select(User.id))
            )
        )
        or 0
    )
    orphan_predictions = int(
        session.scalar(
            select(func.count(Prediction.id)).where(~Prediction.student_id.in_(select(User.id)))
        )
        or 0
    )
    if orphan_profiles or orphan_academics or orphan_predictions:
        raise RuntimeError(
            f"FK integrity check failed: orphan_profiles={orphan_profiles}, "
            f"orphan_academics={orphan_academics}, orphan_predictions={orphan_predictions}"
        )
    return counts


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Migrate Dron-AI SQLite DBs to PostgreSQL")
    parser.add_argument(
        "--source-dbs",
        nargs="+",
        default=[
            str(REPO_ROOT / "instance" / "dron_ai.db"),
            str(REPO_ROOT / "app" / "instance" / "dron_ai.db"),
        ],
        help="Legacy SQLite database paths to merge",
    )
    parser.add_argument(
        "--target-url",
        default=get_settings().DATABASE_SYNC_URL,
        help="Target SQLAlchemy sync database URL",
    )
    parser.add_argument("--dry-run", action="store_true", help="Rollback instead of committing")
    parser.add_argument("--verify-only", action="store_true", help="Only run verification checks")
    args = parser.parse_args()

    engine = create_engine(args.target_url, future=True)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with SessionLocal() as session:
        if not args.verify_only:
            stats = migrate_sqlite_to_target(
                [Path(p) for p in args.source_dbs],
                session,
                dry_run=args.dry_run,
            )
            logger.info("Migration stats: %s", stats)
        counts = verify_migration(session)
        logger.info("Verified target row counts: %s", counts)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
