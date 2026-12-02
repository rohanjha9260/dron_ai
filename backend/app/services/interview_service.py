"""AI mock interview question bank, deterministic rubric evaluation, and persistence service."""

import re
import uuid
from typing import Any

from fastapi import status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.core.logging import request_id_ctx
from app.models.interview import InterviewResponse, InterviewSession
from app.repositories.auth_repository import AuthRepository
from app.repositories.interview_repository import InterviewRepository
from app.repositories.user_repository import UserRepository
from app.schemas.interview import InterviewResponseSubmit

_QUESTION_BANK: dict[str, list[dict[str, Any]]] = {
    "software engineer": [
        {
            "code": "SWE-DSA-01",
            "title": (
                "Design an LRU Cache with O(1) get and put operations. "
                "Explain data structures and edge cases."
            ),
            "category": "Data Structures",
            "difficulty": "Mid",
            "expected_keywords": ["hashmap", "doubly", "linked", "o(1)", "evict", "capacity"],
        },
        {
            "code": "SWE-SYS-01",
            "title": (
                "Design a scalable URL shortener handling high read throughput "
                "and collision avoidance."
            ),
            "category": "System Design",
            "difficulty": "Senior",
            "expected_keywords": [
                "hash",
                "cache",
                "redis",
                "database",
                "index",
                "latency",
                "scale",
            ],
        },
    ],
    "ml engineer": [
        {
            "code": "ML-CORE-01",
            "title": "How do you prevent data leakage during cross-validation and feature scaling?",
            "category": "Machine Learning",
            "difficulty": "Mid",
            "expected_keywords": ["split", "train", "fit", "transform", "leakage", "pipeline"],
        },
        {
            "code": "ML-PROD-01",
            "title": (
                "Explain how SHAP tree explainability helps debug model drift "
                "and feature bias."
            ),
            "category": "Explainability",
            "difficulty": "Senior",
            "expected_keywords": [
                "shap",
                "feature",
                "contribution",
                "baseline",
                "drift",
                "monitor",
            ],
        },
    ],
    "general": [
        {
            "code": "BEH-STAR-01",
            "title": (
                "Describe a difficult technical bug or bottleneck you resolved "
                "and how you verified the fix."
            ),
            "category": "Behavioral / Soft Skills",
            "difficulty": "Junior",
            "expected_keywords": [
                "situation",
                "task",
                "action",
                "result",
                "test",
                "impact",
                "metric",
            ],
        },
        {
            "code": "BEH-TEAM-01",
            "title": (
                "How do you communicate architectural trade-offs to "
                "non-technical stakeholders?"
            ),
            "category": "Communication",
            "difficulty": "Mid",
            "expected_keywords": ["trade-off", "risk", "cost", "timeline", "outcome", "clear"],
        },
    ],
}


def _select_questions(target_role: str) -> list[dict[str, Any]]:
    key = target_role.strip().lower()
    selected: list[dict[str, Any]] = []
    for role_key, items in _QUESTION_BANK.items():
        if role_key != "general" and (role_key in key or key in role_key):
            selected.extend(items)
    if not selected:
        selected.extend(_QUESTION_BANK["software engineer"])
    selected.extend(_QUESTION_BANK["general"])
    return selected


def _evaluate_answer(
    *,
    question_code: str,
    target_role: str,
    answer_text: str,
    duration_seconds: int | None,
) -> tuple[float, dict[str, Any]]:
    answer_lower = answer_text.lower()
    raw_tokens = re.findall(r"[A-Za-z0-9_+#.()-]+", answer_lower)
    words = [tok.strip(".,-") for tok in raw_tokens if tok.strip(".,-")]
    word_count = len(words)
    tokens = set(words)

    # Depth/clarity baseline (0-45)
    length_score = min(45.0, (word_count / 60.0) * 45.0)

    # Keyword relevance against role & prompt bank (0-40)
    questions = {q["code"]: q for q in _select_questions(target_role)}
    expected = questions.get(question_code, {}).get(
        "expected_keywords", ["design", "complexity", "test", "trade-off", "result"]
    )
    matched = [
        kw
        for kw in expected
        if kw.lower() in tokens
        or any(kw.lower() in t for t in tokens)
        or (not kw.isalnum() and kw.lower() in answer_lower)
    ]
    keyword_score = (len(matched) / max(1, len(expected))) * 40.0

    # Communication structure & trade-offs/examples (0-15)
    structure_markers = {"first", "then", "because", "therefore", "example", "trade-off", "result"}
    structure_hits = len(tokens & structure_markers)
    structure_score = min(15.0, structure_hits * 5.0 + (5.0 if word_count >= 25 else 0.0))

    total = round(min(100.0, max(5.0, length_score + keyword_score + structure_score)), 2)

    strengths: list[str] = []
    improvements: list[str] = []
    if word_count >= 35:
        strengths.append("Provided sufficient explanatory depth and context.")
    else:
        improvements.append("Expand your answer with concrete steps, complexity, or metrics.")
    if matched:
        strengths.append(f"Covered core concepts: {', '.join(matched)}.")
    missing_kw = [kw for kw in expected if kw not in matched]
    if missing_kw:
        improvements.append(f"Consider addressing key terms: {', '.join(missing_kw[:3])}.")
    if duration_seconds is not None and duration_seconds > 240:
        improvements.append("Tighten response pacing to stay crisp under interview time limits.")

    return total, {
        "word_count": word_count,
        "matched_keywords": matched,
        "strengths": strengths,
        "improvements": improvements,
    }


def _readiness_grade(score: float) -> str:
    if score >= 85.0:
        return "Strong Hire"
    if score >= 70.0:
        return "Hire"
    if score >= 50.0:
        return "Developing"
    return "Needs Practice"


class InterviewService:
    """Service managing mock interview sessions, scoring, and history."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.users = UserRepository(db)
        self.interviews = InterviewRepository(db)
        self.auth = AuthRepository(db)

    def get_questions(self, target_role: str) -> list[dict[str, Any]]:
        """Return tailored question prompts for ``target_role``."""
        return _select_questions(target_role)

    async def create_session(
        self,
        student_id: uuid.UUID,
        *,
        target_role: str,
        difficulty: str,
        mode: str,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> InterviewSession:
        """Start and persist a new mock interview session."""
        user = await self.users.get_by_id(student_id)
        if user is None:
            raise AppError(status_code=status.HTTP_404_NOT_FOUND, message="Student not found")

        session = await self.interviews.create_session(
            student_id=student_id,
            target_role=target_role.strip(),
            difficulty=difficulty,
            mode=mode,
        )
        await self.auth.record_audit(
            action="interview.started",
            actor_user_id=student_id,
            college_id=user.college_id,
            resource_type="interview_session",
            resource_id=str(session.id),
            ip_address=ip_address,
            user_agent=user_agent,
            request_id=request_id_ctx.get(),
            metadata={"target_role": session.target_role, "difficulty": difficulty},
        )
        await self.db.commit()
        return session

    async def list_sessions(self, student_id: uuid.UUID) -> list[InterviewSession]:
        """List all interview sessions owned by ``student_id``."""
        return await self.interviews.list_sessions(student_id)

    async def get_session(
        self, student_id: uuid.UUID, session_id: uuid.UUID
    ) -> InterviewSession:
        """Fetch an interview session owned by ``student_id``."""
        session = await self.interviews.get_session_for_student(session_id, student_id)
        if session is None:
            raise AppError(
                status_code=status.HTTP_404_NOT_FOUND, message="Interview session not found"
            )
        return session

    async def submit_response(
        self,
        student_id: uuid.UUID,
        session_id: uuid.UUID,
        payload: InterviewResponseSubmit,
    ) -> InterviewResponse:
        """Evaluate and persist an interview answer inside an active session."""
        session = await self.get_session(student_id, session_id)
        if session.status == "completed":
            raise AppError(
                status_code=status.HTTP_400_BAD_REQUEST,
                message="Interview session is already completed",
            )

        question_code = payload.question_code.strip()
        score, feedback = _evaluate_answer(
            question_code=question_code,
            target_role=session.target_role,
            answer_text=payload.answer_text,
            duration_seconds=payload.duration_seconds,
        )
        resp = await self.interviews.add_response(
            session_id=session.id,
            question_code=question_code,
            question_title=payload.question_title.strip(),
            answer_text=payload.answer_text.strip(),
            duration_seconds=payload.duration_seconds,
            score=score,
            feedback_json=feedback,
        )

        # Keep running average current even before explicit completion
        all_scores = [float(r.score) for r in session.responses if r.score is not None]
        if resp.id not in {r.id for r in session.responses}:
            all_scores.append(score)
        avg = round(sum(all_scores) / max(1, len(all_scores)), 2)
        session.overall_score = avg
        session.readiness_grade = _readiness_grade(avg)

        await self.db.commit()
        return resp

    async def complete_session(
        self,
        student_id: uuid.UUID,
        session_id: uuid.UUID,
        *,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> InterviewSession:
        """Finalize an interview session and persist summary metrics."""
        session = await self.get_session(student_id, session_id)
        scores = [float(r.score) for r in session.responses if r.score is not None]
        if not scores:
            raise AppError(
                status_code=status.HTTP_400_BAD_REQUEST,
                message="Submit at least one response before completing the interview",
            )

        avg = round(sum(scores) / len(scores), 2)
        grade = _readiness_grade(avg)
        summary = {
            "total_questions": len(session.responses),
            "average_score": avg,
            "highest_score": max(scores),
            "lowest_score": min(scores),
        }
        updated = await self.interviews.complete_session(
            session,
            overall_score=avg,
            readiness_grade=grade,
            summary_json=summary,
        )
        await self.auth.record_audit(
            action="interview.completed",
            actor_user_id=student_id,
            resource_type="interview_session",
            resource_id=str(session.id),
            ip_address=ip_address,
            user_agent=user_agent,
            request_id=request_id_ctx.get(),
            metadata={"overall_score": avg, "readiness_grade": grade},
        )
        await self.db.commit()
        return updated
