"""
Authenticated Educational Recommendations API Routes.
"""

from fastapi import APIRouter, Depends
from services.recommendation_service import RecommendationService
from utils.auth_deps import AuthenticatedUser, get_current_user
from utils.helpers import standard_response

router = APIRouter(prefix="/recommendations", tags=["Recommendations"])


@router.get("", summary="Get General Educational Nutrition Guidance")
def get_recommendations(current_user: AuthenticatedUser = Depends(get_current_user)):
    """
    Retrieve general educational food reference guides and user's profile context.
    """
    data = RecommendationService.get_recommendations(current_user)
    return standard_response(
        status="success",
        message="Educational nutrition guide retrieved successfully",
        data=data,
    )
