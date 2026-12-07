"""
Pydantic Schemas for Food Diary Entries.
"""

from typing import Optional
from pydantic import BaseModel, Field


class FoodDiaryItemBase(BaseModel):
    food_name: str = Field(..., description="Name of the food item", min_length=1, max_length=150)
    meal_type: Optional[str] = Field(
        None, description="Meal category (Breakfast, Lunch, Evening Snack, Dinner)"
    )
    meal_category: Optional[str] = Field(
        None, description="Alias for meal_type"
    )
    serving: Optional[str] = Field(default="1 serving", description="Portion size")
    quantity: Optional[str] = Field(None, description="Portion quantity alias")
    calories: float = Field(..., description="Calories in kcal", ge=0)
    protein: float = Field(..., description="Protein in grams", ge=0)
    carbohydrates: float = Field(..., description="Carbohydrates in grams", ge=0)
    fat: Optional[float] = Field(None, description="Fat in grams", ge=0)
    fats: Optional[float] = Field(None, description="Fats in grams alias", ge=0)
    consumed_at: Optional[str] = Field(
        None, description="Date of consumption in YYYY-MM-DD format"
    )
    consumption_date: Optional[str] = Field(
        None, description="Alias for consumed_at in YYYY-MM-DD format"
    )


class FoodDiaryCreate(FoodDiaryItemBase):
    pass


class FoodDiaryUpdate(BaseModel):
    food_name: Optional[str] = None
    meal_type: Optional[str] = None
    meal_category: Optional[str] = None
    serving: Optional[str] = None
    quantity: Optional[str] = None
    calories: Optional[float] = None
    protein: Optional[float] = None
    carbohydrates: Optional[float] = None
    fat: Optional[float] = None
    fats: Optional[float] = None
    consumed_at: Optional[str] = None
    consumption_date: Optional[str] = None


class FoodDiaryResponse(FoodDiaryItemBase):
    id: str
    user_id: str
    created_at: Optional[str] = None
