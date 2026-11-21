"""
Tests for Input Sanitization, Validation Utilities, Rate Limiting, and Error Handlers
"""

import json
import pytest
from app import create_app
from app.extensions import db
from app.utils.sanitizer import (
    strip_html_tags,
    sanitize_string,
    sanitize_url,
    sanitize_username,
    validate_numeric_bounds,
    validate_integer_bounds,
    sanitize_cgpa,
    sanitize_attendance,
    sanitize_skill_score,
)


class TestInputSanitizer:
    """Test suite for input sanitization and XSS prevention."""

    def test_strip_html_tags_removes_scripts_and_markup(self):
        malicious = "<script>alert('pwned');</script>Hello <b>World</b>"
        cleaned = strip_html_tags(malicious)
        assert cleaned == "Hello World"
        assert "<script>" not in cleaned

    def test_sanitize_string_strips_tags_and_escapes(self):
        payload = "<script>alert('xss')</script>John & Jane <doe>"
        sanitized = sanitize_string(payload)
        assert "<script>" not in sanitized
        assert "alert('xss')" not in sanitized
        assert "John &amp; Jane" in sanitized

    def test_sanitize_string_handles_non_string(self):
        assert sanitize_string(12345) == 12345
        assert sanitize_string(None) is None

    def test_sanitize_url_valid(self):
        assert sanitize_url("https://github.com/rohanjha9260") == "https://github.com/rohanjha9260"
        assert sanitize_url("http://localhost:5000/api") == "http://localhost:5000/api"
        assert sanitize_url("") == ""
        assert sanitize_url(None) == ""

    def test_sanitize_url_invalid_raises_error(self):
        with pytest.raises(ValueError, match="Invalid URL format"):
            sanitize_url("javascript:alert(1)")
        with pytest.raises(ValueError, match="Invalid URL format"):
            sanitize_url("not_a_url")

    def test_sanitize_username_valid(self):
        assert sanitize_username("rohan_jha-92") == "rohan_jha-92"
        assert sanitize_username("") == ""
        assert sanitize_username(None) == ""

    def test_sanitize_username_invalid_raises_error(self):
        with pytest.raises(ValueError, match="Invalid username format"):
            sanitize_username("user<script>")
        with pytest.raises(ValueError, match="Invalid username format"):
            sanitize_username("user name with spaces")


class TestNumericBounds:
    """Test suite for numeric parameter validation."""

    def test_cgpa_bounds(self):
        assert sanitize_cgpa(8.5) == 8.5
        assert sanitize_cgpa(0.0) == 0.0
        assert sanitize_cgpa(10.0) == 10.0
        assert sanitize_cgpa(None) is None

        with pytest.raises(ValueError, match="cgpa must be between 0.0 and 10.0"):
            sanitize_cgpa(-0.1)
        with pytest.raises(ValueError, match="cgpa must be between 0.0 and 10.0"):
            sanitize_cgpa(10.5)

    def test_attendance_bounds(self):
        assert sanitize_attendance(85.5) == 85.5
        assert sanitize_attendance(0.0) == 0.0
        assert sanitize_attendance(100.0) == 100.0

        with pytest.raises(ValueError, match="attendance_pct must be between 0.0 and 100.0"):
            sanitize_attendance(-5.0)
        with pytest.raises(ValueError, match="attendance_pct must be between 0.0 and 100.0"):
            sanitize_attendance(105.0)

    def test_skill_score_bounds(self):
        assert sanitize_skill_score(95.0, "dsa_score") == 95.0
        with pytest.raises(ValueError, match="dsa_score must be between 0.0 and 100.0"):
            sanitize_skill_score(150.0, "dsa_score")

    def test_integer_bounds(self):
        assert validate_integer_bounds(5, 0, 10, "backlogs") == 5
        with pytest.raises(ValueError, match="backlogs must be greater than or equal to 0"):
            validate_integer_bounds(-1, 0, 10, "backlogs")
        with pytest.raises(ValueError, match="backlogs must be less than or equal to 10"):
            validate_integer_bounds(15, 0, 10, "backlogs")


@pytest.fixture
def client():
    app = create_app("testing")
    with app.test_client() as client:
        with app.app_context():
            db.create_all()
        yield client
        with app.app_context():
            db.drop_all()


class TestCentralizedErrorHandlers:
    """Test suite for structured JSON error handling."""

    def test_404_returns_structured_json(self, client):
        resp = client.get("/api/nonexistent-route-xyz")
        assert resp.status_code == 404
        assert resp.is_json
        body = resp.get_json()
        assert body["success"] is False
        assert body["error"]["code"] == 404
        assert "Resource not found" in body["error"]["message"]

    def test_400_malformed_json_returns_structured_json(self, client):
        resp = client.post(
            "/api/auth/register",
            data="{invalid_json:",
            content_type="application/json",
        )
        assert resp.status_code == 400
        assert resp.is_json
        body = resp.get_json()
        assert body["success"] is False
        assert body["error"]["code"] == 400


class TestRateLimiting:
    """Test suite for rate limiting enforcement."""

    def test_auth_rate_limiting_triggers_429(self):
        app = create_app("development")
        with app.test_client() as test_client:
            statuses = []
            for _ in range(15):
                res = test_client.post(
                    "/api/auth/login",
                    data=json.dumps({"email": "test@example.com", "password": "pass"}),
                    content_type="application/json",
                )
                statuses.append(res.status_code)

            assert 429 in statuses
            resp_429 = test_client.post(
                "/api/auth/login",
                data=json.dumps({"email": "test@example.com", "password": "pass"}),
                content_type="application/json",
            )
            assert resp_429.status_code == 429
            assert resp_429.is_json
            body = resp_429.get_json()
            assert body["success"] is False
            assert body["error"]["code"] == 429
            assert "Rate limit exceeded" in body["error"]["message"]


