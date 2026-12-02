"""Health and readiness endpoints for API v1."""

import asyncio

from fastapi import APIRouter

from app.core.config import get_settings
from app.core.ml import get_ml_manifest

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


@router.get("/health/ml", summary="ML Artifact & Model Manifest Health")
async def ml_health_check() -> dict[str, object]:
    """Return serialized ML artifact verification metadata."""
    return {
        "success": True,
        "models": await asyncio.to_thread(get_ml_manifest),
    }
