"""
Pydantic Schemas for Part 3 Wellness & Symptom Assessment Questionnaire.
"""

from datetime import date as date_cls
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, field_validator, model_validator


VALID_SYMPTOM_CATEGORIES = (
    "fatigue",
    "hair_loss",
    "skin_condition",
    "muscle_weakness",
    "mood",
    "other_symptoms",
)


class SymptomQuestionAnswer(BaseModel):
    id: str = Field(..., min_length=1, description="Question identifier")
    category: Optional[str] = Field(None, description="Category key (fatigue, hair_loss, skin_condition, muscle_weakness, mood, other_symptoms)")
    title: Optional[str] = Field(None, description="Question title")
    question: Optional[str] = Field(None, description="Full question text")
    response: str = Field(..., min_length=1, description="Selected frequency, duration, or symptom answer")
    tags: Optional[List[str]] = Field(default_factory=list, description="Associated wellness tags")


class SymptomAssessmentCreate(BaseModel):
    assessment_date: Optional[str] = Field(None, description="Assessment date in YYYY-MM-DD format")
    selected_categories: List[str] = Field(
        default_factory=list,
        description="Symptom categories explicitly chosen by the user",
    )
    no_symptoms_reported: bool = Field(
        default=False,
        description="True when user confirms submitting an assessment with no current symptoms",
    )
    user_name: Optional[str] = None
    user_age: Optional[int] = Field(None, ge=1, le=120)
    user_gender: Optional[str] = None
    user_height: Optional[float] = Field(None, gt=0)
    user_weight: Optional[float] = Field(None, gt=0)
    user_profile: Optional[Dict[str, Any]] = None
    fatigue_responses: Dict[str, Any] = Field(default_factory=dict)
    hair_loss_responses: Dict[str, Any] = Field(default_factory=dict)
    skin_condition_responses: Dict[str, Any] = Field(default_factory=dict)
    muscle_weakness_responses: Dict[str, Any] = Field(default_factory=dict)
    mood_responses: Dict[str, Any] = Field(default_factory=dict)
    other_symptoms: Dict[str, Any] = Field(default_factory=dict)
    symptoms: List[SymptomQuestionAnswer] = Field(
        default_factory=list, description="Flattened list of answered questionnaire items"
    )
    additional_notes: Optional[str] = Field(
        default="", max_length=2000, description="Optional context or notes from user"
    )

    @field_validator("selected_categories")
    @classmethod
    def check_selected_categories(cls, v: List[str]) -> List[str]:
        if not v:
            return []
        cleaned: List[str] = []
        seen = set()
        for raw in v:
            cat = str(raw).strip()
            if cat not in VALID_SYMPTOM_CATEGORIES:
                raise ValueError(
                    f"Invalid symptom category '{cat}'. Allowed values: {', '.join(VALID_SYMPTOM_CATEGORIES)}."
                )
            if cat not in seen:
                cleaned.append(cat)
                seen.add(cat)
        return cleaned

    @field_validator("assessment_date")
    @classmethod
    def check_assessment_date(cls, v: Optional[str]) -> Optional[str]:
        if v is None or v == "":
            return None
        clean = str(v).strip()[:10]
        try:
            date_cls.fromisoformat(clean)
        except ValueError:
            raise ValueError("assessment_date must be in YYYY-MM-DD format.")
        return clean

    @model_validator(mode="after")
    def validate_responses_present(self):
        if self.no_symptoms_reported and len(self.selected_categories) > 0:
            raise ValueError(
                "Cannot confirm no symptoms while symptom categories remain selected."
            )

        has_categories = any(
            bool(d)
            for d in (
                self.fatigue_responses,
                self.hair_loss_responses,
                self.skin_condition_responses,
                self.muscle_weakness_responses,
                self.mood_responses,
                self.other_symptoms,
            )
        )
        has_notes = bool((self.additional_notes or "").strip())

        if (
            not self.no_symptoms_reported
            and len(self.selected_categories) == 0
            and not has_categories
            and len(self.symptoms) == 0
            and not has_notes
        ):
            raise ValueError(
                "Please select at least one symptom category or confirm that you have no symptoms to report."
            )
        return self


class SymptomAssessmentResponse(BaseModel):
    id: Optional[str] = None
    user_id: Optional[str] = None
    assessment_date: Optional[str] = None
    selected_categories: List[str] = Field(default_factory=list)
    no_symptoms_reported: bool = False
    user_name: Optional[str] = None
    user_age: Optional[int] = None
    user_gender: Optional[str] = None
    fatigue_responses: Dict[str, Any] = Field(default_factory=dict)
    hair_loss_responses: Dict[str, Any] = Field(default_factory=dict)
    skin_condition_responses: Dict[str, Any] = Field(default_factory=dict)
    muscle_weakness_responses: Dict[str, Any] = Field(default_factory=dict)
    mood_responses: Dict[str, Any] = Field(default_factory=dict)
    other_symptoms: Dict[str, Any] = Field(default_factory=dict)
    symptoms: List[Dict[str, Any]] = Field(default_factory=list)
    additional_notes: Optional[str] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None
