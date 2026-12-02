"""Phase 2 integration & security tests: models, Alembic, Argon2id, RBAC, CSRF, OAuth."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import bcrypt
import httpx
import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.rate_limit import AuthRateLimiter
from app.core.security import create_oauth_state_token, hash_password, verify_password
from app.db.base import Base
from app.models.audit import AuditLog
from app.models.auth import RefreshSession
from app.models.college import College
from app.models.rbac import RoleName, UserRole
from app.models.user import User
from app.repositories.auth_repository import AuthRepository
from app.repositories.user_repository import UserRepository
from app.services.auth_service import AuthService
from sqlalchemy import create_engine, delete, inspect, select
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import IntegrityError
from sqlalchemy.schema import CreateTable
from starlette.requests import Request

from tests.conftest import SyncToAsyncSessionAdapter

BACKEND_DIR = Path(__file__).resolve().parents[1]


def test_postgresql_ddl_and_alembic_schema_parity() -> None:
    """Verify PG DDL uses UUID/JSONB and Alembic initial revision matches ORM metadata."""
    pg_ddl = "\n".join(
        str(CreateTable(t).compile(dialect=postgresql.dialect()))
        for t in Base.metadata.sorted_tables
    )
    assert "UUID" in pg_ddl
    assert "JSONB" in pg_ddl
    assert len(Base.metadata.tables) == 21

    orig_db_url = os.environ.get("DATABASE_URL")
    orig_sync_url = os.environ.get("DATABASE_SYNC_URL")

    env = os.environ.copy()
    env["DATABASE_URL"] = "postgresql+asyncpg://dron_ai:dron_ai_pass@localhost:5432/dron_ai"
    env["DATABASE_SYNC_URL"] = "postgresql+psycopg://dron_ai:dron_ai_pass@localhost:5432/dron_ai"
    sql_res = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head", "--sql"],
        cwd=str(BACKEND_DIR),
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    assert "CREATE TABLE users" in sql_res.stdout
    assert "CREATE TABLE refresh_sessions" in sql_res.stdout
    assert "uq_user_role_global" in sql_res.stdout

    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tf:
        db_path = tf.name
    try:
        sync_url = f"sqlite:///{db_path.replace(chr(92), '/')}"
        os.environ["DATABASE_URL"] = sync_url
        os.environ["DATABASE_SYNC_URL"] = sync_url
        get_settings.cache_clear()
        cfg = Config(str(BACKEND_DIR / "alembic.ini"))
        cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
        command.upgrade(cfg, "head")

        engine = create_engine(sync_url)
        with engine.connect() as conn:
            diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
            assert diff == []

        command.downgrade(cfg, "base")
        remaining = [t for t in inspect(engine).get_table_names() if t != "alembic_version"]
        assert remaining == []
        engine.dispose()
    finally:
        get_settings.cache_clear()
        if orig_db_url is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = orig_db_url
        if orig_sync_url is None:
            os.environ.pop("DATABASE_SYNC_URL", None)
        else:
            os.environ["DATABASE_SYNC_URL"] = orig_sync_url
        if os.path.exists(db_path):
            os.remove(db_path)


async def test_register_login_cookies_and_me_rbac(
    async_client: httpx.AsyncClient,
    sync_db,
) -> None:
    """Verify Argon2id registration, HttpOnly cookies, /me identity, and RBAC denial."""
    reg_resp = await async_client.post(
        "/api/v1/auth/register",
        json={
            "email": "Rohan.Student@Example.EDU",
            "password": "StrongPassword!123",
            "full_name": "Rohan Student",
            "cohort_year": 2026,
            "academic_branch": "CSE",
        },
    )
    assert reg_resp.status_code == 201
    reg_body = reg_resp.json()
    assert reg_body["user"]["email"] == "rohan.student@example.edu"
    assert reg_body["user"]["roles"] == ["student"]
    assert "dron_access_token" in reg_resp.cookies
    assert "dron_refresh_token" in reg_resp.cookies
    assert "dron_csrf_token" in reg_resp.cookies

    set_cookie_attrs = {
        header.split("=", 1)[0].strip(): [
            attr.strip().lower() for attr in header.split(";")[1:]
        ]
        for header in reg_resp.headers.get_list("set-cookie")
    }
    assert "httponly" in set_cookie_attrs["dron_access_token"]
    assert "httponly" in set_cookie_attrs["dron_refresh_token"]

    db_user = sync_db.execute(
        select(User).where(User.email == "rohan.student@example.edu")
    ).scalar_one()
    assert db_user.password_hash is not None
    assert db_user.password_hash.startswith("$argon2id$")

    # Authenticated /me succeeds via cookies set on client
    me_resp = await async_client.get("/api/v1/auth/me")
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "rohan.student@example.edu"

    # Student cannot access college/super admin endpoint
    admin_denied = await async_client.get("/api/v1/auth/admin-check")
    assert admin_denied.status_code == 403

    # Duplicate email or reserved guest email is rejected with 409
    dup_resp = await async_client.post(
        "/api/v1/auth/register",
        json={
            "email": "rohan.student@example.edu",
            "password": "StrongPassword!123",
            "full_name": "Duplicate Student",
        },
    )
    assert dup_resp.status_code == 409

    guest_resp = await async_client.post(
        "/api/v1/auth/register",
        json={
            "email": "guest@dron.ai",
            "password": "StrongPassword!123",
            "full_name": "Guest Attempt",
        },
    )
    assert guest_resp.status_code == 409

    # Tenant-scoped COLLEGE_ADMIN with NULL college_id must NOT authorize
    adapter = SyncToAsyncSessionAdapter(sync_db)
    user_repo = UserRepository(adapter)
    null_admin_role = await user_repo.assign_role(
        user_id=db_user.id, role_name=RoleName.COLLEGE_ADMIN
    )
    sync_db.commit()
    assert (await async_client.get("/api/v1/auth/admin-check")).status_code == 403

    # Partial unique index enforces uniqueness of (user_id, role_id) when college_id IS NULL
    sync_db.add(
        UserRole(
            user_id=db_user.id,
            role_id=null_admin_role.role_id,
            college_id=None,
        )
    )
    with pytest.raises(IntegrityError):
        sync_db.commit()
    sync_db.rollback()

    # College-scoped COLLEGE_ADMIN authorizes; physical College deletion cascade-revokes it
    college = College(name="Admin College", code="admin-col")
    sync_db.add(college)
    sync_db.commit()
    await user_repo.assign_role(
        user_id=db_user.id,
        role_name=RoleName.COLLEGE_ADMIN,
        college_id=college.id,
    )
    sync_db.commit()
    assert (await async_client.get("/api/v1/auth/admin-check")).status_code == 200

    sync_db.execute(delete(College).where(College.id == college.id))
    sync_db.commit()
    sync_db.expire_all()
    remaining_scoped = sync_db.execute(
        select(UserRole).where(
            UserRole.user_id == db_user.id,
            UserRole.college_id == college.id,
        )
    ).scalars().all()
    assert remaining_scoped == []
    assert (await async_client.get("/api/v1/auth/admin-check")).status_code == 403

    # Intentional global SUPER_ADMIN (college_id IS NULL) authorizes
    await user_repo.assign_role(user_id=db_user.id, role_name=RoleName.SUPER_ADMIN)
    sync_db.commit()
    admin_ok = await async_client.get("/api/v1/auth/admin-check")
    assert admin_ok.status_code == 200


async def test_legacy_bcrypt_upgrade_to_argon2id_on_login(
    async_client: httpx.AsyncClient,
    sync_db,
    monkeypatch,
) -> None:
    """Verify legacy bcrypt password hashes authenticate and transparently upgrade to Argon2id."""
    legacy_hash = bcrypt.hashpw(b"LegacyPass@2026", bcrypt.gensalt()).decode("utf-8")
    adapter = SyncToAsyncSessionAdapter(sync_db)
    user = await UserRepository(adapter).create_student_account(
        email="legacy.student@dron.ai",
        password_hash=legacy_hash,
        full_name="Legacy Migrated User",
    )
    sync_db.commit()

    valid, needs_rehash = verify_password("LegacyPass@2026", legacy_hash)
    assert valid and needs_rehash

    login_resp = await async_client.post(
        "/api/v1/auth/login",
        json={"email": "legacy.student@dron.ai", "password": "LegacyPass@2026"},
    )
    assert login_resp.status_code == 200

    sync_db.expire_all()
    upgraded = sync_db.execute(select(User).where(User.id == user.id)).scalar_one()
    assert upgraded.password_hash is not None
    assert upgraded.password_hash.startswith("$argon2id$")

    # Wrong password returns 401 and records audit event
    bad_resp = await async_client.post(
        "/api/v1/auth/login",
        json={"email": "legacy.student@dron.ai", "password": "WrongPassword"},
    )
    assert bad_resp.status_code == 401
    audit_actions = [row.action for row in sync_db.execute(select(AuditLog)).scalars().all()]
    assert "auth.login.failed" in audit_actions

    # None hash returns (False, False); >72-byte bcrypt truncates cleanly without ValueError
    assert verify_password("any-password", None) == (False, False)
    long_pw = "A" * 80 + "!2026"
    long_bcrypt = bcrypt.hashpw(long_pw.encode("utf-8")[:72], bcrypt.gensalt()).decode("utf-8")
    await UserRepository(adapter).create_student_account(
        email="long.legacy@dron.ai",
        password_hash=long_bcrypt,
        full_name="Long Password User",
    )
    sync_db.commit()
    long_login = await async_client.post(
        "/api/v1/auth/login",
        json={"email": "long.legacy@dron.ai", "password": long_pw},
    )
    assert long_login.status_code == 200
    sync_db.expire_all()
    upgraded_long = sync_db.execute(
        select(User).where(User.email == "long.legacy@dron.ai")
    ).scalar_one()
    assert upgraded_long.password_hash is not None
    assert upgraded_long.password_hash.startswith("$argon2id$")
    assert verify_password(long_pw, upgraded_long.password_hash) == (True, False)
    assert verify_password(long_pw + "X", upgraded_long.password_hash) == (False, False)

    # Unknown user login runs dummy verification to avoid timing discrepancy
    verify_calls = 0
    import app.services.auth_service as auth_service_mod

    orig_verify = auth_service_mod.verify_password

    def _spy_verify(pw: str, stored: str | None) -> tuple[bool, bool]:
        nonlocal verify_calls
        verify_calls += 1
        return orig_verify(pw, stored)

    monkeypatch.setattr(auth_service_mod, "verify_password", _spy_verify)
    missing_login = await async_client.post(
        "/api/v1/auth/login",
        json={"email": "definitely.missing@dron.ai", "password": "SomePassword!1"},
    )
    assert missing_login.status_code == 401
    assert verify_calls == 1


async def test_csrf_refresh_rotation_and_reuse_detection(
    async_client: httpx.AsyncClient,
    sync_db,
) -> None:
    """Verify CSRF enforcement, refresh token rotation, family revocation on reuse, and logout."""
    reg_resp = await async_client.post(
        "/api/v1/auth/register",
        json={
            "email": "rotate@dron.ai",
            "password": "StrongPassword!123",
            "full_name": "Rotate Tester",
        },
    )
    assert reg_resp.status_code == 201
    csrf_1 = reg_resp.json()["csrf_token"]
    old_refresh = reg_resp.cookies["dron_refresh_token"]

    # Missing CSRF header on cookie-authenticated refresh must fail with 403
    no_csrf = await async_client.post("/api/v1/auth/refresh")
    assert no_csrf.status_code == 403

    # Valid CSRF rotates refresh token
    rot_resp = await async_client.post(
        "/api/v1/auth/refresh",
        headers={"X-CSRF-Token": csrf_1},
    )
    assert rot_resp.status_code == 200
    csrf_2 = rot_resp.json()["csrf_token"]
    new_refresh = rot_resp.cookies["dron_refresh_token"]
    assert new_refresh != old_refresh

    # Replay of already-rotated old_refresh triggers family reuse detection -> 401
    async_client.cookies.set("dron_refresh_token", old_refresh)
    replay_resp = await async_client.post(
        "/api/v1/auth/refresh",
        headers={"X-CSRF-Token": csrf_2},
    )
    assert replay_resp.status_code == 401

    # Entire token family is now revoked, so even new_refresh cannot be used!
    async_client.cookies.set("dron_refresh_token", new_refresh)
    post_compromise = await async_client.post(
        "/api/v1/auth/refresh",
        headers={"X-CSRF-Token": csrf_2},
    )
    assert post_compromise.status_code == 401

    sessions = sync_db.execute(select(RefreshSession)).scalars().all()
    assert len(sessions) == 2
    assert all(s.revoked_at is not None for s in sessions)

    # Logout clears cookies cleanly
    logout_resp = await async_client.post(
        "/api/v1/auth/logout",
        headers={"X-CSRF-Token": csrf_2},
    )
    assert logout_resp.status_code == 200
    unauthed = await async_client.get("/api/v1/auth/me")
    assert unauthed.status_code == 401


async def test_email_verification_and_password_reset_revokes_sessions(
    async_client: httpx.AsyncClient,
    sync_db,
) -> None:
    """Verify single-use email verification and password reset revoking all active sessions."""
    captured_tokens: list[tuple[str, str, str]] = []

    async def _capture_dispatcher(purpose: str, email: str, token: str) -> None:
        captured_tokens.append((purpose, email, token))

    adapter = SyncToAsyncSessionAdapter(sync_db)
    svc = AuthService(adapter, token_dispatcher=_capture_dispatcher)

    from app.schemas.auth import RegisterRequest

    college = College(name="Test Institute", code="test-inst")
    sync_db.add(college)
    sync_db.commit()

    bundle = await svc.register(
        RegisterRequest(
            email="verify.reset@dron.ai",
            password="InitialPassword#1",
            full_name="Verify User",
            college_code="test-inst",
        )
    )
    assert bundle.user.college_id == college.id
    verify_token = next(t for p, _e, t in captured_tokens if p == "email_verify")

    # Verify email via API
    v_resp = await async_client.post("/api/v1/auth/verify-email", json={"token": verify_token})
    assert v_resp.status_code == 200

    # Reusing same verification token fails
    v_reuse = await async_client.post("/api/v1/auth/verify-email", json={"token": verify_token})
    assert v_reuse.status_code == 400

    # Resend verification and forgot-password routes return neutral 200 envelopes
    resend_resp = await async_client.post(
        "/api/v1/auth/resend-verification",
        json={"email": "verify.reset@dron.ai"},
    )
    assert resend_resp.status_code == 200
    forgot_resp = await async_client.post(
        "/api/v1/auth/forgot-password",
        json={"email": "unknown.user@dron.ai"},
    )
    assert forgot_resp.status_code == 200
    csrf_resp = await async_client.get("/api/v1/auth/csrf")
    assert csrf_resp.status_code == 200
    assert "csrf_token" in csrf_resp.json()

    # Request password reset
    await svc.request_password_reset("verify.reset@dron.ai")
    reset_token = next(t for p, _e, t in captured_tokens if p == "password_reset")

    reset_resp = await async_client.post(
        "/api/v1/auth/reset-password",
        json={"token": reset_token, "new_password": "BrandNewPassword#2"},
    )
    assert reset_resp.status_code == 200

    # Active refresh sessions were revoked on reset
    sessions = sync_db.execute(select(RefreshSession)).scalars().all()
    assert all(s.revoked_at is not None for s in sessions)

    # New password works, old password rejected
    old_login = await async_client.post(
        "/api/v1/auth/login",
        json={"email": "verify.reset@dron.ai", "password": "InitialPassword#1"},
    )
    assert old_login.status_code == 401
    new_login = await async_client.post(
        "/api/v1/auth/login",
        json={"email": "verify.reset@dron.ai", "password": "BrandNewPassword#2"},
    )
    assert new_login.status_code == 200


async def test_github_oauth_flow_with_mock_transport(
    async_client: httpx.AsyncClient,
    sync_db,
    monkeypatch,
) -> None:
    """Verify GitHub OAuth URL generation and callback provisioning with mocked HTTPX."""
    # Unconfigured OAuth returns 503
    monkeypatch.setenv("GITHUB_CLIENT_ID", "")
    monkeypatch.setenv("GITHUB_CLIENT_SECRET", "")
    get_settings.cache_clear()
    unconf = await async_client.get("/api/v1/auth/github/login")
    assert unconf.status_code == 503

    monkeypatch.setenv("GITHUB_CLIENT_ID", "gh-client-123")
    monkeypatch.setenv("GITHUB_CLIENT_SECRET", "gh-secret-456")
    get_settings.cache_clear()

    login_url_resp = await async_client.get("/api/v1/auth/github/login")
    assert login_url_resp.status_code == 200
    state = login_url_resp.json()["state"]
    assert "github.com/login/oauth/authorize" in login_url_resp.json()["authorization_url"]
    oauth_set_cookies = {
        h.split("=", 1)[0].strip(): [a.strip().lower() for a in h.split(";")[1:]]
        for h in login_url_resp.headers.get_list("set-cookie")
    }
    assert "dron_oauth_state" in login_url_resp.cookies
    assert "httponly" in oauth_set_cookies["dron_oauth_state"]

    # Invalid state rejects with 400
    bad_cb = await async_client.get(
        "/api/v1/auth/github/callback",
        params={"code": "mock-code", "state": "tampered-invalid-state"},
    )
    assert bad_cb.status_code == 400

    # Missing or mismatched browser-bound OAuth cookie rejects with 400
    async_client.cookies.delete("dron_oauth_state")
    no_cookie_cb = await async_client.get(
        "/api/v1/auth/github/callback",
        params={"code": "mock-code", "state": state},
    )
    assert no_cookie_cb.status_code == 400

    # Re-issue login URL cleanly to obtain genuine server-set cookie in the jar
    login_url_resp2 = await async_client.get("/api/v1/auth/github/login")
    assert login_url_resp2.status_code == 200
    fresh_state = login_url_resp2.json()["state"]

    # State from previous flow mismatches the browser's current cookie -> 400
    mismatch_cb = await async_client.get(
        "/api/v1/auth/github/callback",
        params={"code": "mock-code", "state": state},
    )
    assert mismatch_cb.status_code == 400
    state = fresh_state

    def _mock_github_handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "github.com":
            return httpx.Response(200, json={"access_token": "gho_test_token"})
        if request.url.path == "/user":
            return httpx.Response(
                200,
                json={"id": 987654, "login": "octocat-dron", "name": "Octo Student"},
            )
        if request.url.path == "/user/emails":
            return httpx.Response(
                200,
                content=json.dumps(
                    [{"email": "octo@dron.ai", "verified": True, "primary": True}]
                ).encode(),
                headers={"Content-Type": "application/json"},
            )
        return httpx.Response(404)

    transport = httpx.MockTransport(_mock_github_handler)
    real_async_client = httpx.AsyncClient
    monkeypatch.setattr(
        "app.services.auth_service.httpx.AsyncClient",
        lambda *args, **kwargs: real_async_client(transport=transport),
    )

    # Full HTTP callback creates passwordless user and deletes state cookie to prevent replay
    cb_resp = await async_client.get(
        "/api/v1/auth/github/callback",
        params={"code": "oauth-code-123", "state": state},
    )
    assert cb_resp.status_code == 200
    assert cb_resp.json()["user"]["email"] == "octo@dron.ai"
    assert cb_resp.json()["user"]["is_verified"] is True
    cb_set_cookies = {
        h.split("=", 1)[0].strip(): h.lower()
        for h in cb_resp.headers.get_list("set-cookie")
    }
    assert "max-age=0" in cb_set_cookies["dron_oauth_state"]
    assert "dron_oauth_state" not in async_client.cookies

    sync_db.expire_all()
    oauth_user = sync_db.execute(select(User).where(User.email == "octo@dron.ai")).scalar_one()
    assert oauth_user.password_hash is None

    # Password login must reject passwordless GitHub-provisioned account with 401
    pw_attempt = await async_client.post(
        "/api/v1/auth/login",
        json={"email": "octo@dron.ai", "password": "any-password"},
    )
    assert pw_attempt.status_code == 401

    # Replaying callback after cookie deletion must fail with 400
    replay_cb = await async_client.get(
        "/api/v1/auth/github/callback",
        params={"code": "oauth-code-123", "state": state},
    )
    assert replay_cb.status_code == 400

    # Linking existing unverified user clears pre-existing password & revokes sessions
    unverified_reg = await async_client.post(
        "/api/v1/auth/register",
        json={
            "email": "victim@dron.ai",
            "password": "AttackerPassword!99",
            "full_name": "Victim Student",
        },
    )
    assert unverified_reg.status_code == 201
    victim = sync_db.execute(select(User).where(User.email == "victim@dron.ai")).scalar_one()
    assert victim.password_hash is not None
    assert not victim.is_verified

    def _victim_github_handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "github.com":
            return httpx.Response(200, json={"access_token": "gho_victim_tok"})
        if request.url.path == "/user":
            return httpx.Response(
                200,
                json={"id": 112233, "login": "victim-gh", "name": "Victim GH"},
            )
        if request.url.path == "/user/emails":
            return httpx.Response(
                200,
                content=json.dumps(
                    [{"email": "victim@dron.ai", "verified": True, "primary": True}]
                ).encode(),
                headers={"Content-Type": "application/json"},
            )
        return httpx.Response(404)

    pre_link_session = sync_db.execute(
        select(RefreshSession).where(RefreshSession.user_id == victim.id)
    ).scalar_one()
    assert pre_link_session.revoked_at is None

    adapter = SyncToAsyncSessionAdapter(sync_db)
    victim_svc = AuthService(
        adapter,
        http_client_factory=lambda: real_async_client(
            transport=httpx.MockTransport(_victim_github_handler)
        ),
    )
    _url, v_state, v_nonce = victim_svc.build_github_login_url()
    victim_bundle = await victim_svc.handle_github_callback(
        code="victim-code", state=v_state, expected_nonce=v_nonce
    )
    assert victim_bundle.user.is_verified is True

    sync_db.expire_all()
    victim_after = sync_db.execute(select(User).where(User.id == victim.id)).scalar_one()
    assert victim_after.password_hash is None
    assert victim_after.is_verified is True
    pre_link_after = sync_db.execute(
        select(RefreshSession).where(RefreshSession.id == pre_link_session.id)
    ).scalar_one()
    assert pre_link_after.revoked_at is not None
    old_pw_login = await async_client.post(
        "/api/v1/auth/login",
        json={"email": "victim@dron.ai", "password": "AttackerPassword!99"},
    )
    assert old_pw_login.status_code == 401

    # httpx.HTTPError and invalid JSON map to 502 AppError
    def _broken_transport_error(_request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("upstream down")

    err_svc = AuthService(
        adapter,
        http_client_factory=lambda: real_async_client(
            transport=httpx.MockTransport(_broken_transport_error)
        ),
    )
    with pytest.raises(AppError) as err_exc:
        await err_svc.handle_github_callback(code="code", state=v_state, expected_nonce=v_nonce)
    assert err_exc.value.status_code == 502

    def _invalid_json_handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "github.com":
            return httpx.Response(200, content=b"not-valid-json{{{")
        return httpx.Response(404)

    json_svc = AuthService(
        adapter,
        http_client_factory=lambda: real_async_client(
            transport=httpx.MockTransport(_invalid_json_handler)
        ),
    )
    with pytest.raises(AppError) as json_exc:
        await json_svc.handle_github_callback(code="code", state=v_state, expected_nonce=v_nonce)
    assert json_exc.value.status_code == 502


async def test_auth_rate_limiter_enforces_429(
    async_client: httpx.AsyncClient,
    monkeypatch,
) -> None:
    """Verify sliding-window auth rate limiter returns 429 with Retry-After header."""
    monkeypatch.setenv("AUTH_RATE_LIMIT_MAX_ATTEMPTS", "2")
    monkeypatch.setenv("AUTH_RATE_LIMIT_WINDOW_SECONDS", "60")
    get_settings.cache_clear()

    for _ in range(2):
        r = await async_client.post(
            "/api/v1/auth/login",
            json={"email": "nobody@dron.ai", "password": "wrong"},
        )
        assert r.status_code == 401

    limited = await async_client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@dron.ai", "password": "wrong"},
    )
    assert limited.status_code == 429
    assert "Retry-After" in limited.headers
    _ = hash_password("sanity-check-argon2")


async def test_atomic_session_claim_and_token_consumption(sync_db, monkeypatch) -> None:
    """Verify conditional UPDATE prevents concurrent refresh and single-use token double-spend."""
    adapter = SyncToAsyncSessionAdapter(sync_db)
    user_repo = UserRepository(adapter)
    auth_repo = AuthRepository(adapter)
    user = await user_repo.create_student_account(
        email="atomic@dron.ai",
        password_hash=hash_password("StrongPassword!1"),
        full_name="Atomic Tester",
    )
    svc = AuthService(adapter)
    bundle = await svc._issue_session_bundle(user)
    sync_db.commit()

    session = sync_db.execute(
        select(RefreshSession).where(RefreshSession.user_id == user.id)
    ).scalar_one()
    from datetime import UTC, datetime, timedelta

    now = datetime.now(UTC)
    assert await auth_repo.claim_refresh_session(session.id, revoked_at=now) is True
    assert await auth_repo.claim_refresh_session(session.id, revoked_at=now) is False

    # Verification & reset tokens consume once via conditional UPDATE
    from app.core.security import generate_opaque_token

    raw_verify, hash_verify = generate_opaque_token()
    tok = await auth_repo.create_verification_token(
        user_id=user.id,
        purpose="email_verify",
        token_hash=hash_verify,
        expires_at=now + timedelta(hours=1),
    )
    raw_reset, hash_reset = generate_opaque_token()
    reset_tok = await auth_repo.create_verification_token(
        user_id=user.id,
        purpose="password_reset",
        token_hash=hash_reset,
        expires_at=now + timedelta(hours=1),
    )
    sync_db.commit()
    assert await auth_repo.consume_verification_token(token_id=tok.id, used_at=now) is True
    assert await auth_repo.consume_verification_token(token_id=tok.id, used_at=now) is False

    # Simulated concurrent loss in service methods aborts cleanly without mutating user state
    fresh_raw, fresh_hash = generate_opaque_token()
    await auth_repo.create_verification_token(
        user_id=user.id,
        purpose="email_verify",
        token_hash=fresh_hash,
        expires_at=now + timedelta(hours=1),
    )
    sync_db.commit()

    async def _always_false(*_args, **_kwargs) -> bool:
        return False

    monkeypatch.setattr(svc.auth, "consume_verification_token", _always_false)
    with pytest.raises(AppError) as v_exc:
        await svc.verify_email(fresh_raw)
    assert v_exc.value.status_code == 400
    assert user.is_verified is False

    prev_hash = user.password_hash
    with pytest.raises(AppError) as r_exc:
        await svc.reset_password(raw_token=raw_reset, new_password="NeverApplied#999")
    assert r_exc.value.status_code == 400
    assert user.password_hash == prev_hash

    bundle2 = await svc._issue_session_bundle(user)
    sync_db.commit()
    monkeypatch.setattr(svc.auth, "claim_refresh_session", _always_false)
    with pytest.raises(AppError) as ref_exc:
        await svc.refresh(bundle2.refresh_token)
    assert ref_exc.value.status_code == 401

    assert create_oauth_state_token({"nonce": "n"}) is not None
    assert bundle.access_token and raw_verify and tok.id != reset_tok.id


async def test_rate_limiter_redis_sliding_window_and_bucket_eviction(monkeypatch) -> None:
    """Verify Redis Lua sliding window contract and idle in-memory bucket eviction."""
    limiter = AuthRateLimiter()
    monkeypatch.setenv("AUTH_RATE_LIMIT_MAX_ATTEMPTS", "2")
    monkeypatch.setenv("AUTH_RATE_LIMIT_WINDOW_SECONDS", "10")
    get_settings.cache_clear()

    from collections import deque

    limiter._buckets["rl:login:stale"] = deque([1.0])
    limiter._buckets["rl:login:active"] = deque([1000.0])
    limiter._last_sweep = 0.0
    monkeypatch.setattr("app.core.rate_limit.time.monotonic", lambda: 1002.0)

    req = Request({"type": "http", "client": ("127.0.0.2", 12345), "headers": []})
    await limiter.check(req, bucket="login")
    assert "rl:login:stale" not in limiter._buckets
    assert "rl:login:active" in limiter._buckets
    assert "rl:login:127.0.0.2" in limiter._buckets

    class _FakeRedis:
        def __init__(self) -> None:
            self.calls: list[tuple] = []
            self.closed = False

        async def eval(self, script: str, numkeys: int, *args: str):
            self.calls.append((script, numkeys, args))
            return [1, 0] if len(self.calls) <= 2 else [0, 9]

        async def aclose(self) -> None:
            self.closed = True

    fake = _FakeRedis()
    monkeypatch.setattr("app.core.rate_limit.aioredis.from_url", lambda *a, **kw: fake)
    assert await limiter._check_redis("redis://localhost:6379/0", "rl:k", 2, 10) == (True, 0)
    assert await limiter._check_redis("redis://localhost:6379/0", "rl:k", 2, 10) == (True, 0)
    assert await limiter._check_redis("redis://localhost:6379/0", "rl:k", 2, 10) == (False, 9)
    assert fake.closed is True
    assert "ZREMRANGEBYSCORE" in fake.calls[0][0]
