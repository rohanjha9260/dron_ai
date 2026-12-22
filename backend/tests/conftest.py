"""Pytest fixtures for FastAPI v2 API, database, and security testing."""

import asyncio
import sys
from collections.abc import AsyncGenerator
from pathlib import Path
from typing import Any

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import app.models as _models  # noqa: E402, F401
from app.core.config import get_settings  # noqa: E402
from app.core.rate_limit import auth_rate_limiter  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import get_db  # noqa: E402
from app.main import create_application  # noqa: E402


class SyncToAsyncSessionAdapter:
    """AsyncSession-compatible test adapter executing real SQL over an in-memory SQLite Session."""

    def __init__(self, sync_session: Session) -> None:
        self._session = sync_session

    def add(self, instance: object) -> None:
        self._session.add(instance)

    def add_all(self, instances: list[object]) -> None:
        self._session.add_all(instances)

    async def execute(self, statement: Any, *args: Any, **kwargs: Any) -> Any:
        return self._session.execute(statement, *args, **kwargs)

    async def flush(self) -> None:
        self._session.flush()

    async def commit(self) -> None:
        self._session.commit()

    async def rollback(self) -> None:
        self._session.rollback()

    def begin_nested(self):
        """Return async context manager wrapping SQLAlchemy sync savepoint."""
        session = self._session

        class _NestedCtx:
            def __init__(self) -> None:
                self._tx = None

            async def __aenter__(self):
                self._tx = session.begin_nested()
                return self._tx

            async def __aexit__(self, exc_type, _exc, _tb) -> None:
                if self._tx is not None:
                    if exc_type is not None:
                        self._tx.rollback()
                    else:
                        self._tx.commit()

        return _NestedCtx()

    async def refresh(self, instance: object) -> None:
        self._session.refresh(instance)

    async def close(self) -> None:
        self._session.close()


@pytest.fixture(autouse=True)
def _reset_auth_rate_limiter(monkeypatch: pytest.MonkeyPatch) -> None:
    """Isolate auth tests from host .env secrets and reset sliding-window rate limits."""
    monkeypatch.setenv("SECRET_KEY", "test-only-secret-key-at-least-32-bytes-long")
    monkeypatch.setenv("JWT_SECRET_KEY", "test-only-jwt-secret-key-at-least-32-bytes")
    auth_rate_limiter.reset()
    get_settings.cache_clear()


@pytest.fixture
def sqlite_engine() -> Engine:
    """Create an isolated in-memory SQLite engine with foreign keys enabled."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _enable_sqlite_fk(dbapi_connection: Any, _connection_record: Any) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    return engine


@pytest.fixture
def sync_db(sqlite_engine: Engine) -> Session:
    """Provide a synchronous SQLAlchemy Session bound to the isolated SQLite test DB."""
    factory = sessionmaker(bind=sqlite_engine, expire_on_commit=False, autoflush=False)
    session = factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def db_session(sync_db: Session) -> SyncToAsyncSessionAdapter:
    """Provide an async-compatible session wrapper backed by SQLite."""
    return SyncToAsyncSessionAdapter(sync_db)


@pytest_asyncio.fixture
async def async_client(
    sqlite_engine: Engine,
) -> AsyncGenerator[httpx.AsyncClient, None]:
    """Async HTTPX client mounted against FastAPI with isolated SQLite DB session override."""
    session_factory = sessionmaker(bind=sqlite_engine, expire_on_commit=False, autoflush=False)

    async def _override_get_db() -> AsyncGenerator[Any, None]:
        raw_session = session_factory()
        adapter = SyncToAsyncSessionAdapter(raw_session)
        try:
            yield adapter
        finally:
            await asyncio.sleep(0)
            raw_session.close()

    app = create_application()
    fastapi_app = getattr(app, "app", app)
    fastapi_app.dependency_overrides[get_db] = _override_get_db

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield client

    fastapi_app.dependency_overrides.clear()
