"""
Longitudinal Progress Tracking Service (Baseline + 4 / 8 / 12-Week Milestones).

Tracks real historical changes strictly for the authenticated user without fabricating
improvements, inventing missing baseline snapshots, or masking changes in input
data availability.

Adherence formula:
  adherence_percentage = (completed_meals / total_scheduled_meals) * 100
Skipped meals are tracked separately (`skipped_meals`) and never counted as completed.
"""

from __future__ import annotations

import logging
import re
from datetime import date as date_cls, datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from fastapi import HTTPException, status

from ml_engine.config import TARGET_COLUMNS, TARGET_METADATA
from schemas.blood_report import BIOMARKER_KEYS
from services.deficiency_service import DeficiencyService
from services.food_recommendation_service import _extract_effective_deficiency_risks
from services.meal_planner_service import MealPlannerService
from services.nutrition_service import NutritionService
from services.report_service import ReportService
from services.supabase_service import get_authed_supabase_client
from services.weeks5_6_db_utils import raise_weeks5_6_db_error
from utils.auth_deps import AuthenticatedUser

logger = logging.getLogger("vitanex.progress")

MILESTONE_WEEKS = (4, 8, 12)


def _parse_numeric_biomarker(raw_val: Any) -> Tuple[Optional[float], Optional[str]]:
    if raw_val is None or raw_val == "":
        return None, None
    if isinstance(raw_val, (int, float)):
        return float(raw_val), "="
    text = str(raw_val).strip()
    m = re.match(r"^\s*([<>]=?|=)?\s*(\d+(?:\.\d+)?)\s*$", text)
    if not m:
        return None, None
    op = m.group(1) or "="
    return float(m.group(2)), op


def _extract_confirmed_biomarker_snapshot(user: AuthenticatedUser) -> Tuple[Optional[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Collect confirmed blood reports strictly (`processing_status == 'confirmed'`) ordered
    oldest-to-newest plus the latest confirmed biomarker values.
    """
    try:
        reports = ReportService.get_reports(user) or []
    except Exception:
        return None, []

    confirmed = [r for r in reports if r.get("processing_status") == "confirmed"]
    if not confirmed:
        return None, []

    def _sort_key(rep: Dict[str, Any]) -> str:
        return str(rep.get("report_date") or rep.get("created_at") or "")

    confirmed_sorted = sorted(confirmed, key=_sort_key)
    formatted_reports: List[Dict[str, Any]] = []
    for rep in confirmed_sorted:
        bio_dict: Dict[str, Any] = {}
        rep_units = rep.get("units") or {}
        conf_bio = ((rep.get("confirmed_report_data") or {}).get("biomarkers")) or {}
        for bk in BIOMARKER_KEYS:
            val = rep.get(bk)
            if val is None and isinstance(conf_bio.get(bk), dict):
                val = conf_bio[bk].get("value")
            unit = rep_units.get(bk)
            if not unit and isinstance(conf_bio.get(bk), dict):
                unit = conf_bio[bk].get("unit")
            if val is not None:
                bio_dict[bk] = {"raw": str(val), "unit": unit}

        formatted_reports.append(
            {
                "report_id": rep.get("id"),
                "report_date": str(rep.get("report_date") or rep.get("created_at") or "")[:10],
                "laboratory_name": rep.get("laboratory_name"),
                "biomarkers": bio_dict,
            }
        )

    return formatted_reports[-1], formatted_reports


def _compute_diary_averages(diary_range: Dict[str, Any]) -> Dict[str, Any]:
    """Compute averages ONLY over actually logged days without zero-filling empty days."""
    daily_records = diary_range.get("daily_records") or []
    logged_days = len(daily_records)
    if logged_days == 0:
        return {
            "status": "Insufficient data",
            "logged_days": 0,
            "window_days": diary_range.get("lookback_days", 7),
            "avg_calories": None,
            "avg_protein_g": None,
            "avg_carbohydrates_g": None,
            "avg_fat_g": None,
            "micronutrients": {},
        }

    cal_vals = [float(d["summary"]["macros"]["calories"]["total"]) for d in daily_records if d.get("summary", {}).get("macros", {}).get("calories", {}).get("total") is not None]
    pro_vals = [float(d["summary"]["macros"]["protein"]["total"]) for d in daily_records if d.get("summary", {}).get("macros", {}).get("protein", {}).get("total") is not None]
    carb_vals = [float(d["summary"]["macros"]["carbohydrates"]["total"]) for d in daily_records if d.get("summary", {}).get("macros", {}).get("carbohydrates", {}).get("total") is not None]
    fat_vals = [float(d["summary"]["macros"]["fat"]["total"]) for d in daily_records if d.get("summary", {}).get("macros", {}).get("fat", {}).get("total") is not None]

    micro_keys = ["iron", "calcium", "vitamin_d", "vitamin_b12", "vitamin_c", "zinc", "magnesium", "folate", "vitamin_a"]
    micro_avgs: Dict[str, Any] = {}
    for mk in micro_keys:
        vals = []
        unit = None
        for d in daily_records:
            m_entry = (d.get("summary") or {}).get("micronutrients", {}).get(mk)
            if isinstance(m_entry, dict) and m_entry.get("total") is not None:
                vals.append(float(m_entry["total"]))
                unit = unit or m_entry.get("unit")
        if vals:
            micro_avgs[mk] = {
                "average": round(sum(vals) / len(vals), 2),
                "unit": unit,
                "logged_days_with_nutrient": len(vals),
            }
        else:
            micro_avgs[mk] = {"average": None, "unit": unit, "logged_days_with_nutrient": 0}

    return {
        "status": "available" if logged_days >= 2 else "limited",
        "logged_days": logged_days,
        "window_days": diary_range.get("lookback_days", 7),
        "avg_calories": round(sum(cal_vals) / len(cal_vals), 1) if cal_vals else None,
        "avg_protein_g": round(sum(pro_vals) / len(pro_vals), 1) if pro_vals else None,
        "avg_carbohydrates_g": round(sum(carb_vals) / len(carb_vals), 1) if carb_vals else None,
        "avg_fat_g": round(sum(fat_vals) / len(fat_vals), 1) if fat_vals else None,
        "micronutrients": micro_avgs,
    }


def _extract_deficiency_score_map(prediction_record: Optional[Dict[str, Any]]) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    if not prediction_record:
        return {}, {}
    risks = _extract_effective_deficiency_risks(prediction_record)
    scores = {
        r["nutrient_key"]: {
            "risk_percentage": r["risk_percentage"],
            "risk_tier": r["risk_tier"],
            "probability_source": r["probability_source"],
            "predicted_deficient": r["predicted_deficient"],
        }
        for r in risks
    }
    availability = {
        "analysis_mode": prediction_record.get("analysis_mode"),
        "prediction_reliability": prediction_record.get("prediction_reliability"),
        "dietary_data_available": prediction_record.get("dietary_data_available"),
        "blood_report_available": prediction_record.get("blood_report_available"),
        "symptom_data_available": prediction_record.get("symptom_data_available"),
        "health_profile_available": prediction_record.get("health_profile_available"),
        "missing_data_sources": prediction_record.get("missing_data_sources") or [],
    }
    return scores, availability


def _compute_biomarker_comparisons(
    baseline_bio: Dict[str, Any],
    latest_bio: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """Compare earliest/baseline confirmed biomarkers vs latest confirmed biomarkers safely."""
    b_markers = (baseline_bio or {}).get("biomarkers") or {}
    l_markers = (latest_bio or {}).get("biomarkers") or {}
    comparisons: List[Dict[str, Any]] = []

    for bk in BIOMARKER_KEYS:
        b_item = b_markers.get(bk)
        l_item = l_markers.get(bk)
        if not b_item and not l_item:
            continue

        b_num, b_op = _parse_numeric_biomarker(b_item.get("raw") if b_item else None)
        l_num, l_op = _parse_numeric_biomarker(l_item.get("raw") if l_item else None)
        unit = (l_item or b_item or {}).get("unit")

        delta = None
        trend = "Insufficient data"
        if b_num is not None and l_num is not None:
            if b_op == "=" and l_op == "=":
                delta = round(l_num - b_num, 2)
                if abs(delta) < 0.01:
                    trend = "unchanged"
                else:
                    trend = "increased" if delta > 0 else "decreased"
            else:
                trend = "censored_comparison_review_clinically"

        comparisons.append(
            {
                "biomarker": bk,
                "unit": unit,
                "baseline_value": b_item.get("raw") if b_item else "Not recorded",
                "latest_value": l_item.get("raw") if l_item else "Not recorded",
                "delta": delta,
                "trend": trend,
            }
        )
    return comparisons


class ProgressTrackingService:
    @staticmethod
    def _assemble_live_snapshot_payload(
        user: AuthenticatedUser,
        recorded_date: Optional[str] = None,
        prediction_id: Optional[str] = None,
        blood_report_id: Optional[str] = None,
        meal_plan_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        clean_date = (recorded_date or datetime.now(timezone.utc).date().isoformat())[:10]
        try:
            date_cls.fromisoformat(clean_date)
        except ValueError:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid recorded_date (use YYYY-MM-DD).")

        pred_rec: Optional[Dict[str, Any]] = None
        if prediction_id:
            pred_rec = DeficiencyService.get_result_by_id(prediction_id, user)
        else:
            try:
                hist = DeficiencyService.list_results(user)
                if hist:
                    pred_rec = hist[0]
            except Exception:
                pred_rec = None

        deficiency_scores, data_avail = _extract_deficiency_score_map(pred_rec)

        diary_7d = NutritionService.get_food_diary_range(user, end_date_str=clean_date, lookback_days=7)
        intake_avg = _compute_diary_averages(diary_7d)

        latest_bio, all_confirmed_bios = _extract_confirmed_biomarker_snapshot(user)
        selected_bio = latest_bio
        if blood_report_id and all_confirmed_bios:
            match_bio = next((b for b in all_confirmed_bios if b["report_id"] == blood_report_id), None)
            if not match_bio:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Specified blood_report_id was not found or is not confirmed (`processing_status == confirmed`).",
                )
            selected_bio = match_bio

        plan_rec: Optional[Dict[str, Any]] = None
        try:
            plan_rec = (
                MealPlannerService.get_plan_by_id(meal_plan_id, user)
                if meal_plan_id
                else MealPlannerService.get_latest_plan(user)
            )
        except HTTPException as exc:
            if exc.status_code != status.HTTP_503_SERVICE_UNAVAILABLE:
                raise
        except Exception:
            plan_rec = None

        adherence_metrics = (
            plan_rec.get("adherence")
            if plan_rec
            else {
                "total_scheduled_meals": 0,
                "completed_meals": 0,
                "skipped_meals": 0,
                "pending_meals": 0,
                "adherence_percentage": None,
                "status": "Insufficient data",
            }
        )

        warnings: List[str] = []
        if not pred_rec:
            warnings.append("No saved Deficiency Analysis was available at this snapshot timestamp.")
        if intake_avg["logged_days"] == 0:
            warnings.append("No Food Diary logs were found in the preceding 7-day window.")
        if not selected_bio:
            warnings.append("No user-confirmed Blood Report was available at this snapshot timestamp.")

        return {
            "recorded_date": clean_date,
            "deficiency_prediction_id": pred_rec.get("id") if pred_rec else None,
            "blood_report_id": selected_bio.get("report_id") if selected_bio else None,
            "meal_plan_id": plan_rec.get("id") if plan_rec else None,
            "deficiency_scores": deficiency_scores,
            "intake_averages": intake_avg,
            "biomarker_snapshot": selected_bio or {},
            "adherence_metrics": adherence_metrics,
            "data_availability": data_avail,
            "warnings": warnings,
        }

    @staticmethod
    def create_baseline(payload: Dict[str, Any], user: AuthenticatedUser) -> Dict[str, Any]:
        """
        Capture an immutable baseline snapshot (unless `force_replace=True` is explicitly passed).
        """
        supabase = get_authed_supabase_client(user.access_token)
        force_replace = bool(payload.get("force_replace", False))

        try:
            existing_res = (
                supabase.from_("progress_snapshots")
                .select("*")
                .eq("user_id", user.id)
                .eq("is_baseline", True)
                .limit(1)
                .execute()
            )
            existing = existing_res.data[0] if existing_res.data else None
        except Exception as exc:
            raise_weeks5_6_db_error(exc, "progress_snapshots", user.id, "check baseline")
            existing = None

        if existing and not force_replace:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Baseline snapshot already exists. Regenerating meal plans preserves baseline; pass force_replace=true only to explicitly reset baseline.",
            )

        snap_data = ProgressTrackingService._assemble_live_snapshot_payload(
            user,
            recorded_date=payload.get("recorded_date"),
            prediction_id=payload.get("prediction_id"),
            blood_report_id=payload.get("blood_report_id"),
            meal_plan_id=payload.get("meal_plan_id"),
        )
        now_iso = datetime.now(timezone.utc).isoformat()
        row = {
            "user_id": user.id,
            "snapshot_type": "baseline",
            "milestone_week": 0,
            "is_baseline": True,
            **snap_data,
            "created_at": now_iso,
            "updated_at": now_iso,
        }

        try:
            if existing and force_replace:
                row.pop("created_at", None)
                upd = (
                    supabase.from_("progress_snapshots")
                    .update(row)
                    .eq("id", existing["id"])
                    .eq("user_id", user.id)
                    .execute()
                )
                return upd.data[0] if upd.data else existing
            ins = supabase.from_("progress_snapshots").insert([row]).execute()
            return ins.data[0] if ins.data else row
        except HTTPException:
            raise
        except Exception as exc:
            raise_weeks5_6_db_error(exc, "progress_snapshots", user.id, "create baseline")
            raise

    @staticmethod
    def record_snapshot(payload: Dict[str, Any], user: AuthenticatedUser) -> Dict[str, Any]:
        """Record a 4/8/12-week milestone or ad-hoc progress snapshot."""
        milestone_week = payload.get("milestone_week")
        if milestone_week is not None and int(milestone_week) not in (0, 4, 8, 12):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="milestone_week must be 4, 8, or 12 (or omitted for an ad-hoc milestone).",
            )

        snap_data = ProgressTrackingService._assemble_live_snapshot_payload(
            user,
            recorded_date=payload.get("recorded_date"),
            prediction_id=payload.get("prediction_id"),
            blood_report_id=payload.get("blood_report_id"),
            meal_plan_id=payload.get("meal_plan_id"),
        )
        now_iso = datetime.now(timezone.utc).isoformat()
        row = {
            "user_id": user.id,
            "snapshot_type": "milestone" if milestone_week in (4, 8, 12) else "manual",
            "milestone_week": int(milestone_week) if milestone_week is not None else None,
            "is_baseline": False,
            **snap_data,
            "created_at": now_iso,
            "updated_at": now_iso,
        }

        supabase = get_authed_supabase_client(user.access_token)
        try:
            res = supabase.from_("progress_snapshots").insert([row]).execute()
            return res.data[0] if res.data else row
        except Exception as exc:
            raise_weeks5_6_db_error(exc, "progress_snapshots", user.id, "record snapshot")
            raise

    @staticmethod
    def get_timeline(user: AuthenticatedUser) -> Dict[str, Any]:
        supabase = get_authed_supabase_client(user.access_token)
        try:
            res = (
                supabase.from_("progress_snapshots")
                .select("*")
                .eq("user_id", user.id)
                .order("recorded_date", desc=False)
                .order("created_at", desc=False)
                .execute()
            )
            snapshots = res.data or []
        except Exception as exc:
            raise_weeks5_6_db_error(exc, "progress_snapshots", user.id, "fetch timeline")
            snapshots = []

        return {
            "total_snapshots": len(snapshots),
            "snapshots": snapshots,
        }

    @staticmethod
    def get_progress_summary(user: AuthenticatedUser) -> Dict[str, Any]:
        """
        Compute complete longitudinal comparison across Baseline -> Latest / 4w / 8w / 12w milestones
        handling `"Insufficient data"` states honestly.
        """
        timeline = ProgressTrackingService.get_timeline(user)
        snapshots: List[Dict[str, Any]] = timeline["snapshots"]

        baseline = next((s for s in snapshots if s.get("is_baseline")), None)
        followups = [s for s in snapshots if not s.get("is_baseline")]
        latest_snap = followups[-1] if followups else baseline

        # Also inspect live current indicators (diary 7d & 30d, latest prediction, confirmed labs, meal adherence)
        today_str = datetime.now(timezone.utc).date().isoformat()
        diary_7d = NutritionService.get_food_diary_range(user, end_date_str=today_str, lookback_days=7)
        diary_30d = NutritionService.get_food_diary_range(user, end_date_str=today_str, lookback_days=30)
        avg_7d = _compute_diary_averages(diary_7d)
        avg_30d = _compute_diary_averages(diary_30d)

        latest_bio, all_confirmed_bios = _extract_confirmed_biomarker_snapshot(user)
        earliest_bio = all_confirmed_bios[0] if len(all_confirmed_bios) >= 2 else None

        try:
            pred_history = DeficiencyService.list_results(user)
        except Exception:
            pred_history = []
        latest_pred = pred_history[0] if pred_history else None
        live_scores, live_avail = _extract_deficiency_score_map(latest_pred)

        try:
            latest_plan = MealPlannerService.get_latest_plan(user)
        except HTTPException as exc:
            if exc.status_code == status.HTTP_503_SERVICE_UNAVAILABLE:
                latest_plan = None
            else:
                raise
        except Exception:
            latest_plan = None

        adherence = (
            latest_plan.get("adherence")
            if latest_plan
            else {
                "total_scheduled_meals": 0,
                "completed_meals": 0,
                "skipped_meals": 0,
                "pending_meals": 0,
                "adherence_percentage": None,
                "status": "Insufficient data",
            }
        )

        # Build Deficiency Risk Deltas (baseline vs latest snapshot OR baseline vs latest prediction)
        reliability_warnings: List[str] = []
        deficiency_comparison: Dict[str, Any]
        if baseline and (followups or latest_pred):
            compare_target_scores = (
                latest_snap.get("deficiency_scores")
                if followups and latest_snap and latest_snap.get("deficiency_scores")
                else live_scores
            )
            compare_avail = (
                latest_snap.get("data_availability")
                if followups and latest_snap and latest_snap.get("data_availability")
                else live_avail
            )
            b_scores = baseline.get("deficiency_scores") or {}
            b_avail = baseline.get("data_availability") or {}

            if b_avail.get("analysis_mode") != compare_avail.get("analysis_mode") or (
                b_avail.get("blood_report_available") != compare_avail.get("blood_report_available")
            ):
                reliability_warnings.append(
                    "Input data availability changed between baseline and current analysis "
                    f"(baseline mode: {b_avail.get('analysis_mode') or 'unknown'}, "
                    f"current mode: {compare_avail.get('analysis_mode') or 'unknown'}). "
                    "Risk score differences may reflect newly added inputs rather than true physiological change."
                )

            deltas: List[Dict[str, Any]] = []
            for nk in TARGET_METADATA.values():
                key = nk["nutrient_key"]
                b_val = (b_scores.get(key) or {}).get("risk_percentage")
                c_val = (compare_target_scores.get(key) or {}).get("risk_percentage")
                if b_val is None and c_val is None:
                    continue
                diff = round(float(c_val) - float(b_val), 1) if (b_val is not None and c_val is not None) else None
                deltas.append(
                    {
                        "nutrient_key": key,
                        "label": nk["display_name"],
                        "baseline_risk_pct": b_val,
                        "current_risk_pct": c_val,
                        "delta_pct": diff,
                        "direction": (
                            "improved" if diff is not None and diff < -2.0
                            else ("increased" if diff is not None and diff > 2.0 else ("stable" if diff is not None else "Insufficient data"))
                        ),
                    }
                )
            deficiency_comparison = {
                "status": "available" if deltas else "Insufficient data",
                "deltas": deltas,
            }
        else:
            deficiency_comparison = {
                "status": "Insufficient data",
                "message": "Record a Baseline snapshot and at least one follow-up analysis/snapshot to evaluate longitudinal risk changes.",
                "deltas": [],
            }

        # Confirmed Blood Report Comparison
        if baseline and baseline.get("biomarker_snapshot") and latest_bio and (
            baseline["biomarker_snapshot"].get("report_id") != latest_bio.get("report_id")
        ):
            biomarker_comparison = {
                "status": "available",
                "baseline_report_date": baseline["biomarker_snapshot"].get("report_date"),
                "latest_report_date": latest_bio.get("report_date"),
                "markers": _compute_biomarker_comparisons(baseline["biomarker_snapshot"], latest_bio),
            }
        elif earliest_bio and latest_bio and earliest_bio["report_id"] != latest_bio["report_id"]:
            biomarker_comparison = {
                "status": "available",
                "baseline_report_date": earliest_bio.get("report_date"),
                "latest_report_date": latest_bio.get("report_date"),
                "markers": _compute_biomarker_comparisons(earliest_bio, latest_bio),
            }
        else:
            biomarker_comparison = {
                "status": "Insufficient data",
                "message": "At least two confirmed blood reports from different dates are required to track biomarker progression.",
                "markers": [],
            }

        # Milestone Buckets (Baseline, Week 4, Week 8, Week 12)
        milestones: List[Dict[str, Any]] = [
            {
                "milestone_week": 0,
                "label": "Baseline",
                "status": "recorded" if baseline else "pending",
                "snapshot": baseline,
            }
        ]
        for wk in MILESTONE_WEEKS:
            wk_snap = next((s for s in followups if s.get("milestone_week") == wk), None)
            if not wk_snap and baseline:
                # Match snapshot recorded near the target week window if untagged
                try:
                    b_dt = date_cls.fromisoformat(str(baseline["recorded_date"])[:10])
                    for s in followups:
                        s_dt = date_cls.fromisoformat(str(s["recorded_date"])[:10])
                        days_elapsed = (s_dt - b_dt).days
                        if (wk == 4 and 21 <= days_elapsed <= 41) or (wk == 8 and 42 <= days_elapsed <= 69) or (wk == 12 and 70 <= days_elapsed <= 105):
                            wk_snap = s
                            break
                except Exception:
                    pass
            milestones.append(
                {
                    "milestone_week": wk,
                    "label": f"Week {wk}",
                    "status": "recorded" if wk_snap else "Insufficient data",
                    "snapshot": wk_snap,
                }
            )

        return {
            "has_baseline": baseline is not None,
            "baseline": baseline,
            "latest_snapshot": latest_snap,
            "total_snapshots": len(snapshots),
            "milestones": milestones,
            "deficiency_comparison": deficiency_comparison,
            "intake_comparison": {
                "last_7_days": avg_7d,
                "last_30_days": avg_30d,
            },
            "adherence_summary": adherence,
            "biomarker_comparison": biomarker_comparison,
            "reliability_warnings": reliability_warnings,
            "snapshots": snapshots,
        }

