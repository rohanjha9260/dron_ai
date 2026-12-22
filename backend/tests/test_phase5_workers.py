"""Phase 5 tests: Celery workers, Redis cache fallback, async metrics queue, and MLflow lineage."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import httpx
import pytest
from app.core.cache import CacheClient
from app.core.config import get_settings
from app.workers.celery_app import celery_app


async def test_cache_client_memory_fallback_and_invalidation() -> None:
    cache = CacheClient(redis_url="redis://127.0.0.1:6399/9")
    await cache.set_json("phase5:key", {"hello": "world", "count": 2}, ttl_seconds=60)
    assert await cache.get_json("phase5:key") == {"hello": "world", "count": 2}
    await cache.delete("phase5:key")
    assert await cache.get_json("phase5:key") is None
    await cache.close()


def test_celery_app_registers_phase5_tasks_and_beat_schedule() -> None:
    assert celery_app.conf.task_acks_late is True
    assert "refresh-stale-telemetry-hourly" in celery_app.conf.beat_schedule
    for task_name in (
        "app.workers.tasks.sync_student_metrics_task",
        "app.workers.tasks.generate_batch_shap_task",
        "app.workers.tasks.generate_roadmap_task",
        "app.workers.tasks.refresh_stale_telemetry_task",
    ):
        assert task_name in celery_app.tasks


async def test_async_metrics_sync_fallback_and_celery_polling(
    async_client: httpx.AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    reg = await async_client.post(
        "/api/v1/auth/register",
        json={
            "email": "worker.student@dron.ai",
            "password": "StrongPassword123!",
            "full_name": "Worker Student",
        },
    )
    assert reg.status_code == 201
    csrf = {"X-CSRF-Token": reg.cookies["dron_csrf_token"]}

    real_async_client = httpx.AsyncClient

    def _mock_transport(request: httpx.Request) -> httpx.Response:
        if request.url.host == "api.github.com" and request.url.path == "/users/worker-gh":
            return httpx.Response(200, json={"public_repos": 5, "followers": 2})
        if request.url.host == "api.github.com" and request.url.path == "/users/worker-gh/repos":
            return httpx.Response(
                200,
                json=[{"name": "proj", "stargazers_count": 3, "language": "Python"}],
            )
        if request.url.host == "api.github.com" and "/commits" in request.url.path:
            return httpx.Response(200, json=[{"sha": "1"}, {"sha": "2"}])
        if request.url.host == "leetcode.com":
            return httpx.Response(
                200,
                json={
                    "data": {
                        "matchedUser": {
                            "submitStats": {
                                "acSubmissionNum": [
                                    {"difficulty": "All", "count": 120},
                                    {"difficulty": "Easy", "count": 60},
                                    {"difficulty": "Medium", "count": 50},
                                    {"difficulty": "Hard", "count": 10},
                                ]
                            }
                        },
                        "userContestRanking": {"rating": 1520.0},
                    }
                },
            )
        return httpx.Response(404, json={"message": "not found"})

    monkeypatch.setattr(
        "app.services.integrations_service.httpx.AsyncClient",
        lambda *a, **kw: real_async_client(transport=httpx.MockTransport(_mock_transport)),
    )

    # 1. Force Celery delay failure -> inline fallback + cached task status polling
    monkeypatch.setattr(
        "app.api.v1.endpoints.metrics.sync_student_metrics_task.delay",
        MagicMock(side_effect=ConnectionError("redis down")),
    )
    queued = await async_client.post(
        "/api/v1/metrics/sync/async",
        headers=csrf,
        json={"github_handle": "worker-gh", "leetcode_username": "worker-lc"},
    )
    assert queued.status_code == 202
    q_body = queued.json()
    assert q_body["status"] == "SUCCESS"
    assert q_body["mode"] == "inline_fallback"
    assert q_body["result"]["github"]["total_commits"] == 2

    polled = await async_client.get(f"/api/v1/metrics/tasks/{q_body['task_id']}")
    assert polled.status_code == 200
    assert polled.json()["status"] == "SUCCESS"

    # 2. Mocked Celery broker dispatch + AsyncResult polling
    monkeypatch.setattr(
        "app.api.v1.endpoints.metrics.sync_student_metrics_task.delay",
        MagicMock(return_value=SimpleNamespace(id="celery-task-123")),
    )
    celery_queued = await async_client.post(
        "/api/v1/metrics/sync/async",
        headers=csrf,
        json={"github_handle": "worker-gh"},
    )
    assert celery_queued.status_code == 202
    assert celery_queued.json()["task_id"] == "celery-task-123"
    assert celery_queued.json()["status"] == "queued"

    monkeypatch.setattr(
        "app.api.v1.endpoints.metrics.celery_app.AsyncResult",
        MagicMock(
            return_value=SimpleNamespace(state="SUCCESS", result={"github_status": "available"})
        ),
    )
    celery_polled = await async_client.get("/api/v1/metrics/tasks/celery-task-123")
    assert celery_polled.status_code == 200
    assert celery_polled.json()["status"] == "SUCCESS"
    assert celery_polled.json()["result"] == {"github_status": "available"}


def test_mlflow_lineage_registry_records_run(tmp_path: Path) -> None:
    from app.core.ml import _configure_ml_env

    _configure_ml_env()
    from ml_engine.versioning import list_training_runs, log_training_run

    settings = get_settings()
    model_file = Path(settings.ML_MODEL_DIR) / "xgboost_placement.pkl"
    lineage_file = tmp_path / "mlflow_runs.json"

    record = log_training_run(
        model_name="placement_xgboost",
        model_version="xgboost-v1",
        metrics={"accuracy": 0.91, "roc_auc": 0.95},
        params={"max_depth": 5, "n_estimators": 150},
        artifact_path=str(model_file),
        lineage_path=str(lineage_file),
    )
    assert record["model_name"] == "placement_xgboost"
    assert record["artifact_sha256"] is not None
    runs = list_training_runs(str(lineage_file))
    assert len(runs) == 1
    assert runs[0]["run_id"] == record["run_id"]
