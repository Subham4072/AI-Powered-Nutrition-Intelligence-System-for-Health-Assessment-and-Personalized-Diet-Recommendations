"""
Authenticated Health Profile & Onboarding API Routes.

Exposes:
- `GET  /api/profile/me`      - Retrieve authenticated user's profile
- `GET  /api/profile/status`  - Check onboarding completion status
- `POST /api/profile`         - Create / complete authenticated user's profile
- `POST /api/profile/setup`   - Alias for completing onboarding setup
- `PUT  /api/profile/me`      - Update authenticated user's profile
- `/api/health-profile` (GET, POST, PUT /{profile_id}) for compatibility

All routes enforce JWT verification and scope data strictly to `current_user.id`.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from schemas.health_profile import HealthProfileCreate, HealthProfileUpdate
from services.health_service import HealthService
from utils.auth_deps import AuthenticatedUser, get_current_user
from utils.helpers import standard_response

router = APIRouter(prefix="/health-profile", tags=["Health Profile"])
profile_router = APIRouter(prefix="/profile", tags=["User Profile"])


@profile_router.get("/me", summary="Get Authenticated User Profile")
@router.get("", summary="Get Authenticated User Health Profile")
def get_health_profile(current_user: AuthenticatedUser = Depends(get_current_user)):
    """
    Retrieve the authenticated user's profile from `public.profiles`.
    """
    profile = HealthService.get_profile(current_user)
    return standard_response(
        status="success",
        message="Health profile retrieved successfully",
        data=profile,
    )


@profile_router.get("/status", summary="Check Onboarding Profile Status")
def get_profile_status(current_user: AuthenticatedUser = Depends(get_current_user)):
    """
    Check whether the authenticated user's onboarding profile is complete.
    """
    status_info = HealthService.get_profile_status(current_user)
    return standard_response(
        status="success",
        message="Profile status retrieved successfully",
        data=status_info,
    )


@profile_router.post(
    "",
    summary="Create Authenticated User Health Profile",
    status_code=status.HTTP_201_CREATED,
)
@profile_router.post(
    "/setup",
    summary="Complete Onboarding Profile Setup",
    status_code=status.HTTP_201_CREATED,
)
@router.post("", summary="Create or Update Health Profile", status_code=status.HTTP_201_CREATED)
def create_health_profile(
    payload: HealthProfileCreate,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """
    Create or complete the health profile for the authenticated user and mark `onboarding_completed = True`.
    """
    saved = HealthService.save_profile(
        payload.model_dump(exclude_unset=False),
        current_user,
        mark_completed=True,
    )
    return standard_response(
        status="success",
        message="Health profile saved successfully",
        data=saved,
    )


@profile_router.put("/me", summary="Update Authenticated User Profile")
@router.put("/{profile_id}", summary="Update Existing Health Profile")
def update_health_profile(
    payload: HealthProfileUpdate,
    profile_id: str | None = None,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """
    Update the authenticated user's profile. Ignores arbitrary `profile_id` ownership spoofing
    and enforces `id == current_user.id`.
    """
    if profile_id and profile_id not in ("me", "default", current_user.id, f"hp_{current_user.id}"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to modify another user's profile.",
        )

    data = payload.model_dump(exclude_unset=True)
    updated = HealthService.save_profile(data, current_user)
    return standard_response(
        status="success",
        message="Health profile updated successfully",
        data=updated,
    )
