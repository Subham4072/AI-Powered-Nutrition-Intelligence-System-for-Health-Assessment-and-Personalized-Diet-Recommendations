"""
Authenticated Longitudinal Progress Tracking Routes (`/api/progress`).
"""

from fastapi import APIRouter, Depends, status
from schemas.weeks5_6 import BaselineCreateRequest, ProgressSnapshotRequest
from services.progress_tracking_service import ProgressTrackingService
from utils.auth_deps import AuthenticatedUser, get_current_user
from utils.helpers import standard_response

router = APIRouter(prefix="/progress", tags=["Progress Tracking"])


@router.post("/baseline", summary="Capture Baseline Health & Nutrition Snapshot", status_code=status.HTTP_201_CREATED)
def create_progress_baseline(
    payload: BaselineCreateRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    data = ProgressTrackingService.create_baseline(payload.model_dump(), current_user)
    return standard_response(
        status="success",
        message="Baseline progress snapshot recorded successfully",
        data=data,
    )


@router.post("/snapshot", summary="Record Milestone (4/8/12 Weeks) or Manual Progress Snapshot", status_code=status.HTTP_201_CREATED)
def record_progress_snapshot(
    payload: ProgressSnapshotRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    data = ProgressTrackingService.record_snapshot(payload.model_dump(), current_user)
    return standard_response(
        status="success",
        message="Progress snapshot recorded successfully",
        data=data,
    )


@router.get("/summary", summary="Get Longitudinal Progress Comparison & Milestones")
def get_progress_summary(current_user: AuthenticatedUser = Depends(get_current_user)):
    data = ProgressTrackingService.get_progress_summary(current_user)
    return standard_response(
        status="success",
        message="Longitudinal progress summary retrieved successfully",
        data=data,
    )


@router.get("/timeline", summary="Get Chronological Progress Snapshots")
def get_progress_timeline(current_user: AuthenticatedUser = Depends(get_current_user)):
    data = ProgressTrackingService.get_timeline(current_user)
    return standard_response(
        status="success",
        message="Progress timeline retrieved successfully",
        data=data,
    )


@router.get("/milestones", summary="Get Baseline & 4/8/12-Week Milestone Statuses")
def get_progress_milestones(current_user: AuthenticatedUser = Depends(get_current_user)):
    summary = ProgressTrackingService.get_progress_summary(current_user)
    return standard_response(
        status="success",
        message="Progress milestones retrieved successfully",
        data={
            "has_baseline": summary["has_baseline"],
            "milestones": summary["milestones"],
            "reliability_warnings": summary["reliability_warnings"],
        },
    )

