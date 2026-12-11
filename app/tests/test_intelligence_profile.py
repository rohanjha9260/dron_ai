"""
Tests for the Student Intelligence Profile System:
  - Extended profile CRUD & validation (diploma_pct, historical_backlogs, assessments)
  - Optional assessment skipping (never blocks predictions or turns into 0)
  - Profile completion calculation & data export
  - Profile-to-feature mapping (13-D vector + ongoing vs completed projects)
  - CGPA forecast endpoint & Codeforces/CLIST fetcher fallbacks
"""

import json
import pytest
from app import create_app
from app.extensions import db
from ml_engine.feature_mapper import map_profile_to_ml_inputs
from app.integrations.codeforces_fetcher import fetch_codeforces_profile
from app.integrations.clist_fetcher import fetch_clist_account


@pytest.fixture
def intel_client():
    app = create_app("testing")
    app.config["TESTING"] = True
    app.config["RATELIMIT_ENABLED"] = False
    with app.app_context():
        db.create_all()
        client = app.test_client()
        yield client, app
        db.session.remove()
        db.drop_all()


def _register_and_auth(client, email="intel@dron.ai"):
    resp = client.post(
        "/api/auth/register",
        data=json.dumps({
            "full_name": "Intel Student",
            "email": email,
            "password": "StrongPassword123!",
            "academic_branch": "Computer Science & Engineering",
            "cohort_year": 2026,
        }),
        content_type="application/json",
    )
    assert resp.status_code == 201
    login_resp = client.post(
        "/api/auth/login",
        data=json.dumps({"email": email, "password": "StrongPassword123!"}),
        content_type="application/json",
    )
    assert login_resp.status_code == 200
    token = login_resp.get_json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_intelligence_profile_crud_and_optional_assessments(intel_client):
    client, _ = intel_client
    headers = _register_and_auth(client)

    # 1. Update base academics & skills
    base_resp = client.put(
        "/api/users/profile",
        headers=headers,
        data=json.dumps({
            "academics": [{"semester": 6, "cgpa": 8.6, "attendance_pct": 88.0, "active_backlogs": 0}],
            "skills": {"dsa_score": 78.0, "python_prof": 85.0, "cpp_prof": 65.0, "aiml_knowledge": 80.0, "project_count": 2},
        }),
        content_type="application/json",
    )
    assert base_resp.status_code == 200

    # 2. Save extended intelligence profile with skipped assessments
    intel_resp = client.put(
        "/api/users/profile/intelligence",
        headers=headers,
        data=json.dumps({
            "diploma_pct": 84.5,
            "historical_backlogs": 1,
            "tech_stack": [{"name": "Python", "level": "Advanced", "experienceMonths": 18}],
            "projects": [
                {"name": "Completed App", "status": "Completed"},
                {"name": "Ongoing App", "status": "Ongoing"},
            ],
            "internships": [{"organization": "Acme", "role": "SWE", "durationMonths": 3}],
            "assessments": {"python": {"status": "Skipped", "score": None}},
        }),
        content_type="application/json",
    )
    assert intel_resp.status_code == 200
    intel_data = intel_resp.get_json()["profile"]["intelligence"]
    assert intel_data["diploma_pct"] == 84.5
    assert intel_data["assessments"]["python"]["status"] == "Skipped"
    assert intel_data["assessments"]["python"]["score"] is None

    # 3. Skipped assessments must NOT block placement prediction or CGPA forecast
    pred_resp = client.post("/api/predictions/placement", headers=headers)
    assert pred_resp.status_code == 200
    assert "placement_probability" in pred_resp.get_json()

    cgpa_resp = client.get("/api/predictions/cgpa-forecast", headers=headers)
    assert cgpa_resp.status_code == 200
    assert 0.0 <= cgpa_resp.get_json()["forecast_cgpa_10"] <= 10.0

    # 4. Submit individual optional assessment
    ass_resp = client.post(
        "/api/users/profile/assessments",
        headers=headers,
        data=json.dumps({"assessment_id": "dsa", "status": "Completed", "score": 88}),
        content_type="application/json",
    )
    assert ass_resp.status_code == 200
    assert ass_resp.get_json()["assessments"]["dsa"]["score"] == 88.0

    # 5. Export profile
    exp_resp = client.get("/api/users/profile/export", headers=headers)
    assert exp_resp.status_code == 200
    assert exp_resp.get_json()["completion"]["completion_pct"] >= 25


def test_intelligence_profile_validation_rejects_invalid_values(intel_client):
    client, _ = intel_client
    headers = _register_and_auth(client, "invalid@dron.ai")

    bad_diploma = client.put(
        "/api/users/profile/intelligence",
        headers=headers,
        data=json.dumps({"diploma_pct": 120.0}),
        content_type="application/json",
    )
    assert bad_diploma.status_code == 400

    bad_status = client.post(
        "/api/users/profile/assessments",
        headers=headers,
        data=json.dumps({"assessment_id": "python", "status": "InvalidStatus"}),
        content_type="application/json",
    )
    assert bad_status.status_code == 400


def test_feature_mapper_ongoing_projects_and_missing_data():
    mapped = map_profile_to_ml_inputs({
        "academics": [{"cgpa": 8.4, "attendance_pct": 90.0, "active_backlogs": 0}],
        "skills": {"dsa_score": 75.0, "communication_score": 80.0},
        "intelligence": {
            "tech_stack": [{"name": "Python", "level": "Expert"}],
            "projects": [
                {"name": "Done", "status": "Completed"},
                {"name": "WIP", "status": "Ongoing"},
            ],
            "soft_skills": {"communication_not_assessed": True},
            "assessments": {"python": {"status": "Skipped", "score": None}},
        },
    })
    assert mapped["vector_13d"].shape == (13,)
    assert mapped["feature_dict"]["project_count"] == 1.0  # ongoing project excluded
    assert mapped["feature_dict"]["python_prof"] == 95.0
    assert mapped["can_predict_placement"] is True
    assert "python" in mapped["provenance"]["skipped_or_pending_assessments"]


def test_external_fetcher_fallbacks():
    cf = fetch_codeforces_profile("")
    assert cf["status"] == "missing_handle"
    cl = fetch_clist_account("codechef", "")
    assert cl["status"] == "missing_handle"
