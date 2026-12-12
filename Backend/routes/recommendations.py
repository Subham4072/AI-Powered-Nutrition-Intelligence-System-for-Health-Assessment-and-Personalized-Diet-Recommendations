"""
Authenticated Nutrition & Deficiency-to-Food Recommendation Routes (`/api/recommendations`).
"""

from typing import Optional
from fastapi import APIRouter, Depends, Query, status
from schemas.weeks5_6 import RecommendationGenerateRequest
from services.food_recommendation_service import FoodRecommendationService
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


@router.post(
    "/generate",
    summary="Generate Personalized Deficiency-to-Food Recommendations",
    status_code=status.HTTP_200_OK,
)
def generate_personalized_recommendations(
    payload: RecommendationGenerateRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """
    Generate personalized deficiency-targeted food recommendations strictly honoring
    dietary preferences and hard allergy/restriction exclusions.
    """
    data = FoodRecommendationService.generate_recommendations(payload.model_dump(), current_user)
    return standard_response(
        status="success",
        message="Personalized deficiency-to-food recommendations generated successfully",
        data=data,
    )


@router.get("/latest", summary="Get Latest Saved Personalized Food Recommendations")
def get_latest_recommendations(current_user: AuthenticatedUser = Depends(get_current_user)):
    data = FoodRecommendationService.get_latest(current_user)
    return standard_response(
        status="success",
        message="Latest personalized recommendations retrieved successfully"
        if data
        else "No saved personalized recommendations yet",
        data=data,
    )


@router.get("/history", summary="List Saved Personalized Recommendation History")
def get_recommendation_history(current_user: AuthenticatedUser = Depends(get_current_user)):
    rows = FoodRecommendationService.get_history(current_user)
    return standard_response(
        status="success",
        message=f"Retrieved {len(rows)} recommendation records",
        data=rows,
    )


@router.get("/foods", summary="Browse Verified Nutrient Reference Foods")
def list_reference_foods(
    nutrient: Optional[str] = Query(
        default=None,
        description="Optional nutrient key (e.g. iron, vitamin_d, vitamin_b12, calcium)",
    ),
    dietary_preference: Optional[str] = Query(default=None),
    allergies: Optional[str] = Query(default=None, description="Comma-separated allergies"),
    restrictions: Optional[str] = Query(default=None, description="Comma-separated dietary restrictions"),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Inspect ICMR-IFCT & USDA verified whole foods filtered safely by nutrient and constraints."""
    allergy_list = [a.strip() for a in allergies.split(",") if a.strip()] if allergies else []
    restriction_list = [r.strip() for r in restrictions.split(",") if r.strip()] if restrictions else []
    data = FoodRecommendationService.list_curated_foods(
        nutrient=nutrient,
        dietary_preference=dietary_preference,
        allergies=allergy_list,
        restrictions=restriction_list,
    )
    return standard_response(
        status="success",
        message="Verified food reference catalog retrieved successfully",
        data=data,
    )
