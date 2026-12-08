"""
Authenticated Dashboard Summary Route (`/api/dashboard/summary`).

Aggregates real user data strictly for the authenticated user:
- User profile (`public.profiles`)
- Today's food diary entries & macro totals (`public.food_diary`)
- Saved blood reports count (`public.blood_reports`)
- Saved symptom assessments count (`public.symptom_assessments`)
"""

from typing import Optional
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, Query
from services.health_service import HealthService
from services.nutrition_service import NutritionService
from services.report_service import ReportService
from services.symptom_service import SymptomService
from utils.auth_deps import AuthenticatedUser, get_current_user
from utils.helpers import standard_response

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


def _calculate_targets(profile: dict) -> dict:
    """
    Compute simple transparent reference daily targets from user's saved weight & goal,
    or return neutral baseline targets when weight/goal are not yet configured.
    """
    weight = profile.get("weight")
    goal = (profile.get("health_goal") or "").lower()

    if not weight or float(weight) <= 0:
        return {"calories": 2000, "protein": 100, "carbohydrates": 250, "fat": 65}

    w = float(weight)
    base_cal = round(w * 30)
    if "loss" in goal:
        calories = max(1400, base_cal - 350)
    elif "gain" in goal:
        calories = base_cal + 350
    else:
        calories = base_cal

    protein = round(w * 1.6)
    fat = round((calories * 0.25) / 9)
    carbs = max(50, round((calories - (protein * 4 + fat * 9)) / 4))

    return {
        "calories": calories,
        "protein": protein,
        "carbohydrates": carbs,
        "fat": fat,
    }


@router.get("/summary", summary="Get Authenticated User Dashboard Summary")
def get_dashboard_summary(
    date: Optional[str] = Query(None, description="Date in YYYY-MM-DD format"),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """
    Aggregate authenticated user's real profile, food diary totals, and health record counts.
    """
    target_date = date or datetime.now(timezone.utc).date().isoformat()
    profile = HealthService.get_profile(current_user)
    diary = NutritionService.get_food_diary(current_user, date_str=target_date)

    reports_count = 0
    latest_report_date = None
    try:
        reports = ReportService.get_reports(current_user)
        reports_count = len(reports)
        if reports:
            latest_report_date = reports[0].get("report_date") or reports[0].get("created_at")
    except Exception:
        pass

    assessments_count = 0
    try:
        assessments = SymptomService.get_assessments(current_user)
        assessments_count = len(assessments)
    except Exception:
        pass

    targets = _calculate_targets(profile)

    return standard_response(
        status="success",
        message="Dashboard summary retrieved successfully",
        data={
            "date": target_date,
            "profile": profile,
            "targets": targets,
            "totals": diary["totals"],
            "summary": diary["summary"],
            "meals": diary["meals"],
            "entries_count": len(diary["entries"]),
            "reports_count": reports_count,
            "latest_report_date": latest_report_date,
            "assessments_count": assessments_count,
        },
    )

