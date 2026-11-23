"""
Pydantic Schemas for Food Diary Entries.
"""

from typing import Optional
from pydantic import BaseModel, Field


class FoodDiaryItemBase(BaseModel):
    food_name: str = Field(..., description="Name of the food item", min_length=1)
    meal_category: str = Field(
        ..., description="Meal category (Breakfast, Lunch, Evening Snack, Dinner)"
    )
    serving: Optional[str] = Field(default="1 serving", description="Portion size")
    calories: float = Field(..., description="Calories in kcal", ge=0)
    protein: float = Field(..., description="Protein in grams", ge=0)
    carbohydrates: float = Field(..., description="Carbohydrates in grams", ge=0)
    fat: float = Field(..., description="Fat in grams", ge=0)
    consumption_date: Optional[str] = Field(
        None, description="Date of consumption in YYYY-MM-DD format"
    )


class FoodDiaryCreate(FoodDiaryItemBase):
    pass


class FoodDiaryUpdate(BaseModel):
    food_name: Optional[str] = None
    meal_category: Optional[str] = None
    serving: Optional[str] = None
    calories: Optional[float] = None
    protein: Optional[float] = None
    carbohydrates: Optional[float] = None
    fat: Optional[float] = None
    consumption_date: Optional[str] = None


class FoodDiaryResponse(FoodDiaryItemBase):
    id: str
    demo_user_id: str
    created_at: Optional[str] = None

