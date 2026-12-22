"""Celery application entrypoint configured from backend Settings."""

from celery import Celery
from celery.schedules import crontab

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "dron_ai",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=["app.workers.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_default_queue="dron_ai_default",
    beat_schedule={
        "refresh-stale-telemetry-hourly": {
            "task": "app.workers.tasks.refresh_stale_telemetry_task",
            "schedule": crontab(minute=0),
        },
    },
)
