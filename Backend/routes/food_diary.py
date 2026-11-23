"""
Food Diary API Routes.
"""

from typing import Optional
from fastapi import APIRouter, HTTPException, status, Query
from schemas.food_diary import (
    FoodDiaryCreate,
    FoodDiaryUpdate,
    FoodDiaryResponse,
)
from services.nutrition_service import NutritionService
from utils.helpers import standard_response

router = APIRouter(prefix="/food-diary", tags=["Food Diary"])


@router.get("", summary="Get Daily Food Diary")
def get_food_diary(date: Optional[str] = Query(None, description="Date in YYYY-MM-DD format")):
    """
    Retrieve food entries for a specific day, grouped by meal category.
    """
    try:
        diary_data = NutritionService.get_food_diary(date_str=date)
        return standard_response(
            status="success",
            message="Food diary retrieved successfully",
            data=diary_data,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch food diary: {str(exc)}",
        )


@router.post("", summary="Add Food Item to Diary", status_code=status.HTTP_201_CREATED)
def add_food_entry(payload: FoodDiaryCreate):
    """
    Log a new food item into the food diary.
    """
    try:
        created = NutritionService.add_entry(payload.model_dump())
        return standard_response(
            status="success",
            message=f"Added '{payload.food_name}' to {payload.meal_category}",
            data=created,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to add food entry: {str(exc)}",
        )


@router.put("/{entry_id}", summary="Update Food Diary Entry")
def update_food_entry(entry_id: str, payload: FoodDiaryUpdate):
    """
    Update an existing food diary item.
    """
    try:
        updated = NutritionService.update_entry(
            entry_id, payload.model_dump(exclude_unset=True)
        )
        return standard_response(
            status="success",
            message=f"Food entry '{entry_id}' updated successfully",
            data=updated,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to update food entry: {str(exc)}",
        )


@router.delete("/{entry_id}", summary="Delete Food Diary Entry")
def delete_food_entry(entry_id: str):
    """
    Remove an item from the food diary.
    """
    try:
        NutritionService.delete_entry(entry_id)
        return standard_response(
            status="success",
            message=f"Food entry '{entry_id}' deleted successfully",
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to delete food entry: {str(exc)}",
        )

