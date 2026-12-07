"""
Supabase Authentication Service for Vitanex AI.

Handles registration, login, session refresh, logout, and password reset exclusively
through the FastAPI backend using the Supabase Python SDK.
"""

import logging
from typing import Dict, Any, Optional
from fastapi import HTTPException, status
from services.supabase_service import get_supabase_client, get_authed_supabase_client

logger = logging.getLogger("vitanex.auth")


class AuthService:
    @staticmethod
    def signup(full_name: str, email: str, password: str) -> Dict[str, Any]:
        """Register a new user in Supabase Authentication."""
        supabase = get_supabase_client()
        if not supabase:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Authentication service unavailable.",
            )

        clean_email = email.strip().lower()
        clean_name = full_name.strip()

        try:
            res = supabase.auth.sign_up(
                {
                    "email": clean_email,
                    "password": password,
                    "options": {
                        "data": {
                            "full_name": clean_name,
                        }
                    },
                }
            )
        except Exception as exc:
            msg = str(exc)
            logger.warning(f"[Auth] Signup failed for {clean_email}: {msg}")
            lower = msg.lower()
            if "already registered" in lower or "already exists" in lower or "user_already_exists" in lower:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="An account with this email address already exists. Please sign in.",
                )
            if "password" in lower and ("weak" in lower or "least" in lower or "character" in lower):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=msg,
                )
            if "rate limit" in lower or "429" in lower:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many signup attempts. Please wait a moment and try again.",
                )
            if "invalid" in lower and "email" in lower:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Please provide a valid email address.",
                )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Registration failed: {msg}",
            )

        supa_user = getattr(res, "user", None)
        session = getattr(res, "session", None)

        if not supa_user or not getattr(supa_user, "id", None):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Could not register user account.",
            )

        # Supabase returns identities=[] for obfuscated duplicate signups when email confirmation is on
        identities = getattr(supa_user, "identities", None)
        if identities is not None and len(identities) == 0:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email address already exists. Please sign in.",
            )

        user_info = {
            "id": str(supa_user.id),
            "email": getattr(supa_user, "email", clean_email),
            "full_name": clean_name,
        }

        if session and getattr(session, "access_token", None):
            # Email autoconfirm is enabled: create initial profile skeleton safely
            AuthService._ensure_initial_profile(
                user_id=user_info["id"],
                full_name=clean_name,
                access_token=session.access_token,
            )
            return {
                "user": user_info,
                "requires_email_verification": False,
                "onboarding_completed": False,
                "access_token": session.access_token,
                "refresh_token": session.refresh_token,
                "expires_in": getattr(session, "expires_in", 3600),
            }

        # Email verification is required before a session is issued
        return {
            "user": user_info,
            "requires_email_verification": True,
            "onboarding_completed": False,
            "access_token": None,
            "refresh_token": None,
        }

    @staticmethod
    def login(email: str, password: str) -> Dict[str, Any]:
        """Authenticate an existing user via Supabase Auth and check onboarding status."""
        supabase = get_supabase_client()
        if not supabase:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Authentication service unavailable.",
            )

        clean_email = email.strip().lower()

        try:
            res = supabase.auth.sign_in_with_password(
                {
                    "email": clean_email,
                    "password": password,
                }
            )
        except Exception as exc:
            msg = str(exc)
            lower = msg.lower()
            logger.warning(f"[Auth] Login failed for {clean_email}: {msg}")
            if "email not confirmed" in lower or "not confirmed" in lower:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Your email address has not been verified yet. Please check your inbox for the verification link.",
                )
            if "invalid login credentials" in lower or "invalid" in lower:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid email or password.",
                )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Authentication failed: {msg}",
            )

        supa_user = getattr(res, "user", None)
        session = getattr(res, "session", None)
        if not supa_user or not session or not getattr(session, "access_token", None):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Unable to establish authentication session.",
            )

        metadata = getattr(supa_user, "user_metadata", None) or {}
        full_name = metadata.get("full_name") or metadata.get("name") or ""
        user_id = str(supa_user.id)

        onboarding_completed = AuthService._get_onboarding_status(
            user_id=user_id,
            full_name=full_name,
            access_token=session.access_token,
        )

        return {
            "user": {
                "id": user_id,
                "email": getattr(supa_user, "email", clean_email),
                "full_name": full_name,
            },
            "onboarding_completed": onboarding_completed,
            "access_token": session.access_token,
            "refresh_token": session.refresh_token,
            "expires_in": getattr(session, "expires_in", 3600),
        }

    @staticmethod
    def refresh_session(refresh_token: str) -> Dict[str, Any]:
        """Refresh access & refresh tokens using Supabase Auth."""
        supabase = get_supabase_client()
        if not supabase:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Authentication service unavailable.",
            )

        try:
            res = supabase.auth.refresh_session(refresh_token)
            session = getattr(res, "session", None)
            supa_user = getattr(res, "user", None)
            if not session or not getattr(session, "access_token", None):
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Session expired. Please sign in again.",
                )

            metadata = getattr(supa_user, "user_metadata", None) or {}
            full_name = metadata.get("full_name") or metadata.get("name") or ""

            return {
                "user": {
                    "id": str(supa_user.id),
                    "email": getattr(supa_user, "email", ""),
                    "full_name": full_name,
                },
                "access_token": session.access_token,
                "refresh_token": session.refresh_token,
                "expires_in": getattr(session, "expires_in", 3600),
            }
        except HTTPException:
            raise
        except Exception as exc:
            logger.warning(f"[Auth] Session refresh failed: {exc}")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Session expired. Please sign in again.",
            )

    @staticmethod
    def logout(access_token: Optional[str] = None) -> None:
        """Sign out user session in Supabase Auth."""
        if not access_token:
            return
        try:
            authed = get_authed_supabase_client(access_token)
            authed.auth.sign_out()
        except Exception as exc:
            logger.debug(f"[Auth] Non-fatal sign_out notice: {exc}")

    @staticmethod
    def request_password_reset(email: str) -> None:
        """Send password reset email through Supabase Auth."""
        supabase = get_supabase_client()
        if not supabase:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Authentication service unavailable.",
            )
        try:
            supabase.auth.reset_password_for_email(email.strip().lower())
        except Exception as exc:
            logger.warning(f"[Auth] Password reset notice: {exc}")

    @staticmethod
    def _ensure_initial_profile(user_id: str, full_name: str, access_token: str) -> None:
        """Create an empty initial profile row if `public.profiles` exists."""
        try:
            authed = get_authed_supabase_client(access_token)
            authed.from_("profiles").upsert(
                {
                    "id": user_id,
                    "full_name": full_name or "User",
                    "onboarding_completed": False,
                },
                on_conflict="id",
            ).execute()
        except Exception as exc:
            logger.debug(f"[Auth] Could not pre-create profile row: {exc}")

    @staticmethod
    def _get_onboarding_status(user_id: str, full_name: str, access_token: str) -> bool:
        """Check whether the user has completed profile onboarding in `public.profiles`."""
        try:
            authed = get_authed_supabase_client(access_token)
            res = (
                authed.from_("profiles")
                .select("onboarding_completed, full_name")
                .eq("id", user_id)
                .limit(1)
                .execute()
            )
            if res.data and len(res.data) > 0:
                return bool(res.data[0].get("onboarding_completed", False))

            # Ensure initial profile record exists for newly verified user
            AuthService._ensure_initial_profile(user_id, full_name, access_token)
            return False
        except Exception as exc:
            logger.warning(f"[Auth] Onboarding status check failed ({exc}); defaulting to False.")
            return False

