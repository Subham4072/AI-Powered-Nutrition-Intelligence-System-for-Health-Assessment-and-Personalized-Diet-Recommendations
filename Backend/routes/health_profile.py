"""
Health Profile API Routes.
"""

from fastapi import APIRouter, HTTPException, status
from schemas.health_profile import (
    HealthProfileCreate,
    HealthProfileUpdate,
    HealthProfileResponse,
)
from services.health_service import HealthService
from utils.helpers import standard_response

router = APIRouter(prefix="/health-profile", tags=["Health Profile"])


@router.get("", summary="Get User Health Profile")
def get_health_profile():
    """
    Retrieve current health profile settings for the active demonstration user.
    """
    try:
        profile = HealthService.get_profile()
        return standard_response(
            status="success",
            message="Health profile retrieved successfully",
            data=profile,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve health profile: {str(exc)}",
        )


@router.post("", summary="Create or Upsert Health Profile", status_code=status.HTTP_201_CREATED)
def create_health_profile(payload: HealthProfileCreate):
    """
    Create or record a new user health profile.
    """
    try:
        saved = HealthService.save_profile(payload.model_dump())
        return standard_response(
            status="success",
            message="Health profile created successfully",
            data=saved,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to save health profile: {str(exc)}",
        )


@router.put("/{profile_id}", summary="Update Existing Health Profile")
def update_health_profile(profile_id: str, payload: HealthProfileUpdate):
    """
    Update an existing health profile by identifier.
    """
    try:
        data = payload.model_dump(exclude_unset=True)
        updated = HealthService.save_profile(data)
        return standard_response(
            status="success",
            message=f"Health profile '{profile_id}' updated successfully",
            data=updated,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to update health profile: {str(exc)}",
        )

