"""
FastAPI Authentication Dependencies for Vitanex AI.

Extracts the Supabase JWT access token from either:
1. HttpOnly cookie (`vitanex_access_token`) — primary browser mechanism.
2. `Authorization: Bearer <token>` header — API client / Swagger support.

Verifies the token via Supabase Auth (`supabase.auth.get_user(token)`).
NEVER trusts any `user_id` supplied by the frontend request body or query params.
"""

import logging
from dataclasses import dataclass
from typing import Optional
from fastapi import Request, HTTPException, status
from services.supabase_service import get_supabase_client

logger = logging.getLogger("vitanex.auth_deps")

ACCESS_COOKIE_NAME = "vitanex_access_token"
REFRESH_COOKIE_NAME = "vitanex_refresh_token"


@dataclass
class AuthenticatedUser:
    id: str
    email: str
    full_name: str
    access_token: str


def extract_access_token(request: Request) -> Optional[str]:
    """Extract JWT access token from HttpOnly cookie or Authorization header."""
    cookie_token = request.cookies.get(ACCESS_COOKIE_NAME)
    if cookie_token:
        return cookie_token.strip()

    auth_header = request.headers.get("Authorization", "")
    if auth_header.lower().startswith("bearer "):
        token = auth_header[7:].strip()
        if token:
            return token

    return None


def get_current_user(request: Request) -> AuthenticatedUser:
    """
    FastAPI dependency enforcing verified authentication on protected routes.
    Raises 401 Unauthorized if token is missing, invalid, or expired.
    """
    token = extract_access_token(request)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please sign in.",
        )

    supabase = get_supabase_client()
    if not supabase:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service is unavailable. Check Supabase configuration.",
        )

    try:
        user_response = supabase.auth.get_user(token)
        supa_user = getattr(user_response, "user", None)
        if not supa_user or not getattr(supa_user, "id", None):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired session. Please sign in again.",
            )

        metadata = getattr(supa_user, "user_metadata", None) or {}
        full_name = metadata.get("full_name") or metadata.get("name") or ""
        email = getattr(supa_user, "email", "") or ""

        return AuthenticatedUser(
            id=str(supa_user.id),
            email=email,
            full_name=full_name,
            access_token=token,
        )
    except HTTPException:
        raise
    except Exception as exc:
        logger.warning(f"[Auth] Token verification failed: {exc}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication session.",
        )

