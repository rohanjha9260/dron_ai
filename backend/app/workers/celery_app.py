"""Celery application entrypoint configured from backend Settings."""

from celery import Celery

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "dron_ai",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
)
