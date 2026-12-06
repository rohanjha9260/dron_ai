# Authentication & Security

- **Password Hashing**: Argon2id primary (`argon2-cffi`) with transparent legacy bcrypt upgrade on login.
- **Session Cookies**: HttpOnly `dron_access_token` (15m) and `dron_refresh_token` (7d) cookies with `SameSite=lax`.
- **Refresh Rotation & Reuse Detection**: Refresh tokens are single-use and rotated; token reuse revokes the entire session family.
- **CSRF Protection**: Double-submit `dron_csrf_token` cookie validated against `X-CSRF-Token` header on all state-changing routes.
- **GitHub OAuth**: Short-lived HttpOnly `dron_oauth_state` cookie binds the authorization state to the initiating browser.
- **Rate Limiting**: Redis sliding-window rate limiter on auth endpoints with in-memory fallback.
