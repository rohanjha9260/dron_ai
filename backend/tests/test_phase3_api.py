"""Phase 3 tests: reorganized ML engine, academics, telemetry, SHAP, roadmaps, interviews."""

import json
import shutil
import uuid
from pathlib import Path

import httpx
import numpy as np
import pytest
from app.core.config import get_settings
from app.core.ml import ensure_ml_engine_on_path
from app.main import app as asgi_app


async def _register_and_headers(
    async_client: httpx.AsyncClient,
    *,
    email: str,
    full_name: str,
) -> tuple[str, dict[str, str]]:
    resp = await async_client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword!123",
            "full_name": full_name,
            "cohort_year": 2026,
            "academic_branch": "CSE",
        },
    )
    assert resp.status_code == 201
    body = resp.json()
    return body["user"]["id"], {"X-CSRF-Token": body["csrf_token"]}


async def test_ml_health_marks_predictor_shap_and_latency_sla(
    async_client: httpx.AsyncClient,
    tmp_path: Path,
) -> None:
    """Verify ML manifest endpoint, RandomForest marks predictor integrity, SHAP, and <5ms SLA."""
    ensure_ml_engine_on_path()
    from ml_engine.evaluation import benchmark_single_row_latency
    from ml_engine.inference import AcademicMarksPredictor, get_placement_model

    health_ml = await async_client.get("/api/v1/health/ml")
    assert health_ml.status_code == 200
    models = health_ml.json()["models"]
    assert models["placement_xgboost"]["sidecar_exists"] is True
    assert models["feature_scaler"]["sidecar_exists"] is True
    assert models["academic_marks_rf"]["sidecar_exists"] is True

    # Latency SLA (<5ms target) & SHAP detail check on XGBoost placement model
    placement = get_placement_model()
    assert placement is not None
    sample = np.array([8.5, 90.0, 0, 82, 85, 72, 70, 95, 220, 1620, 4, 80, 3], dtype=np.float64)
    bench = benchmark_single_row_latency(lambda x: placement.predict(x), sample, iterations=40)
    assert bench["p95_ms"] < 5.0
    assert bench["max_ms"] < 5.0

    shap_out = placement.predict(sample, include_shap=True)
    assert "shap_values" in shap_out
    assert "top_drivers" in shap_out
    assert len(shap_out["shap_values"]) == 13

    # AcademicMarksPredictor fails closed when tampered
    src_marks = Path(get_settings().ML_MODEL_DIR) / "marks_predictor.pkl"
    dst_marks = tmp_path / "marks_predictor.pkl"
    shutil.copy2(src_marks, dst_marks)
    shutil.copy2(f"{src_marks}.sha256", f"{dst_marks}.sha256")

    marks_model = AcademicMarksPredictor()
    marks_model.load(str(dst_marks), allowed_dir=str(tmp_path))
    pred = marks_model.predict(attendance_pct=88.0, study_hours_per_week=18.0, projects_completed=4)
    assert 0.0 <= pred["predicted_next_cgpa"] <= 10.0
    assert 0.0 <= pred["predicted_marks_pct"] <= 100.0

    dst_marks.write_bytes(dst_marks.read_bytes() + b"tamper")
    with pytest.raises(ValueError, match="Integrity check failed"):
        marks_model.load(str(dst_marks), allowed_dir=str(tmp_path))


async def test_profile_skills_and_academics_regression_flow(
    async_client: httpx.AsyncClient,
) -> None:
    """Verify /users/me/* and /academics CRUD + RandomForest prediction + CSRF/validation."""
    _, csrf_headers = await _register_and_headers(
        async_client, email="acad.student@dron.ai", full_name="Academic Student"
    )

    prof = await async_client.get("/api/v1/users/me/profile")
    assert prof.status_code == 200
    assert prof.json()["academics"] == []

    # Missing CSRF rejected on cookie-authenticated PUT
    assert (
        await async_client.put("/api/v1/users/me/skills", json={"dsa_score": 78.0})
    ).status_code == 403

    # Out-of-bounds rejection (422)
    assert (
        await async_client.put(
            "/api/v1/academics",
            headers=csrf_headers,
            json={"records": [{"semester": 1, "cgpa": 11.2, "attendance_pct": 90.0}]},
        )
    ).status_code == 422

    # Consolidated profile update with academics + skills + links
    upd = await async_client.put(
        "/api/v1/users/me/profile",
        headers=csrf_headers,
        json={
            "full_name": "Rohan Updated",
            "cohort_year": 2027,
            "academic_branch": "AI & DS",
            "target_career_slug": "ml-engineer",
            "academics": [
                {"semester": 1, "cgpa": 8.1, "attendance_pct": 85.0, "active_backlogs": 0},
                {"semester": 2, "cgpa": 8.6, "attendance_pct": 91.0, "active_backlogs": 0},
            ],
            "platform_links": {
                "github_handle": "rohan-dev",
                "leetcode_username": "rohan_lc",
            },
            "skills": {
                "dsa_score": 78.0,
                "python_prof": 88.0,
                "cpp_prof": 64.0,
                "aiml_knowledge": 82.0,
                "project_count": 4,
                "communication_score": 79.0,
                "internship_exp": 3,
            },
        },
    )
    assert upd.status_code == 200
    upd_body = upd.json()
    assert upd_body["user"]["profile"]["full_name"] == "Rohan Updated"
    assert len(upd_body["academics"]) == 2
    assert upd_body["platform_links"]["github_username"] == "rohan-dev"
    assert upd_body["skills"]["python_prof"] == 88.0

    # Academic RandomForest + trend trajectory prediction
    pred = await async_client.post(
        "/api/v1/academics/predict",
        headers=csrf_headers,
        json={"study_hours_per_week": 20.0},
    )
    assert pred.status_code == 200
    pred_body = pred.json()
    assert pred_body["model_version"] == "rf-marks-v1"
    assert pred_body["trend_slope"] > 0.0
    assert len(pred_body["trajectory"]) == 3
    assert pred_body["trajectory"][-1]["is_projected"] is True
    assert pred_body["trajectory"][-1]["semester"] == 3

    # Delete semester 1 cleanly, second delete returns 404
    del_resp = await async_client.delete("/api/v1/academics/1", headers=csrf_headers)
    assert del_resp.status_code == 200
    del_missing = await async_client.delete("/api/v1/academics/1", headers=csrf_headers)
    assert del_missing.status_code == 404


async def test_metrics_sync_and_explicit_stale_error_semantics(
    async_client: httpx.AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify async GitHub/LeetCode sync and stale-metric preservation on upstream failures."""
    _, csrf_headers = await _register_and_headers(
        async_client, email="sync.student@dron.ai", full_name="Telemetry Student"
    )

    # Zero-network telemetry starts unlinked
    t0 = await async_client.get("/api/v1/metrics/telemetry")
    assert t0.status_code == 200
    assert t0.json()["github_status"] == "unlinked"

    def _healthy_transport(request: httpx.Request) -> httpx.Response:
        if request.url.host == "api.github.com" and request.url.path == "/users/dron-gh":
            return httpx.Response(200, json={"public_repos": 12, "followers": 40, "name": "Dron"})
        if request.url.host == "api.github.com" and request.url.path == "/users/dron-gh/repos":
            return httpx.Response(
                200,
                json=[
                    {
                        "name": "ai-proj",
                        "fork": False,
                        "stargazers_count": 7,
                        "language": "Python",
                    }
                ],
            )
        if request.url.host == "api.github.com" and request.url.path.endswith("/commits"):
            return httpx.Response(200, json=[{"sha": "a"}, {"sha": "b"}, {"sha": "c"}])
        if request.url.host == "leetcode.com":
            payload = json.loads(request.content.decode("utf-8"))
            assert payload.get("variables", {}).get("username") == "dron-lc"
            query = payload.get("query", "")
            if "getUserProfile" in query:
                return httpx.Response(
                    200,
                    json={
                        "data": {
                            "matchedUser": {
                                "username": "dron-lc",
                                "profile": {"realName": "Dron", "ranking": 12345, "reputation": 9},
                                "submitStats": {
                                    "acSubmissionNum": [
                                        {"difficulty": "All", "count": 210},
                                        {"difficulty": "Easy", "count": 90},
                                        {"difficulty": "Medium", "count": 100},
                                        {"difficulty": "Hard", "count": 20},
                                    ]
                                },
                            }
                        }
                    },
                )
            if "userContestRankingInfo" in query:
                return httpx.Response(
                    200,
                    json={
                        "data": {
                            "userContestRanking": {
                                "rating": 1725.5,
                                "globalRanking": 9999,
                                "attendedContestsCount": 8,
                                "topPercentage": 11.4,
                            }
                        }
                    },
                )
            return httpx.Response(400)
        return httpx.Response(404)

    real_async_client = httpx.AsyncClient
    monkeypatch.setattr(
        "app.services.integrations_service.httpx.AsyncClient",
        lambda *a, **kw: real_async_client(transport=httpx.MockTransport(_healthy_transport)),
    )

    sync_ok = await async_client.post(
        "/api/v1/metrics/sync",
        headers=csrf_headers,
        json={"github_handle": "dron-gh", "leetcode_username": "dron-lc"},
    )
    assert sync_ok.status_code == 200
    sync_body = sync_ok.json()
    assert sync_body["github_status"] == "available"
    assert sync_body["github"]["total_commits"] == 3
    assert sync_body["leetcode"]["problems_solved"] == 210
    assert sync_body["dsa_score"] == 70.0

    # Integration status route reflects linked handles
    status_resp = await async_client.get("/api/v1/integrations/status")
    assert status_resp.status_code == 200
    assert status_resp.json()["github_username"] == "dron-gh"

    # Rate-limited GitHub (403) must preserve valid prior metrics cleanly marked stale
    def _rate_limited_transport(request: httpx.Request) -> httpx.Response:
        if request.url.host == "api.github.com":
            return httpx.Response(403, json={"message": "API rate limit exceeded"})
        raise httpx.ConnectError("leetcode down")

    monkeypatch.setattr(
        "app.services.integrations_service.httpx.AsyncClient",
        lambda *a, **kw: real_async_client(
            transport=httpx.MockTransport(_rate_limited_transport)
        ),
    )
    degraded = await async_client.post(
        "/api/v1/integrations/github",
        headers=csrf_headers,
        json={"github_username": "dron-gh"},
    )
    assert degraded.status_code == 200
    deg_body = degraded.json()
    assert deg_body["github_status"] == "stale"
    assert deg_body["github"]["total_commits"] == 3
    assert "rate limit" in deg_body["github"]["last_error"].lower()

    skills_after = await async_client.get("/api/v1/users/me/skills")
    assert skills_after.json()["total_commits"] == 3


async def test_predictions_career_roadmaps_and_cross_tenant_isolation(
    async_client: httpx.AsyncClient,
) -> None:
    """Verify placement prediction + SHAP, career matching, roadmap tasks, and ownership checks."""
    _, csrf_a = await _register_and_headers(
        async_client, email="ml.student@dron.ai", full_name="ML Student"
    )

    # Incomplete profile rejects with 400
    incomplete = await async_client.post("/api/v1/predictions/placement", headers=csrf_a)
    assert incomplete.status_code == 400

    # Populate academics + skills
    await async_client.put(
        "/api/v1/users/me/profile",
        headers=csrf_a,
        json={
            "academics": [
                {"semester": 4, "cgpa": 8.7, "attendance_pct": 92.0, "active_backlogs": 0}
            ],
            "skills": {
                "dsa_score": 45.0,
                "python_prof": 82.0,
                "cpp_prof": 50.0,
                "aiml_knowledge": 65.0,
                "total_commits": 40,
                "problems_solved": 90,
                "contest_rating": 1450.0,
                "project_count": 3,
                "communication_score": 70.0,
                "internship_exp": 1,
            },
        },
    )

    pred_resp = await async_client.post("/api/v1/predictions/placement", headers=csrf_a)
    assert pred_resp.status_code == 200
    pred_data = pred_resp.json()
    pred_id = pred_data["prediction_id"]
    assert 0.0 <= pred_data["placement_probability"] <= 1.0
    assert pred_data["readiness_tier"] in {
        "Highly Prepared",
        "Prepared",
        "Needs Improvement",
        "High Risk / Action Required",
    }
    assert len(pred_data["feature_importance"]) == 13
    assert len(pred_data["shap_values"]) == 13

    hist = await async_client.get("/api/v1/predictions")
    assert hist.status_code == 200
    assert hist.json()["total"] == 1
    assert hist.json()["items"][0]["id"] == pred_id

    # Career paths + recommendations
    paths_resp = await async_client.get("/api/v1/career/paths")
    assert paths_resp.status_code == 200
    assert len(paths_resp.json()["paths"]) >= 7

    rec_resp = await async_client.post(
        "/api/v1/career/recommend", headers=csrf_a, json={"top_k": 3}
    )
    assert rec_resp.status_code == 200
    recs = rec_resp.json()["recommendations"]
    assert len(recs) == 3
    assert recs[0]["match_pct"] >= recs[1]["match_pct"] >= recs[2]["match_pct"]

    saved_matches = await async_client.get("/api/v1/career/matches")
    assert saved_matches.status_code == 200
    assert len(saved_matches.json()["recommendations"]) == 3

    # Unknown career returns 400
    bad_rm = await async_client.post(
        "/api/v1/roadmaps/generate",
        headers=csrf_a,
        json={"target_career": "Underwater Basket Weaver"},
    )
    assert bad_rm.status_code == 400

    # Roadmap generation persists child tasks & task toggle updates DB
    rm_resp = await async_client.post(
        "/api/v1/roadmaps/generate",
        headers=csrf_a,
        json={"target_career": "Software Engineer", "max_phases": 3},
    )
    assert rm_resp.status_code == 200
    roadmap = rm_resp.json()["roadmap"]
    roadmap_id = roadmap["id"]
    assert len(roadmap["tasks"]) > 0
    first_task_id = roadmap["tasks"][0]["id"]

    toggle = await async_client.patch(
        f"/api/v1/roadmaps/{roadmap_id}/tasks/{first_task_id}",
        headers=csrf_a,
        json={"is_completed": True},
    )
    assert toggle.status_code == 200
    assert toggle.json()["task"]["is_completed"] is True
    assert toggle.json()["task"]["completed_at"] is not None

    # User A can inspect own prediction & roadmap details before User B registers
    own_pred = await async_client.get(f"/api/v1/predictions/{pred_id}")
    assert own_pred.status_code == 200
    assert own_pred.json()["id"] == pred_id
    own_rm = await async_client.get(f"/api/v1/roadmaps/{roadmap_id}")
    assert own_rm.status_code == 200
    assert own_rm.json()["roadmap"]["id"] == roadmap_id

    # Register second user in same client jar -> must receive 404 for User A resources
    await _register_and_headers(
        async_client, email="other.student@dron.ai", full_name="Other Student"
    )
    assert (await async_client.get(f"/api/v1/predictions/{pred_id}")).status_code == 404
    assert (await async_client.get(f"/api/v1/roadmaps/{roadmap_id}")).status_code == 404
    assert (await async_client.get(f"/api/v1/predictions/{uuid.uuid4()}")).status_code == 404


async def test_mock_interview_question_bank_scoring_and_completion(
    async_client: httpx.AsyncClient,
) -> None:
    """Verify mock interview session lifecycle, deterministic scoring, and post-complete lock."""
    _, csrf = await _register_and_headers(
        async_client, email="interview.student@dron.ai", full_name="Interview Student"
    )

    q_resp = await async_client.get(
        "/api/v1/interviews/questions", params={"target_role": "ML Engineer"}
    )
    assert q_resp.status_code == 200
    questions = q_resp.json()["questions"]
    assert any(q["code"] == "ML-CORE-01" for q in questions)

    start = await async_client.post(
        "/api/v1/interviews",
        headers=csrf,
        json={"target_role": "ML Engineer", "difficulty": "Senior", "mode": "written"},
    )
    assert start.status_code == 201
    session_id = start.json()["session"]["id"]

    # Rich technical answer scores well
    ans1 = await async_client.post(
        f"/api/v1/interviews/{session_id}/responses",
        headers=csrf,
        json={
            "question_code": "ML-CORE-01",
            "question_title": "How do you prevent data leakage during cross-validation?",
            "answer_text": (
                "First, we perform a stratified train test split before running any "
                "preprocessing or StandardScaler fit. Next, inside our pipeline we fit "
                "transformers only on the training fold and transform the validation split "
                "so there is zero data leakage across folds, because test statistics "
                "must never influence training scaling. For example, this improved generalization "
                "metrics cleanly in our placement model."
            ),
            "duration_seconds": 95,
        },
    )
    assert ans1.status_code == 201
    score1 = ans1.json()["response"]["score"]
    assert score1 >= 70.0
    assert "leakage" in ans1.json()["response"]["feedback_json"]["matched_keywords"]

    # Very short answer scores noticeably lower
    ans2 = await async_client.post(
        f"/api/v1/interviews/{session_id}/responses",
        headers=csrf,
        json={
            "question_code": "BEH-STAR-01",
            "question_title": "Describe a bug fix.",
            "answer_text": "I fixed it.",
            "duration_seconds": 10,
        },
    )
    assert ans2.status_code == 201
    score2 = ans2.json()["response"]["score"]
    assert score2 < score1

    done = await async_client.post(
        f"/api/v1/interviews/{session_id}/complete", headers=csrf
    )
    assert done.status_code == 200
    sess = done.json()["session"]
    assert sess["status"] == "completed"
    assert sess["overall_score"] == round((score1 + score2) / 2.0, 2)
    assert sess["summary_json"]["total_questions"] == 2

    # Completed session locks out further submissions
    locked = await async_client.post(
        f"/api/v1/interviews/{session_id}/responses",
        headers=csrf,
        json={
            "question_code": "ML-PROD-01",
            "question_title": "Explain SHAP drift debugging.",
            "answer_text": "Monitoring SHAP baseline contributions helps catch drift.",
        },
    )
    assert locked.status_code == 400

    listed = await async_client.get("/api/v1/interviews")
    assert listed.status_code == 200
    assert len(listed.json()["sessions"]) == 1
    assert asgi_app is not None


async def test_phase3_review_regressions(
    async_client: httpx.AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Verify integrity sidecar, ML guards, profile null clearing, and integration failures."""
    ensure_ml_engine_on_path()
    import pandas as pd
    from app.services.interview_service import _evaluate_answer
    from ml_engine import model_loader
    from ml_engine.artifacts.integrity import ChecksumNotFoundError, verify_file_integrity
    from ml_engine.explainability.shap_explainer import ShapExplainer
    from ml_engine.inference.academic import AcademicMarksPredictor, forecast_cgpa_trajectory
    from ml_engine.inference.placement import PlacementPredictor
    from ml_engine.preprocessing import FEATURE_NAMES, clean_data, prepare_dataset_features
    from ml_engine.recommenders import analyze_gaps

    # 1. Placement shallow-copy cache, NaN sanitization, and missing-sidecar fail-closed
    p_model = PlacementPredictor()
    xgb_src = Path(get_settings().ML_MODEL_DIR) / "xgboost_placement.pkl"
    xgb_dst = tmp_path / "xgboost_placement.pkl"
    shutil.copy2(xgb_src, xgb_dst)
    expected_sha = Path(f"{xgb_src}.sha256").read_text(encoding="utf-8").strip()
    with pytest.raises(ChecksumNotFoundError):
        verify_file_integrity(str(xgb_dst), expected_hash=expected_sha, require_sidecar=True)
    shutil.copy2(f"{xgb_src}.sha256", f"{xgb_dst}.sha256")
    p_model.load(str(xgb_dst), allowed_dir=str(tmp_path), expected_hash=expected_sha)

    sample = np.array([8.5, 90.0, 0, 82, 85, 72, 70, 95, 220, 1620, 4, 80, 3], dtype=np.float64)
    out = p_model.predict(sample)
    out["feature_importance"]["cgpa"] = -999.0
    out["top_factors"].append("mutated")
    out2 = p_model.predict(np.array([np.nan] * 13, dtype=np.float64))
    assert out2["feature_importance"]["cgpa"] != -999.0
    assert "mutated" not in out2["top_factors"]

    # 2. ShapExplainer rejects multi-row inputs
    assert p_model.model is not None
    expl = ShapExplainer(p_model.model, FEATURE_NAMES)
    with pytest.raises(ValueError, match="single-row"):
        expl.explain_single(np.ones((2, 13), dtype=np.float64))

    # 3. clean_data inf handling, canonical cgpa preservation, and backlog gap direction
    inf_df = pd.DataFrame({"cgpa": [3.5, np.inf, -np.inf], "attendance_pct": [80.0, 90.0, 85.0]})
    cleaned = clean_data(inf_df)
    assert np.all(np.isfinite(cleaned.to_numpy(dtype=np.float64)))
    x_canon, _ = prepare_dataset_features(pd.DataFrame({"cgpa": [3.5, 4.0]}))
    np.testing.assert_allclose(x_canon["cgpa"].to_numpy(), [3.5, 4.0])

    s13 = np.array([8.5, 90.0, 3.0] + [80.0] * 10, dtype=np.float64)
    c13 = np.array([8.0, 85.0, 0.0] + [80.0] * 10, dtype=np.float64)
    backlog_gaps = analyze_gaps(s13, c13)
    assert backlog_gaps == [
        {"skill": "active_backlogs", "current": 3.0, "required": 0.0, "gap": 3.0, "gap_pct": 100.0}
    ]

    # 4. Academic non-finite sanitization & terminal semester 12
    marks_src = Path(get_settings().ML_MODEL_DIR) / "marks_predictor.pkl"
    marks_p = AcademicMarksPredictor()
    marks_p.load(str(marks_src))
    m_res = marks_p.predict(
        attendance_pct=float("nan"), study_hours_per_week=float("inf"), projects_completed=2
    )
    assert 0.0 <= m_res["predicted_next_cgpa"] <= 10.0
    term = forecast_cgpa_trajectory([11, 12], [8.2, 8.5])
    assert term["next_semester"] is None and term["trajectory_next_cgpa"] is None

    # 5. Shim _get_config_paths patch honored by loader
    called_shim = False

    def _patched_paths(_app=None):
        nonlocal called_shim
        called_shim = True
        return str(tmp_path), None

    monkeypatch.setattr(model_loader, "_get_config_paths", _patched_paths)
    model_loader.reset_models()
    model_loader.load_models()
    assert called_shim is True
    model_loader.reset_models()

    # 6. Interview O(1) complexity matching
    _, fb_o1 = _evaluate_answer(
        question_code="SWE-DSA-01",
        target_role="Software Engineer",
        answer_text="Use a hashmap and doubly linked list to achieve O(1) lookup.",
        duration_seconds=45,
    )
    assert "o(1)" in fb_o1["matched_keywords"]

    # 7. Profile null-clearing via model_fields_set & handle-scoped stale telemetry
    _, csrf = await _register_and_headers(
        async_client, email="nullclear@dron.ai", full_name="Null Clear"
    )
    await async_client.put(
        "/api/v1/users/me/profile",
        headers=csrf,
        json={"bio": "Initial bio"},
    )
    cleared = await async_client.put(
        "/api/v1/users/me/profile",
        headers=csrf,
        json={"bio": None},
    )
    assert cleared.status_code == 200
    assert cleared.json()["user"]["profile"]["bio"] is None

    real_async_client = httpx.AsyncClient

    def _broken_lc(request: httpx.Request) -> httpx.Response:
        if request.url.host == "leetcode.com":
            return httpx.Response(
                200, json={"errors": [{"message": "upstream error"}], "data": None}
            )
        return httpx.Response(429)

    monkeypatch.setattr(
        "app.services.integrations_service.httpx.AsyncClient",
        lambda *a, **kw: real_async_client(transport=httpx.MockTransport(_broken_lc)),
    )
    fail_sync = await async_client.post(
        "/api/v1/metrics/sync",
        headers=csrf,
        json={"github_handle": "new-gh-user", "leetcode_username": "lc-err"},
    )
    assert fail_sync.status_code == 200
    assert fail_sync.json()["github_status"] == "rate_limited"
    assert fail_sync.json()["leetcode_status"] == "unavailable"
