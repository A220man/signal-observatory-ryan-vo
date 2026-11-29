"""OpenID Connect (OIDC) minimal support: PKCE and authorization URL generation.

See RFC 7636 for PKCE and RFC 6749 for the authorization code flow.
Only the initiation step (redirect user to Keycloak) is implemented here;
token exchange and validation are separate steps.
"""
from __future__ import annotations

import base64
import hashlib
import secrets
from urllib.parse import quote as url_query

# Minimum code verifier length per RFC 7636
PKCE_VERIFIER_MIN = 43  # ~32 bytes base64url -> ~43 chars
PKCE_VERIFIER_MAX = 128


def _base64url_encode(data: bytes) -> str:
    """Encode bytes to base64url string (no padding, URL-safe)."""
    raw = base64.urlsafe_b64encode(data).rstrip(b"=")
    return raw.decode("ascii")


def generate_pkce() -> tuple[str, str]:
    """Generate PKCE code verifier and challenge.

    Returns
    -------
    verifier : str
        Random string 43-128 characters, alphanumeric plus -._~
    challenge : str
        S256 hash of the verifier as base64url string
    """
    # 32 cryptographically random bytes -> ~43 char base64url string
    verifier_bytes = secrets.token_bytes(32)
    verifier = _base64url_encode(verifier_bytes)
    # Clamp to valid character set (base64url is already alphanumeric + -._~)
    # Ensure minimum length by regenerating if too short (extremely unlikely)
    if len(verifier) < PKCE_VERIFIER_MIN:
        return generate_pkce()  # recursive, safe with 32 bytes
    challenge = _base64url_encode(hashlib.sha256(verifier.encode("ascii")).digest())
    return verifier, challenge


def build_authorization_url(
    *,
    server_url: str,
    realm: str,
    client_id: str,
    redirect_uri: str,
    state: str,
    code_challenge: str,
    code_challenge_method: str = "S256",
) -> str:
    """Build the Keycloak OIDC authorization request URL.

    Parameters
    ----------
    server_url : str
        Keycloak server base URL (e.g. https://keycloak.example.com)
    realm : str
        Keycloak realm name
    client_id : str
        OIDC client identifier
    redirect_uri : str
        Callback URI registered with the client
    state : str
        Random state token to prevent CSRF
    code_challenge : str
        PKCE code challenge
    code_challenge_method : str
        "S256" (recommended) or "plain"

    Returns
    -------
    url : str
        Full authorization endpoint URL query string ready for 302 redirect
    """
    params = {
        "client_id": url_query(client_id, safe=""),
        "redirect_uri": url_query(redirect_uri, safe=""),
        "response_type": "code",
        "scope": "openid profile email",
        "state": url_query(state, safe=""),
        "code_challenge": url_query(code_challenge, safe=""),
        "code_challenge_method": code_challenge_method,
    }
    # Build query string manually to preserve order and encoding
    qsl = "&".join(f"{k}={v}" for k, v in params.items())
    base = f"{server_url}/realms/{url_query(realm, safe='')}/protocol/openid-connect/auth"
    url = f"{base}?{qsl}"
    return url
