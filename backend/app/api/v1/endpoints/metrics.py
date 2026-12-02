"""Developer telemetry sync and zero-network snapshot endpoints."""

from fastapi import APIRouter, Depends, Request

from app.api.deps import CurrentUserDep, DbSessionDep, get_client_meta
from app.core.csrf import require_csrf
from app.schemas.metrics import MetricsSyncRequest, TelemetryResponse
from app.services.metrics_service import MetricsService

router = APIRouter()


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
