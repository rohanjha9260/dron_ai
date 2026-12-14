"""
Platform_Settings Model

Key-value store for persisted platform and admin dashboard settings
(e.g., eligibility thresholds, institution branding, academic cycle).
"""

from datetime import datetime, timezone
from app.extensions import db, UTCDateTime


class PlatformSetting(db.Model):
    """SQLAlchemy model for the platform_settings table."""

    __tablename__ = "platform_settings"

    setting_key = db.Column(db.String(100), primary_key=True)
    setting_value = db.Column(db.Text, nullable=False, default="")
    description = db.Column(db.String(255), nullable=True)
    updated_at = db.Column(
        UTCDateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    def to_dict(self):
        return {
            "setting_key": self.setting_key,
            "setting_value": self.setting_value,
            "description": self.description,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }

    def __repr__(self):
        return f"<PlatformSetting {self.setting_key}={self.setting_value}>"
