"""Cosine Similarity career paths and recommendation endpoints."""

from typing import Annotated

from fastapi import APIRouter, Body, Depends, Request

from app.api.deps import CurrentUserDep, DbSessionDep, get_client_meta
from app.core.csrf import require_csrf
from app.schemas.career import (
    CareerMatchItem,
    CareerPathListResponse,
    CareerPathRead,
    CareerRecommendRequest,
    CareerRecommendResponse,
)
from app.services.career_service import CareerService

router = APIRouter()


@router.get(
    "/paths",
    response_model=CareerPathListResponse,
    summary="List Canonical Career Paths",
)
async def list_career_paths(
    _current_user: CurrentUserDep,
    db: DbSessionDep,
) -> CareerPathListResponse:
    """Return active career benchmark vectors seeded from career_vectors.json."""
    svc = CareerService(db)
    paths = await svc.list_career_paths()
    return CareerPathListResponse(
        paths=[CareerPathRead.model_validate(p) for p in paths]
    )


@router.post(
    "/recommend",
    response_model=CareerRecommendResponse,
    dependencies=[Depends(require_csrf)],
    summary="Recommend Careers via Cosine Similarity",
)
async def recommend_careers(
    request: Request,
    current_user: CurrentUserDep,
    db: DbSessionDep,
    payload: Annotated[CareerRecommendRequest | None, Body()] = None,
) -> CareerRecommendResponse:
    """Compute top-K career matches against ideal skill vectors."""
    ip, ua = get_client_meta(request)
    opts = payload or CareerRecommendRequest()
    svc = CareerService(db)
    recs = await svc.recommend_careers(
        current_user.id,
        top_k=opts.top_k,
        ip_address=ip,
        user_agent=ua,
    )
    return CareerRecommendResponse(
        recommendations=[CareerMatchItem(**item) for item in recs]
    )


@router.get(
    "/matches",
    response_model=CareerRecommendResponse,
    summary="Get Recent Career Matches",
)
async def get_recent_career_matches(
    current_user: CurrentUserDep,
    db: DbSessionDep,
) -> CareerRecommendResponse:
    """Retrieve recent persisted career recommendation rankings for the caller."""
    svc = CareerService(db)
    matches = await svc.list_recent_matches(current_user.id)
    return CareerRecommendResponse(
        recommendations=[
            CareerMatchItem(
                career=m.career_title,
                match_pct=m.match_pct,
                description="",
                rank=m.rank,
                career_path_id=m.career_path_id,
            )
            for m in matches
        ]
    )
