"""
Admin Dashboard API & Authorization Tests

Tests:
    - Role separation (Student vs Admin) & strict backend authorization
    - Admin overview KPIs, recent registrations, intervention alerts
    - Student management CRUD, search, filtering, placement status, bulk import
    - Academic records, semester marks, backlogs, technical skills, certifications, GitHub/LeetCode
    - Career prediction records, recommended roles, skill gaps, improvement suggestions, bulk run
    - Company eligibility shortlister, mentor notes, admin audit logs, announcements
    - Student analytics & platform settings
"""

import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from app import create_app
from app.extensions import db
from app.models import User
from app.services.auth_service import create_admin_user


@pytest.fixture
def app_instance():
    """Create an isolated in-memory test Flask app."""
    app = create_app("testing")
    with app.app_context():
        db.create_all()
        yield app
        db.drop_all()


@pytest.fixture
def client(app_instance):
    return app_instance.test_client()


@pytest.fixture
def admin_creds(app_instance):
    """Provision an admin account inside the test database."""
    with app_instance.app_context():
        create_admin_user({
            "full_name": "Chief Admin",
            "email": "admin@dron.ai",
            "password": "AdminPassword123!",
        })
    return {"email": "admin@dron.ai", "password": "AdminPassword123!"}


@pytest.fixture
def student_creds(client):
    """Register a normal student via public /api/auth/register."""
    payload = {
        "full_name": "Rohan Student",
        "email": "student@dron.ai",
        "password": "StudentPass123!",
        "cohort_year": 2026,
        "academic_branch": "Computer Science & Engineering",
        "role": "admin",
    }
    resp = client.post(
        "/api/auth/register",
        data=json.dumps(payload),
        content_type="application/json",
    )
    assert resp.status_code == 201
    assert resp.get_json()["role"] == "student"
    return payload


def _login_admin(client, creds):
    resp = client.post(
        "/api/admin/auth/login",
        data=json.dumps({"email": creds["email"], "password": creds["password"]}),
        content_type="application/json",
    )
    assert resp.status_code == 200
    return resp.get_json()["access_token"]


def _login_student(client, creds):
    resp = client.post(
        "/api/auth/login",
        data=json.dumps({"email": creds["email"], "password": creds["password"]}),
        content_type="application/json",
    )
    assert resp.status_code == 200
    return resp.get_json()["access_token"]


class TestAdminAuthorization:
    """Verify strict RBAC and isolation between Student and Admin roles."""

    def test_student_cannot_escalate_role_on_register(self, app_instance, student_creds):
        with app_instance.app_context():
            user = User.query.filter_by(email=student_creds["email"]).first()
            assert user is not None
            assert user.role == "student"

    def test_student_blocked_from_admin_login(self, client, student_creds):
        resp = client.post(
            "/api/admin/auth/login",
            data=json.dumps({
                "email": student_creds["email"],
                "password": student_creds["password"],
            }),
            content_type="application/json",
        )
        assert resp.status_code == 403

    @pytest.mark.parametrize(
        "method,path",
        [
            ("GET", "/api/admin/auth/me"),
            ("GET", "/api/admin/overview"),
            ("GET", "/api/admin/analytics"),
            ("GET", "/api/admin/students"),
            ("POST", "/api/admin/students"),
            ("GET", "/api/admin/academics"),
            ("GET", "/api/admin/predictions"),
            ("GET", "/api/admin/settings"),
            ("PUT", "/api/admin/settings"),
            ("POST", "/api/admin/admins"),
            ("GET", "/api/admin/audit-logs"),
            ("GET", "/api/admin/announcements"),
            ("POST", "/api/admin/shortlist"),
        ],
    )
    def test_admin_endpoints_require_auth_and_admin_role(self, client, student_creds, method, path):
        unauth_resp = client.open(path, method=method)
        assert unauth_resp.status_code == 401

        student_token = _login_student(client, student_creds)
        stud_resp = client.open(
            path,
            method=method,
            headers={"Authorization": f"Bearer {student_token}"},
            data=json.dumps({}) if method in ("POST", "PUT") else None,
            content_type="application/json" if method in ("POST", "PUT") else None,
        )
        assert stud_resp.status_code == 403

    def test_admin_login_and_me_never_exposes_password(self, client, admin_creds):
        token = _login_admin(client, admin_creds)
        resp = client.get(
            "/api/admin/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 200
        body = resp.get_json()
        assert body["role"] == "admin"
        assert body["email"] == admin_creds["email"]
        assert "password_hash" not in body


class TestAdminUserAndAcademicCRUD:
    """Verify real DB CRUD, bulk operations, shortlist, notes, audit logs, and announcements."""

    def test_full_admin_workflow(self, client, admin_creds, student_creds):
        admin_token = _login_admin(client, admin_creds)
        headers = {"Authorization": f"Bearer {admin_token}"}

        # 1. Create a second student via Admin API
        create_resp = client.post(
            "/api/admin/students",
            headers=headers,
            data=json.dumps({
                "full_name": "Priya Verma",
                "email": "priya.verma@dron.ai",
                "password": "Pass1234!",
                "cohort_year": 2026,
                "academic_branch": "Information Technology",
            }),
            content_type="application/json",
        )
        assert create_resp.status_code == 201
        priya = create_resp.get_json()["student"]
        priya_id = priya["user"]["student_id"]

        # 2. Bulk import students
        bulk_resp = client.post(
            "/api/admin/students/bulk-import",
            headers=headers,
            data=json.dumps({
                "students": [
                    {
                        "full_name": "Bulk Student",
                        "email": "bulk@dron.ai",
                        "academic_branch": "Computer Science & Engineering",
                        "cohort_year": 2026,
                        "cgpa": 8.4,
                        "semester": 6,
                        "attendance_pct": 90.0,
                        "active_backlogs": 0,
                    },
                    {
                        "full_name": "Duplicate",
                        "email": "priya.verma@dron.ai",
                    },
                ]
            }),
            content_type="application/json",
        )
        assert bulk_resp.status_code == 200
        assert bulk_resp.get_json()["created_count"] == 1
        assert bulk_resp.get_json()["skipped_count"] == 1

        # 3. Update academics & skills for Priya
        acad_resp = client.put(
            f"/api/admin/students/{priya_id}/academics",
            headers=headers,
            data=json.dumps({
                "semester": 6,
                "cgpa": 7.4,
                "sgpa": 7.8,
                "marks_pct": 76.5,
                "attendance_pct": 82.0,
                "active_backlogs": 1,
                "subjects": [{"subject": "OS", "marks": 81, "max_marks": 100, "grade": "A"}],
            }),
            content_type="application/json",
        )
        assert acad_resp.status_code == 200

        skills_resp = client.put(
            f"/api/admin/students/{priya_id}/skills",
            headers=headers,
            data=json.dumps({
                "skills": {
                    "dsa_score": 68.0,
                    "python_prof": 74.0,
                    "technical_skills": ["Python", "SQL"],
                    "certifications": [{"name": "AWS Cloud", "issuer": "Amazon", "year": 2025}],
                }
            }),
            content_type="application/json",
        )
        assert skills_resp.status_code == 200

        # 4. Bulk run assessments
        bulk_pred = client.post(
            "/api/admin/predictions/bulk-run",
            headers=headers,
            data=json.dumps({}),
            content_type="application/json",
        )
        assert bulk_pred.status_code == 200
        assert bulk_pred.get_json()["processed_count"] >= 2

        # 5. Company eligibility shortlister
        shortlist_resp = client.post(
            "/api/admin/shortlist",
            headers=headers,
            data=json.dumps({"min_cgpa": 8.0, "max_backlogs": 0}),
            content_type="application/json",
        )
        assert shortlist_resp.status_code == 200
        eligible = shortlist_resp.get_json()["eligible_students"]
        assert any(s["email"] == "bulk@dron.ai" for s in eligible)
        assert not any(s["email"] == "priya.verma@dron.ai" for s in eligible)

        # 6. Placement status update
        place_resp = client.put(
            f"/api/admin/students/{priya_id}",
            headers=headers,
            data=json.dumps({
                "placement_status": "Placed",
                "placed_company": "Google",
                "placed_package_lpa": 24.5,
            }),
            content_type="application/json",
        )
        assert place_resp.status_code == 200
        assert place_resp.get_json()["student"]["user"]["placement_status"] == "Placed"

        # 7. Mentor notes
        note_resp = client.post(
            f"/api/admin/students/{priya_id}/notes",
            headers=headers,
            data=json.dumps({"category": "Placement", "note_text": "Mock interview scheduled"}),
            content_type="application/json",
        )
        assert note_resp.status_code == 201
        note_id = note_resp.get_json()["note"]["note_id"]

        notes_list = client.get(f"/api/admin/students/{priya_id}/notes", headers=headers)
        assert notes_list.status_code == 200
        assert len(notes_list.get_json()["notes"]) == 1

        del_note = client.delete(f"/api/admin/notes/{note_id}", headers=headers)
        assert del_note.status_code == 200

        # 8. Announcements (admin publish + student read)
        ann_resp = client.post(
            "/api/admin/announcements",
            headers=headers,
            data=json.dumps({
                "title": "TCS Drive Registration",
                "message": "Apply before Friday 5 PM.",
                "priority": "drive",
            }),
            content_type="application/json",
        )
        assert ann_resp.status_code == 201
        ann_id = ann_resp.get_json()["announcement"]["announcement_id"]

        student_token = _login_student(client, student_creds)
        stud_ann = client.get("/api/users/announcements", headers={"Authorization": f"Bearer {student_token}"})
        assert stud_ann.status_code == 200
        assert len(stud_ann.get_json()["announcements"]) == 1

        del_ann = client.delete(f"/api/admin/announcements/{ann_id}", headers=headers)
        assert del_ann.status_code == 200

        # 9. Audit logs
        logs_resp = client.get("/api/admin/audit-logs", headers=headers)
        assert logs_resp.status_code == 200
        assert len(logs_resp.get_json()["logs"]) >= 4

        # 10. Overview & Intervention alerts
        ov_resp = client.get("/api/admin/overview", headers=headers)
        assert ov_resp.status_code == 200
        assert len(ov_resp.get_json()["intervention_alerts"]) >= 1
