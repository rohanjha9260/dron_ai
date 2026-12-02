"""External GitHub & LeetCode provider integration endpoints."""

from fastapi import APIRouter, Depends, Request

from app.api.deps import CurrentUserDep, DbSessionDep, get_client_meta
from app.core.csrf import require_csrf
from app.schemas.metrics import (
    IntegrationLinkGitHubRequest,
    IntegrationLinkLeetCodeRequest,
    IntegrationStatusResponse,
    TelemetryResponse,
)
from app.services.metrics_service import MetricsService

router = APIRouter()


@router.get(
    "/status",
    response_model=IntegrationStatusResponse,
    summary="Get External Integration Link Status",
)
async def get_integration_status(
    current_user: CurrentUserDep,
    db: DbSessionDep,
) -> IntegrationStatusResponse:
    """Return linked handles and last sync status across GitHub & LeetCode."""
    svc = MetricsService(db)
    result = await svc.get_integrations_status(current_user.id)
    return IntegrationStatusResponse(**result)


@router.post(
    "/github",
    response_model=TelemetryResponse,
    dependencies=[Depends(require_csrf)],
    summary="Link & Sync GitHub Profile",
)
async def sync_github_integration(
    payload: IntegrationLinkGitHubRequest,
    request: Request,
    current_user: CurrentUserDep,
    db: DbSessionDep,
) -> TelemetryResponse:
    """Bind GitHub handle and fetch public/PAT-authorized repository telemetry."""
    ip, ua = get_client_meta(request)
    svc = MetricsService(db)
    result = await svc.sync_metrics(
        current_user.id,
        github_handle=payload.github_username,
        ip_address=ip,
        user_agent=ua,
    )
    return TelemetryResponse(**result)


@router.post(
    "/leetcode",
    response_model=TelemetryResponse,
    dependencies=[Depends(require_csrf)],
    summary="Link & Sync LeetCode Profile",
)
async def sync_leetcode_integration(
    payload: IntegrationLinkLeetCodeRequest,
    request: Request,
    current_user: CurrentUserDep,
    db: DbSessionDep,
) -> TelemetryResponse:
    """Bind LeetCode handle and fetch solved problem & contest rating telemetry."""
    ip, ua = get_client_meta(request)
    svc = MetricsService(db)
    result = await svc.sync_metrics(
        current_user.id,
        leetcode_username=payload.leetcode_username,
        ip_address=ip,
        user_agent=ua,
    )
    return TelemetryResponse(**result)
