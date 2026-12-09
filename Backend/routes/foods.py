"""
Authenticated External Food Search & Nutrition Lookup Routes.
Supports USDA FoodData Central and OpenFoodFacts queries exclusively via FastAPI.
"""

from typing import Optional
from fastapi import APIRouter, Depends, Query
from services.food_search_service import FoodSearchService
from utils.auth_deps import AuthenticatedUser, get_current_user
from utils.helpers import standard_response

router = APIRouter(prefix="/foods", tags=["Food Database Search"])


@router.get("/search", summary="Search External Food Databases (USDA & OpenFoodFacts)")
async def search_foods(
    q: str = Query(..., description="Food search keywords"),
    source: Optional[str] = Query("all", description="Source filter: all, usda, or openfoodfacts"),
    limit: int = Query(10, ge=1, le=25, description="Max total food suggestions returned"),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """
    Query USDA FoodData Central and OpenFoodFacts through the FastAPI backend.
    """
    data = await FoodSearchService.search_foods(query=q, source=source, limit=limit)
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

