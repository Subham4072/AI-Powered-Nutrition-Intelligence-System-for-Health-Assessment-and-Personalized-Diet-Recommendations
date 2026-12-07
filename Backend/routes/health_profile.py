"""
Authenticated Health Profile & Onboarding API Routes.

Exposes:
- `/api/profile/me` (GET, PUT)
- `/api/profile/setup` (POST)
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
    Save onboarding profile details for the authenticated user and mark `onboarding_completed = True`.
    """
    saved = HealthService.save_profile(
        payload.model_dump(),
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
