"""Academic semester record CRUD and RandomForest marks/CGPA trajectory forecasting."""

import uuid
from typing import Any

from fastapi import status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.core.logging import request_id_ctx
from app.core.ml import ensure_ml_engine_on_path, get_academic_predictor
from app.models.academic import AcademicRecord
from app.repositories.academic_repository import AcademicRepository
from app.repositories.auth_repository import AuthRepository
from app.repositories.metrics_repository import MetricsRepository
from app.repositories.user_repository import UserRepository
from app.schemas.academic import AcademicPredictRequest, AcademicTrajectoryPoint
from app.schemas.user import AcademicRecordInput


class AcademicService:
    """Service managing student semester academics and marks regression predictions."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.users = UserRepository(db)
        self.academics = AcademicRepository(db)
        self.metrics = MetricsRepository(db)
        self.auth = AuthRepository(db)

    async def list_records(self, student_id: uuid.UUID) -> list[AcademicRecord]:
        """List all semester records chronologically."""
        return await self.academics.list_by_student(student_id)

    async def upsert_records(
        self,
        student_id: uuid.UUID,
        items: list[AcademicRecordInput],
        *,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> list[AcademicRecord]:
        """Insert or update one or more semester academic records."""
        user = await self.users.get_by_id(student_id)
        if user is None:
            raise AppError(status_code=status.HTTP_404_NOT_FOUND, message="Student not found")

        for item in items:
            await self.academics.upsert_semester(
                student_id=student_id,
                college_id=user.college_id,
                semester=item.semester,
                cgpa=item.cgpa,
                attendance_pct=item.attendance_pct,
                active_backlogs=item.active_backlogs,
                source=item.source,
            )

        await self.auth.record_audit(
            action="academics.upserted",
            actor_user_id=student_id,
            college_id=user.college_id,
            resource_type="academic_record",
            ip_address=ip_address,
            user_agent=user_agent,
            request_id=request_id_ctx.get(),
            metadata={"semesters": [i.semester for i in items]},
        )
        await self.db.commit()
        return await self.academics.list_by_student(student_id)

    async def delete_record(
        self,
        student_id: uuid.UUID,
        semester: int,
        *,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> None:
        """Delete a single semester record for ``student_id``."""
        deleted = await self.academics.delete_semester(student_id, semester)
        if not deleted:
            raise AppError(
                status_code=status.HTTP_404_NOT_FOUND,
                message=f"Academic record for semester {semester} not found",
            )
        await self.auth.record_audit(
            action="academics.deleted",
            actor_user_id=student_id,
            resource_type="academic_record",
            resource_id=str(semester),
            ip_address=ip_address,
            user_agent=user_agent,
            request_id=request_id_ctx.get(),
        )
        await self.db.commit()

    async def predict_performance(
        self,
        student_id: uuid.UUID,
        payload: AcademicPredictRequest,
        *,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> dict[str, Any]:
        """Run RandomForest marks prediction alongside linear CGPA trajectory regression."""
        records = await self.academics.list_by_student(student_id)
        latest = records[-1] if records else None
        skills = await self.metrics.get_skill_assessment(student_id)

        attendance_pct = (
            payload.attendance_pct
            if payload.attendance_pct is not None
            else (latest.attendance_pct if latest is not None else 75.0)
        )
        projects_completed = (
            payload.projects_completed
            if payload.projects_completed is not None
            else (skills.project_count if skills is not None else 2)
        )
        study_hours = payload.study_hours_per_week

        predictor = get_academic_predictor()
        if predictor is None:
            raise AppError(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                message="Academic prediction model is not available",
            )

        ensure_ml_engine_on_path()
        from ml_engine.inference.academic import forecast_cgpa_trajectory

        rf_out = predictor.predict(
            attendance_pct=attendance_pct,
            study_hours_per_week=study_hours,
            projects_completed=projects_completed,
        )
        traj = forecast_cgpa_trajectory(
            [r.semester for r in records],
            [r.cgpa for r in records],
        )

        # Blend RF marks prediction with semester trajectory when historical records exist
        predicted_next_cgpa = float(rf_out["predicted_next_cgpa"])
        traj_cgpa = traj["trajectory_next_cgpa"]
        if traj_cgpa is not None:
            predicted_next_cgpa = round(
                min(10.0, max(0.0, 0.55 * float(traj_cgpa) + 0.45 * predicted_next_cgpa)),
                2,
            )

        points = [
            AcademicTrajectoryPoint(semester=r.semester, cgpa=r.cgpa, is_projected=False)
            for r in records
        ]
        if traj["next_semester"] is not None:
            points.append(
                AcademicTrajectoryPoint(
                    semester=int(traj["next_semester"]),
                    cgpa=predicted_next_cgpa,
                    is_projected=True,
                )
            )

        await self.auth.record_audit(
            action="academics.predicted",
            actor_user_id=student_id,
            resource_type="academic_prediction",
            ip_address=ip_address,
            user_agent=user_agent,
            request_id=request_id_ctx.get(),
            metadata={"predicted_next_cgpa": predicted_next_cgpa},
        )
        await self.db.commit()

        return {
            "predicted_marks_pct": float(rf_out["predicted_marks_pct"]),
            "predicted_next_cgpa": predicted_next_cgpa,
            "trend_slope": float(traj["trend_slope"]),
            "trajectory_next_cgpa": traj_cgpa,
            "model_version": str(rf_out["model_version"]),
            "inputs_used": {
                "attendance_pct": attendance_pct,
                "study_hours_per_week": study_hours,
                "projects_completed": projects_completed,
            },
            "trajectory": points,
        }
