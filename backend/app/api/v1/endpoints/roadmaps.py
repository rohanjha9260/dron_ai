"""Personalized learning roadmap generation and milestone task CRUD endpoints."""

import uuid

from fastapi import APIRouter, Depends, Request

from app.api.deps import CurrentUserDep, DbSessionDep, get_client_meta
from app.core.csrf import require_csrf
from app.schemas.roadmap import (
    RoadmapGenerateRequest,
    RoadmapListResponse,
    RoadmapRead,
    RoadmapResponse,
    RoadmapTaskRead,
    RoadmapTaskResponse,
    RoadmapTaskUpdateRequest,
)
from app.services.roadmap_service import RoadmapService

router = APIRouter()


@router.post(
    "/generate",
    response_model=RoadmapResponse,
    dependencies=[Depends(require_csrf)],
    summary="Generate Personalized Learning Roadmap",
)
async def generate_roadmap(
    payload: RoadmapGenerateRequest,
    request: Request,
    current_user: CurrentUserDep,
    db: DbSessionDep,
) -> RoadmapResponse:
    """Analyze target-career skill gaps and persist a phased learning roadmap with tasks."""
    ip, ua = get_client_meta(request)
    svc = RoadmapService(db)
    roadmap = await svc.generate_roadmap(
        current_user.id,
        target_career=payload.target_career,
        max_phases=payload.max_phases,
        ip_address=ip,
        user_agent=ua,
    )
    return RoadmapResponse(roadmap=RoadmapRead.model_validate(roadmap))


@router.get(
    "",
    response_model=RoadmapListResponse,
    summary="List Student Roadmaps",
)
async def list_roadmaps(
    current_user: CurrentUserDep,
    db: DbSessionDep,
) -> RoadmapListResponse:
    """List saved career learning roadmaps and their milestone tasks."""
    svc = RoadmapService(db)
    rows = await svc.list_roadmaps(current_user.id)
    return RoadmapListResponse(
        roadmaps=[RoadmapRead.model_validate(r) for r in rows]
    )


@router.get(
    "/{roadmap_id}",
    response_model=RoadmapResponse,
    summary="Get Roadmap Detail",
)
async def get_roadmap(
    roadmap_id: uuid.UUID,
    current_user: CurrentUserDep,
    db: DbSessionDep,
) -> RoadmapResponse:
    """Return a single saved roadmap and milestone tasks owned by the caller."""
    svc = RoadmapService(db)
    roadmap = await svc.get_roadmap(current_user.id, roadmap_id)
    return RoadmapResponse(roadmap=RoadmapRead.model_validate(roadmap))


@router.patch(
    "/{roadmap_id}/tasks/{task_id}",
    response_model=RoadmapTaskResponse,
    dependencies=[Depends(require_csrf)],
    summary="Toggle Roadmap Task Completion",
)
async def update_roadmap_task(
    roadmap_id: uuid.UUID,
    task_id: uuid.UUID,
    payload: RoadmapTaskUpdateRequest,
    current_user: CurrentUserDep,
    db: DbSessionDep,
) -> RoadmapTaskResponse:
    """Mark a roadmap task completed or pending cleanly in PostgreSQL."""
    svc = RoadmapService(db)
    task = await svc.update_task(
        student_id=current_user.id,
        roadmap_id=roadmap_id,
        task_id=task_id,
        is_completed=payload.is_completed,
    )
    return RoadmapTaskResponse(task=RoadmapTaskRead.model_validate(task))
