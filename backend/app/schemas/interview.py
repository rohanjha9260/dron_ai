"""Pydantic v2 schemas for AI mock interviews and response scoring."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class InterviewSessionCreate(BaseModel):
    """Start a new mock interview session."""

    target_role: str = Field(min_length=2, max_length=150)
    difficulty: Literal["Junior", "Mid", "Senior"] = "Senior"
    mode: Literal["written", "voice"] = "written"


class InterviewResponseSubmit(BaseModel):
    """Submit a written or transcribed voice answer to an interview question."""

    question_code: str = Field(min_length=1, max_length=100)
    question_title: str = Field(min_length=3, max_length=300)
    answer_text: str = Field(min_length=1, max_length=10000)
    duration_seconds: int | None = Field(default=None, ge=0, le=3600)


class InterviewQuestionItem(BaseModel):
    """Interview prompt from role/difficulty question bank."""

    code: str
    title: str
    category: str
    difficulty: str
    expected_keywords: list[str]


class InterviewQuestionBankResponse(BaseModel):
    """Question bank response envelope."""

    success: bool = True
    target_role: str
    questions: list[InterviewQuestionItem]


class InterviewResponseRead(BaseModel):
    """Serialized scored candidate answer."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    session_id: uuid.UUID
    question_code: str
    question_title: str
    answer_text: str
    duration_seconds: int | None = None
    score: float | None = None
    feedback_json: dict[str, Any] | None = None
    created_at: datetime


class InterviewSessionRead(BaseModel):
    """Serialized interview session and graded responses."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    student_id: uuid.UUID
    target_role: str
    difficulty: str
    mode: str
    overall_score: float | None = None
    readiness_grade: str | None = None
    status: str
    completed_at: datetime | None = None
    summary_json: dict[str, Any] | None = None
    responses: list[InterviewResponseRead] = Field(default_factory=list)
    created_at: datetime


class InterviewSessionResponse(BaseModel):
    """Single interview session response."""

    success: bool = True
    session: InterviewSessionRead


class InterviewSessionListResponse(BaseModel):
    """Student interview history response."""

    success: bool = True
    sessions: list[InterviewSessionRead]


class InterviewAnswerResultResponse(BaseModel):
    """Graded answer response envelope."""

    success: bool = True
    response: InterviewResponseRead
