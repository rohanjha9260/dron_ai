"""Student profile and skill vector REST endpoints."""

from fastapi import APIRouter, Depends, Request

from app.api.deps import CurrentUserDep, DbSessionDep, get_client_meta
from app.core.csrf import require_csrf
from app.schemas.user import (
    AcademicRecordRead,
    PlatformAccountRead,
    ProfileUpdateRequest,
    SkillAssessmentRead,
    SkillAssessmentUpdate,
    StudentFullProfileResponse,
)
from app.services.auth_service import user_to_read_schema
from app.services.profile_service import ProfileService

router = APIRouter()


@router.get(
    "/me/profile",
    response_model=StudentFullProfileResponse,
    summary="Get Full Student Profile",
)
async def get_my_profile(
    current_user: CurrentUserDep,
    db: DbSessionDep,
) -> StudentFullProfileResponse:
    """Return user identity, academic records, platform links, and skill assessment."""
    svc = ProfileService(db)
    user, academics, account, skills = await svc.get_full_profile(current_user.id)
    return StudentFullProfileResponse(
        user=user_to_read_schema(user),
        academics=[AcademicRecordRead.model_validate(a) for a in academics],
        platform_links=PlatformAccountRead.model_validate(account),
        skills=SkillAssessmentRead.model_validate(skills),
    )


@router.put(
    "/me/profile",
    response_model=StudentFullProfileResponse,
    dependencies=[Depends(require_csrf)],
    summary="Update Full Student Profile",
)
async def update_my_profile(
    payload: ProfileUpdateRequest,
    request: Request,
    current_user: CurrentUserDep,
    db: DbSessionDep,
) -> StudentFullProfileResponse:
    """Update student profile metadata, optional academics, platform handles, and skills."""
    ip, ua = get_client_meta(request)
    svc = ProfileService(db)
    user, academics, account, skills = await svc.update_profile(
        current_user.id,
        payload,
        ip_address=ip,
        user_agent=ua,
    )
    return StudentFullProfileResponse(
        message="Profile updated successfully",
        user=user_to_read_schema(user),
        academics=[AcademicRecordRead.model_validate(a) for a in academics],
        platform_links=PlatformAccountRead.model_validate(account),
        skills=SkillAssessmentRead.model_validate(skills),
    )


@router.get(
    "/me/skills",
    response_model=SkillAssessmentRead,
    summary="Get Student Skill Vector",
)
async def get_my_skills(
    current_user: CurrentUserDep,
    db: DbSessionDep,
) -> SkillAssessmentRead:
    """Fetch student self-assessed and synced 10-D skill vector."""
    svc = ProfileService(db)
    skills = await svc.get_skills(current_user.id)
    return SkillAssessmentRead.model_validate(skills)


@router.put(
    "/me/skills",
    response_model=SkillAssessmentRead,
    dependencies=[Depends(require_csrf)],
    summary="Update Student Skill Vector",
)
async def update_my_skills(
    payload: SkillAssessmentUpdate,
    request: Request,
    current_user: CurrentUserDep,
    db: DbSessionDep,
) -> SkillAssessmentRead:
    """Update student skill vector metrics cleanly with bounds enforcement."""
    ip, ua = get_client_meta(request)
    svc = ProfileService(db)
    skills = await svc.update_skills(
        current_user.id,
        payload,
        ip_address=ip,
        user_agent=ua,
    )
    return SkillAssessmentRead.model_validate(skills)
