"""
Pydantic Schemas for Health Profile.
"""

from typing import Optional
from pydantic import BaseModel, Field


class HealthProfileBase(BaseModel):
    name: str = Field(..., description="Full name of the user", min_length=1, max_length=100)
    age: Optional[int] = Field(None, description="Age in years", ge=1, le=120)
    gender: Optional[str] = Field("Male", description="Gender identity")
    height: Optional[float] = Field(None, description="Height in cm", ge=50, le=280)
    weight: Optional[float] = Field(None, description="Weight in kg", ge=20, le=350)
    dietary_preference: Optional[str] = Field(
        "Non-Vegetarian", description="Primary dietary pattern"
    )
    health_goal: Optional[str] = Field(
        "Maintain Fitness", description="Primary health or fitness goal"
    )
    activity_level: Optional[str] = Field(
        "Moderate", description="Physical activity frequency/intensity"
    )


class HealthProfileCreate(HealthProfileBase):
    pass


class HealthProfileUpdate(BaseModel):
    name: Optional[str] = None
    age: Optional[int] = None
    gender: Optional[str] = None
    height: Optional[float] = None
    weight: Optional[float] = None
    dietary_preference: Optional[str] = None
    health_goal: Optional[str] = None
    activity_level: Optional[str] = None


class HealthProfileResponse(HealthProfileBase):
    id: Optional[str] = None
    demo_user_id: Optional[str] = None
    bmi: Optional[float] = None
    bmi_category: Optional[str] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None

