"""
Authenticated Blood Reports API Routes.
All operations strictly enforce JWT verification and user ownership (`current_user.id`).
"""

from fastapi import APIRouter, UploadFile, File, HTTPException, status, Query, Depends
from schemas.blood_report import BloodReportCreate, BloodReportUpdate
from services.report_service import ReportService
from utils.auth_deps import AuthenticatedUser, get_current_user
from utils.helpers import standard_response

router = APIRouter(prefix="/blood-reports", tags=["Blood Reports"])


@router.post(
    "/upload",
    summary="Upload, Validate, OCR-Process and Stage Blood Test Report",
    status_code=status.HTTP_201_CREATED,
)
async def upload_blood_report(
    file: UploadFile = File(...),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """
    Validates PDF/image, extracts laboratory text (direct PDF text or OCR fallback),
    stores original document privately in `{current_user.id}/...`, and returns unverified
    biomarker extraction results alongside a `review_required` report draft for user confirmation.
    """
    staged_data = await ReportService.upload_and_process(file, current_user)
    return standard_response(
        status="success",
        message=f"File '{file.filename}' processed. Please review and confirm biomarkers.",
        data=staged_data,
    )


@router.post(
    "",
    summary="Save Structured or Manually Entered Blood Report",
    status_code=status.HTTP_201_CREATED,
)
def create_blood_report(
    payload: BloodReportCreate,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """
    Create a new structured blood report (manual input or confirmed values) under `current_user.id`.
    """
    saved_record = ReportService.create_report(payload.model_dump(), current_user)
    return standard_response(
        status="success",
        message="Blood report recorded successfully",
        data=saved_record,
    )


@router.put(
    "/{report_id}",
    summary="Confirm or Update Biomarker Values for an Existing Report",
)
def update_blood_report(
    report_id: str,
    payload: BloodReportUpdate,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """
    Confirm or edit structured biomarker values for a report owned by `current_user.id`.
    Preserves original extracted OCR output separately from confirmed values.
    """
    updated_record = ReportService.update_report(
        report_id, payload.model_dump(exclude_unset=True), current_user
    )
    return standard_response(
        status="success",
        message="Confirmed blood report values saved successfully",
        data=updated_record,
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


@router.get("/file-url", summary="Get Short-Lived Signed URL for Stored Report File")
def get_report_file_url(
    path: str = Query(..., description="Private storage file path"),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """
    Verify ownership and return a short-lived signed URL (300s) for a privately stored blood report file.
    """
    url = ReportService.get_file_url(path, current_user)
    return standard_response(
        status="success",
        message="Signed file URL retrieved",
        data={"signed_url": url, "public_url": url},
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
    Removes blood report owned by the authenticated user from database and private storage.
    """
    ReportService.delete_report(report_id, current_user)
    return standard_response(
        status="success",
        message="Blood report deleted successfully",
    )
