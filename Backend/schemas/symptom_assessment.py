"""
Pydantic Schemas for Symptom Assessment.
"""

from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field


class SymptomQuestionAnswer(BaseModel):
    id: str = Field(..., description="Question identifier (e.g. q1, q2)")
    title: Optional[str] = Field(None, description="Question title")
    question: Optional[str] = Field(None, description="Full question text")
    response: str = Field(..., description="Selected frequency or answer")
    tags: Optional[List[str]] = Field(default_factory=list, description="Associated symptom tags")


class SymptomAssessmentCreate(BaseModel):
    user_name: Optional[str] = None
    user_age: Optional[int] = None
    user_gender: Optional[str] = None
    user_height: Optional[float] = None
    user_weight: Optional[float] = None
    user_profile: Optional[Dict[str, Any]] = None
    symptoms: List[SymptomQuestionAnswer] = Field(
        ..., description="List of answered questionnaire items"
    )
    additional_notes: Optional[str] = Field(
        default="", description="Optional context or notes from user"
    )


class SymptomAssessmentResponse(BaseModel):
    id: Optional[str] = None
    user_id: Optional[str] = None
    user_name: Optional[str] = None
    user_age: Optional[int] = None
    user_gender: Optional[str] = None
    symptoms: List[Dict[str, Any]]
    additional_notes: Optional[str] = None
    created_at: Optional[str] = None

