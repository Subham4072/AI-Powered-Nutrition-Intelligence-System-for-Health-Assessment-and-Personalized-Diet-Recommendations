"""
Pydantic Request Schemas for Vitanex AI Weeks 5-6 APIs:
- Personalized Food Recommendations
- 7-Day Personalized Meal Planner
- Longitudinal Progress Tracking
"""

from __future__ import annotations

from typing import List, Optional
from pydantic import BaseModel, Field, model_validator


class RecommendationGenerateRequest(BaseModel):
    prediction_id: Optional[str] = Field(default=None, description="Optional UUID of a saved deficiency prediction (defaults to latest).")
    target_nutrients: Optional[List[str]] = Field(default=None, description="Optional explicit list of nutrient keys to prioritize.")
    dietary_preference: Optional[str] = Field(default=None, description="Optional override (otherwise reads saved Health Profile).")
    allergies: Optional[List[str]] = Field(default=None, description="Optional override list of allergies (hard exclusions).")
    restrictions: Optional[List[str]] = Field(default=None, description="Optional dietary restriction overrides.")
    save_result: bool = Field(default=True, description="Persist generated recommendation to public.food_recommendations.")


class MealPlanGenerateRequest(BaseModel):
    prediction_id: Optional[str] = Field(default=None)
    recommendation_id: Optional[str] = Field(default=None)
    plan_title: Optional[str] = Field(default=None, max_length=160)
    start_date: Optional[str] = Field(default=None, description="YYYY-MM-DD plan start date (defaults to today UTC).")
    target_nutrients: Optional[List[str]] = Field(default=None)
    dietary_preference: Optional[str] = Field(default=None)
    allergies: Optional[List[str]] = Field(default=None)
    restrictions: Optional[List[str]] = Field(default=None)


class ReplaceMealRequest(BaseModel):
    meal_item_id: Optional[str] = Field(default=None, description="UUID of the scheduled meal row to replace.")
    day_number: Optional[int] = Field(default=None, ge=1, le=7)
    meal_slot: Optional[str] = Field(default=None)
    replacement_template_id: Optional[str] = Field(
        default=None,
        description="Optional explicit alternative template_id selected by user from /alternatives.",
    )


class MealIngredientEditItem(BaseModel):
    food_id: str = Field(..., min_length=1)
    grams: Optional[float] = Field(default=None, gt=0, le=2000)
    quantity: Optional[float] = Field(default=None, gt=0, le=2000)
    unit: Optional[str] = Field(default="g", max_length=20)

    @model_validator(mode="after")
    def _ensure_quantity(self) -> "MealIngredientEditItem":
        val = self.quantity if self.quantity is not None else self.grams
        if val is None or val <= 0 or val > 2000:
            raise ValueError("Ingredient quantity/grams must be between 0 and 2000.")
        return self


class UpdateMealIngredientsRequest(BaseModel):
    dish_name: Optional[str] = Field(default=None, max_length=160)
    ingredients: List[MealIngredientEditItem] = Field(..., min_length=1, max_length=25)
    preserve_completion_status: bool = Field(
        default=True,
        description="Preserve the meal's current completed/skipped/pending adherence status when editing ingredients.",
    )


class RegenerateDayRequest(BaseModel):
    day_number: int = Field(..., ge=1, le=7)


class CompleteMealRequest(BaseModel):
    meal_item_id: str = Field(..., min_length=1)
    status: str = Field(..., description="One of: completed, skipped, pending")
    notes: Optional[str] = Field(default=None, max_length=500)


class BaselineCreateRequest(BaseModel):
    recorded_date: Optional[str] = Field(default=None, description="YYYY-MM-DD date (defaults to today UTC).")
    prediction_id: Optional[str] = Field(default=None)
    blood_report_id: Optional[str] = Field(default=None)
    meal_plan_id: Optional[str] = Field(default=None)
    force_replace: bool = Field(default=False, description="Set true only to explicitly reset an existing baseline.")


class ProgressSnapshotRequest(BaseModel):
    milestone_week: Optional[int] = Field(default=None, description="Target milestone week: 4, 8, or 12 (or null for ad-hoc).")
    recorded_date: Optional[str] = Field(default=None)
    prediction_id: Optional[str] = Field(default=None)
    blood_report_id: Optional[str] = Field(default=None)
    meal_plan_id: Optional[str] = Field(default=None)


class ActivateMealPlanRequest(BaseModel):
    activation_start_date: Optional[str] = Field(
        default=None,
        description="Optional YYYY-MM-DD local date when the 7-day cycle starts (defaults to user's local today).",
    )
    timezone: Optional[str] = Field(
        default=None,
        max_length=80,
        description="IANA timezone identifier (e.g., Asia/Kolkata, America/New_York).",
    )
    replace_existing: bool = Field(
        default=False,
        description="Set true when user confirms replacing an already active meal plan.",
    )


class ConsumePlannedMealRequest(BaseModel):
    servings_consumed: float = Field(default=1.0, gt=0, le=10.0)
    notes: Optional[str] = Field(default=None, max_length=500)


class ModifyPlannedMealRequest(BaseModel):
    scope: str = Field(
        default="this_date",
        description="Customization scope: 'this_date' (only this date) or 'future_repetitions' (update recurring template).",
    )
    replacement_template_id: Optional[str] = Field(
        default=None,
        description="Optional template_id chosen from /alternatives when using Change with Suggestions.",
    )
    dish_name: Optional[str] = Field(default=None, max_length=160)
    ingredients: Optional[List[MealIngredientEditItem]] = Field(
        default=None,
        min_length=1,
        max_length=25,
    )
    notes: Optional[str] = Field(default=None, max_length=500)

