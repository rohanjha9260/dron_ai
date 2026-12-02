"""Authentication, session rotation, verification, password reset, and GitHub OAuth routes."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response, status

from app.api.deps import CurrentUserDep, DbSessionDep, require_roles
from app.core.config import get_settings
from app.core.csrf import (
    clear_auth_cookies,
    clear_oauth_state_cookie,
    generate_csrf_token,
    require_csrf,
    set_auth_cookies,
    set_oauth_state_cookie,
)
from app.core.exceptions import AppError
from app.core.rate_limit import rate_limit_dependency
from app.models.rbac import RoleName
from app.models.user import User
from app.schemas.auth import (
    AuthResponse,
    CsrfTokenResponse,
    ForgotPasswordRequest,
    LoginRequest,
    OAuthUrlResponse,
    RegisterRequest,
    ResendVerificationRequest,
    ResetPasswordRequest,
    UserRead,
    VerifyEmailRequest,
)
from app.schemas.common import MessageResponse
from app.services.auth_service import AuthService, user_to_read_schema

router = APIRouter()

AdminUserDep = Annotated[
    User,
    Depends(require_roles(RoleName.COLLEGE_ADMIN, RoleName.SUPER_ADMIN)),
]


def _client_meta(request: Request) -> tuple[str | None, str | None]:
    ip = request.client.host if request.client else None
    ua = request.headers.get("User-Agent")
    return ip, ua


@router.get(
    "/csrf",
    response_model=CsrfTokenResponse,
    summary="Issue Double-Submit CSRF Token Cookie",
)
async def issue_csrf_token(response: Response) -> CsrfTokenResponse:
    """Issue a signed CSRF token cookie usable for state-changing cookie requests."""
    settings = get_settings()
    token = generate_csrf_token()
    response.set_cookie(
        key=settings.CSRF_COOKIE_NAME,
        value=token,
        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400,
        path="/",
        domain=settings.COOKIE_DOMAIN,
        secure=settings.COOKIE_SECURE,
        httponly=False,
        samesite=settings.COOKIE_SAMESITE.lower(),  # type: ignore[arg-type]
    )
    return CsrfTokenResponse(csrf_token=token)


@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit_dependency("register"))],
    summary="Register Student Account",
)
async def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    db: DbSessionDep,
) -> AuthResponse:
    """Create a student account with Argon2id hashing and set HttpOnly session cookies."""
    ip, ua = _client_meta(request)
    service = AuthService(db)
    bundle = await service.register(payload, ip_address=ip, user_agent=ua)
    csrf_token = set_auth_cookies(
        response,
        access_token=bundle.access_token,
        refresh_token=bundle.refresh_token,
    )
    return AuthResponse(
        message="Account registered successfully",
        user=bundle.user,
        csrf_token=csrf_token,
        access_token=bundle.access_token,
        expires_in=bundle.expires_in,
    )


@router.post(
    "/login",
    response_model=AuthResponse,
    dependencies=[Depends(rate_limit_dependency("login"))],
    summary="Authenticate With Email & Password",
)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: DbSessionDep,
) -> AuthResponse:
    """Verify student credentials and attach rotating HttpOnly auth cookies."""
    ip, ua = _client_meta(request)
    service = AuthService(db)
    bundle = await service.login(payload, ip_address=ip, user_agent=ua)
    csrf_token = set_auth_cookies(
        response,
        access_token=bundle.access_token,
        refresh_token=bundle.refresh_token,
    )
    return AuthResponse(
        message="Login successful",
        user=bundle.user,
        csrf_token=csrf_token,
        access_token=bundle.access_token,
        expires_in=bundle.expires_in,
    )


@router.post(
    "/refresh",
    response_model=AuthResponse,
    dependencies=[Depends(require_csrf), Depends(rate_limit_dependency("refresh"))],
    summary="Rotate Refresh Token & Reissue Access Cookie",
)
async def refresh_session(
    request: Request,
    response: Response,
    db: DbSessionDep,
) -> AuthResponse:
    """Rotate HttpOnly refresh session token and detect token replay/reuse."""
    settings = get_settings()
    raw_refresh = request.cookies.get(settings.REFRESH_COOKIE_NAME)
    if not raw_refresh:
        raise AppError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            message="Refresh cookie missing",
            headers={"WWW-Authenticate": "Bearer"},
        )
    ip, ua = _client_meta(request)
    service = AuthService(db)
    bundle = await service.refresh(raw_refresh, ip_address=ip, user_agent=ua)
    csrf_token = set_auth_cookies(
        response,
        access_token=bundle.access_token,
        refresh_token=bundle.refresh_token,
    )
    return AuthResponse(
        message="Session refreshed",
        user=bundle.user,
        csrf_token=csrf_token,
        access_token=bundle.access_token,
        expires_in=bundle.expires_in,
    )


@router.post(
    "/logout",
    response_model=MessageResponse,
    dependencies=[Depends(require_csrf)],
    summary="Revoke Current Session & Clear Cookies",
)
async def logout(
    request: Request,
    response: Response,
    db: DbSessionDep,
) -> MessageResponse:
    """Revoke the refresh session family and expire authentication cookies."""
    settings = get_settings()
    raw_refresh = request.cookies.get(settings.REFRESH_COOKIE_NAME)
    ip, ua = _client_meta(request)
    service = AuthService(db)
    await service.logout(raw_refresh_token=raw_refresh, ip_address=ip, user_agent=ua)
    clear_auth_cookies(response)
    return MessageResponse(message="Logged out successfully")


@router.get(
    "/me",
    response_model=UserRead,
    summary="Get Current Authenticated User",
)
async def get_me(current_user: CurrentUserDep) -> UserRead:
    """Return authenticated user profile and RBAC roles."""
    return user_to_read_schema(current_user)


@router.get(
    "/admin-check",
    response_model=MessageResponse,
    summary="Verify College/Super Admin RBAC Access",
)
async def admin_rbac_check(_admin: AdminUserDep) -> MessageResponse:
    """Diagnostic RBAC gate validating college/super admin privileges."""
    return MessageResponse(message="Admin RBAC check passed")


@router.post(
    "/verify-email",
    response_model=MessageResponse,
    dependencies=[Depends(rate_limit_dependency("verify"))],
    summary="Verify User Email With Single-Use Token",
)
async def verify_email(
    payload: VerifyEmailRequest,
    request: Request,
    db: DbSessionDep,
) -> MessageResponse:
    """Confirm account email using single-use verification token."""
    ip, ua = _client_meta(request)
    service = AuthService(db)
    await service.verify_email(payload.token, ip_address=ip, user_agent=ua)
    return MessageResponse(message="Email verified successfully")


@router.post(
    "/resend-verification",
    response_model=MessageResponse,
    dependencies=[Depends(rate_limit_dependency("verify"))],
    summary="Resend Verification Token",
)
async def resend_verification(
    payload: ResendVerificationRequest,
    request: Request,
    db: DbSessionDep,
) -> MessageResponse:
    """Reissue email verification token if unverified."""
    ip, ua = _client_meta(request)
    service = AuthService(db)
    await service.resend_verification(payload.email, ip_address=ip, user_agent=ua)
    return MessageResponse(message="If the account exists and is unverified, a token was issued")


@router.post(
    "/forgot-password",
    response_model=MessageResponse,
    dependencies=[Depends(rate_limit_dependency("password_reset"))],
    summary="Request Password Reset Token",
)
async def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    db: DbSessionDep,
) -> MessageResponse:
    """Initiate password reset without leaking whether the email exists."""
    ip, ua = _client_meta(request)
    service = AuthService(db)
    await service.request_password_reset(payload.email, ip_address=ip, user_agent=ua)
    return MessageResponse(message="If an account matches that email, reset instructions were sent")


@router.post(
    "/reset-password",
    response_model=MessageResponse,
    dependencies=[Depends(rate_limit_dependency("password_reset"))],
    summary="Complete Password Reset",
)
async def reset_password(
    payload: ResetPasswordRequest,
    request: Request,
    response: Response,
    db: DbSessionDep,
) -> MessageResponse:
    """Set a new Argon2id password, revoke active sessions, and clear auth cookies."""
    ip, ua = _client_meta(request)
    service = AuthService(db)
    await service.reset_password(
        raw_token=payload.token,
        new_password=payload.new_password,
        ip_address=ip,
        user_agent=ua,
    )
    clear_auth_cookies(response)
    return MessageResponse(message="Password updated successfully")


@router.get(
    "/github/login",
    response_model=OAuthUrlResponse,
    summary="Start GitHub OAuth Sign-In",
)
async def github_login(response: Response, db: DbSessionDep) -> OAuthUrlResponse:
    """Return signed GitHub OAuth authorization URL and bind nonce in HttpOnly cookie."""
    service = AuthService(db)
    auth_url, state, nonce = service.build_github_login_url()
    set_oauth_state_cookie(response, nonce)
    return OAuthUrlResponse(authorization_url=auth_url, state=state)


@router.get(
    "/github/callback",
    response_model=AuthResponse,
    dependencies=[Depends(rate_limit_dependency("oauth"))],
    summary="Complete GitHub OAuth Callback",
)
async def github_callback(
    request: Request,
    response: Response,
    code: Annotated[str, Query(min_length=4)],
    state: Annotated[str, Query(min_length=8)],
    db: DbSessionDep,
) -> AuthResponse:
    """Exchange GitHub authorization code, provision/link user, and issue HttpOnly cookies."""
    ip, ua = _client_meta(request)
    settings = get_settings()
    cookie_nonce = request.cookies.get(settings.OAUTH_STATE_COOKIE_NAME)
    service = AuthService(db)
    bundle = await service.handle_github_callback(
        code=code,
        state=state,
        expected_nonce=cookie_nonce,
        ip_address=ip,
        user_agent=ua,
    )
    clear_oauth_state_cookie(response)
    csrf_token = set_auth_cookies(
        response,
        access_token=bundle.access_token,
        refresh_token=bundle.refresh_token,
    )
    return AuthResponse(
        message="GitHub authentication successful",
        user=bundle.user,
        csrf_token=csrf_token,
        access_token=bundle.access_token,
        expires_in=bundle.expires_in,
    )
