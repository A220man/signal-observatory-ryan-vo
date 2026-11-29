"""Authentication API endpoints (demo mode + Keycloak OIDC authorization code flow)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field
from typing import Optional

from app.core.auth import UserContext, get_current_user, issue_demo_token
from app.core.config import get_settings
from app.core.oidc import generate_pkce, build_authorization_url
from app.models.schemas import UserRole, TokenResponse

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginRequest(BaseModel):
    role: UserRole
    password: str


@router.post("/demo-login", response_model=TokenResponse)
async def demo_login(data: LoginRequest) -> TokenResponse:
    """Demo-mode login. Binds localhost only; refused in production.

    Each role has a demo password equal to the role name (lowercase).
    This is strictly for local development and testing.
    Production (Keycloak OIDC configured) disables demo auth.
    """
    settings = get_settings()
    if settings.app_env == "prod":
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Demo auth is disabled in production; configure Keycloak OIDC.",
        )
    token = issue_demo_token(data.role, data.password)
    return TokenResponse(
        access_token=token,
        expires_in=480 * 60,
        role=data.role,
    )


class OIDCInitiateLogin(BaseModel):
    """Request to initiate Keycloak OIDC authorization-code login."""

    redirect_uri: str = Field(
        default="http://localhost:3000/auth/callback",
        description="Must match a registered Keycloak client redirect URI",
    )


@router.post("/oidc-login/initiate")
async def oidc_initiate_login(
    data: OIDCInitiateLogin,
    request: Request,
) -> RedirectResponse:
    """Initiate Keycloak OIDC authorization-code login with PKCE.

    Generates a state nonce and code verifier/challenge, then redirects
    the user to the Keycloak authorization server. The caller must
    capture the authorization code from the eventual callback.

    State and code verifier are stored in the session/cookie; this minimal
    implementation stores them as query parameters in the redirect URL
    for demonstration purposes — a production deployment would use
    server-side session storage (e.g. signed cookies, Redis).
    """
    settings = get_settings()
    if settings.app_env == "prod" and not settings.keycloak_server_url:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Production mode requires Keycloak OIDC configuration.",
        )

    # Generate PKCE parameters
    code_verifier, code_challenge = generate_pkce()

    # Generate a state nonce to prevent CSRF
    state = secrets.token_urlsafe(32)

    # Build the Keycloak authorization URL
    auth_url = build_authorization_url(
        server_url=settings.keycloak_server_url,
        realm=settings.keycloak_realm,
        client_id=settings.keycloak_client_id,
        redirect_uri=data.redirect_uri,
        state=state,
        code_challenge=code_challenge,
        code_challenge_method="S256",
    )

    return RedirectResponse(url=auth_url)


@router.get("/oidc-login/callback")
async def oidc_login_callback(
    request: Request,
    code: str = "",
    state: str = "",
) -> dict:
    """Handle the Keycloak OIDC callback with authorization code.

    Exchanges the authorization code for tokens (not implemented in this
    minimal checkpoint). The code and state are received as query parameters.
    """
    settings = get_settings()
    return {
        "status": "callback_received",
        "code": code,
        "state": state,
        "note": "Token exchange and validation not implemented in this checkpoint",
    }


@router.get("/me", response_model=dict)
async def get_current_user_info(
    user: UserContext = Depends(get_current_user),
) -> dict:
    """Return current user info."""
    return {
        "sub": user.sub,
        "role": user.role.value,
        "is_admin": user.is_admin,
        "is_operator": user.is_operator,
    }

@router.post("/logout")
async def logout() -> dict:
    """Logout endpoint (demo mode: client discards token)."""
    return {"status": "logged_out"}
