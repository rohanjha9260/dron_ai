"""
Dron-AI Database Models Package

Exports all SQLAlchemy ORM models and provides an idempotent SQLite
schema migration helper so existing databases upgrade seamlessly.
"""

from sqlalchemy import text

from app.models.user import User
from app.models.academic import AcademicHistory
from app.models.platform_link import PlatformLink
from app.models.skill_vector import SkillVector
from app.models.prediction import MLPrediction
from app.models.platform_setting import PlatformSetting
from app.models.admin_extras import MentorNote, AdminAuditLog, Announcement

__all__ = [
    "User",
    "AcademicHistory",
    "PlatformLink",
    "SkillVector",
    "MLPrediction",
    "PlatformSetting",
    "MentorNote",
    "AdminAuditLog",
    "Announcement",
    "ensure_schema_columns",
]


_SQLITE_MIGRATIONS = {
    "users_master": [
        ("role", "VARCHAR(20) NOT NULL DEFAULT 'student'"),
        ("is_active", "BOOLEAN NOT NULL DEFAULT 1"),
        ("last_login_at", "DATETIME"),
        ("placement_status", "VARCHAR(30) NOT NULL DEFAULT 'Unplaced'"),
        ("placed_company", "VARCHAR(150)"),
        ("placed_package_lpa", "FLOAT"),
    ],
    "academic_history": [
        ("sgpa", "FLOAT"),
        ("marks_pct", "FLOAT"),
        ("subjects_json", "TEXT"),
        ("tenth_pct", "FLOAT"),
        ("twelfth_pct", "FLOAT"),
        ("credits_completed", "INTEGER"),
        ("remarks", "VARCHAR(500)"),
        ("updated_at", "DATETIME"),
    ],
    "skill_vectors": [
        ("github_repos", "INTEGER DEFAULT 0"),
        ("leetcode_easy", "INTEGER DEFAULT 0"),
        ("leetcode_medium", "INTEGER DEFAULT 0"),
        ("leetcode_hard", "INTEGER DEFAULT 0"),
        ("technical_skills_json", "TEXT"),
        ("certifications_json", "TEXT"),
        ("certifications_count", "INTEGER DEFAULT 0"),
    ],
    "ml_predictions": [
        ("skill_gaps_json", "TEXT"),
        ("improvement_suggestions_json", "TEXT"),
    ],
}


def ensure_schema_columns(db):
    """
    Add any newly introduced columns on existing SQLite tables idempotently.

    Note: This lightweight helper only targets SQLite for local development.
    For PostgreSQL/MySQL or production deployments, use Flask-Migrate / Alembic
    (`flask db migrate` / `flask db upgrade`).
    """
    if db.engine.dialect.name != "sqlite":
        return

    with db.engine.begin() as conn:
        for table_name, columns in _SQLITE_MIGRATIONS.items():
            existing_rows = conn.execute(text(f"PRAGMA table_info({table_name})")).fetchall()
            if not existing_rows:
                continue
            existing_cols = {row[1] for row in existing_rows}
            for col_name, col_def in columns:
                if col_name not in existing_cols:
                    conn.execute(
                        text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_def}")
                    )
