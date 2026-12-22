"""Aggregated API v1 router."""

from fastapi import APIRouter

from app.api.v1.endpoints import (
    academics,
    auth,
    career,
    health,
    integrations,
    interviews,
    metrics,
    predictions,
    roadmaps,
    users,
)

api_router = APIRouter()
api_router.include_router(health.router, tags=["Health"])
api_router.include_router(auth.router, prefix="/auth", tags=["Authentication"])
api_router.include_router(users.router, prefix="/users", tags=["Users & Profiles"])
api_router.include_router(academics.router, prefix="/academics", tags=["Academics"])
api_router.include_router(metrics.router, prefix="/metrics", tags=["Metrics & Telemetry"])
api_router.include_router(
    integrations.router, prefix="/integrations", tags=["External Integrations"]
)
api_router.include_router(predictions.router, prefix="/predictions", tags=["Predictions"])
api_router.include_router(career.router, prefix="/career", tags=["Career Matching"])
api_router.include_router(roadmaps.router, prefix="/roadmaps", tags=["Learning Roadmaps"])
api_router.include_router(interviews.router, prefix="/interviews", tags=["Mock Interviews"])
