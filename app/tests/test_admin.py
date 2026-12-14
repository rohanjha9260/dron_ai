"""
Admin Dashboard API & Authorization Tests

Tests:
    - Role separation (Student vs Admin) & strict backend authorization
    - Admin overview KPIs & recent registrations
    - Student management CRUD, search, filtering, and profile inspection
    - Academic records, semester marks, backlogs, technical skills, certifications, GitHub/LeetCode
    - Career prediction records, recommended roles, skill gaps, improvement suggestions, history
    - Student analytics (CGPA trends, branch comparison, skills distribution, progress)
    - Platform settings & admin password/account management
    - Automatic visibility of student-submitted updates in Admin Dashboard
"""

import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from app import create_app
from app.extensions import db
from app.models import User
from app.services.auth_service import create_admin_user, ensure_default_admin

_PLACEMENT_MODEL_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "ml_engine",
    "saved_models",
    "xgboost_placement.pkl",
)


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
        "role": "admin",  # Attempted privilege escalation — must be ignored!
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
        ],
    )
    def test_admin_endpoints_require_auth_and_admin_role(self, client, student_creds, method, path):
        # 1. Unauthenticated -> 401
        unauth_resp = client.open(path, method=method)
        assert unauth_resp.status_code == 401

        # 2. Student JWT -> 403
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
    """Verify real DB CRUD for students, academics, skills, certifications, and predictions."""

    @pytest.mark.skipif(
        not os.path.exists(_PLACEMENT_MODEL_PATH),
        reason="Trained placement model artifact not present",
    )
    def test_full_student_academic_skills_prediction_analytics_flow(self, client, admin_creds, student_creds):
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
        assert "password_hash" not in priya["user"]

        # 2. Student 1 updates their own profile -> Admin sees it automatically
        student_token = _login_student(client, student_creds)
        stud_update = client.put(
            "/api/users/profile",
            headers={"Authorization": f"Bearer {student_token}"},
            data=json.dumps({
                "academics": [
                    {
                        "semester": 5,
                        "cgpa": 8.75,
                        "sgpa": 8.9,
                        "marks_pct": 87.5,
                        "tenth_pct": 93.0,
                        "twelfth_pct": 91.0,
                        "attendance_pct": 92.0,
                        "active_backlogs": 0,
                    }
                ],
                "skills": {
                    "dsa_score": 84.0,
                    "python_prof": 90.0,
                    "cpp_prof": 76.0,
                    "aiml_knowledge": 82.0,
                    "communication_score": 80.0,
                    "total_commits": 140,
                    "problems_solved": 210,
                    "contest_rating": 1620.0,
                    "project_count": 4,
                    "internship_exp": 3,
                    "technical_skills": ["Python", "DSA", "SQL"],
                },
            }),
            content_type="application/json",
        )
        assert stud_update.status_code == 200

        # 3. Admin saves academic marks, subjects, backlogs for Priya
        acad_resp = client.put(
            f"/api/admin/students/{priya_id}/academics",
            headers=headers,
            data=json.dumps({
                "semester": 6,
                "cgpa": 7.4,
                "sgpa": 7.8,
                "marks_pct": 76.5,
                "tenth_pct": 86.0,
                "twelfth_pct": 84.5,
                "attendance_pct": 82.0,
                "active_backlogs": 1,
                "credits_completed": 115,
                "remarks": "Strong lab scores, 1 backlog to clear",
                "subjects": [
                    {"subject": "Operating Systems", "marks": 81, "max_marks": 100, "grade": "A"},
                    {"subject": "DBMS", "marks": 78, "max_marks": 100, "grade": "B+"},
                ],
            }),
            content_type="application/json",
        )
        assert acad_resp.status_code == 200
        priya_acad = acad_resp.get_json()["student"]["academics"][0]
        assert priya_acad["cgpa"] == 7.4
        assert priya_acad["marks_pct"] == 76.5
        assert priya_acad["active_backlogs"] == 1
        assert len(priya_acad["subjects"]) == 2

        # 4. Admin saves technical skills, certifications, GitHub & LeetCode progress
        skills_resp = client.put(
            f"/api/admin/students/{priya_id}/skills",
            headers=headers,
            data=json.dumps({
                "skills": {
                    "dsa_score": 68.0,
                    "python_prof": 74.0,
                    "cpp_prof": 60.0,
                    "aiml_knowledge": 55.0,
                    "communication_score": 78.0,
                    "total_commits": 85,
                    "github_repos": 11,
                    "problems_solved": 135,
                    "leetcode_easy": 70,
                    "leetcode_medium": 55,
                    "leetcode_hard": 10,
                    "contest_rating": 1460.0,
                    "project_count": 3,
                    "internship_exp": 2,
                    "technical_skills": ["Python", "SQL", "React"],
                    "certifications": [
                        {"name": "AWS Cloud Practitioner", "issuer": "Amazon", "year": 2025}
                    ],
                },
                "platform_links": {
                    "github_username": "priya-dev",
                    "leetcode_username": "priya_lc",
                },
            }),
            content_type="application/json",
        )
        assert skills_resp.status_code == 200
        updated_skills = skills_resp.get_json()["student"]["skills"]
        assert updated_skills["technical_skills"] == ["Python", "SQL", "React"]
        assert updated_skills["certifications_count"] == 1
        assert updated_skills["github_repos"] == 11
        assert updated_skills["leetcode_medium"] == 55

        # 5. Admin runs ML assessment & saves career prediction record
        pred_resp = client.post(
            f"/api/admin/students/{priya_id}/predictions/run",
            headers=headers,
            data=json.dumps({}),
            content_type="application/json",
        )
        assert pred_resp.status_code == 201
        pred = pred_resp.get_json()["prediction"]
        assert pred["student_id"] == priya_id
        assert pred["placement_probability"] is not None
        assert len(pred["career_matches"]) > 0
        assert isinstance(pred["skill_gaps"], list)
        assert len(pred["improvement_suggestions"]) > 0

        # 6. Verify Career Prediction Records & History endpoints
        list_pred_resp = client.get("/api/admin/predictions", headers=headers)
        assert list_pred_resp.status_code == 200
        assert list_pred_resp.get_json()["pagination"]["total"] >= 1

        hist_resp = client.get(f"/api/admin/students/{priya_id}/predictions", headers=headers)
        assert hist_resp.status_code == 200
        assert len(hist_resp.get_json()["predictions"]) == 1

        # 7. Verify Search & Filter in /api/admin/students
        search_resp = client.get("/api/admin/students?search=Priya&has_backlogs=true", headers=headers)
        assert search_resp.status_code == 200
        matched = search_resp.get_json()["students"]
        assert len(matched) == 1
        assert matched[0]["email"] == "priya.verma@dron.ai"

        # 8. Verify Dashboard Overview reflects real DB stats
        ov_resp = client.get("/api/admin/overview", headers=headers)
        assert ov_resp.status_code == 200
        kpis = ov_resp.get_json()["kpis"]
        assert kpis["total_students"] == 2
        assert kpis["active_users"] == 2
        assert kpis["total_assessments"] >= 1
        assert kpis["average_cgpa"] == round((8.75 + 7.4) / 2, 2)

        # 9. Verify Analytics endpoint
        an_resp = client.get("/api/admin/analytics", headers=headers)
        assert an_resp.status_code == 200
        an_data = an_resp.get_json()
        assert len(an_data["cgpa_by_semester"]) == 2
        assert len(an_data["branch_comparison"]) == 2
        assert an_data["skills_distribution"]["coding_averages"]["total_certifications"] == 1

        # 10. Deactivate student -> cannot login
        deact_resp = client.put(
            f"/api/admin/students/{priya_id}",
            headers=headers,
            data=json.dumps({"is_active": False}),
            content_type="application/json",
        )
        assert deact_resp.status_code == 200
        assert deact_resp.get_json()["student"]["user"]["is_active"] is False

        blocked_login = client.post(
            "/api/auth/login",
            data=json.dumps({"email": "priya.verma@dron.ai", "password": "Pass1234!"}),
            content_type="application/json",
        )
        assert blocked_login.status_code == 403

        # 11. Settings CRUD & Admin creation
        set_resp = client.put(
            "/api/admin/settings",
            headers=headers,
            data=json.dumps({
                "settings": {
                    "institution_name": "Dron Placement Cell",
                    "min_cgpa_eligibility": "7.0",
                }
            }),
            content_type="application/json",
        )
        assert set_resp.status_code == 200
        assert set_resp.get_json()["settings"]["institution_name"] == "Dron Placement Cell"

        new_admin_resp = client.post(
            "/api/admin/admins",
            headers=headers,
            data=json.dumps({
                "full_name": "Second Admin",
                "email": "admin2@dron.ai",
                "password": "Admin2Pass123!",
            }),
            content_type="application/json",
        )
        assert new_admin_resp.status_code == 201
        assert new_admin_resp.get_json()["admin"]["role"] == "admin"

        # 12. Manual prediction + delete prediction + student history isolation
        manual_pred = client.post(
            f"/api/admin/students/{priya_id}/predictions",
            headers=headers,
            data=json.dumps({
                "placement_probability": 78,
                "target_career_path": "Backend Developer",
                "career_matches": [{"career": "Backend Developer", "match_pct": 86}],
                "skill_gaps": [{"skill": "dsa_score", "current": 68, "required": 85, "gap": 17}],
                "improvement_suggestions": ["Practice system design"],
            }),
            content_type="application/json",
        )
        assert manual_pred.status_code == 201
        manual_pred_id = manual_pred.get_json()["prediction"]["prediction_id"]

        del_pred = client.delete(f"/api/admin/predictions/{manual_pred_id}", headers=headers)
        assert del_pred.status_code == 200

        # Student history isolation: student 1 cannot see Priya's prediction
        stud_hist = client.get("/api/predictions/history", headers={"Authorization": f"Bearer {student_token}"})
        assert stud_hist.status_code == 200
        assert all(p["student_id"] != priya_id for p in stud_hist.get_json()["predictions"])

        # Delete academic record
        del_acad = client.delete(
            f"/api/admin/students/{priya_id}/academics/{priya_acad['record_id']}",
            headers=headers,
        )
        assert del_acad.status_code == 200
        assert len(del_acad.get_json()["student"]["academics"]) == 0

        # Admin password update (rejects < 8 chars, accepts >= 8 chars)
        weak_pw_resp = client.put(
            "/api/admin/auth/password",
            headers=headers,
            data=json.dumps({
                "current_password": admin_creds["password"],
                "new_password": "short7",
            }),
            content_type="application/json",
        )
        assert weak_pw_resp.status_code == 400

        pw_resp = client.put(
            "/api/admin/auth/password",
            headers=headers,
            data=json.dumps({
                "current_password": admin_creds["password"],
                "new_password": "NewAdminPassword99!",
            }),
            content_type="application/json",
        )
        assert pw_resp.status_code == 200

        relogin = client.post(
            "/api/admin/auth/login",
            data=json.dumps({"email": admin_creds["email"], "password": "NewAdminPassword99!"}),
            content_type="application/json",
        )
        assert relogin.status_code == 200

        # 13. Delete student cascades cleanly
        del_resp = client.delete(f"/api/admin/students/{priya_id}", headers=headers)
        assert del_resp.status_code == 200
        get_deleted = client.get(f"/api/admin/students/{priya_id}", headers=headers)
        assert get_deleted.status_code == 404


def test_pr77_review_hardening_validations(app_instance, client, admin_creds, monkeypatch):
    """Verify PR #77 hardening: no default admin seed, strict bool/float/settings checks, 403 deactivation."""
    monkeypatch.delenv("ADMIN_EMAIL", raising=False)
    monkeypatch.delenv("ADMIN_PASSWORD", raising=False)
    with app_instance.app_context():
        # Remove seeded test admin temporarily to verify ensure_default_admin refuses to seed
        User.query.filter_by(role="admin").delete()
        db.session.commit()
        ensure_default_admin()
        assert User.query.filter_by(role="admin").count() == 0

        # Re-create admin for endpoint validation checks
        create_admin_user({
            "full_name": "Test Admin",
            "email": admin_creds["email"],
            "password": admin_creds["password"],
        })

    login_resp = client.post(
        "/api/admin/auth/login",
        data=json.dumps({"email": admin_creds["email"], "password": admin_creds["password"]}),
        content_type="application/json",
    )
    assert login_resp.status_code == 200
    headers = {"Authorization": f"Bearer {login_resp.get_json()['access_token']}"}

    # Create student
    stud_resp = client.post(
        "/api/admin/students",
        headers=headers,
        data=json.dumps({
            "full_name": "Validation Student",
            "email": "validate@dron.ai",
            "password": "StrongPassword123!",
        }),
        content_type="application/json",
    )
    assert stud_resp.status_code == 201
    stud_id = stud_resp.get_json()["student"]["user"]["student_id"]

    # Non-boolean is_active rejected with 400
    bad_active = client.put(
        f"/api/admin/students/{stud_id}",
        headers=headers,
        data=json.dumps({"is_active": "false"}),
        content_type="application/json",
    )
    assert bad_active.status_code == 400

    # Deactivate student with proper boolean -> login returns 403
    deact = client.put(
        f"/api/admin/students/{stud_id}",
        headers=headers,
        data=json.dumps({"is_active": False}),
        content_type="application/json",
    )
    assert deact.status_code == 200
    deact_login = client.post(
        "/api/auth/login",
        data=json.dumps({"email": "validate@dron.ai", "password": "StrongPassword123!"}),
        content_type="application/json",
    )
    assert deact_login.status_code == 403

    # Non-numeric placement_probability returns 400 instead of 500
    bad_prob = client.post(
        f"/api/admin/students/{stud_id}/predictions",
        headers=headers,
        data=json.dumps({"placement_probability": "abc"}),
        content_type="application/json",
    )
    assert bad_prob.status_code == 400

    # Unknown setting key rejected with 400
    bad_setting = client.put(
        "/api/admin/settings",
        headers=headers,
        data=json.dumps({"settings": {"unknown_key": "123"}}),
        content_type="application/json",
    )
    assert bad_setting.status_code == 400
