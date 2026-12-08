"""
Pydantic Schemas for Health Profile & Onboarding Setup.

Supports all required and optional personal, medical, dietary, goal, lifestyle,
and additional information fields with strict server-side validation.
"""

from typing import Optional, List
from pydantic import BaseModel, Field, field_validator, model_validator

ALLOWED_GENDERS = {"Male", "Female", "Other", "Prefer not to say"}
ALLOWED_DIETS = {
    "vegetarian": "Vegetarian",
    "non-vegetarian": "Non-Vegetarian",
    "vegan": "Vegan",
    "eggetarian": "Eggetarian",
    "pescatarian": "Pescatarian",
}
ALLOWED_GOALS = {
    "weight loss": "Weight Loss",
    "weight gain": "Weight Gain",
    "muscle gain": "Muscle Gain",
    "lean muscle gain": "Lean Muscle Gain",
    "maintain muscle": "Maintain Muscle",
    "overall health improvement": "Overall Health Improvement",
    "maintain overall health": "Overall Health Improvement",
    "improve nutritional balance": "Improve Nutritional Balance",
    "weight management": "Weight Management",
}
ALLOWED_ACTIVITY = {
    "sedentary": "Sedentary",
    "lightly active": "Lightly Active",
    "moderately active": "Moderately Active",
    "very active": "Very Active",
}


def _clean_str_list(value: Optional[List[str]]) -> Optional[List[str]]:
    if value is None:
        return None
    cleaned: List[str] = []
    seen = set()
    for item in value:
        text = str(item).strip()
        if text and text not in seen:
            seen.add(text)
            cleaned.append(text)
    return cleaned


def _validate_measurements(
    height: Optional[float],
    height_unit: Optional[str],
    weight: Optional[float],
    weight_unit: Optional[str],
) -> None:
    if height is not None:
        h_unit = (height_unit or "cm").strip().lower()
        if h_unit not in ("cm", "ft"):
            raise ValueError("Height unit must be 'cm' or 'ft'.")
        if height <= 0:
            raise ValueError("Height must be a positive number.")
        if h_unit == "cm" and (height < 90 or height > 250):
            raise ValueError("Height in cm must be between 90 and 250.")
        if h_unit == "ft" and (height < 3.0 or height > 8.5):
            raise ValueError("Height in ft must be between 3.0 and 8.5.")

    if weight is not None:
        w_unit = (weight_unit or "kg").strip().lower()
        if w_unit not in ("kg", "lbs"):
            raise ValueError("Weight unit must be 'kg' or 'lbs'.")
        if weight <= 0:
            raise ValueError("Weight must be a positive number.")
        if w_unit == "kg" and (weight < 25 or weight > 300):
            raise ValueError("Weight in kg must be between 25 and 300.")
        if w_unit == "lbs" and (weight < 55 or weight > 660):
            raise ValueError("Weight in lbs must be between 55 and 660.")


class HealthProfileBase(BaseModel):
    name: Optional[str] = Field(None, description="Full name of the user", max_length=100)
    full_name: Optional[str] = Field(None, description="Alias for full name", max_length=100)
    age: int = Field(..., description="Age in years", ge=10, le=120)
    gender: str = Field(..., description="Gender identity")
    dob: Optional[str] = Field(None, description="Optional date of birth (YYYY-MM-DD)")
    height: float = Field(..., description="Height value (converted to cm server-side if unit is ft)", gt=0)
    height_unit: Optional[str] = Field("cm", description="Original height unit ('cm' or 'ft')")
    weight: float = Field(..., description="Weight value (converted to kg server-side if unit is lbs)", gt=0)
    weight_unit: Optional[str] = Field("kg", description="Original weight unit ('kg' or 'lbs')")
    medical_conditions: Optional[List[str]] = Field(
        default_factory=list, description="Diagnosed medical conditions"
    )
    health_concerns: Optional[List[str]] = Field(
        default_factory=list, description="Existing health concerns"
    )
    dietary_preference: str = Field(..., description="Primary dietary pattern")
    health_goal: str = Field(..., description="Primary health or fitness goal")
    activity_level: str = Field(..., description="Physical activity frequency/intensity")
    food_allergies: Optional[List[str]] = Field(
        default=None, description="Selected food allergies"
    )
    allergies: Optional[List[str]] = Field(default=None, description="Alias for food_allergies")
    other_allergy: Optional[str] = Field(None, description="Custom food allergy specification")
    food_restrictions: Optional[List[str]] = Field(
        default=None, description="Selected dietary restrictions"
    )
    dietary_restrictions: Optional[List[str]] = Field(
        default=None, description="Alias for food_restrictions"
    )
    other_restriction: Optional[str] = Field(None, description="Custom avoided foods")
    additional_notes: Optional[str] = Field(None, description="Optional health and dietary notes")
    additional_information: Optional[str] = Field(
        None, description="Alias for additional_notes"
    )
    profile_completed: Optional[bool] = Field(
        True, description="Whether onboarding profile setup is complete"
    )

    @field_validator("gender")
    @classmethod
    def validate_gender(cls, value: str) -> str:
        clean = value.strip()
        if clean not in ALLOWED_GENDERS:
            raise ValueError("Please select a valid gender option.")
        return clean

    @field_validator("dietary_preference")
    @classmethod
    def validate_dietary_preference(cls, value: str) -> str:
        canonical = ALLOWED_DIETS.get(value.strip().lower())
        if not canonical:
            raise ValueError(
                "Dietary preference must be Vegetarian, Non-Vegetarian, Vegan, Eggetarian, or Pescatarian."
            )
        return canonical

    @field_validator("health_goal")
    @classmethod
    def validate_health_goal(cls, value: str) -> str:
        clean = value.strip()
        if not clean:
            raise ValueError("Health goal is required.")
        return ALLOWED_GOALS.get(clean.lower(), clean)

    @field_validator("activity_level")
    @classmethod
    def validate_activity_level(cls, value: str) -> str:
        canonical = ALLOWED_ACTIVITY.get(value.strip().lower())
        if not canonical:
            raise ValueError(
                "Activity level must be Sedentary, Lightly Active, Moderately Active, or Very Active."
            )
        return canonical

    @field_validator(
        "medical_conditions",
        "health_concerns",
        "food_allergies",
        "allergies",
        "food_restrictions",
        "dietary_restrictions",
        mode="before",
    )
    @classmethod
    def sanitize_lists(cls, value):
        return _clean_str_list(value)

    @model_validator(mode="after")
    def validate_all_fields(self):
        resolved_name = (self.name or self.full_name or "").strip()
        if len(resolved_name) < 2:
            raise ValueError("Full name is required (at least 2 characters).")
        self.name = resolved_name
        self.full_name = resolved_name

        resolved_allergies = (
            self.food_allergies
            if self.food_allergies is not None
            else (self.allergies if self.allergies is not None else [])
        )
        self.food_allergies = resolved_allergies
        self.allergies = resolved_allergies

        resolved_restrictions = (
            self.food_restrictions
            if self.food_restrictions is not None
            else (self.dietary_restrictions if self.dietary_restrictions is not None else [])
        )
        self.food_restrictions = resolved_restrictions
        self.dietary_restrictions = resolved_restrictions

        if self.additional_notes is None and self.additional_information is not None:
            self.additional_notes = self.additional_information

        _validate_measurements(self.height, self.height_unit, self.weight, self.weight_unit)
        return self


class HealthProfileCreate(HealthProfileBase):
    pass


class HealthProfileUpdate(BaseModel):
    name: Optional[str] = Field(None, max_length=100)
    full_name: Optional[str] = Field(None, max_length=100)
    age: Optional[int] = Field(None, ge=10, le=120)
    gender: Optional[str] = None
    dob: Optional[str] = None
    height: Optional[float] = Field(None, gt=0)
    height_unit: Optional[str] = None
    weight: Optional[float] = Field(None, gt=0)
    weight_unit: Optional[str] = None
    medical_conditions: Optional[List[str]] = None
    health_concerns: Optional[List[str]] = None
    dietary_preference: Optional[str] = None
    health_goal: Optional[str] = None
    activity_level: Optional[str] = None
    food_allergies: Optional[List[str]] = None
    allergies: Optional[List[str]] = None
    other_allergy: Optional[str] = None
    food_restrictions: Optional[List[str]] = None
    dietary_restrictions: Optional[List[str]] = None
    other_restriction: Optional[str] = None
    additional_notes: Optional[str] = None
    additional_information: Optional[str] = None
    profile_completed: Optional[bool] = None

    @field_validator("name", "full_name")
    @classmethod
    def validate_optional_name(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        clean = value.strip()
        if len(clean) < 2:
            raise ValueError("Full name must be at least 2 characters.")
        return clean

    @field_validator("gender")
    @classmethod
    def validate_optional_gender(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        clean = value.strip()
        if clean not in ALLOWED_GENDERS:
            raise ValueError("Please select a valid gender option.")
        return clean

    @field_validator("dietary_preference")
    @classmethod
    def validate_optional_diet(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        canonical = ALLOWED_DIETS.get(value.strip().lower())
        if not canonical:
            raise ValueError(
                "Dietary preference must be Vegetarian, Non-Vegetarian, Vegan, Eggetarian, or Pescatarian."
            )
        return canonical

    @field_validator("health_goal")
    @classmethod
    def validate_optional_goal(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        clean = value.strip()
        if not clean:
            raise ValueError("Health goal cannot be empty.")
        return ALLOWED_GOALS.get(clean.lower(), clean)

    @field_validator("activity_level")
    @classmethod
    def validate_optional_activity(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        canonical = ALLOWED_ACTIVITY.get(value.strip().lower())
        if not canonical:
            raise ValueError(
                "Activity level must be Sedentary, Lightly Active, Moderately Active, or Very Active."
            )
        return canonical

    @field_validator(
        "medical_conditions",
        "health_concerns",
        "food_allergies",
        "allergies",
        "food_restrictions",
        "dietary_restrictions",
        mode="before",
    )
    @classmethod
    def sanitize_optional_lists(cls, value):
        return _clean_str_list(value)

    @model_validator(mode="after")
    def validate_optional_measurements(self):
        _validate_measurements(self.height, self.height_unit, self.weight, self.weight_unit)
        return self


class HealthProfileResponse(BaseModel):
    id: Optional[str] = None
    user_id: Optional[str] = None
    name: Optional[str] = None
    full_name: Optional[str] = None
    age: Optional[int] = None
    gender: Optional[str] = None
    dob: Optional[str] = None
    height: Optional[float] = None
    height_unit: Optional[str] = "cm"
    weight: Optional[float] = None
    weight_unit: Optional[str] = "kg"
    medical_conditions: Optional[List[str]] = Field(default_factory=list)
    health_concerns: Optional[List[str]] = Field(default_factory=list)
    dietary_preference: Optional[str] = None
    health_goal: Optional[str] = None
    activity_level: Optional[str] = None
    food_allergies: Optional[List[str]] = Field(default_factory=list)
    other_allergy: Optional[str] = None
    food_restrictions: Optional[List[str]] = Field(default_factory=list)
    dietary_restrictions: Optional[List[str]] = Field(default_factory=list)
    other_restriction: Optional[str] = None
    additional_notes: Optional[str] = None
    additional_information: Optional[str] = None
    profile_completed: Optional[bool] = False
    onboarding_completed: Optional[bool] = False
    bmi: Optional[float] = None
    bmi_category: Optional[str] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None
