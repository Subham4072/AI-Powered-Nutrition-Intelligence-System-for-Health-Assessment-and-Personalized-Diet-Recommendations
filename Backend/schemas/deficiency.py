"""
Pydantic Schemas for Vitanex AI Deficiency Detection, SHAP Explainability & Bayesian Updating.
"""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class DeficiencyPredictRequest(BaseModel):
    """
    Request payload for running multi-label deficiency risk prediction.

    Can supply `features` explicitly (partial or full), OR set `use_saved_data=True`
    (default) to assemble demographic, dietary intake, and symptom features directly from
    the authenticated user's Supabase `profiles`, `food_diary`, and `symptom_assessments`.
    Explicit non-None fields in `features` override fetched database records.
    """

    use_saved_data: bool = Field(
        default=True,
        description="Assemble features from user's Supabase profile, food diary, and symptoms.",
    )
    diary_date: Optional[str] = Field(
        default=None,
        description="Optional YYYY-MM-DD food diary end/observation date (defaults to today UTC if omitted).",
    )
    lookback_days: int = Field(
        default=1,
        ge=1,
        le=14,
        description="Observation window in days ending at diary_date (1 = single-day, 2-14 = multi-day lookback).",
    )
    include_shap: bool = Field(
        default=True,
        description="Compute local TreeSHAP top contributing factors for each target.",
    )
    include_blood_evidence: bool = Field(
        default=True,
        description="Apply latest confirmed blood report via experimental Bayesian updating when available.",
    )
    blood_report_id: Optional[str] = Field(
        default=None,
        description="Specific confirmed blood report UUID to apply if include_blood_evidence is True.",
    )
    save_result: bool = Field(
        default=True,
        description="Persist prediction result in Supabase `public.deficiency_predictions`.",
    )

    # Optional explicit feature overrides matching trained schema
    age: Optional[float] = Field(default=None, ge=1, le=120)
    gender_female: Optional[float] = Field(default=None, ge=0, le=1)
    calories: Optional[float] = Field(default=None, ge=0, le=10000)
    protein_g: Optional[float] = Field(default=None, ge=0, le=600)
    iron_mg: Optional[float] = Field(default=None, ge=0, le=200)
    calcium_mg: Optional[float] = Field(default=None, ge=0, le=5000)
    vitamin_d_iu: Optional[float] = Field(default=None, ge=0, le=20000)
    vitamin_b12_mcg: Optional[float] = Field(default=None, ge=0, le=500)
    fatigue_score: Optional[float] = Field(default=None, ge=0, le=3)
    hair_loss_score: Optional[float] = Field(default=None, ge=0, le=3)
    skin_issues_score: Optional[float] = Field(default=None, ge=0, le=3)
    muscle_weakness_score: Optional[float] = Field(default=None, ge=0, le=3)
    mood_changes_score: Optional[float] = Field(default=None, ge=0, le=3)


class BayesianUpdateRequest(BaseModel):
    """
    Request payload for updating an existing prediction (or explicit priors) using blood evidence.
    """

    prediction_id: Optional[str] = Field(
        default=None,
        description="Existing `deficiency_predictions` UUID belonging to the authenticated user.",
    )
    blood_report_id: Optional[str] = Field(
        default=None,
        description="Optional blood report UUID belonging to the authenticated user to pull confirmed markers from.",
    )
    biomarkers: Dict[str, Any] = Field(
        default_factory=dict,
        description="Optional direct biomarker overrides (hemoglobin, vitamin_d, vitamin_b12, serum_iron, calcium).",
    )
    units: Dict[str, str] = Field(
        default_factory=dict,
        description="Explicit units keyed by biomarker (e.g. {'vitamin_d': 'ng/mL', 'vitamin_b12': 'pg/mL'}).",
    )
    gender_female: Optional[float] = Field(default=None, ge=0, le=1)
    save_result: bool = Field(
        default=True,
        description="Persist updated posterior scores back to Supabase if prediction_id is supplied.",
    )

