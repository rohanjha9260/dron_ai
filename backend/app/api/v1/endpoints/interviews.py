"""AI mock interview and soft-skills persistence endpoints."""

import uuid

from fastapi import APIRouter, Depends, Query, Request, status

from app.api.deps import CurrentUserDep, DbSessionDep, get_client_meta
from app.core.csrf import require_csrf
from app.schemas.interview import (
    InterviewAnswerResultResponse,
    InterviewQuestionBankResponse,
    InterviewQuestionItem,
    InterviewResponseRead,
    InterviewResponseSubmit,
    InterviewSessionCreate,
    InterviewSessionListResponse,
    InterviewSessionRead,
    InterviewSessionResponse,
)
from app.services.interview_service import InterviewService

router = APIRouter()


@router.get(
    "/questions",
    response_model=InterviewQuestionBankResponse,
    summary="List Role-Tailored Interview Prompts",
)
async def list_interview_questions(
    _current_user: CurrentUserDep,
    db: DbSessionDep,
    target_role: str = Query(default="Software Engineer", min_length=2, max_length=150),
) -> InterviewQuestionBankResponse:
    """Return interview prompts matched to ``target_role``."""
    svc = InterviewService(db)
    questions = svc.get_questions(target_role)
    return InterviewQuestionBankResponse(
        target_role=target_role,
        questions=[InterviewQuestionItem(**q) for q in questions],
    )


@router.post(
    "",
    response_model=InterviewSessionResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
    summary="Start Mock Interview Session",
)
async def start_interview_session(
    payload: InterviewSessionCreate,
    request: Request,
    current_user: CurrentUserDep,
    db: DbSessionDep,
) -> InterviewSessionResponse:
    """Create a persisted AI mock interview session."""
    ip, ua = get_client_meta(request)
    svc = InterviewService(db)
    session = await svc.create_session(
        current_user.id,
        target_role=payload.target_role,
        difficulty=payload.difficulty,
        mode=payload.mode,
        ip_address=ip,
        user_agent=ua,
    )
    return InterviewSessionResponse(session=InterviewSessionRead.model_validate(session))


@router.get(
    "",
    response_model=InterviewSessionListResponse,
    summary="List Mock Interview Sessions",
)
async def list_interview_sessions(
    current_user: CurrentUserDep,
    db: DbSessionDep,
) -> InterviewSessionListResponse:
    """List past and active mock interview sessions for the caller."""
    svc = InterviewService(db)
    sessions = await svc.list_sessions(current_user.id)
    return InterviewSessionListResponse(
        sessions=[InterviewSessionRead.model_validate(s) for s in sessions]
    )


@router.get(
    "/{session_id}",
    response_model=InterviewSessionResponse,
    summary="Get Mock Interview Session",
)
async def get_interview_session(
    session_id: uuid.UUID,
    current_user: CurrentUserDep,
    db: DbSessionDep,
) -> InterviewSessionResponse:
    """Fetch a single mock interview session and graded responses."""
    svc = InterviewService(db)
    session = await svc.get_session(current_user.id, session_id)
    return InterviewSessionResponse(session=InterviewSessionRead.model_validate(session))


@router.post(
    "/{session_id}/responses",
    response_model=InterviewAnswerResultResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
    summary="Submit & Evaluate Interview Answer",
)
async def submit_interview_response(
    session_id: uuid.UUID,
    payload: InterviewResponseSubmit,
    current_user: CurrentUserDep,
    db: DbSessionDep,
) -> InterviewAnswerResultResponse:
    """Evaluate answer against technical/STAR rubric and persist score & feedback."""
    svc = InterviewService(db)
    resp = await svc.submit_response(current_user.id, session_id, payload)
    return InterviewAnswerResultResponse(
        response=InterviewResponseRead.model_validate(resp)
    )


@router.post(
    "/{session_id}/complete",
    response_model=InterviewSessionResponse,
    dependencies=[Depends(require_csrf)],
    summary="Finalize Mock Interview Session",
)
async def complete_interview_session(
    session_id: uuid.UUID,
    request: Request,
    current_user: CurrentUserDep,
    db: DbSessionDep,
) -> InterviewSessionResponse:
    """Compute final overall score, readiness grade, and mark session completed."""
    ip, ua = get_client_meta(request)
    svc = InterviewService(db)
    session = await svc.complete_session(
        current_user.id,
        session_id,
        ip_address=ip,
        user_agent=ua,
    )
    return InterviewSessionResponse(session=InterviewSessionRead.model_validate(session))
