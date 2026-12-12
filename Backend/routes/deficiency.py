"""
Authenticated API Routes for Vitanex AI ML Nutritional Deficiency Detection Engine.
All endpoints verify Supabase JWT and strictly enforce user ownership (`current_user.id`).
"""

from typing import Optional
from fastapi import APIRouter, Depends, Query, status

from schemas.deficiency import BayesianUpdateRequest, DeficiencyPredictRequest
from services.deficiency_service import DeficiencyService
from utils.auth_deps import AuthenticatedUser, get_current_user
from utils.helpers import standard_response

router = APIRouter(prefix="/deficiency", tags=["ML Deficiency Detection"])


@router.get(
    "/readiness",
    summary="Inspect Available User Data Sources Before Deficiency Analysis",
)
def get_deficiency_data_readiness(
    diary_date: Optional[str] = Query(
        default=None,
        description="Optional YYYY-MM-DD food diary end/observation date (defaults to today UTC).",
    ),
    lookback_days: int = Query(
        default=1,
        ge=1,
        le=14,
        description="Observation window length in days (1 = single-day, 2-14 = multi-day lookback).",
    ),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Return read-only availability summary across Profile, Food Diary, Symptoms, and Blood Reports."""
    readiness = DeficiencyService.get_data_readiness(
        current_user, diary_date=diary_date, lookback_days=lookback_days
    )
    return standard_response(
        status="success",
        message="User deficiency data readiness retrieved successfully",
        data=readiness,
    )


@router.post(
    "/predict",
    summary="Run Multi-Label Deficiency Risk Prediction & SHAP Explainability",
    status_code=status.HTTP_200_OK,
)
def predict_deficiencies(
    payload: DeficiencyPredictRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """
    Predict experimental nutritional deficiency risk probabilities across 10 micronutrients
    using the user's saved Supabase health profile, daily food diary, and symptom assessment
    (plus optional feature overrides), optionally computing TreeSHAP explanations and
    Bayesian blood-biomarker updates.
    """
    result = DeficiencyService.predict_for_user(payload.model_dump(), current_user)
    return standard_response(
        status="success",
        message="Deficiency risk scores calculated successfully (experimental risk score, non-diagnostic).",
        data=result,
    )


@router.get(
    "/results",
    summary="List Saved Deficiency Predictions for Authenticated User",
)
def list_deficiency_results(
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Fetch stored deficiency prediction history belonging strictly to `current_user.id`."""
    results = DeficiencyService.list_results(current_user)
    return standard_response(
        status="success",
        message=f"Retrieved {len(results)} deficiency prediction records",
        data=results,
    )


@router.get(
    "/results/{result_id}",
    summary="Get Single Deficiency Prediction Record",
)
def get_deficiency_result(
    result_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Fetch a specific deficiency prediction record owned by `current_user.id`."""
    record = DeficiencyService.get_result_by_id(result_id, current_user)
    return standard_response(
        status="success",
        message="Deficiency prediction retrieved successfully",
        data=record,
    )


@router.post(
    "/update-blood-evidence",
    summary="Apply Bayesian Probability Updating with Confirmed Blood Biomarkers",
)
def update_blood_evidence(
    payload: BayesianUpdateRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """
    Update prior ML risk scores in log-odds space using confirmed blood test biomarkers
    from a user's `blood_reports` record or explicit biomarker measurements.
    """
    updated = DeficiencyService.update_with_blood_evidence(payload.model_dump(), current_user)
    return standard_response(
        status="success",
        message="Bayesian blood-biomarker probability updating completed",
        data=updated,
    )


@router.get(
    "/explanations/{result_id}",
    summary="Get SHAP Feature Contributions for a Deficiency Prediction",
)
def get_deficiency_explanations(
    result_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Retrieve per-target local TreeSHAP feature contributions for a user's saved prediction."""
    explanation_data = DeficiencyService.get_explanations(result_id, current_user)
    return standard_response(
        status="success",
        message="SHAP prediction explanations retrieved successfully",
        data=explanation_data,
    )

