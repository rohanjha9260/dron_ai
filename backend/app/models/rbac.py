"""Role-based access control (RBAC) models."""

import uuid
from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Index, String, UniqueConstraint, Uuid, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.user import User


class RoleName(StrEnum):
    """Canonical application RBAC role identifiers."""

    STUDENT = "student"
    ADVISOR = "advisor"
    COLLEGE_ADMIN = "college_admin"
    SUPER_ADMIN = "super_admin"


TENANT_SCOPED_ROLES: frozenset[str] = frozenset(
    {RoleName.ADVISOR.value, RoleName.COLLEGE_ADMIN.value}
)


class Role(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """RBAC role catalog entry."""

    __tablename__ = "roles"

    name: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)

    user_roles: Mapped[list["UserRole"]] = relationship(
        "UserRole",
        back_populates="role",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class UserRole(Base, UUIDPrimaryKeyMixin, CreatedAtMixin):
    """Association assigning a role to a user, optionally scoped to a college tenant."""

    __tablename__ = "user_roles"
    __table_args__ = (
        UniqueConstraint("user_id", "role_id", "college_id", name="uq_user_role_college"),
        Index(
            "uq_user_role_global",
            "user_id",
            "role_id",
            unique=True,
            postgresql_where=text("college_id IS NULL"),
            sqlite_where=text("college_id IS NULL"),
        ),
        Index("ix_user_roles_user_id", "user_id"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    role_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("roles.id", ondelete="CASCADE"),
        nullable=False,
    )
    college_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("colleges.id", ondelete="CASCADE"),
        nullable=True,
    )

    user: Mapped["User"] = relationship("User", back_populates="user_roles")
    role: Mapped["Role"] = relationship("Role", back_populates="user_roles")
