"""
Personalized Recommendations API Routes.
"""

from fastapi import APIRouter, HTTPException, status
from services.recommendation_service import RecommendationService
from utils.helpers import standard_response

router = APIRouter(prefix="/recommendations", tags=["Recommendations"])


@router.get("", summary="Get Nutrition & Meal Plan Recommendations")
def get_recommendations():
    """
    Retrieve curated food options, sample meal plans, and nutrient pairing tips.
    Structured for future integration with predictive machine learning algorithms.
    """
    try:
        data = RecommendationService.get_recommendations()
        return standard_response(
            status="success",
            message="Recommendations retrieved successfully",
            data=data,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate recommendations: {str(exc)}",
        )

