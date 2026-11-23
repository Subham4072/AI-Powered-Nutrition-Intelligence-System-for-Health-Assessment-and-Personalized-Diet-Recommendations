"""
Symptom Assessment API Routes.
"""

from typing import Optional
from fastapi import APIRouter, HTTPException, status
from schemas.symptom_assessment import (
    SymptomAssessmentCreate,
    SymptomAssessmentResponse,
)
from services.symptom_service import SymptomService
from utils.helpers import standard_response

router = APIRouter(prefix="/symptom-assessment", tags=["Symptom Assessment"])


@router.post("", summary="Submit Symptom Assessment Questionnaire", status_code=status.HTTP_201_CREATED)
def submit_symptom_assessment(payload: SymptomAssessmentCreate):
    """
    Submit completed symptom questionnaire for lifestyle review and storage.
    NOTE: This records questionnaire responses; it does NOT provide clinical diagnosis.
    """
    try:
        saved_record = SymptomService.create_assessment(payload.model_dump())
        return standard_response(
            status="success",
            message="Symptom assessment saved successfully",
            data=saved_record,
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to record symptom assessment: {str(exc)}",
        )


@router.get("", summary="List Historical Symptom Assessments")
def list_symptom_assessments():
    """
    Retrieve previous symptom assessment submissions for the demonstration user.
    """
    try:
        records = SymptomService.get_assessments()
        return standard_response(
            status="success",
            message=f"Retrieved {len(records)} symptom assessments",
            data=records,
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch symptom assessments: {str(exc)}",
        )


@router.get("/{assessment_id}", summary="Get Specific Assessment by ID")
def get_symptom_assessment(assessment_id: str):
    """
    Retrieve a specific symptom assessment record by its unique ID.
    """
    try:
        record = SymptomService.get_assessment_by_id(assessment_id)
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
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve assessment: {str(exc)}",
        )


@router.delete("/{assessment_id}", summary="Delete Symptom Assessment Record")
def delete_symptom_assessment(assessment_id: str):
    """
    Delete a specific symptom assessment record from Supabase by ID.
    """
    try:
        SymptomService.delete_assessment(assessment_id)
        return standard_response(
            status="success",
            message=f"Symptom assessment '{assessment_id}' deleted successfully",
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to delete assessment: {str(exc)}",
        )
