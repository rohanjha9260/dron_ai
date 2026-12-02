"""Health and readiness endpoints for API v1."""

from fastapi import APIRouter

from app.core.config import get_settings

router = APIRouter()


@router.get("/health", summary="API Health Check")
async def health_check() -> dict[str, object]:
    """Return service status, version, and environment metadata."""
    settings = get_settings()
    return {
        "success": True,
        "status": "online",
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "environment": settings.ENVIRONMENT,
    }
