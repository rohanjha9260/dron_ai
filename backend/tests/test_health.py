"""Foundation tests for FastAPI v2 health, config, request IDs, CORS, and error formatting."""

import httpx
from app.core.config import Settings
from app.main import create_application
from fastapi import APIRouter, HTTPException


async def test_health_endpoint(async_client: httpx.AsyncClient) -> None:
    """Verify /api/v1/health returns structured status and X-Request-ID header."""
    response = await async_client.get("/api/v1/health")
    assert response.status_code == 200
    assert "X-Request-ID" in response.headers
    payload = response.json()
    assert payload["success"] is True
    assert payload["status"] == "online"


async def test_not_found_returns_standard_error(async_client: httpx.AsyncClient) -> None:
    """Verify unhandled routes return structured JSON error with request_id."""
    response = await async_client.get(
        "/api/v1/does-not-exist",
        headers={"X-Request-ID": "req-test-123"},
    )
    assert response.status_code == 404
    assert response.headers.get("X-Request-ID") == "req-test-123"
    body = response.json()
    assert body["success"] is False
    assert body["error"]["code"] == 404
    assert body["error"]["request_id"] == "req-test-123"


def test_settings_cors_comma_and_json_parsing(monkeypatch) -> None:
    """Verify CORS_ORIGINS supports both comma-separated strings and JSON arrays."""
    monkeypatch.setenv("CORS_ORIGINS", "https://a.example, https://b.example")
    settings_csv = Settings()
    assert settings_csv.CORS_ORIGINS == ["https://a.example", "https://b.example"]

    monkeypatch.setenv("CORS_ORIGINS", '["https://json.example"]')
    settings_json = Settings()
    assert settings_json.CORS_ORIGINS == ["https://json.example"]


def test_settings_database_url_special_password_chars(monkeypatch) -> None:
    """Verify passwords with @ and % are safely percent-encoded via URL.create."""
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("DATABASE_SYNC_URL", raising=False)
    monkeypatch.setenv("POSTGRES_PASSWORD", "p@ss%word#1")
    settings = Settings(_env_file=None)
    assert "p%40ss%25word%231@" in settings.DATABASE_URL
    assert "p%40ss%25word%231@" in settings.DATABASE_SYNC_URL


def test_settings_sync_url_derived_from_async_database_url(monkeypatch) -> None:
    """Verify DATABASE_SYNC_URL derives from DATABASE_URL when only async URL is provided."""
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql+asyncpg://svc_user:p%40ss%231@custom-db.internal:5433/prod_dron",
    )
    monkeypatch.delenv("DATABASE_SYNC_URL", raising=False)
    settings = Settings(_env_file=None)
    assert (
        settings.DATABASE_SYNC_URL
        == "postgresql+psycopg://svc_user:p%40ss%231@custom-db.internal:5433/prod_dron"
    )


async def test_http_exception_headers_and_unhandled_error_preserve_cors_and_request_id() -> None:
    """Verify custom HTTPException headers, X-Request-ID, and CORS survive exceptions."""
    asgi_app = create_application()
    inner_app = asgi_app.app  # CORSMiddleware wraps FastAPI

    router = APIRouter()

    @router.get("/_test/auth-header-error")
    async def auth_header_error() -> None:
        raise HTTPException(
            status_code=401,
            detail="Unauthorized",
            headers={"WWW-Authenticate": "Bearer"},
        )

    @router.get("/_test/crash")
    async def crash() -> None:
        raise RuntimeError("boom")

    inner_app.include_router(router)

    transport = httpx.ASGITransport(app=asgi_app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        r_auth = await client.get(
            "/_test/auth-header-error",
            headers={"Origin": "http://localhost:3000", "X-Request-ID": "req-auth-1"},
        )
        assert r_auth.status_code == 401
        assert r_auth.headers.get("WWW-Authenticate") == "Bearer"
        assert r_auth.headers.get("Access-Control-Allow-Origin") == "http://localhost:3000"

        r_crash = await client.get(
            "/_test/crash",
            headers={"Origin": "http://localhost:3000", "X-Request-ID": "req-crash-99"},
        )
        assert r_crash.status_code == 500
        assert r_crash.headers.get("Access-Control-Allow-Origin") == "http://localhost:3000"
        assert r_crash.headers.get("X-Request-ID") == "req-crash-99"
        body = r_crash.json()
        assert body["error"]["request_id"] == "req-crash-99"
