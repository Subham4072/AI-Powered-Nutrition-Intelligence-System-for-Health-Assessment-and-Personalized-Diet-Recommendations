"""
FastAPI Authentication Dependencies for Vitanex AI.

Extracts the Supabase JWT access token from either:
1. HttpOnly cookie (`vitanex_access_token`) — primary browser mechanism.
2. `Authorization: Bearer <token>` header — API client / Swagger support.

Verifies the token via Supabase Auth (`supabase.auth.get_user(token)`), retrying once
on transient socket/protocol errors so idle disconnects never falsely trigger 401 logouts.
"""

import logging
from dataclasses import dataclass
from typing import Optional
import httpx
from fastapi import Request, HTTPException, status
from services.supabase_service import get_supabase_client, reset_supabase_client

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


def _is_transient_network_error(exc: Exception) -> bool:
    if isinstance(exc, (httpx.HTTPError, ConnectionError, TimeoutError, OSError)):
        return True
    msg = str(exc).lower()
    return any(
        tok in msg
        for tok in (
            "server disconnected",
            "remoteprotocolerror",
            "connection reset",
            "timed out",
            "timeout",
            "connecterror",
            "readerror",
            "10054",
            "getaddrinfo",
        )
    )


def get_current_user(request: Request) -> AuthenticatedUser:
    """
    FastAPI dependency enforcing verified authentication on protected routes.
    Raises 401 Unauthorized if token is missing/invalid/expired, or 503 if Supabase is unreachable.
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

    user_response = None
    last_exc: Optional[Exception] = None

    for attempt in range(2):
        try:
            user_response = supabase.auth.get_user(token)
            last_exc = None
            break
        except Exception as exc:
            last_exc = exc
            if attempt == 0 and _is_transient_network_error(exc):
                logger.warning(f"[Auth] Transient Supabase connection drop, retrying once: {exc}")
                reset_supabase_client()
                supabase = get_supabase_client()
                if supabase:
                    continue
            break

    if last_exc is not None:
        if _is_transient_network_error(last_exc):
            logger.error(f"[Auth] Supabase Auth unreachable after retry: {last_exc}")
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Authentication service temporarily unreachable. Please retry.",
            )
        logger.warning(f"[Auth] Token verification failed: {last_exc}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication session.",
        )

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
