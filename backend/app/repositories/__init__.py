"""Repository package encapsulating PostgreSQL/SQLAlchemy 2.0 queries."""

from app.repositories.academic_repository import AcademicRepository
from app.repositories.auth_repository import AuthRepository
from app.repositories.career_repository import CareerRepository
from app.repositories.interview_repository import InterviewRepository
from app.repositories.metrics_repository import MetricsRepository
from app.repositories.prediction_repository import PredictionRepository
from app.repositories.roadmap_repository import RoadmapRepository
from app.repositories.user_repository import UserRepository

__all__ = [
    "AcademicRepository",
    "AuthRepository",
    "CareerRepository",
    "InterviewRepository",
    "MetricsRepository",
    "PredictionRepository",
    "RoadmapRepository",
    "UserRepository",
]
