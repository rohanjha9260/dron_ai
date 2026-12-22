"""Academic semester CRUD and RandomForest marks/CGPA prediction endpoints."""

from fastapi import APIRouter, Depends, Path, Request

from app.api.deps import CurrentUserDep, DbSessionDep, get_client_meta
from app.core.csrf import require_csrf
from app.schemas.academic import (
    AcademicBatchUpsertRequest,
    AcademicListResponse,
    AcademicPredictRequest,
    AcademicPredictResponse,
)
from app.schemas.common import MessageResponse
from app.schemas.user import AcademicRecordRead
from app.services.academic_service import AcademicService

router = APIRouter()


@router.get(
    "",
    response_model=AcademicListResponse,
    summary="List Semester Academic Records",
)
async def list_academics(
    current_user: CurrentUserDep,
    db: DbSessionDep,
) -> AcademicListResponse:
    """Return semester academic history ordered chronologically."""
    svc = AcademicService(db)
    rows = await svc.list_records(current_user.id)
    return AcademicListResponse(
        records=[AcademicRecordRead.model_validate(r) for r in rows]
    )


@router.put(
    "",
    response_model=AcademicListResponse,
    dependencies=[Depends(require_csrf)],
    summary="Upsert Semester Academic Records",
)
async def upsert_academics(
    payload: AcademicBatchUpsertRequest,
    request: Request,
    current_user: CurrentUserDep,
    db: DbSessionDep,
) -> AcademicListResponse:
    """Upsert one or more semester CGPA/attendance/backlog records."""
    ip, ua = get_client_meta(request)
    svc = AcademicService(db)
    rows = await svc.upsert_records(
        current_user.id,
        payload.records,
        ip_address=ip,
        user_agent=ua,
    )
    return AcademicListResponse(
        records=[AcademicRecordRead.model_validate(r) for r in rows]
    )


@router.delete(
    "/{semester}",
    response_model=MessageResponse,
    dependencies=[Depends(require_csrf)],
    summary="Delete Semester Record",
)
async def delete_academic_semester(
    request: Request,
    current_user: CurrentUserDep,
    db: DbSessionDep,
    semester: int = Path(ge=1, le=12),
) -> MessageResponse:
    """Delete an owned semester academic record."""
    ip, ua = get_client_meta(request)
    svc = AcademicService(db)
    await svc.delete_record(current_user.id, semester, ip_address=ip, user_agent=ua)
    return MessageResponse(message=f"Academic record for semester {semester} deleted")


@router.post(
    "/predict",
    response_model=AcademicPredictResponse,
    dependencies=[Depends(require_csrf)],
    summary="Predict Next-Semester CGPA & Marks",
)
async def predict_academic_trajectory(
    payload: AcademicPredictRequest,
    request: Request,
    current_user: CurrentUserDep,
    db: DbSessionDep,
) -> AcademicPredictResponse:
    """Forecast expected marks/CGPA using RandomForest model and semester regression."""
    ip, ua = get_client_meta(request)
    svc = AcademicService(db)
    result = await svc.predict_performance(
        current_user.id,
        payload,
        ip_address=ip,
        user_agent=ua,
    )
    return AcademicPredictResponse(**result)
