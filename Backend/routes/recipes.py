"""
Authenticated Recipe Recommendation & Details Routes (`/api/recipes`).
"""

from typing import Optional
from fastapi import APIRouter, Depends, Query
from services.health_service import HealthService
from services.recipe_service import RecipeService
from utils.auth_deps import AuthenticatedUser, get_current_user
from utils.helpers import standard_response

router = APIRouter(prefix="/recipes", tags=["Recipes"])


@router.get("/search", summary="Search Safe Verified & Open Recipes")
def search_recipes(
    query: str = Query(default="", description="Dish or nutrient keyword (e.g. spinach, dal, ragi, iron)"),
    include_external: bool = Query(default=True, description="Include server-side TheMealDB lookup"),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    profile = {}
    try:
        profile = HealthService.get_profile(current_user) or {}
    except Exception:
        profile = {}

    data = RecipeService.search_recipes(
        query=query,
        dietary_preference=profile.get("dietary_preference"),
        allergies=profile.get("allergies") or [],
        restrictions=profile.get("restrictions") or [],
        include_external=include_external,
    )
    return standard_response(
        status="success",
        message="Recipes retrieved successfully",
        data=data,
    )


@router.get("/details", summary="Get Preparation Steps & Ingredients for a Dish")
def get_recipe_details(
    dish_name: str = Query(..., min_length=2),
    prefer_external: bool = Query(default=False),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    profile = {}
    try:
        profile = HealthService.get_profile(current_user) or {}
    except Exception:
        profile = {}

    data = RecipeService.get_recipe_details(
        dish_name=dish_name,
        dietary_preference=profile.get("dietary_preference"),
        allergies=profile.get("allergies") or [],
        restrictions=profile.get("restrictions") or [],
        prefer_external=prefer_external,
    )
    return standard_response(
        status="success",
        message="Recipe details retrieved successfully",
        data=data,
    )

