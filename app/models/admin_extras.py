"""
Admin Extended Models

Includes:
    - MentorNote      : Counselor / Admin remarks linked to a student
    - AdminAuditLog   : Timestamped audit trail of administrative actions
    - Announcement    : Placement drive & deadline announcements
"""

from datetime import datetime, timezone
from app.extensions import db, UTCDateTime


class MentorNote(db.Model):
    """Counseling / intervention notes attached to a student."""

    __tablename__ = "mentor_notes"

    note_id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    student_id = db.Column(
        db.Integer,
        db.ForeignKey("users_master.student_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    admin_id = db.Column(
        db.Integer,
        db.ForeignKey("users_master.student_id", ondelete="SET NULL"),
        nullable=True,
    )
    admin_name = db.Column(db.String(150), nullable=True)
    category = db.Column(db.String(50), default="General", nullable=False)
    note_text = db.Column(db.Text, nullable=False)
    created_at = db.Column(
        UTCDateTime, default=lambda: datetime.now(timezone.utc), nullable=False
    )

    def to_dict(self):
        return {
            "note_id": self.note_id,
            "student_id": self.student_id,
            "admin_id": self.admin_id,
            "admin_name": self.admin_name or "Administrator",
            "category": self.category,
            "note_text": self.note_text,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class AdminAuditLog(db.Model):
    """Immutable audit log of administrative actions."""

    __tablename__ = "admin_audit_logs"

    log_id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    admin_id = db.Column(db.Integer, nullable=True, index=True)
    admin_email = db.Column(db.String(255), nullable=False)
    action = db.Column(db.String(80), nullable=False, index=True)
    target_type = db.Column(db.String(50), nullable=True)
    target_id = db.Column(db.String(100), nullable=True)
    details = db.Column(db.Text, nullable=True)
    created_at = db.Column(
        UTCDateTime, default=lambda: datetime.now(timezone.utc), nullable=False
    )

    def to_dict(self):
        return {
            "log_id": self.log_id,
            "admin_id": self.admin_id,
            "admin_email": self.admin_email,
            "action": self.action,
            "target_type": self.target_type,
            "target_id": self.target_id,
            "details": self.details,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class Announcement(db.Model):
    """Platform-wide placement drive & deadline announcements."""

    __tablename__ = "announcements"

    announcement_id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    title = db.Column(db.String(200), nullable=False)
    message = db.Column(db.Text, nullable=False)
    priority = db.Column(db.String(20), default="info", nullable=False)
    created_by_id = db.Column(db.Integer, nullable=True)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(
        UTCDateTime, default=lambda: datetime.now(timezone.utc), nullable=False
    )

    def to_dict(self):
        return {
            "announcement_id": self.announcement_id,
            "title": self.title,
            "message": self.message,
            "priority": self.priority,
            "is_active": bool(self.is_active),
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
