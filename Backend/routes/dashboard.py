"""
Authenticated Dashboard Summary Route (`/api/dashboard/summary`).

Aggregates real user data strictly for the authenticated user:
- User profile (`public.profiles`)
- Today's food diary entries & macro totals (`public.food_diary`)
- Saved blood reports count (`public.blood_reports`)
- Saved symptom assessments count (`public.symptom_assessments`)
"""

from typing import Any, Dict, List, Optional
from datetime import date as date_cls, datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, status
from services.deficiency_service import DeficiencyService
from services.food_recommendation_service import _extract_effective_deficiency_risks
from services.health_service import HealthService
from services.meal_plan_sync_service import MealPlanSyncService
from services.meal_planner_service import MealPlannerService
from services.nutrition_service import NutritionService
from services.progress_tracking_service import ProgressTrackingService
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


@router.get("/overview", summary="Get Comprehensive Weeks 5-6 Personal Health Dashboard Overview")
def get_dashboard_overview(
    date: Optional[str] = Query(None, description="Selected YYYY-MM-DD date (defaults to today UTC)"),
    days: int = Query(7, ge=1, le=90, description="Trend lookback window (7, 30, or 90 days)"),
    tz_name: Optional[str] = Query(None, alias="timezone", description="Optional IANA timezone for active schedule"),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """
    Aggregate authenticated user's complete health overview:
    - Profile, today/selected-date Food Diary & targets
    - 7/30/90-day intake trends & Food Diary Calendar markers (missing days stay null, never fabricated)
    - 10 Deficiency risk cards (experimental ML + Bayesian posterior if confirmed blood report applied)
    - Latest 7-Day Meal Plan & adherence summary
    - Longitudinal Progress Tracker summary (with graceful pending-migration flags if tables absent)
    """
    target_date = (date or datetime.now(timezone.utc).date().isoformat())[:10]
    try:
        end_dt = date_cls.fromisoformat(target_date)
    except ValueError:
        end_dt = datetime.now(timezone.utc).date()
        target_date = end_dt.isoformat()

    profile = HealthService.get_profile(current_user)
    diary = NutritionService.get_food_diary(current_user, date_str=target_date)
    targets = _calculate_targets(profile)

    reports_count = 0
    latest_report_date = None
    try:
        reports = ReportService.get_reports(current_user) or []
        reports_count = len(reports)
        if reports:
            latest_report_date = reports[0].get("report_date") or reports[0].get("created_at")
    except Exception:
        pass

    assessments_count = 0
    try:
        assessments = SymptomService.get_assessments(current_user) or []
        assessments_count = len(assessments)
    except Exception:
        pass

    # Multi-day intake trends & calendar
    range_days = max(1, min(int(days), 90))
    diary_range = NutritionService.get_food_diary_range(
        current_user, end_date_str=target_date, lookback_days=range_days
    )
    by_date_map: Dict[str, Dict[str, Any]] = {
        rec["date"]: rec for rec in (diary_range.get("daily_records") or [])
    }

    trend_series: List[Dict[str, Any]] = []
    calendar_days: List[Dict[str, Any]] = []
    start_dt = end_dt - timedelta(days=range_days - 1)
    logged_cal_vals: List[float] = []
    logged_pro_vals: List[float] = []

    micro_trend_keys = [
        "iron",
        "calcium",
        "vitamin_d",
        "vitamin_b12",
        "vitamin_c",
        "zinc",
        "magnesium",
        "folate",
        "vitamin_a",
    ]

    for offset in range(range_days):
        cur_dt = start_dt + timedelta(days=offset)
        d_str = cur_dt.isoformat()
        rec = by_date_map.get(d_str)

        if not rec:
            point: Dict[str, Any] = {
                "date": d_str,
                "logged": False,
                "entries_count": 0,
                "calories": None,
                "protein": None,
                "carbohydrates": None,
                "fat": None,
            }
            for mk in micro_trend_keys:
                point[mk] = None
            trend_series.append(point)
            calendar_days.append(
                {
                    "date": d_str,
                    "has_logs": False,
                    "entries_count": 0,
                    "calories": None,
                    "meals_logged": [],
                }
            )
            continue

        day_sum = rec.get("summary") or {}
        macros = day_sum.get("macros") or {}
        micros = day_sum.get("micronutrients") or {}
        cal_val = (macros.get("calories") or {}).get("total")
        pro_val = (macros.get("protein") or {}).get("total")
        carb_val = (macros.get("carbohydrates") or {}).get("total")
        fat_val = (macros.get("fat") or {}).get("total")

        if cal_val is not None:
            logged_cal_vals.append(float(cal_val))
        if pro_val is not None:
            logged_pro_vals.append(float(pro_val))

        point = {
            "date": d_str,
            "logged": True,
            "entries_count": len(rec.get("entries") or []),
            "calories": cal_val,
            "protein": pro_val,
            "carbohydrates": carb_val,
            "fat": fat_val,
        }
        for mk in micro_trend_keys:
            m_obj = micros.get(mk)
            point[mk] = m_obj.get("total") if isinstance(m_obj, dict) else None

        trend_series.append(point)
        calendar_days.append(
            {
                "date": d_str,
                "has_logs": True,
                "entries_count": len(rec.get("entries") or []),
                "calories": cal_val,
                "meals_logged": [mg.get("meal") for mg in (rec.get("meals") or [])],
            }
        )

    # Latest deficiency risks (10 nutrients)
    deficiency_overview: Dict[str, Any] = {
        "has_prediction": False,
        "latest_prediction_id": None,
        "created_at": None,
        "analysis_mode": None,
        "prediction_reliability": None,
        "risks": [],
    }
    try:
        preds = DeficiencyService.list_results(current_user) or []
        if preds:
            latest_pred = preds[0]
            deficiency_overview = {
                "has_prediction": True,
                "latest_prediction_id": latest_pred.get("id"),
                "created_at": latest_pred.get("created_at"),
                "analysis_mode": latest_pred.get("analysis_mode"),
                "prediction_reliability": latest_pred.get("prediction_reliability"),
                "disclaimer": latest_pred.get("disclaimer"),
                "risks": _extract_effective_deficiency_risks(latest_pred),
            }
    except Exception:
        pass

    # Latest meal plan (graceful pending-schema check)
    meal_plan_schema_ready = True
    latest_meal_plan: Optional[Dict[str, Any]] = None
    try:
        latest_meal_plan = MealPlannerService.get_latest_plan(current_user)
    except HTTPException as exc:
        if exc.status_code == status.HTTP_503_SERVICE_UNAVAILABLE:
            meal_plan_schema_ready = False
        else:
            raise
    except Exception:
        latest_meal_plan = None

    # Longitudinal progress summary (graceful pending-schema check)
    progress_schema_ready = True
    progress_summary: Optional[Dict[str, Any]] = None
    try:
        progress_summary = ProgressTrackingService.get_progress_summary(current_user)
    except HTTPException as exc:
        if exc.status_code == status.HTTP_503_SERVICE_UNAVAILABLE:
            progress_schema_ready = False
        else:
            raise
    except Exception:
        progress_summary = None

    # Planned vs Actual synchronized comparison (graceful pending-schema check)
    sync_schema_ready = True
    nutrition_comparison: Optional[Dict[str, Any]] = None
    try:
        nutrition_comparison = MealPlanSyncService.get_nutrition_comparison(
            current_user, date_str=target_date, tz_name=tz_name
        )
    except HTTPException as exc:
        if exc.status_code == status.HTTP_503_SERVICE_UNAVAILABLE:
            sync_schema_ready = False
        else:
            raise
    except Exception:
        nutrition_comparison = None

    return standard_response(
        status="success",
        message="Comprehensive dashboard overview retrieved successfully",
        data={
            "date": target_date,
            "lookback_days": range_days,
            "profile": profile,
            "targets": targets,
            "totals": diary["totals"],
            "summary": diary["summary"],
            "meals": diary["meals"],
            "entries_count": len(diary["entries"]),
            "reports_count": reports_count,
            "latest_report_date": latest_report_date,
            "assessments_count": assessments_count,
            "intake_trends": {
                "lookback_days": range_days,
                "logged_days_count": len(by_date_map),
                "avg_calories_logged_days": (
                    round(sum(logged_cal_vals) / len(logged_cal_vals), 1)
                    if logged_cal_vals
                    else None
                ),
                "avg_protein_logged_days": (
                    round(sum(logged_pro_vals) / len(logged_pro_vals), 1)
                    if logged_pro_vals
                    else None
                ),
                "series": trend_series,
            },
            "calendar_days": calendar_days,
            "deficiency_overview": deficiency_overview,
            "meal_plan_overview": {
                "schema_ready": meal_plan_schema_ready,
                "plan": latest_meal_plan,
            },
            "progress_overview": {
                "schema_ready": progress_schema_ready,
                "summary": progress_summary,
            },
            "sync_overview": {
                "schema_ready": sync_schema_ready,
                "comparison": nutrition_comparison,
            },
        },
    )


@router.get("/nutrition-comparison", summary="Get Planned vs Actual Daily Nutritional Intake")
def get_dashboard_nutrition_comparison(
    date: Optional[str] = Query(None, description="Selected YYYY-MM-DD date"),
    tz_name: Optional[str] = Query(None, alias="timezone", description="Optional IANA timezone"),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    data = MealPlanSyncService.get_nutrition_comparison(
        current_user, date_str=date, tz_name=tz_name
    )
    return standard_response(
        status="success",
        message="Planned vs. actual nutritional comparison retrieved successfully",
        data=data,
    )

