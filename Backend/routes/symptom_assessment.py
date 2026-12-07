"""
Authenticated Symptom Assessment API Routes.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from schemas.symptom_assessment import SymptomAssessmentCreate
from services.symptom_service import SymptomService
from utils.auth_deps import AuthenticatedUser, get_current_user
from utils.helpers import standard_response

router = APIRouter(prefix="/symptom-assessment", tags=["Symptom Assessment"])


@router.post("", summary="Submit Symptom Assessment Questionnaire", status_code=status.HTTP_201_CREATED)
def submit_symptom_assessment(
    payload: SymptomAssessmentCreate,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """
    Submit completed symptom questionnaire for lifestyle review and storage under `current_user.id`.
    """
    saved_record = SymptomService.create_assessment(payload.model_dump(), current_user)
    return standard_response(
        status="success",
        message="Symptom assessment saved successfully",
        data=saved_record,
    )


@router.get("", summary="List Authenticated User's Symptom Assessments")
def list_symptom_assessments(current_user: AuthenticatedUser = Depends(get_current_user)):
    """
    Retrieve previous symptom assessment submissions belonging to the authenticated user.
    """
    records = SymptomService.get_assessments(current_user)
    return standard_response(
        status="success",
        message=f"Retrieved {len(records)} symptom assessments",
        data=records,
    )


@router.get("/{assessment_id}", summary="Get Specific Assessment by ID")
def get_symptom_assessment(
    assessment_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """
    Retrieve a specific symptom assessment record owned by the authenticated user.
    """
    record = SymptomService.get_assessment_by_id(assessment_id, current_user)
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Symptom assessment '{assessment_id}' not found",
        )
    return standard_response(
        status="success",
        message="Assessment retrieved successfully",
        data=record,
    )


@router.delete("/{assessment_id}", summary="Delete Symptom Assessment Record")
def delete_symptom_assessment(
    assessment_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """
    Delete a specific symptom assessment owned by the authenticated user.
    """
    SymptomService.delete_assessment(assessment_id, current_user)
    return standard_response(
        status="success",
        message="Symptom assessment deleted successfully",
    )
