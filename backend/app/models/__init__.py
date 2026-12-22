"""ORM model package exporting all domain tables for SQLAlchemy and Alembic discovery."""

from app.models.academic import AcademicRecord
from app.models.audit import AuditLog
from app.models.auth import OAuthAccount, RefreshSession, VerificationToken
from app.models.career import CareerMatch, CareerPath
from app.models.college import College
from app.models.interview import InterviewResponse, InterviewSession
from app.models.platform import PlatformAccount, PlatformMetric
from app.models.prediction import Prediction, PredictionExplanation
from app.models.rbac import Role, RoleName, UserRole
from app.models.roadmap import Roadmap, RoadmapTask
from app.models.skill import SkillAssessment
from app.models.user import StudentProfile, User

__all__ = [
    "AcademicRecord",
    "AuditLog",
    "CareerMatch",
    "CareerPath",
    "College",
    "InterviewResponse",
    "InterviewSession",
    "OAuthAccount",
    "PlatformAccount",
    "PlatformMetric",
    "Prediction",
    "PredictionExplanation",
    "RefreshSession",
    "Role",
    "RoleName",
    "Roadmap",
    "RoadmapTask",
    "SkillAssessment",
    "StudentProfile",
    "User",
    "UserRole",
    "VerificationToken",
]
