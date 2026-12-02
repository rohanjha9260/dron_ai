"""
Application settings using Pydantic Settings v2.
Supports PostgreSQL, Redis, Celery, CORS, JWT, and ML engine paths via environment variables.
"""

import json
from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict
from sqlalchemy.engine import URL, make_url

ROOT_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Environment-driven application configuration."""

    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    APP_NAME: str = "Dron-AI Career Intelligence API"
    APP_VERSION: str = "2.0.0"
    ENVIRONMENT: str = "development"
    DEBUG: bool = True

    API_V1_PREFIX: str = "/api/v1"

    # Security & Auth
    SECRET_KEY: str = "dev-only-secret-key-change-in-production-32chars"
    JWT_SECRET_KEY: str = "dev-only-jwt-secret-key-change-in-production"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    EMAIL_VERIFICATION_EXPIRE_HOURS: int = 24
    PASSWORD_RESET_EXPIRE_MINUTES: int = 30
    COOKIE_SECURE: bool = False
    COOKIE_SAMESITE: str = "lax"
    COOKIE_DOMAIN: str | None = None
    ACCESS_COOKIE_NAME: str = "dron_access_token"
    REFRESH_COOKIE_NAME: str = "dron_refresh_token"
    CSRF_COOKIE_NAME: str = "dron_csrf_token"
    CSRF_HEADER_NAME: str = "X-CSRF-Token"
    OAUTH_STATE_COOKIE_NAME: str = "dron_oauth_state"
    OAUTH_STATE_EXPIRE_SECONDS: int = 600
    AUTH_RATE_LIMIT_MAX_ATTEMPTS: int = 10
    AUTH_RATE_LIMIT_WINDOW_SECONDS: int = 60

    # GitHub OAuth & Frontend Redirects
    GITHUB_CLIENT_ID: str = ""
    GITHUB_CLIENT_SECRET: str = ""
    GITHUB_REDIRECT_URI: str = "http://localhost:8000/api/v1/auth/github/callback"
    FRONTEND_URL: str = "http://localhost:3000"

    # Database (PostgreSQL primary; asyncpg for FastAPI, psycopg for Alembic/sync)
    POSTGRES_USER: str = "dron_ai"
    POSTGRES_PASSWORD: str = "dron_ai_pass"
    POSTGRES_HOST: str = "localhost"
    POSTGRES_PORT: int = 5432
    POSTGRES_DB: str = "dron_ai"

    DATABASE_URL: str = ""
    DATABASE_SYNC_URL: str = ""
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20

    # Redis & Celery
    REDIS_URL: str = "redis://localhost:6379/0"
    CELERY_BROKER_URL: str = "redis://localhost:6379/1"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/2"

    # CORS
    CORS_ORIGINS: Annotated[list[str], NoDecode] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ]

    # ML Engine Paths
    ML_MODEL_DIR: str = str(ROOT_DIR / "ml_engine" / "saved_models")
    CAREER_VECTORS_PATH: str = str(ROOT_DIR / "ml_engine" / "data" / "career_vectors.json")

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: str | list[str]) -> list[str]:
        if isinstance(value, str):
            stripped = value.strip()
            if stripped.startswith("["):
                parsed = json.loads(stripped)
                if isinstance(parsed, list):
                    return [str(origin).strip() for origin in parsed if str(origin).strip()]
            return [origin.strip() for origin in stripped.split(",") if origin.strip()]
        return value

    @model_validator(mode="after")
    def build_database_urls(self) -> "Settings":
        if not self.DATABASE_URL:
            self.DATABASE_URL = URL.create(
                drivername="postgresql+asyncpg",
                username=self.POSTGRES_USER,
                password=self.POSTGRES_PASSWORD,
                host=self.POSTGRES_HOST,
                port=self.POSTGRES_PORT,
                database=self.POSTGRES_DB,
            ).render_as_string(hide_password=False)
        if not self.DATABASE_SYNC_URL:
            parsed = make_url(self.DATABASE_URL)
            driver_map = {
                "postgresql+asyncpg": "postgresql+psycopg",
                "postgresql": "postgresql+psycopg",
                "sqlite+aiosqlite": "sqlite",
            }
            sync_driver = driver_map.get(
                parsed.drivername,
                parsed.drivername.replace("+asyncpg", "+psycopg").replace("+aiosqlite", ""),
            )
            self.DATABASE_SYNC_URL = parsed.set(drivername=sync_driver).render_as_string(
                hide_password=False
            )
        return self


@lru_cache
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
