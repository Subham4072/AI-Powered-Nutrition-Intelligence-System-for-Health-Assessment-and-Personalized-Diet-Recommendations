"""
Blood Reports API Routes.
"""

from typing import Dict, Any, Optional
from fastapi import APIRouter, UploadFile, File, HTTPException, status, Query, Body
from services.report_service import ReportService
from utils.helpers import standard_response

router = APIRouter(prefix="/blood-reports", tags=["Blood Reports"])


@router.post("/upload", summary="Upload and Validate Blood Test Report", status_code=status.HTTP_201_CREATED)
async def upload_blood_report(file: UploadFile = File(...)):
    """
    Securely uploads and validates MIME type, magic bytes, and file size for laboratory report.
    Stages the file in Supabase Storage.
    """
    try:
        report_data = await ReportService.validate_and_stage_upload(file)
        return standard_response(
            status="success",
            message=f"File '{file.filename}' uploaded and staged in Supabase Storage successfully",
            data=report_data,
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Upload processing failed: {str(exc)}",
        )


@router.post("", summary="Save Extracted Blood Report to Database", status_code=status.HTTP_201_CREATED)
def create_blood_report(payload: Dict[str, Any] = Body(...)):
    """
    Record biomarker values and document metadata into public.blood_reports in Supabase.
    """
    try:
        saved_record = ReportService.create_report(payload)
        return standard_response(
            status="success",
            message="Blood report recorded in Supabase successfully",
            data=saved_record,
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to save blood report: {str(exc)}",
        )


@router.get("", summary="List Historical Blood Reports")
def list_blood_reports():
    """
    Fetch blood reports previously saved in Supabase for the current user.
    """
    try:
        reports = ReportService.get_reports()
        return standard_response(
            status="success",
            message=f"Retrieved {len(reports)} blood reports",
            data=reports,
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch blood reports: {str(exc)}",
        )


@router.get("/file-url", summary="Get Public URL for Stored Report File")
def get_report_file_url(path: str = Query(..., description="Storage file path")):
    """
    Retrieve viewable public URL from Supabase Storage for an uploaded report file.
    """
    try:
        url = ReportService.get_file_url(path)
        return standard_response(
            status="success",
            message="File URL retrieved",
            data={"public_url": url},
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get file URL: {str(exc)}",
        )


@router.get("/{report_id}", summary="Get Specific Blood Report by ID")
def get_blood_report(report_id: str):
    """
    Retrieve single blood report details by ID.
    """
    try:
        report = ReportService.get_report_by_id(report_id)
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
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch blood report: {str(exc)}",
        )


@router.delete("/{report_id}", summary="Delete Blood Report from Database & Storage")
def delete_blood_report(report_id: str):
    """
    Removes blood report record from Supabase database and deletes file from Supabase Storage.
    """
    try:
        ReportService.delete_report(report_id)
        return standard_response(
            status="success",
            message=f"Blood report '{report_id}' and associated storage file deleted successfully",
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to delete blood report: {str(exc)}",
        )
