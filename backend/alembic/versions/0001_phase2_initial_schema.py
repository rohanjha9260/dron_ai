"""Phase 2 initial PostgreSQL schema: colleges, RBAC, users, auth, academic, ML, and interviews.

Revision ID: 0001_phase2_initial
Revises:
Create Date: 2026-12-02 16:08:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001_phase2_initial"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSONB_TYPE = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    op.create_table(
        "colleges",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("domain", sa.String(length=255), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("settings_json", JSONB_TYPE, nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_colleges_code", "colleges", ["code"], unique=True)
    op.create_index("ix_colleges_deleted_at", "colleges", ["deleted_at"], unique=False)
    op.create_index("ix_colleges_domain", "colleges", ["domain"], unique=False)

    op.create_table(
        "roles",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_roles_name", "roles", ["name"], unique=True)

    op.create_table(
        "career_paths",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("slug", sa.String(length=100), nullable=False),
        sa.Column("title", sa.String(length=150), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("ideal_vector_json", JSONB_TYPE, nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("title"),
    )
    op.create_index("ix_career_paths_slug", "career_paths", ["slug"], unique=True)

    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("legacy_student_id", sa.Integer(), nullable=True),
        sa.Column("college_id", sa.Uuid(), nullable=True),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("is_verified", sa.Boolean(), nullable=False),
        sa.Column("is_guest", sa.Boolean(), nullable=False),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["college_id"], ["colleges.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_users_college_id", "users", ["college_id"], unique=False)
    op.create_index("ix_users_deleted_at", "users", ["deleted_at"], unique=False)
    op.create_index("ix_users_email", "users", ["email"], unique=True)
    op.create_index(
        "ix_users_legacy_student_id", "users", ["legacy_student_id"], unique=True
    )

    op.create_table(
        "user_roles",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("role_id", sa.Uuid(), nullable=False),
        sa.Column("college_id", sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(["college_id"], ["colleges.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["role_id"], ["roles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "role_id", "college_id", name="uq_user_role_college"),
    )
    op.create_index(
        "uq_user_role_global",
        "user_roles",
        ["user_id", "role_id"],
        unique=True,
        postgresql_where=sa.text("college_id IS NULL"),
        sqlite_where=sa.text("college_id IS NULL"),
    )
    op.create_index("ix_user_roles_user_id", "user_roles", ["user_id"], unique=False)

    op.create_table(
        "student_profiles",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("full_name", sa.String(length=150), nullable=False),
        sa.Column("cohort_year", sa.Integer(), nullable=True),
        sa.Column("academic_branch", sa.String(length=100), nullable=True),
        sa.Column("target_career_slug", sa.String(length=100), nullable=True),
        sa.Column("bio", sa.Text(), nullable=True),
        sa.Column("metadata_json", JSONB_TYPE, nullable=True),
        sa.CheckConstraint(
            "cohort_year IS NULL OR (cohort_year >= 1900 AND cohort_year <= 2100)",
            name="ck_student_profiles_cohort_year",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id"),
    )

    op.create_table(
        "refresh_sessions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("token_jti", sa.String(length=64), nullable=False),
        sa.Column("token_hash", sa.String(length=128), nullable=False),
        sa.Column("token_family_id", sa.Uuid(), nullable=False),
        sa.Column("replaced_by_session_id", sa.Uuid(), nullable=True),
        sa.Column("user_agent", sa.String(length=512), nullable=True),
        sa.Column("ip_address", sa.String(length=64), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_index(
        "ix_refresh_sessions_family_id",
        "refresh_sessions",
        ["token_family_id"],
        unique=False,
    )
    op.create_index(
        "ix_refresh_sessions_token_jti", "refresh_sessions", ["token_jti"], unique=True
    )
    op.create_index("ix_refresh_sessions_user_id", "refresh_sessions", ["user_id"], unique=False)

    op.create_table(
        "oauth_accounts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("provider_account_id", sa.String(length=128), nullable=False),
        sa.Column("provider_username", sa.String(length=255), nullable=True),
        sa.Column("provider_email", sa.String(length=255), nullable=True),
        sa.Column("encrypted_access_token", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("provider", "provider_account_id", name="uq_oauth_provider_account"),
    )
    op.create_index("ix_oauth_accounts_user_id", "oauth_accounts", ["user_id"], unique=False)

    op.create_table(
        "verification_tokens",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("purpose", sa.String(length=32), nullable=False),
        sa.Column("token_hash", sa.String(length=128), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_verification_tokens_token_hash",
        "verification_tokens",
        ["token_hash"],
        unique=True,
    )
    op.create_index(
        "ix_verification_tokens_user_purpose",
        "verification_tokens",
        ["user_id", "purpose"],
        unique=False,
    )

    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("actor_user_id", sa.Uuid(), nullable=True),
        sa.Column("college_id", sa.Uuid(), nullable=True),
        sa.Column("action", sa.String(length=120), nullable=False),
        sa.Column("resource_type", sa.String(length=64), nullable=True),
        sa.Column("resource_id", sa.String(length=128), nullable=True),
        sa.Column("ip_address", sa.String(length=64), nullable=True),
        sa.Column("user_agent", sa.String(length=512), nullable=True),
        sa.Column("request_id", sa.String(length=64), nullable=True),
        sa.Column("metadata_json", JSONB_TYPE, nullable=True),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["college_id"], ["colleges.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_audit_logs_action", "audit_logs", ["action"], unique=False)
    op.create_index(
        "ix_audit_logs_actor_action", "audit_logs", ["actor_user_id", "action"], unique=False
    )
    op.create_index("ix_audit_logs_actor_user_id", "audit_logs", ["actor_user_id"], unique=False)

    op.create_table(
        "academic_records",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("college_id", sa.Uuid(), nullable=True),
        sa.Column("semester", sa.Integer(), nullable=False),
        sa.Column("cgpa", sa.Float(), nullable=False),
        sa.Column("attendance_pct", sa.Float(), nullable=False),
        sa.Column("active_backlogs", sa.Integer(), nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.CheckConstraint("active_backlogs >= 0", name="ck_academic_backlogs_nonnegative"),
        sa.CheckConstraint(
            "attendance_pct >= 0.0 AND attendance_pct <= 100.0",
            name="ck_academic_attendance_range",
        ),
        sa.CheckConstraint("cgpa >= 0.0 AND cgpa <= 10.0", name="ck_academic_cgpa_range"),
        sa.CheckConstraint("semester >= 1 AND semester <= 12", name="ck_academic_semester_range"),
        sa.ForeignKeyConstraint(["college_id"], ["colleges.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["student_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("student_id", "semester", name="uq_academic_records_student_semester"),
    )
    op.create_index(
        "ix_academic_records_student_id", "academic_records", ["student_id"], unique=False
    )

    op.create_table(
        "platform_accounts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("github_username", sa.String(length=255), nullable=True),
        sa.Column("leetcode_username", sa.String(length=255), nullable=True),
        sa.Column("linkedin_url", sa.String(length=500), nullable=True),
        sa.Column("github_status", sa.String(length=32), nullable=False),
        sa.Column("leetcode_status", sa.String(length=32), nullable=False),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sync_metadata_json", JSONB_TYPE, nullable=True),
        sa.ForeignKeyConstraint(["student_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("student_id"),
    )

    op.create_table(
        "platform_metrics",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("total_commits", sa.Integer(), nullable=False),
        sa.Column("public_repos", sa.Integer(), nullable=False),
        sa.Column("github_stars", sa.Integer(), nullable=False),
        sa.Column("problems_solved", sa.Integer(), nullable=False),
        sa.Column("easy_solved", sa.Integer(), nullable=False),
        sa.Column("medium_solved", sa.Integer(), nullable=False),
        sa.Column("hard_solved", sa.Integer(), nullable=False),
        sa.Column("contest_rating", sa.Float(), nullable=False),
        sa.Column("languages_json", JSONB_TYPE, nullable=True),
        sa.Column("raw_payload_json", JSONB_TYPE, nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["student_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_platform_metrics_student_provider",
        "platform_metrics",
        ["student_id", "provider"],
        unique=False,
    )

    op.create_table(
        "skill_assessments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("dsa_score", sa.Float(), nullable=False),
        sa.Column("python_prof", sa.Float(), nullable=False),
        sa.Column("cpp_prof", sa.Float(), nullable=False),
        sa.Column("aiml_knowledge", sa.Float(), nullable=False),
        sa.Column("total_commits", sa.Integer(), nullable=False),
        sa.Column("problems_solved", sa.Integer(), nullable=False),
        sa.Column("contest_rating", sa.Float(), nullable=False),
        sa.Column("project_count", sa.Integer(), nullable=False),
        sa.Column("communication_score", sa.Float(), nullable=False),
        sa.Column("internship_exp", sa.Integer(), nullable=False),
        sa.Column("extra_skills_json", JSONB_TYPE, nullable=True),
        sa.CheckConstraint(
            "aiml_knowledge >= 0.0 AND aiml_knowledge <= 100.0",
            name="ck_skill_aiml_range",
        ),
        sa.CheckConstraint(
            "communication_score >= 0.0 AND communication_score <= 100.0",
            name="ck_skill_comm_range",
        ),
        sa.CheckConstraint("contest_rating >= 0.0", name="ck_skill_rating_nonnegative"),
        sa.CheckConstraint("cpp_prof >= 0.0 AND cpp_prof <= 100.0", name="ck_skill_cpp_range"),
        sa.CheckConstraint("dsa_score >= 0.0 AND dsa_score <= 100.0", name="ck_skill_dsa_range"),
        sa.CheckConstraint("internship_exp >= 0", name="ck_skill_internship_nonnegative"),
        sa.CheckConstraint("problems_solved >= 0", name="ck_skill_problems_nonnegative"),
        sa.CheckConstraint("project_count >= 0", name="ck_skill_projects_nonnegative"),
        sa.CheckConstraint(
            "python_prof >= 0.0 AND python_prof <= 100.0",
            name="ck_skill_python_range",
        ),
        sa.CheckConstraint("total_commits >= 0", name="ck_skill_commits_nonnegative"),
        sa.ForeignKeyConstraint(["student_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("student_id"),
    )

    op.create_table(
        "predictions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("legacy_prediction_id", sa.Integer(), nullable=True),
        sa.Column("model_version", sa.String(length=64), nullable=False),
        sa.Column("placement_probability", sa.Float(), nullable=True),
        sa.Column("readiness_tier", sa.String(length=64), nullable=True),
        sa.Column("predicted_next_cgpa", sa.Float(), nullable=True),
        sa.Column("feature_vector_json", JSONB_TYPE, nullable=True),
        sa.ForeignKeyConstraint(["student_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("legacy_prediction_id"),
    )
    op.create_index("ix_predictions_student_id", "predictions", ["student_id"], unique=False)

    op.create_table(
        "prediction_explanations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("prediction_id", sa.Uuid(), nullable=False),
        sa.Column("method", sa.String(length=32), nullable=False),
        sa.Column("base_value", sa.Float(), nullable=True),
        sa.Column("shap_values_json", JSONB_TYPE, nullable=True),
        sa.Column("top_factors_json", JSONB_TYPE, nullable=True),
        sa.ForeignKeyConstraint(["prediction_id"], ["predictions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("prediction_id"),
    )

    op.create_table(
        "career_matches",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("prediction_id", sa.Uuid(), nullable=True),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("career_path_id", sa.Uuid(), nullable=True),
        sa.Column("career_title", sa.String(length=200), nullable=False),
        sa.Column("match_pct", sa.Float(), nullable=False),
        sa.Column("rank", sa.Integer(), nullable=False),
        sa.Column("gap_summary_json", JSONB_TYPE, nullable=True),
        sa.ForeignKeyConstraint(["career_path_id"], ["career_paths.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["prediction_id"], ["predictions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["student_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_career_matches_prediction_id", "career_matches", ["prediction_id"], unique=False
    )
    op.create_index(
        "ix_career_matches_student_id", "career_matches", ["student_id"], unique=False
    )
    op.create_index(
        "ix_career_matches_student_rank", "career_matches", ["student_id", "rank"], unique=False
    )

    op.create_table(
        "roadmaps",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("target_career_path", sa.String(length=200), nullable=False),
        sa.Column("skill_gaps_json", JSONB_TYPE, nullable=True),
        sa.Column("phases_json", JSONB_TYPE, nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(["student_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_roadmaps_student_id", "roadmaps", ["student_id"], unique=False)
    op.create_index(
        "ix_roadmaps_student_target",
        "roadmaps",
        ["student_id", "target_career_path"],
        unique=False,
    )
    op.create_index(
        "uq_roadmaps_active_student_target",
        "roadmaps",
        ["student_id", "target_career_path"],
        unique=True,
        postgresql_where=sa.text("is_active IS TRUE"),
        sqlite_where=sa.text("is_active = 1"),
    )

    op.create_table(
        "roadmap_tasks",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("roadmap_id", sa.Uuid(), nullable=False),
        sa.Column("phase_number", sa.Integer(), nullable=False),
        sa.Column("phase_title", sa.String(length=200), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("priority", sa.String(length=32), nullable=False),
        sa.Column("estimated_hours", sa.Float(), nullable=True),
        sa.Column("is_completed", sa.Boolean(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["roadmap_id"], ["roadmaps.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_roadmap_tasks_roadmap_id", "roadmap_tasks", ["roadmap_id"], unique=False)

    op.create_table(
        "interview_sessions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("target_role", sa.String(length=150), nullable=False),
        sa.Column("difficulty", sa.String(length=64), nullable=False),
        sa.Column("mode", sa.String(length=32), nullable=False),
        sa.Column("overall_score", sa.Float(), nullable=True),
        sa.Column("readiness_grade", sa.String(length=64), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("summary_json", JSONB_TYPE, nullable=True),
        sa.ForeignKeyConstraint(["student_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_interview_sessions_student_id", "interview_sessions", ["student_id"], unique=False
    )

    op.create_table(
        "interview_responses",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("question_code", sa.String(length=100), nullable=False),
        sa.Column("question_title", sa.String(length=300), nullable=False),
        sa.Column("answer_text", sa.Text(), nullable=False),
        sa.Column("duration_seconds", sa.Integer(), nullable=True),
        sa.Column("score", sa.Float(), nullable=True),
        sa.Column("feedback_json", JSONB_TYPE, nullable=True),
        sa.ForeignKeyConstraint(["session_id"], ["interview_sessions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_interview_responses_session_id",
        "interview_responses",
        ["session_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_interview_responses_session_id", table_name="interview_responses")
    op.drop_table("interview_responses")
    op.drop_index("ix_interview_sessions_student_id", table_name="interview_sessions")
    op.drop_table("interview_sessions")
    op.drop_index("ix_roadmap_tasks_roadmap_id", table_name="roadmap_tasks")
    op.drop_table("roadmap_tasks")
    op.drop_index("uq_roadmaps_active_student_target", table_name="roadmaps")
    op.drop_index("ix_roadmaps_student_target", table_name="roadmaps")
    op.drop_index("ix_roadmaps_student_id", table_name="roadmaps")
    op.drop_table("roadmaps")
    op.drop_index("ix_career_matches_student_rank", table_name="career_matches")
    op.drop_index("ix_career_matches_student_id", table_name="career_matches")
    op.drop_index("ix_career_matches_prediction_id", table_name="career_matches")
    op.drop_table("career_matches")
    op.drop_table("prediction_explanations")
    op.drop_index("ix_predictions_student_id", table_name="predictions")
    op.drop_table("predictions")
    op.drop_table("skill_assessments")
    op.drop_index("ix_platform_metrics_student_provider", table_name="platform_metrics")
    op.drop_table("platform_metrics")
    op.drop_table("platform_accounts")
    op.drop_index("ix_academic_records_student_id", table_name="academic_records")
    op.drop_table("academic_records")
    op.drop_index("ix_audit_logs_actor_user_id", table_name="audit_logs")
    op.drop_index("ix_audit_logs_actor_action", table_name="audit_logs")
    op.drop_index("ix_audit_logs_action", table_name="audit_logs")
    op.drop_table("audit_logs")
    op.drop_index("ix_verification_tokens_user_purpose", table_name="verification_tokens")
    op.drop_index("ix_verification_tokens_token_hash", table_name="verification_tokens")
    op.drop_table("verification_tokens")
    op.drop_index("ix_oauth_accounts_user_id", table_name="oauth_accounts")
    op.drop_table("oauth_accounts")
    op.drop_index("ix_refresh_sessions_user_id", table_name="refresh_sessions")
    op.drop_index("ix_refresh_sessions_token_jti", table_name="refresh_sessions")
    op.drop_index("ix_refresh_sessions_family_id", table_name="refresh_sessions")
    op.drop_table("refresh_sessions")
    op.drop_table("student_profiles")
    op.drop_index("ix_user_roles_user_id", table_name="user_roles")
    op.drop_index("uq_user_role_global", table_name="user_roles")
    op.drop_table("user_roles")
    op.drop_index("ix_users_legacy_student_id", table_name="users")
    op.drop_index("ix_users_email", table_name="users")
    op.drop_index("ix_users_deleted_at", table_name="users")
    op.drop_index("ix_users_college_id", table_name="users")
    op.drop_table("users")
    op.drop_index("ix_career_paths_slug", table_name="career_paths")
    op.drop_table("career_paths")
    op.drop_index("ix_roles_name", table_name="roles")
    op.drop_table("roles")
    op.drop_index("ix_colleges_domain", table_name="colleges")
    op.drop_index("ix_colleges_deleted_at", table_name="colleges")
    op.drop_index("ix_colleges_code", table_name="colleges")
    op.drop_table("colleges")
