"""Celery background tasks for telemetry sync, SHAP, roadmaps, and interviews."""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import Coroutine
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_engine, get_sessionmaker
from app.models import PlatformAccount
from app.services.metrics_service import MetricsService
from app.services.prediction_service import PredictionService
from app.services.roadmap_service import RoadmapService
from app.workers.celery_app import celery_app

logger = logging.getLogger("dron_ai.workers")


def _run_worker_coro(coro: Coroutine[Any, Any, dict[str, Any]]) -> dict[str, Any]:
    """Run an async worker coroutine and dispose pooled connections before loop exit."""

    async def _runner() -> dict[str, Any]:
        try:
            return await coro
        finally:
            await get_engine().dispose()

    return asyncio.run(_runner())


async def _run_sync_student_metrics(
    student_id: str,
    github_handle: str | None = None,
    leetcode_username: str | None = None,
) -> dict[str, Any]:
    session_factory = get_sessionmaker()
    async with session_factory() as db:
        svc = MetricsService(db)
        return await svc.sync_metrics(
            uuid.UUID(student_id),
            github_handle=github_handle,
            leetcode_username=leetcode_username,
        )


async def _run_batch_shap(student_id: str) -> dict[str, Any]:
    session_factory = get_sessionmaker()
    async with session_factory() as db:
        svc = PredictionService(db)
        return await svc.predict_placement(uuid.UUID(student_id), include_shap=True)


async def _run_generate_roadmap(
    student_id: str,
    target_career: str,
    max_phases: int = 4,
) -> dict[str, Any]:
    session_factory = get_sessionmaker()
    async with session_factory() as db:
        svc = RoadmapService(db)
        roadmap = await svc.generate_roadmap(
            uuid.UUID(student_id),
            target_career=target_career,
            max_phases=max_phases,
        )
        return {
            "roadmap_id": str(roadmap.id),
            "target_career_path": roadmap.target_career_path,
        }


async def _run_refresh_stale_telemetry(
    db: AsyncSession | None = None,
    *,
    stale_hours: int = 24,
    limit: int = 50,
) -> dict[str, Any]:
    cutoff = datetime.now(UTC) - timedelta(hours=stale_hours)

    async def _execute(session: AsyncSession) -> dict[str, Any]:
        stmt = (
            select(PlatformAccount)
            .where(
                or_(
                    PlatformAccount.github_username.is_not(None),
                    PlatformAccount.leetcode_username.is_not(None),
                ),
                (PlatformAccount.last_synced_at.is_(None))
                | (PlatformAccount.last_synced_at < cutoff),
            )
            .limit(limit)
        )
        accounts = list((await session.scalars(stmt)).all())
        synced = 0
        failed = 0
        svc = MetricsService(session)
        for acct in accounts:
            if not acct.github_username and not acct.leetcode_username:
                continue
            try:
                await svc.sync_metrics(
                    acct.student_id,
                    github_handle=acct.github_username,
                    leetcode_username=acct.leetcode_username,
                )
                synced += 1
            except Exception as exc:
                await session.rollback()
                logger.warning("Scheduled refresh failed for %s: %s", acct.student_id, exc)
                failed += 1
        return {"scanned": len(accounts), "synced": synced, "failed": failed}

    if db is not None:
        return await _execute(db)
    session_factory = get_sessionmaker()
    async with session_factory() as session:
        return await _execute(session)


@celery_app.task(
    bind=True,
    name="app.workers.tasks.sync_student_metrics_task",
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_jitter=True,
    max_retries=3,
)
def sync_student_metrics_task(
    self: Any,
    student_id: str,
    github_handle: str | None = None,
    leetcode_username: str | None = None,
) -> dict[str, Any]:
    """Sync GitHub & LeetCode metrics asynchronously for a student."""
    return _run_worker_coro(
        _run_sync_student_metrics(
            student_id,
            github_handle=github_handle,
            leetcode_username=leetcode_username,
        )
    )


@celery_app.task(
    bind=True,
    name="app.workers.tasks.generate_batch_shap_task",
    autoretry_for=(Exception,),
    retry_backoff=True,
    max_retries=2,
)
def generate_batch_shap_task(self: Any, student_id: str) -> dict[str, Any]:
    """Compute placement prediction + SHAP explanation in the background."""
    return _run_worker_coro(_run_batch_shap(student_id))


@celery_app.task(
    bind=True,
    name="app.workers.tasks.generate_roadmap_task",
    autoretry_for=(Exception,),
    retry_backoff=True,
    max_retries=2,
)
def generate_roadmap_task(
    self: Any,
    student_id: str,
    target_career: str,
    max_phases: int = 4,
) -> dict[str, Any]:
    """Generate and persist a student's career roadmap asynchronously."""
    return _run_worker_coro(
        _run_generate_roadmap(
            student_id,
            target_career=target_career,
            max_phases=max_phases,
        )
    )


@celery_app.task(name="app.workers.tasks.refresh_stale_telemetry_task")
def refresh_stale_telemetry_task(stale_hours: int = 24, limit: int = 50) -> dict[str, Any]:
    """Periodic task refreshing stale GitHub/LeetCode accounts."""
    return _run_worker_coro(_run_refresh_stale_telemetry(stale_hours=stale_hours, limit=limit))
