"""College/tenant institution model for multi-tenant student scoping."""

from typing import TYPE_CHECKING, Any

from sqlalchemy import Boolean, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import (
    Base,
    JSONBType,
    SoftDeleteMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
)

if TYPE_CHECKING:
    from app.models.user import User


class College(Base, UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin):
    """Partner college or institutional tenant entity."""

    __tablename__ = "colleges"

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    domain: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    settings_json: Mapped[dict[str, Any] | None] = mapped_column(JSONBType, nullable=True)

    users: Mapped[list["User"]] = relationship(
        "User",
        back_populates="college",
        passive_deletes=True,
    )
