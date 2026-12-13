"""
Authentication & Authorization Decorators

Provides role-based access control decorators for Flask endpoints.
"""

from functools import wraps
from flask import jsonify
from flask_jwt_extended import verify_jwt_in_request, get_jwt_identity

from app.extensions import db
from app.models.user import User


def admin_required(fn):
    """
    Decorator that restricts endpoint access to authenticated, active users
    with role == 'admin' verified live against the database.
    """

    @wraps(fn)
    def wrapper(*args, **kwargs):
        verify_jwt_in_request()
        identity = get_jwt_identity()
        try:
            user_id = int(identity)
        except (TypeError, ValueError):
            return jsonify({"error": "Invalid authentication token"}), 401

        user = db.session.get(User, user_id)
        if not user:
            return jsonify({"error": "User not found"}), 401

        if not user.is_active:
            return jsonify({"error": "Account is deactivated"}), 403

        if (user.role or "student").lower() != "admin":
            return jsonify({"error": "Admin privileges required"}), 403

        return fn(*args, **kwargs)

    return wrapper
