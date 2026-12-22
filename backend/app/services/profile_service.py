"""Student profile, skills, and consolidated dashboard data service."""

import uuid

from fastapi import status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.core.logging import request_id_ctx
from app.models.academic import AcademicRecord
from app.models.platform import PlatformAccount
from app.models.skill import SkillAssessment
from app.models.user import StudentProfile, User
from app.repositories.academic_repository import AcademicRepository
from app.repositories.auth_repository import AuthRepository
from app.repositories.metrics_repository import MetricsRepository
from app.repositories.user_repository import UserRepository
from app.schemas.user import ProfileUpdateRequest, SkillAssessmentUpdate

_SKILL_FIELDS = (
    "dsa_score",
    "python_prof",
    "cpp_prof",
    "aiml_knowledge",
    "communication_score",
    "total_commits",
    "problems_solved",
    "contest_rating",
    "project_count",
    "internship_exp",
    "extra_skills_json",
)


def _clean_handle(val: str | None) -> str | None:
    if val is None:
        return None
    stripped = val.strip()
    return stripped or None


class ProfileService:
    """Service coordinating student profile, academics, platform links, and skill vectors."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.users = UserRepository(db)
        self.academics = AcademicRepository(db)
        self.metrics = MetricsRepository(db)
        self.auth = AuthRepository(db)

    async def _require_user(self, student_id: uuid.UUID) -> User:
        user = await self.users.get_by_id(student_id)
        if user is None:
            raise AppError(status_code=status.HTTP_404_NOT_FOUND, message="Profile not found")
        return user

    async def get_full_profile(
        self, student_id: uuid.UUID
    ) -> tuple[User, list[AcademicRecord], PlatformAccount, SkillAssessment]:
        """Load complete student profile, lazily initializing platform/skill extension rows."""
        user = await self._require_user(student_id)
        academics = await self.academics.list_by_student(student_id)
        account = await self.metrics.get_or_create_platform_account(student_id)
        skills = await self.metrics.get_or_create_skill_assessment(student_id)
        await self.db.commit()
        return user, academics, account, skills

    async def update_profile(
        self,
        student_id: uuid.UUID,
        payload: ProfileUpdateRequest,
        *,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> tuple[User, list[AcademicRecord], PlatformAccount, SkillAssessment]:
        """Update profile metadata plus optional nested academics, platform links, and skills."""
        user = await self._require_user(student_id)

        profile_fields = payload.model_fields_set & {
            "full_name",
            "cohort_year",
            "academic_branch",
            "target_career_slug",
            "bio",
        }
        if profile_fields:
            profile = user.profile
            if profile is None:
                profile = StudentProfile(user_id=user.id, full_name=payload.full_name or "Student")
                self.db.add(profile)
            if payload.full_name is not None:
                cleaned_name = payload.full_name.strip()
                if not cleaned_name:
                    raise AppError(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        message="full_name cannot be blank",
                    )
                profile.full_name = cleaned_name
            if "cohort_year" in payload.model_fields_set:
                profile.cohort_year = payload.cohort_year
            if "academic_branch" in payload.model_fields_set:
                profile.academic_branch = _clean_handle(payload.academic_branch)
            if "target_career_slug" in payload.model_fields_set:
                profile.target_career_slug = _clean_handle(payload.target_career_slug)
            if "bio" in payload.model_fields_set:
                profile.bio = _clean_handle(payload.bio)

        if payload.academics is not None:
            for item in payload.academics:
                await self.academics.upsert_semester(
                    student_id=user.id,
                    college_id=user.college_id,
                    semester=item.semester,
                    cgpa=item.cgpa,
                    attendance_pct=item.attendance_pct,
                    active_backlogs=item.active_backlogs,
                    source=item.source,
                )

        if payload.platform_links is not None:
            account = await self.metrics.get_or_create_platform_account(user.id)
            links = payload.platform_links
            if "github_username" in links.model_fields_set:
                gh = _clean_handle(links.github_username)
                account.github_username = gh
                account.github_status = "linked" if gh else "unlinked"
            if "leetcode_username" in links.model_fields_set:
                lc = _clean_handle(links.leetcode_username)
                account.leetcode_username = lc
                account.leetcode_status = "linked" if lc else "unlinked"
            if "linkedin_url" in links.model_fields_set:
                account.linkedin_url = _clean_handle(links.linkedin_url)

        if payload.skills is not None:
            await self._apply_skill_updates(user.id, payload.skills)

        await self.auth.record_audit(
            action="profile.updated",
            actor_user_id=user.id,
            college_id=user.college_id,
            resource_type="student_profile",
            resource_id=str(user.id),
            ip_address=ip_address,
            user_agent=user_agent,
            request_id=request_id_ctx.get(),
        )
        await self.db.commit()
        return await self.get_full_profile(user.id)

    async def get_skills(self, student_id: uuid.UUID) -> SkillAssessment:
        """Fetch or initialize student skill assessment vector."""
        await self._require_user(student_id)
        skills = await self.metrics.get_or_create_skill_assessment(student_id)
        await self.db.commit()
        return skills

    async def update_skills(
        self,
        student_id: uuid.UUID,
        payload: SkillAssessmentUpdate,
        *,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> SkillAssessment:
        """Update specific skill assessment dimensions atomically."""
        user = await self._require_user(student_id)
        skills = await self._apply_skill_updates(user.id, payload)
        await self.auth.record_audit(
            action="skills.updated",
            actor_user_id=user.id,
            college_id=user.college_id,
            resource_type="skill_assessment",
            resource_id=str(skills.id),
            ip_address=ip_address,
            user_agent=user_agent,
            request_id=request_id_ctx.get(),
        )
        await self.db.commit()
        return skills

    async def _apply_skill_updates(
        self, student_id: uuid.UUID, payload: SkillAssessmentUpdate
    ) -> SkillAssessment:
        skills = await self.metrics.get_or_create_skill_assessment(student_id)
        for field_name in _SKILL_FIELDS:
            if field_name in payload.model_fields_set:
                val = getattr(payload, field_name)
                if val is not None or field_name == "extra_skills_json":
                    setattr(skills, field_name, val)
        await self.db.flush()
        return skills
