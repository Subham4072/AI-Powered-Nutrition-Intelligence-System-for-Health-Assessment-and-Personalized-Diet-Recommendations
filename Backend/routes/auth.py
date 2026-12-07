"""
Authentication API Routes (`/api/auth/*`).
Handles signup, login, logout, current user identity, token refresh, and password reset.
Uses HttpOnly, SameSite=Lax cookies for secure browser session management.
"""

import os
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from schemas.auth import (
    SignupRequest,
    LoginRequest,
    RefreshRequest,
    ForgotPasswordRequest,
)
from services.auth_service import AuthService
from utils.auth_deps import (
    ACCESS_COOKIE_NAME,
    REFRESH_COOKIE_NAME,
    AuthenticatedUser,
    extract_access_token,
    get_current_user,
)
from utils.helpers import standard_response

router = APIRouter(prefix="/auth", tags=["Authentication"])

IS_PRODUCTION = os.getenv("ENVIRONMENT", "development").lower() == "production"


def _set_auth_cookies(
    response: Response,
    access_token: str,
    refresh_token: str,
    expires_in: int = 3600,
    remember_me: bool = True,
) -> None:
    """Attach HttpOnly, SameSite=Lax session cookies to the response."""
    access_max_age = expires_in if remember_me else None
    refresh_max_age = 60 * 60 * 24 * 14 if remember_me else None  # 14 days when remembered

    response.set_cookie(
        key=ACCESS_COOKIE_NAME,
        value=access_token,
        httponly=True,
        secure=IS_PRODUCTION,
        samesite="lax",
        path="/",
        max_age=access_max_age,
    )
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=refresh_token,
        httponly=True,
        secure=IS_PRODUCTION,
        samesite="lax",
        path="/",
        max_age=refresh_max_age,
    )


def _clear_auth_cookies(response: Response) -> None:
    """Remove authentication cookies on logout or invalid session."""
    response.delete_cookie(key=ACCESS_COOKIE_NAME, path="/")
    response.delete_cookie(key=REFRESH_COOKIE_NAME, path="/")


@router.post("/signup", summary="Register New User Account", status_code=status.HTTP_201_CREATED)
def signup(payload: SignupRequest, response: Response):
    """
    Create a new Supabase Authentication user account.
    If email confirmation is enabled, returns `requires_email_verification: True` without issuing a session.
    """
    result = AuthService.signup(
        full_name=payload.full_name,
        email=payload.email,
        password=payload.password,
    )

    if result.get("access_token") and result.get("refresh_token"):
        _set_auth_cookies(
            response=response,
            access_token=result["access_token"],
            refresh_token=result["refresh_token"],
            expires_in=result.get("expires_in", 3600),
            remember_me=True,
        )

    return standard_response(
        status="success",
        message=(
            "Account created! Please check your email inbox to verify your address before signing in."
            if result.get("requires_email_verification")
            else "Account registered successfully."
        ),
        data={
            "user": result["user"],
            "requires_email_verification": result["requires_email_verification"],
            "onboarding_completed": result["onboarding_completed"],
        },
    )


@router.post("/login", summary="Authenticate User Session")
def login(payload: LoginRequest, response: Response):
    """
    Authenticate user credentials via Supabase Auth and establish HttpOnly session cookies.
    """
    result = AuthService.login(email=payload.email, password=payload.password)

    _set_auth_cookies(
        response=response,
        access_token=result["access_token"],
        refresh_token=result["refresh_token"],
        expires_in=result.get("expires_in", 3600),
        remember_me=bool(payload.remember_me),
    )

    return standard_response(
        status="success",
        message="Signed in successfully.",
        data={
            "user": result["user"],
            "onboarding_completed": result["onboarding_completed"],
        },
    )


@router.post("/logout", summary="Terminate User Session")
def logout(request: Request, response: Response):
    """
    Invalidate session and clear HttpOnly authentication cookies.
    """
    token = extract_access_token(request)
    AuthService.logout(token)
    _clear_auth_cookies(response)
    return standard_response(
        status="success",
        message="Signed out successfully.",
    )


@router.get("/me", summary="Verify Session & Return Current User")
def get_me(current_user: AuthenticatedUser = Depends(get_current_user)):
    """
    Verify the active authentication session and return the authenticated user's UUID,
    email, full name, and onboarding status.
    """
    onboarding_completed = AuthService._get_onboarding_status(
        user_id=current_user.id,
        full_name=current_user.full_name,
        access_token=current_user.access_token,
    )

    return standard_response(
        status="success",
        message="Session verified.",
        data={
            "user": {
                "id": current_user.id,
                "email": current_user.email,
                "full_name": current_user.full_name,
            },
            "onboarding_completed": onboarding_completed,
        },
    )


@router.post("/refresh", summary="Refresh Access Token")
def refresh_token(request: Request, response: Response, payload: RefreshRequest | None = None):
    """
    Refresh expired access token using the HttpOnly refresh cookie.
    """
    token = request.cookies.get(REFRESH_COOKIE_NAME) or (payload.refresh_token if payload else None)
    if not token:
        _clear_auth_cookies(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token missing. Please sign in again.",
        )

    result = AuthService.refresh_session(token)
    _set_auth_cookies(
        response=response,
        access_token=result["access_token"],
        refresh_token=result["refresh_token"],
        expires_in=result.get("expires_in", 3600),
        remember_me=True,
    )

    return standard_response(
        status="success",
        message="Session refreshed.",
        data={"user": result["user"]},
    )


@router.post("/forgot-password", summary="Request Password Reset Email")
def forgot_password(payload: ForgotPasswordRequest):
    """
    Trigger a password reset email via Supabase Auth.
    """
    AuthService.request_password_reset(payload.email)
    return standard_response(
        status="success",
        message="If an account matches that email, password reset instructions have been sent.",
    )

