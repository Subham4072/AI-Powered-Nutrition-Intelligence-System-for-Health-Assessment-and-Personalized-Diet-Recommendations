"""
Pydantic Schemas for Health Profile & Onboarding Setup.
"""

from typing import Optional, List
from pydantic import BaseModel, Field


class HealthProfileBase(BaseModel):
    name: str = Field(..., description="Full name of the user", min_length=1, max_length=100)
    age: Optional[int] = Field(None, description="Age in years", ge=1, le=120)
    gender: Optional[str] = Field("Male", description="Gender identity")
    dob: Optional[str] = Field(None, description="Optional date of birth (YYYY-MM-DD)")
    height: Optional[float] = Field(None, description="Height value (converted to cm server-side if unit is ft)", ge=1, le=300)
    height_unit: Optional[str] = Field("cm", description="Original height unit ('cm' or 'ft')")
    weight: Optional[float] = Field(None, description="Weight value (converted to kg server-side if unit is lbs)", ge=1, le=700)
    weight_unit: Optional[str] = Field("kg", description="Original weight unit ('kg' or 'lbs')")
    dietary_preference: Optional[str] = Field(
        "Non-Vegetarian", description="Primary dietary pattern"
    )
    health_goal: Optional[str] = Field(
        "Maintain Muscle", description="Primary health or fitness goal"
    )
    activity_level: Optional[str] = Field(
        "Moderately Active", description="Physical activity frequency/intensity"
    )
    food_allergies: Optional[List[str]] = Field(
        default_factory=list, description="Selected food allergies"
    )
    other_allergy: Optional[str] = Field(None, description="Custom food allergy specification")
    food_restrictions: Optional[List[str]] = Field(
        default_factory=list, description="Selected food restrictions"
    )
    other_restriction: Optional[str] = Field(None, description="Custom avoided foods")
    additional_notes: Optional[str] = Field(None, description="Optional dietary habit notes")
    profile_completed: Optional[bool] = Field(True, description="Whether onboarding profile setup is complete")


class HealthProfileCreate(HealthProfileBase):
    pass


class HealthProfileUpdate(BaseModel):
    name: Optional[str] = None
    age: Optional[int] = None
    gender: Optional[str] = None
    dob: Optional[str] = None
    height: Optional[float] = None
    height_unit: Optional[str] = None
    weight: Optional[float] = None
    weight_unit: Optional[str] = None
    dietary_preference: Optional[str] = None
    health_goal: Optional[str] = None
    activity_level: Optional[str] = None
    food_allergies: Optional[List[str]] = None
    other_allergy: Optional[str] = None
    food_restrictions: Optional[List[str]] = None
    other_restriction: Optional[str] = None
    additional_notes: Optional[str] = None
    profile_completed: Optional[bool] = None


class HealthProfileResponse(HealthProfileBase):
    id: Optional[str] = None
    demo_user_id: Optional[str] = None
    bmi: Optional[float] = None
    bmi_category: Optional[str] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None
