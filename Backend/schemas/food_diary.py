"""
Pydantic Schemas for Food Diary Entries & Proportional Portion Logging.
"""

from datetime import date as date_cls
from typing import Any, Dict, Optional, Union
from pydantic import BaseModel, Field, field_validator, model_validator

from utils.nutrition_calc import SUPPORTED_UNITS

CANONICAL_MEAL_MAP = {
    "breakfast": "Breakfast",
    "lunch": "Lunch",
    "snacks": "Snacks",
    "snack": "Snacks",
    "morning snack": "Snacks",
    "evening snack": "Snacks",
    "dinner": "Dinner",
}


def normalize_meal_category(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    clean = str(value).strip().lower()
    canonical = CANONICAL_MEAL_MAP.get(clean)
    if not canonical:
        raise ValueError("Meal category must be Breakfast, Lunch, Snacks, or Dinner.")
    return canonical


def normalize_unit(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    clean = str(value).strip().lower()
    if clean in ("gram", "grams"):
        clean = "g"
    elif clean in ("millilitre", "millilitres", "milliliter", "milliliters"):
        clean = "ml"
    elif clean in ("servings",):
        clean = "serving"
    elif clean in ("pieces", "pc", "pcs"):
        clean = "piece"
    if clean not in SUPPORTED_UNITS:
        raise ValueError(f"Quantity unit must be one of: {', '.join(SUPPORTED_UNITS)}.")
    return clean


def validate_iso_date(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    clean = str(value).strip()[:10]
    try:
        date_cls.fromisoformat(clean)
    except ValueError:
        raise ValueError("Date must be in valid YYYY-MM-DD format.")
    return clean


class ReferenceNutritionSchema(BaseModel):
    base_quantity: float = Field(100.0, gt=0)
    base_unit: str = Field("g")
    serving_size: Optional[float] = Field(None, gt=0)
    serving_unit: Optional[str] = None
    piece_weight: Optional[float] = Field(None, gt=0)
    piece_unit: Optional[str] = None
    density_g_per_ml: Optional[float] = Field(None, gt=0)
    serving_description: Optional[str] = None
    source_food_id: Optional[str] = None
    category: Optional[str] = None
    calories: Optional[float] = Field(None, ge=0)
    protein: Optional[float] = Field(None, ge=0)
    carbohydrates: Optional[float] = Field(None, ge=0)
    fat: Optional[float] = Field(None, ge=0)
    fiber: Optional[float] = Field(None, ge=0)
    sugar: Optional[float] = Field(None, ge=0)
    saturated_fat: Optional[float] = Field(None, ge=0)
    micronutrients: Optional[Dict[str, Any]] = None


class FoodDiaryCreate(BaseModel):
    food_name: str = Field(..., min_length=1, max_length=300)
    food_source: Optional[str] = Field("manual", description="ifct, usda, openfoodfacts, or manual")
    food_external_id: Optional[str] = Field(None, max_length=120)
    meal_type: Optional[str] = Field(None, description="Breakfast, Lunch, Snacks, Dinner")
    meal_category: Optional[str] = Field(None, description="Alias for meal_type")
    quantity: Union[float, int, str] = Field(..., description="Numeric portion quantity (> 0)")
    unit: str = Field("serving", description="g, ml, serving, or piece")
    serving: Optional[str] = Field(None, description="Human-readable display portion string")
    calories: Optional[float] = Field(None, ge=0)
    protein: Optional[float] = Field(None, ge=0)
    carbohydrates: Optional[float] = Field(None, ge=0)
    fat: Optional[float] = Field(None, ge=0)
    fats: Optional[float] = Field(None, ge=0)
    fiber: Optional[float] = Field(None, ge=0)
    sugar: Optional[float] = Field(None, ge=0)
    saturated_fat: Optional[float] = Field(None, ge=0)
    micronutrients: Optional[Dict[str, Any]] = None
    reference_nutrition: Optional[ReferenceNutritionSchema] = None
    consumed_at: Optional[str] = Field(None, description="YYYY-MM-DD consumption date")
    consumption_date: Optional[str] = Field(None, description="Alias for consumed_at")
    planned_occurrence_id: Optional[str] = Field(None, description="Optional UUID of linked meal_plan_occurrences row")
    source_meal_plan_id: Optional[str] = Field(None, description="Optional UUID of originating meal_plans row")

    @field_validator("food_name")
    @classmethod
    def check_food_name(cls, v: str) -> str:
        clean = v.strip()
        if not clean:
            raise ValueError("Food name cannot be blank.")
        return clean

    @field_validator("unit")
    @classmethod
    def check_unit(cls, v: str) -> str:
        return normalize_unit(v) or "serving"

    @field_validator("quantity")
    @classmethod
    def check_positive_quantity(cls, v: Union[float, int, str]) -> float:
        try:
            num = float(v)
        except (TypeError, ValueError):
            raise ValueError("Quantity must be a positive number.")
        if num <= 0 or num > 10000:
            raise ValueError("Quantity must be greater than 0 and at most 10,000.")
        return round(num, 2)

    @field_validator("food_source")
    @classmethod
    def check_food_source(cls, v: Optional[str]) -> str:
        clean = (v or "manual").strip().lower()
        if clean not in ("usda", "openfoodfacts", "off", "ifct", "curated", "manual", "meal_plan"):
            raise ValueError("food_source must be 'ifct', 'usda', 'openfoodfacts', 'meal_plan', or 'manual'.")
        return "openfoodfacts" if clean == "off" else clean

    @model_validator(mode="after")
    def validate_all(self):
        resolved_meal = self.meal_type or self.meal_category
        if not resolved_meal:
            raise ValueError("Meal category is required (Breakfast, Lunch, Snacks, or Dinner).")
        canonical_meal = normalize_meal_category(resolved_meal)
        self.meal_type = canonical_meal
        self.meal_category = canonical_meal

        resolved_date = validate_iso_date(self.consumed_at or self.consumption_date)
        self.consumed_at = resolved_date
        self.consumption_date = resolved_date

        if self.fat is None and self.fats is not None:
            self.fat = self.fats
        elif self.fats is None and self.fat is not None:
            self.fats = self.fat
        return self


class FoodDiaryUpdate(BaseModel):
    food_name: Optional[str] = Field(None, min_length=1, max_length=300)
    meal_type: Optional[str] = None
    meal_category: Optional[str] = None
    quantity: Optional[Union[float, int, str]] = None
    unit: Optional[str] = None
    serving: Optional[str] = None
    calories: Optional[float] = Field(None, ge=0)
    protein: Optional[float] = Field(None, ge=0)
    carbohydrates: Optional[float] = Field(None, ge=0)
    fat: Optional[float] = Field(None, ge=0)
    fats: Optional[float] = Field(None, ge=0)
    fiber: Optional[float] = Field(None, ge=0)
    sugar: Optional[float] = Field(None, ge=0)
    saturated_fat: Optional[float] = Field(None, ge=0)
    micronutrients: Optional[Dict[str, Any]] = None
    consumed_at: Optional[str] = None
    consumption_date: Optional[str] = None

    @field_validator("food_name")
    @classmethod
    def check_optional_name(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        clean = v.strip()
        if not clean:
            raise ValueError("Food name cannot be blank.")
        return clean

    @field_validator("unit")
    @classmethod
    def check_optional_unit(cls, v: Optional[str]) -> Optional[str]:
        return normalize_unit(v)

    @field_validator("quantity")
    @classmethod
    def check_optional_quantity(cls, v: Optional[Union[float, int, str]]) -> Optional[float]:
        if v is None:
            return None
        try:
            num = float(v)
        except (TypeError, ValueError):
            raise ValueError("Quantity must be a positive number.")
        if num <= 0 or num > 10000:
            raise ValueError("Quantity must be greater than 0 and at most 10,000.")
        return round(num, 2)

    @model_validator(mode="after")
    def validate_update_fields(self):
        if self.meal_type or self.meal_category:
            canonical = normalize_meal_category(self.meal_type or self.meal_category)
            self.meal_type = canonical
            self.meal_category = canonical
        if self.consumed_at or self.consumption_date:
            iso = validate_iso_date(self.consumed_at or self.consumption_date)
            self.consumed_at = iso
            self.consumption_date = iso
        if self.fat is None and self.fats is not None:
            self.fat = self.fats
        elif self.fats is None and self.fat is not None:
            self.fats = self.fat
        return self
