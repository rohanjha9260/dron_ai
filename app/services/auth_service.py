"""
Authentication Service

Handles:
    - Password hashing and verification (bcrypt)
    - JWT token creation with role claims
    - User registration logic (student & admin)
    - Login validation and default admin provisioning
"""

import logging
import os
from datetime import datetime, timezone

logger = logging.getLogger(__name__)
MIN_PASSWORD_LENGTH = 8
import bcrypt
from flask_jwt_extended import create_access_token

from app.extensions import db
from app.models.user import User
from app.models.platform_link import PlatformLink
from app.models.skill_vector import SkillVector


def validate_password_strength(password: str) -> None:
    """Enforce minimum password length consistently across student and admin accounts."""
    if not isinstance(password, str) or len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"password_too_short:{MIN_PASSWORD_LENGTH}")


def hash_password(password: str) -> str:
    """
    Hash a plaintext password using bcrypt with an auto-generated salt.

    Returns:
        A UTF-8 decoded bcrypt hash string suitable for VARCHAR(255) storage.
    """
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    """
    Verify a plaintext password against a stored bcrypt hash.
    """
    return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))


def register_student(data: dict) -> dict:
    """
    Register a new student account. Always assigns role='student'.
    """
    required = ("email", "password", "full_name")
    missing = [f for f in required if not data.get(f)]
    if missing:
        raise ValueError("missing_fields")

    email = data["email"].strip().lower()
    if email == "guest@dron.ai":
        raise ValueError("email_taken")
    password = data["password"]
    validate_password_strength(password)
    full_name = data["full_name"].strip()

    if User.query.filter_by(email=email).first():
        raise ValueError("email_taken")

    hashed = hash_password(password)

    user = User(
        full_name=full_name,
        email=email,
        password_hash=hashed,
        role="student",
        is_active=True,
        cohort_year=data.get("cohort_year"),
        academic_branch=data.get("academic_branch"),
    )
    db.session.add(user)
    db.session.flush()

    platform_link = PlatformLink(student_id=user.student_id)
    skill_vector = SkillVector(student_id=user.student_id)
    db.session.add(platform_link)
    db.session.add(skill_vector)

    db.session.commit()

    return {
        "student_id": user.student_id,
        "role": user.role,
        "message": "Registration successful",
    }


def authenticate_student(email: str, password: str, require_admin: bool = False) -> dict:
    """
    Authenticate a user (student or admin) and issue a JWT access token.
    """
    user = User.query.filter_by(email=email.strip().lower()).first()
    if not user:
        raise ValueError("invalid_credentials")

    if not verify_password(password, user.password_hash):
        raise ValueError("invalid_credentials")

    if not user.is_active:
        raise PermissionError("account_deactivated")

    user_role = (user.role or "student").lower()
    if require_admin and user_role != "admin":
        raise PermissionError("admin_required")

    user.last_login_at = datetime.now(timezone.utc)
    db.session.commit()

    access_token = create_access_token(
        identity=str(user.student_id),
        additional_claims={"role": user_role},
    )

    return {
        "access_token": access_token,
        "student_id": user.student_id,
        "role": user_role,
        "full_name": user.full_name,
        "email": user.email,
    }


def create_admin_user(data: dict) -> dict:
    """Create a new admin user account (callable only from authorized admin services/CLI)."""
    required = ("email", "password", "full_name")
    missing = [f for f in required if not data.get(f)]
    if missing:
        raise ValueError("missing_fields")

    validate_password_strength(data["password"])

    email = data["email"].strip().lower()
    if User.query.filter_by(email=email).first():
        raise ValueError("email_taken")

    admin = User(
        full_name=data["full_name"].strip(),
        email=email,
        password_hash=hash_password(data["password"]),
        role="admin",
        is_active=True,
        academic_branch=data.get("academic_branch") or "Administration",
    )
    db.session.add(admin)
    db.session.commit()
    return admin.to_dict()


def ensure_default_admin() -> None:
    """
    Ensure at least one admin account exists in the database for initial access.

    In non-development environments, ADMIN_EMAIL and ADMIN_PASSWORD must be
    explicitly configured. Never auto-promotes an existing student account.
    """
    import logging
    logger = logging.getLogger(__name__)

    existing_admin = User.query.filter_by(role="admin").first()
    if existing_admin:
        return

    admin_email = os.getenv("ADMIN_EMAIL", "").strip().lower()
    admin_password = os.getenv("ADMIN_PASSWORD", "")

    if not admin_email or not admin_password:
        logger.warning(
            "No admin account exists and ADMIN_EMAIL/ADMIN_PASSWORD are not set. "
            "Skipping automatic admin provisioning."
        )
        return

    validate_password_strength(admin_password)

    admin_name = os.getenv("ADMIN_NAME", "System Administrator").strip()

    existing_user = User.query.filter_by(email=admin_email).first()
    if existing_user:
        logger.warning(
            "Cannot auto-provision default admin: email '%s' is already registered as '%s'.",
            admin_email,
            existing_user.role,
        )
        return

    admin = User(
        full_name=admin_name,
        email=admin_email,
        password_hash=hash_password(admin_password),
        role="admin",
        is_active=True,
        academic_branch="Administration",
    )
    db.session.add(admin)
    db.session.commit()


def get_or_create_guest_student() -> dict:
    """
    Get or create a dedicated guest student account and issue a JWT token.
    Allows prospective students to explore all platform features without registering.
    """
    from app.models.academic import AcademicHistory
    from sqlalchemy.exc import IntegrityError

    guest_email = "guest@dron.ai"
    user = User.query.filter_by(email=guest_email).first()
    needs_verification = False

    if user:
        if user.full_name != "Guest Student":
            raise ValueError("Reserved guest email in use by non-guest account")
        needs_verification = True
    else:
        try:
            user = User(
                full_name="Guest Student",
                email=guest_email,
                password_hash=hash_password("guest_demo_password_123"),
                role="student",
                is_active=True,
                cohort_year=2026,
                academic_branch="Computer Science & Engineering",
            )
            db.session.add(user)
            db.session.flush()

            academic = AcademicHistory(
                student_id=user.student_id,
                semester=6,
                cgpa=8.2,
                attendance_pct=85.0,
                active_backlogs=0,
            )
            db.session.add(academic)

            platform_link = PlatformLink(
                student_id=user.student_id,
                github_username="demo-student",
                leetcode_username="demo-coder",
            )
            db.session.add(platform_link)

            skill_vector = SkillVector(
                student_id=user.student_id,
                dsa_score=72.0,
                python_prof=78.0,
                cpp_prof=65.0,
                aiml_knowledge=70.0,
                total_commits=180,
                problems_solved=240,
                contest_rating=1550.0,
                project_count=4,
                communication_score=75.0,
                internship_exp=3,
            )
            db.session.add(skill_vector)
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            user = User.query.filter_by(email=guest_email).first()
            if not user:
                raise ValueError("Failed to provision guest user after IntegrityError")
            needs_verification = True

    if needs_verification:
        if not user.academic_records:
            academic = AcademicHistory(
                student_id=user.student_id,
                semester=6,
                cgpa=8.2,
                attendance_pct=85.0,
                active_backlogs=0,
            )
            db.session.add(academic)
        if not user.platform_link:
            platform_link = PlatformLink(
                student_id=user.student_id,
                github_username="demo-student",
                leetcode_username="demo-coder",
            )
            db.session.add(platform_link)
        if not user.skill_vector:
            skill_vector = SkillVector(
                student_id=user.student_id,
                dsa_score=72.0,
                python_prof=78.0,
                cpp_prof=65.0,
                aiml_knowledge=70.0,
                total_commits=180,
                problems_solved=240,
                contest_rating=1550.0,
                project_count=4,
                communication_score=75.0,
                internship_exp=3,
            )
            db.session.add(skill_vector)
        db.session.commit()

    access_token = create_access_token(
        identity=str(user.student_id),
        additional_claims={"role": user.role or "student"},
    )

    return {
        "access_token": access_token,
        "student_id": user.student_id,
        "role": user.role or "student",
        "full_name": user.full_name,
        "is_guest": True,
        "message": "Welcome, Guest Student! Exploring in Guest Mode.",
    }
