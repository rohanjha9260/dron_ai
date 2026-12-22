"""User, profile, tenant college, and RBAC data-access repository."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.college import College
from app.models.platform import PlatformAccount
from app.models.rbac import Role, RoleName, UserRole
from app.models.skill import SkillAssessment
from app.models.user import StudentProfile, User


class UserRepository:
    """Async repository handling user, profile, college, and RBAC persistence."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_by_id(self, user_id: uuid.UUID) -> User | None:
        """Fetch an active, non-deleted user with profile and roles eagerly loaded."""
        stmt = (
            select(User)
            .where(User.id == user_id, User.deleted_at.is_(None))
            .options(
                selectinload(User.profile),
                selectinload(User.user_roles).selectinload(UserRole.role),
            )
        )
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_email(self, email: str) -> User | None:
        """Fetch a non-deleted user by normalized lowercase email."""
        normalized = email.strip().lower()
        stmt = (
            select(User)
            .where(User.email == normalized, User.deleted_at.is_(None))
            .options(
                selectinload(User.profile),
                selectinload(User.user_roles).selectinload(UserRole.role),
            )
        )
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def get_college_by_code(self, code: str) -> College | None:
        """Look up an active college tenant by slug/code."""
        stmt = select(College).where(
            College.code == code.strip().lower(),
            College.deleted_at.is_(None),
            College.is_active.is_(True),
        )
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def get_or_create_role(self, role_name: RoleName | str) -> Role:
        """Ensure an RBAC Role row exists and return it."""
        name_str = str(role_name.value if isinstance(role_name, RoleName) else role_name)
        stmt = select(Role).where(Role.name == name_str)
        result = await self.db.execute(stmt)
        role = result.scalar_one_or_none()
        if role is None:
            role = Role(name=name_str, description=f"Default {name_str} role")
            self.db.add(role)
            await self.db.flush()
        return role

    async def assign_role(
        self,
        *,
        user_id: uuid.UUID,
        role_name: RoleName | str,
        college_id: uuid.UUID | None = None,
    ) -> UserRole:
        """Assign an RBAC role to a user idempotently."""
        role = await self.get_or_create_role(role_name)
        stmt = select(UserRole).where(
            UserRole.user_id == user_id,
            UserRole.role_id == role.id,
            UserRole.college_id == college_id,
        )
        existing = (await self.db.execute(stmt)).scalar_one_or_none()
        if existing is not None:
            return existing

        user_role = UserRole(user_id=user_id, role_id=role.id, college_id=college_id)
        self.db.add(user_role)
        await self.db.flush()
        return user_role

    async def create_student_account(
        self,
        *,
        email: str,
        password_hash: str | None,
        full_name: str,
        cohort_year: int | None = None,
        academic_branch: str | None = None,
        college_id: uuid.UUID | None = None,
        is_verified: bool = False,
        github_username: str | None = None,
    ) -> User:
        """Create User + StudentProfile + PlatformAccount + SkillAssessment + STUDENT role."""
        user = User(
            email=email.strip().lower(),
            password_hash=password_hash,
            college_id=college_id,
            is_active=True,
            is_verified=is_verified,
            is_guest=False,
        )
        self.db.add(user)
        await self.db.flush()

        profile = StudentProfile(
            user_id=user.id,
            full_name=full_name.strip(),
            cohort_year=cohort_year,
            academic_branch=academic_branch.strip() if academic_branch else None,
        )
        platform_account = PlatformAccount(
            student_id=user.id,
            github_username=github_username,
            github_status="linked" if github_username else "unlinked",
        )
        skill_assessment = SkillAssessment(student_id=user.id)
        self.db.add_all([profile, platform_account, skill_assessment])
        await self.assign_role(
            user_id=user.id,
            role_name=RoleName.STUDENT,
            college_id=college_id,
        )
        await self.db.flush()
        created = await self.get_by_id(user.id)
        assert created is not None
        return created

    async def touch_last_login(self, user: User) -> None:
        """Record the user's latest successful login timestamp."""
        user.last_login_at = datetime.now(UTC)
        await self.db.flush()
