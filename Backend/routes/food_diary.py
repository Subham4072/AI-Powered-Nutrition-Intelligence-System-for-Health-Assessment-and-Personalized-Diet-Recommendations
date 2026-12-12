"""
Authenticated Food Diary API Routes.
All operations strictly require an authenticated user and scope data by `current_user.id`.
"""

from typing import Optional
from fastapi import APIRouter, Depends, Query, status
from schemas.food_diary import FoodDiaryCreate, FoodDiaryUpdate
from schemas.weeks5_6 import ConsumePlannedMealRequest, ModifyPlannedMealRequest
from services.meal_plan_sync_service import MealPlanSyncService
from services.nutrition_service import NutritionService
from utils.auth_deps import AuthenticatedUser, get_current_user
from utils.helpers import standard_response

router = APIRouter(prefix="/food-diary", tags=["Food Diary"])


@router.get("", summary="Get Authenticated User's Daily Food Diary")
def get_food_diary(
    date: Optional[str] = Query(None, description="Date in YYYY-MM-DD format"),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """
    Retrieve authenticated user's food diary entries and nutritional totals for a date.
    """
    diary_data = NutritionService.get_food_diary(current_user, date_str=date)
    return standard_response(
        status="success",
        message="Food diary retrieved successfully",
        data=diary_data,
    )


@router.get("/summary", summary="Get Daily Nutritional Summary (Macros & Micronutrients)")
def get_food_diary_summary(
    date: Optional[str] = Query(None, description="Date in YYYY-MM-DD format"),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """
    Return macronutrient and micronutrient totals (distinguishing complete, partial, and unavailable)
    for the authenticated user on a given date.
    """
    summary = NutritionService.get_daily_summary(current_user, date_str=date)
    return standard_response(
        status="success",
        message="Daily nutritional summary retrieved successfully",
        data=summary,
    )


@router.post("", summary="Add Food Item to Diary", status_code=status.HTTP_201_CREATED)
def add_food_entry(
    payload: FoodDiaryCreate,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """
    Log a new food item with portion & proportional nutrient calculation into the user's diary.
    """
    created = NutritionService.add_entry(payload.model_dump(), current_user)
    return standard_response(
        status="success",
        message=f"Added '{created['food_name']}' to {created['meal_type']}",
        data=created,
    )


@router.get("/planned-meals", summary="Get Active Meal Plan's Scheduled Meals for Date")
def get_planned_meals_for_date(
    date: Optional[str] = Query(None, description="Local calendar date in YYYY-MM-DD format"),
    timezone: Optional[str] = Query(None, description="Optional IANA timezone identifier"),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    data = MealPlanSyncService.get_planned_meals_for_date(
        current_user, date_str=date, tz_name=timezone, create_if_missing=True
    )
    return standard_response(
        status="success",
        message="Scheduled meals retrieved successfully",
        data=data,
    )


@router.post("/planned-meals/{occurrence_id}/consume", summary="Confirm Consuming a Planned Meal")
def consume_planned_meal(
    occurrence_id: str,
    payload: ConsumePlannedMealRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    data = MealPlanSyncService.consume_planned_meal(
        occurrence_id, payload.model_dump(), current_user
    )
    return standard_response(
        status="success",
        message=data.get("message") or "Planned meal logged to Food Diary",
        data=data,
    )


@router.post("/planned-meals/{occurrence_id}/skip", summary="Skip a Planned Meal Occurrence")
def skip_planned_meal(
    occurrence_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    data = MealPlanSyncService.skip_planned_meal(occurrence_id, current_user)
    return standard_response(
        status="success",
        message=data.get("message") or "Planned meal skipped",
        data=data,
    )


@router.get("/planned-meals/{occurrence_id}/alternatives", summary="Get Safe Alternative Meals for Planned Occurrence")
def get_planned_meal_alternatives(
    occurrence_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    data = MealPlanSyncService.get_occurrence_alternatives(occurrence_id, current_user)
    return standard_response(
        status="success",
        message="Compatible alternative meals retrieved successfully",
        data=data,
    )


@router.patch("/planned-meals/{occurrence_id}", summary="Customize a Planned Meal (This Date or Future Repetitions)")
async def modify_planned_meal(
    occurrence_id: str,
    payload: ModifyPlannedMealRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    data = await MealPlanSyncService.modify_planned_meal(
        occurrence_id, payload.model_dump(), current_user
    )
    return standard_response(
        status="success",
        message=data.get("message") or "Planned meal updated successfully",
        data=data,
    )


@router.put("/{entry_id}", summary="Update Food Diary Entry")
def update_food_entry(
    entry_id: str,
    payload: FoodDiaryUpdate,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """
    Update an existing food diary item owned by the authenticated user.
    Recalculates nutrients proportionally when quantity or unit is edited.
    """
    updated = NutritionService.update_entry(
        entry_id, payload.model_dump(exclude_unset=True), current_user
    )
    return standard_response(
        status="success",
        message=f"Food entry '{updated['food_name']}' updated successfully",
        data=updated,
    )


@router.delete("/{entry_id}", summary="Delete Food Diary Entry")
def delete_food_entry(
    entry_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """
    Remove a food diary item owned by the authenticated user.
    """
    NutritionService.delete_entry(entry_id, current_user)
    return standard_response(
        status="success",
        message="Food entry deleted successfully",
    )
