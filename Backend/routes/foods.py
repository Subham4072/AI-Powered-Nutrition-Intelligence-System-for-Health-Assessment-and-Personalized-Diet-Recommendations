"""
Authenticated External Food Search & Nutrition Lookup Routes.
Supports USDA FoodData Central and OpenFoodFacts queries exclusively via FastAPI.
"""

from typing import Optional
from fastapi import APIRouter, Depends, Query
from services.food_search_service import FoodSearchService
from services.health_service import HealthService
from utils.auth_deps import AuthenticatedUser, get_current_user
from utils.helpers import standard_response

router = APIRouter(prefix="/foods", tags=["Food Database Search"])


@router.get("/search", summary="Search External Food Databases (USDA & OpenFoodFacts)")
async def search_foods(
    q: str = Query(..., description="Food search keywords"),
    source: Optional[str] = Query("all", description="Source filter: all, usda, or openfoodfacts"),
    limit: int = Query(10, ge=1, le=25, description="Max total food suggestions returned"),
    respect_profile: bool = Query(
        False,
        description="When true, excludes foods violating the user's saved Health Profile diet/allergy rules.",
    ),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """
    Query verified IFCT/Composition DB, USDA FoodData Central, and OpenFoodFacts via FastAPI.
    """
    dietary_pref = None
    allergies = None
    restrictions = None
    if respect_profile:
        try:
            profile = HealthService.get_profile(current_user) or {}
            dietary_pref = profile.get("dietary_preference")
            allergies = profile.get("allergies") or []
            restrictions = profile.get("restrictions") or []
        except Exception:
            profile = {}

    data = await FoodSearchService.search_foods(
        query=q,
        source=source,
        limit=limit,
        respect_profile=respect_profile,
        dietary_preference=dietary_pref,
        allergies=allergies,
        restrictions=restrictions,
    )
    return standard_response(
        status="success",
        message=f"Found {data['total_results']} food items for '{data['query']}'",
        data=data,
    )


@router.get("/{food_id}", summary="Get Detailed Food Nutrition Info")
async def get_food_details(
    food_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """
    Retrieve normalized nutrition data for a specific food (`usda:<fdcId>` or `off:<barcode>`).
    """
    food = await FoodSearchService.get_food_details(food_id)
    return standard_response(
        status="success",
        message="Food nutrition details retrieved successfully",
        data=food,
    )

