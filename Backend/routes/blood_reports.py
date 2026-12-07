"""
Authenticated Blood Reports API Routes.
All operations strictly enforce JWT verification and user ownership (`current_user.id`).
"""

from typing import Dict, Any
from fastapi import APIRouter, UploadFile, File, HTTPException, status, Query, Body, Depends
from services.report_service import ReportService
from utils.auth_deps import AuthenticatedUser, get_current_user
from utils.helpers import standard_response

router = APIRouter(prefix="/blood-reports", tags=["Blood Reports"])


@router.post("/upload", summary="Upload and Validate Blood Test Report", status_code=status.HTTP_201_CREATED)
async def upload_blood_report(
    file: UploadFile = File(...),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """
    Securely uploads and validates file into `{current_user.id}/...` in Supabase Storage.
    """
    report_data = await ReportService.validate_and_stage_upload(file, current_user)
    return standard_response(
        status="success",
        message=f"File '{file.filename}' uploaded and validated successfully",
        data=report_data,
    )


@router.post("", summary="Save Extracted Blood Report to Database", status_code=status.HTTP_201_CREATED)
def create_blood_report(
    payload: Dict[str, Any] = Body(...),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """
    Record biomarker values and document metadata into `public.blood_reports` under `current_user.id`.
    """
    saved_record = ReportService.create_report(payload, current_user)
    return standard_response(
        status="success",
        message="Blood report recorded successfully",
        data=saved_record,
    )


@router.get("", summary="List Authenticated User's Blood Reports")
def list_blood_reports(current_user: AuthenticatedUser = Depends(get_current_user)):
    """
    Fetch blood reports belonging strictly to the authenticated user.
    """
    reports = ReportService.get_reports(current_user)
    return standard_response(
        status="success",
        message=f"Retrieved {len(reports)} blood reports",
        data=reports,
    )


@router.get("/file-url", summary="Get Signed URL for Stored Report File")
def get_report_file_url(
    path: str = Query(..., description="Storage file path"),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """
    Verify ownership and return a viewable URL for an uploaded blood report file.
    """
    url = ReportService.get_file_url(path, current_user)
    return standard_response(
        status="success",
        message="File URL retrieved",
        data={"public_url": url},
    )


@router.get("/{report_id}", summary="Get Specific Blood Report by ID")
def get_blood_report(
    report_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """
    Retrieve single blood report details owned by the authenticated user.
    """
    report = ReportService.get_report_by_id(report_id, current_user)
    if not report:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Blood report '{report_id}' not found.",
        )
    return standard_response(
        status="success",
        message="Report retrieved successfully",
        data=report,
    )


@router.delete("/{report_id}", summary="Delete Blood Report from Database & Storage")
def delete_blood_report(
    report_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """
    Removes blood report owned by the authenticated user from database and storage.
    """
    ReportService.delete_report(report_id, current_user)
    return standard_response(
        status="success",
        message="Blood report deleted successfully",
    )
