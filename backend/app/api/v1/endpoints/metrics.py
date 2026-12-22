"""Developer telemetry sync, async worker dispatch, and zero-network snapshot endpoints."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Request, status

from app.api.deps import CurrentUserDep, DbSessionDep, get_client_meta
from app.core.cache import get_cache_client
from app.core.csrf import require_csrf
from app.core.exceptions import AppError
from app.schemas.metrics import (
    MetricsAsyncTaskResponse,
    MetricsSyncRequest,
    TelemetryResponse,
)
from app.services.metrics_service import MetricsService
from app.workers.celery_app import celery_app
from app.workers.tasks import sync_student_metrics_task

router = APIRouter()

_TASK_CACHE_PREFIX = "metrics:task:"


@router.post(
    "/sync",
    response_model=TelemetryResponse,
    dependencies=[Depends(require_csrf)],
    summary="Sync GitHub & LeetCode Metrics",
)
async def sync_metrics(
    payload: MetricsSyncRequest,
    request: Request,
    current_user: CurrentUserDep,
    db: DbSessionDep,
) -> TelemetryResponse:
    """Fetch GitHub & LeetCode telemetry asynchronously and record explicit status."""
    ip, ua = get_client_meta(request)
    svc = MetricsService(db)
    result = await svc.sync_metrics(
        current_user.id,
        github_handle=payload.github_handle,
        leetcode_username=payload.leetcode_username,
        ip_address=ip,
        user_agent=ua,
    )
    return TelemetryResponse(**result)


@router.post(
    "/sync/async",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=MetricsAsyncTaskResponse,
    dependencies=[Depends(require_csrf)],
    summary="Queue Background GitHub & LeetCode Telemetry Sync",
)
async def sync_metrics_async(
    payload: MetricsSyncRequest,
    request: Request,
    current_user: CurrentUserDep,
    db: DbSessionDep,
) -> MetricsAsyncTaskResponse:
    """Dispatch telemetry sync to Celery worker, falling back to in-process execution."""
    cache = get_cache_client()
    try:
        async_res = sync_student_metrics_task.delay(
            str(current_user.id),
            payload.github_handle,
            payload.leetcode_username,
        )
        task_id = str(async_res.id)
        await cache.set_json(
            f"{_TASK_CACHE_PREFIX}{task_id}",
            {
                "task_id": task_id,
                "student_id": str(current_user.id),
                "status": "queued",
                "mode": "celery",
            },
            ttl_seconds=3600,
        )
        return MetricsAsyncTaskResponse(task_id=task_id, status="queued", mode="celery")
    except Exception:
        # Broker unavailable (e.g., local dev/test without Redis): execute inline cleanly
        ip, ua = get_client_meta(request)
        svc = MetricsService(db)
        result = await svc.sync_metrics(
            current_user.id,
            github_handle=payload.github_handle,
            leetcode_username=payload.leetcode_username,
            ip_address=ip,
            user_agent=ua,
        )
        task_id = str(uuid.uuid4())
        payload_dict: dict[str, Any] = {
            "task_id": task_id,
            "student_id": str(current_user.id),
            "status": "SUCCESS",
            "mode": "inline_fallback",
            "result": TelemetryResponse(**result).model_dump(mode="json"),
        }
        await cache.set_json(
            f"{_TASK_CACHE_PREFIX}{task_id}",
            payload_dict,
            ttl_seconds=3600,
        )
        return MetricsAsyncTaskResponse(
            task_id=task_id,
            status="SUCCESS",
            mode="inline_fallback",
            result=payload_dict["result"],
        )


@router.get(
    "/tasks/{task_id}",
    response_model=MetricsAsyncTaskResponse,
    summary="Get Background Telemetry Sync Task Status",
)
async def get_metrics_task_status(
    task_id: str,
    current_user: CurrentUserDep,
) -> MetricsAsyncTaskResponse:
    """Return Celery or fallback task state for an owned telemetry sync task."""
    cache = get_cache_client()
    cached = await cache.get_json(f"{_TASK_CACHE_PREFIX}{task_id}")
    if cached is None or cached.get("student_id") != str(current_user.id):
        raise AppError(status_code=status.HTTP_404_NOT_FOUND, message="Task not found")

    if cached.get("mode") == "inline_fallback":
        return MetricsAsyncTaskResponse(
            task_id=str(cached["task_id"]),
            status=str(cached["status"]),
            mode="inline_fallback",
            result=cached.get("result"),
            error=cached.get("error"),
        )

    try:
        res = celery_app.AsyncResult(task_id)
        state = str(res.state)
        if state == "SUCCESS" and isinstance(res.result, dict):
            return MetricsAsyncTaskResponse(
                task_id=task_id,
                status=state,
                mode="celery",
                result=res.result,
            )
        if state == "FAILURE":
            return MetricsAsyncTaskResponse(
                task_id=task_id,
                status=state,
                mode="celery",
                error=str(res.result),
            )
        return MetricsAsyncTaskResponse(
            task_id=task_id,
            status=state,
            mode="celery",
        )
    except Exception:
        return MetricsAsyncTaskResponse(
            task_id=str(cached["task_id"]),
            status=str(cached["status"]),
            mode=str(cached.get("mode", "celery")),
            result=cached.get("result"),
            error=cached.get("error"),
        )


@router.get(
    "/telemetry",
    response_model=TelemetryResponse,
    summary="Get Saved Developer Telemetry",
)
async def get_telemetry(
    current_user: CurrentUserDep,
    db: DbSessionDep,
) -> TelemetryResponse:
    """Return persisted telemetry snapshots and stale/unavailable flags without network I/O."""
    svc = MetricsService(db)
    result = await svc.get_telemetry(current_user.id)
    return TelemetryResponse(**result)
