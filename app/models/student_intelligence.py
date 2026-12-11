"""
Student Intelligence Profile Model

Extends the Dron-AI student schema with a normalized 1-to-1 extension table
(`student_intelligence_profiles`) storing multi-section intake data:
    - Extended academic fields (diploma_pct, historical_backlogs, semester_records)
    - Categorized tech stack, coding platforms, domain interests
    - Self-reported soft skills (with explicit Not Assessed support)
    - Structured projects, internships, certifications/extracurriculars
    - Learning habits & career preferences
    - Optional assessment records (Not Started / In Progress / Completed / Skipped)
    - Manual telemetry fallback & consent
"""

import json
from datetime import datetime, timezone
from app.extensions import db, UTCDateTime


def _safe_json_load(raw: str | None, default):
    if not raw:
        return default
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, type(default)) else default
    except (ValueError, TypeError):
        return default


class StudentIntelligenceProfile(db.Model):
    """One-to-one extended student intelligence profile linked to users_master."""

    __tablename__ = "student_intelligence_profiles"

    student_id = db.Column(
        db.Integer,
        db.ForeignKey("users_master.student_id", ondelete="CASCADE"),
        primary_key=True,
    )

    # Academic extensions
    diploma_pct = db.Column(db.Float, nullable=True)
    historical_backlogs = db.Column(db.Integer, default=0, nullable=False)
    semester_records_json = db.Column(db.Text, nullable=True)

    # Technical & experience extensions
    cp_experience = db.Column(db.String(80), nullable=True)
    coding_platforms_json = db.Column(db.Text, nullable=True)
    domain_interests_json = db.Column(db.Text, nullable=True)
    tech_stack_json = db.Column(db.Text, nullable=True)
    soft_skills_json = db.Column(db.Text, nullable=True)
    projects_json = db.Column(db.Text, nullable=True)
    internships_json = db.Column(db.Text, nullable=True)
    certifications_json = db.Column(db.Text, nullable=True)
    resume_name = db.Column(db.String(255), nullable=True)

    # Learning habits, career preferences, optional assessments & telemetry fallback
    learning_habits_json = db.Column(db.Text, nullable=True)
    career_preferences_json = db.Column(db.Text, nullable=True)
    assessments_json = db.Column(db.Text, nullable=True)
    manual_telemetry_json = db.Column(db.Text, nullable=True)
    telemetry_consent = db.Column(db.Boolean, default=True, nullable=False)
    completion_pct = db.Column(db.Integer, default=0, nullable=False)

    created_at = db.Column(
        UTCDateTime, default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at = db.Column(
        UTCDateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    def to_dict(self) -> dict:
        return {
            "student_id": self.student_id,
            "diploma_pct": self.diploma_pct,
            "historical_backlogs": self.historical_backlogs,
            "semester_records": _safe_json_load(self.semester_records_json, []),
            "cp_experience": self.cp_experience,
            "coding_platforms": _safe_json_load(self.coding_platforms_json, []),
            "domain_interests": _safe_json_load(self.domain_interests_json, []),
            "tech_stack": _safe_json_load(self.tech_stack_json, []),
            "soft_skills": _safe_json_load(self.soft_skills_json, {}),
            "projects": _safe_json_load(self.projects_json, []),
            "internships": _safe_json_load(self.internships_json, []),
            "certifications": _safe_json_load(self.certifications_json, []),
            "resume_name": self.resume_name,
            "learning_habits": _safe_json_load(self.learning_habits_json, {}),
            "career_preferences": _safe_json_load(self.career_preferences_json, {}),
            "assessments": _safe_json_load(self.assessments_json, {}),
            "manual_telemetry": _safe_json_load(self.manual_telemetry_json, {}),
            "telemetry_consent": self.telemetry_consent,
            "completion_pct": self.completion_pct,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
