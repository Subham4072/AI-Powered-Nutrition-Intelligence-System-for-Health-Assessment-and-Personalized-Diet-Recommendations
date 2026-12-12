"""
Authenticated 7-Day Personalized Meal Planner Routes (`/api/meal-plans`).
"""

from typing import Optional
from fastapi import APIRouter, Depends, Query, status
from schemas.weeks5_6 import (
    ActivateMealPlanRequest,
    CompleteMealRequest,
    MealPlanGenerateRequest,
    RegenerateDayRequest,
    ReplaceMealRequest,
    UpdateMealIngredientsRequest,
)
from services.meal_plan_sync_service import MealPlanSyncService
from services.meal_planner_service import MealPlannerService
from utils.auth_deps import AuthenticatedUser, get_current_user
from utils.helpers import standard_response

router = APIRouter(prefix="/meal-plans", tags=["7-Day Meal Planner"])


@router.post("/generate", summary="Generate Personalized 7-Day Meal Plan", status_code=status.HTTP_201_CREATED)
def generate_meal_plan(
    payload: MealPlanGenerateRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    data = MealPlannerService.generate_plan(payload.model_dump(), current_user)
    return standard_response(
        status="success",
        message="Personalized 7-day meal plan generated and saved successfully",
        data=data,
    )


@router.get("/latest", summary="Get Latest Saved 7-Day Meal Plan")
def get_latest_meal_plan(current_user: AuthenticatedUser = Depends(get_current_user)):
    data = MealPlannerService.get_latest_plan(current_user)
    return standard_response(
        status="success",
        message="Latest meal plan retrieved successfully" if data else "No saved meal plan yet",
        data=data,
    )


@router.get("/history", summary="List Saved Meal Plans")
def list_meal_plan_history(current_user: AuthenticatedUser = Depends(get_current_user)):
    rows = MealPlannerService.list_history(current_user)
    return standard_response(
        status="success",
        message=f"Retrieved {len(rows)} saved meal plans",
        data=rows,
    )


@router.get("/active", summary="Get Currently Active 7-Day Meal Plan & Day Schedule")
def get_active_meal_plan(
    date: Optional[str] = Query(default=None, description="Local calendar date (YYYY-MM-DD)"),
    timezone: Optional[str] = Query(default=None, description="Optional IANA timezone override"),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    data = MealPlanSyncService.get_active_plan(current_user, date_str=date, tz_name=timezone)
    return standard_response(
        status="success",
        message="Active 7-day meal plan retrieved successfully" if data else "No active meal plan currently scheduled",
        data=data,
    )


@router.post("/{plan_id}/activate", summary="Apply 7-Day Meal Plan to Food Diary")
def activate_meal_plan(
    plan_id: str,
    payload: ActivateMealPlanRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    data = MealPlanSyncService.activate_plan(plan_id, payload.model_dump(), current_user)
    return standard_response(
        status="success",
        message=data.get("message") or "Meal plan activated",
        data=data,
    )


@router.post("/{plan_id}/deactivate", summary="Deactivate Active 7-Day Meal Plan")
def deactivate_meal_plan(
    plan_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    data = MealPlanSyncService.deactivate_plan(plan_id, current_user)
    return standard_response(
        status="success",
        message="Meal plan deactivated cleanly (all history preserved)",
        data=data,
    )


@router.get("/{plan_id}", summary="Get Single Meal Plan by ID")
def get_meal_plan(plan_id: str, current_user: AuthenticatedUser = Depends(get_current_user)):
    data = MealPlannerService.get_plan_by_id(plan_id, current_user)
    return standard_response(
        status="success",
        message="Meal plan retrieved successfully",
        data=data,
    )


@router.get("/{plan_id}/meals/{meal_item_id}/alternatives", summary="Get Safe Alternatives & Compatible Ingredients for a Meal")
def get_meal_alternatives(
    plan_id: str,
    meal_item_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    data = MealPlannerService.get_meal_alternatives(plan_id, meal_item_id, current_user)
    return standard_response(
        status="success",
        message="Safe alternative meal options and ingredients retrieved successfully",
        data=data,
    )


@router.patch("/{plan_id}/meals/{meal_item_id}", summary="Edit Meal Ingredients and Recalculate Nutrition")
async def update_meal_ingredients(
    plan_id: str,
    meal_item_id: str,
    payload: UpdateMealIngredientsRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    data = await MealPlannerService.update_meal_ingredients(
        plan_id, meal_item_id, payload.model_dump(), current_user
    )
    return standard_response(
        status="success",
        message="Meal ingredients and nutritional calculations updated successfully",
        data=data,
    )


@router.post("/{plan_id}/replace-meal", summary="Replace a Single Scheduled Meal")
def replace_single_meal(
    plan_id: str,
    payload: ReplaceMealRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    data = MealPlannerService.replace_single_meal(plan_id, payload.model_dump(), current_user)
    return standard_response(
        status="success",
        message="Meal slot replaced successfully without altering remaining days",
        data=data,
    )


@router.post("/{plan_id}/regenerate-day", summary="Regenerate All 5 Meals for One Day")
def regenerate_single_day(
    plan_id: str,
    payload: RegenerateDayRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    data = MealPlannerService.regenerate_day(plan_id, payload.day_number, current_user)
    return standard_response(
        status="success",
        message=f"Day {payload.day_number} regenerated successfully",
        data=data,
    )


@router.post("/{plan_id}/complete-meal", summary="Track Meal Adherence (Completed / Skipped / Pending)")
def complete_meal_slot(
    plan_id: str,
    payload: CompleteMealRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    data = MealPlannerService.mark_meal_completion(plan_id, payload.model_dump(), current_user)
    return standard_response(
        status="success",
        message="Meal adherence updated successfully",
        data=data,
    )

