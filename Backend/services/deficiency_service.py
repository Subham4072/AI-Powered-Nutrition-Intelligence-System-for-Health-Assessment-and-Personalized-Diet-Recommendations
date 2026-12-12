"""
Deficiency Detection, SHAP Explainability & Bayesian Evidence FastAPI Service.

Coordinates:
1. Optional multi-source feature assembly from existing Supabase-backed services
   (`HealthService`, `NutritionService`, `SymptomService`, `ReportService`) plus
   optional explicit overrides, tracking full per-feature lineage, units, and
   non-ML contextual attributes.
2. Multi-day and single-day Food Diary observation window inspection without
   fabricating missing entries or silently averaging incomplete days with complete days.
3. Symptom scoring with explicit denial (`Never`/`No changes`/`no_symptoms_reported`)
   strictly separated from unanswered questions, duration metadata, and free text.
4. Strict confirmed-only Blood Report Bayesian prior updates preserving `<` operators
   and reading verified fallback units from `confirmed_report_data`.
5. Limited Data Analysis vs. Comprehensive Data Analysis modes, returning HTTP 422
   only when insufficient usable information exists.
"""

from __future__ import annotations

import logging
from datetime import date as date_cls, datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException, status

from ml_engine.bayesian.probability_updating import update_predictions_with_blood_evidence
from ml_engine.config import (
    EXPERIMENTAL_DISCLAIMER,
    FEATURE_BOUNDS,
    FEATURE_COLUMNS,
)
from ml_engine.explainability.shap_explainer import explain_prediction
from ml_engine.prediction.prediction_service import (
    get_loaded_bundle,
    predict_deficiency_risks,
)
from schemas.blood_report import BIOMARKER_KEYS
from services.health_service import HealthService
from services.nutrition_service import NutritionService
from services.report_service import ReportService
from services.supabase_service import get_authed_supabase_client
from services.symptom_service import SymptomService
from utils.auth_deps import AuthenticatedUser
from utils.nutrition_calc import MACRO_SPECS, TRACKED_MICRONUTRIENTS

logger = logging.getLogger("vitanex.deficiency")

MODEL_FEATURE_UNITS: Dict[str, Optional[str]] = {
    "age": "years",
    "gender_female": "binary_indicator",
    "calories": "kcal",
    "protein_g": "g",
    "iron_mg": "mg",
    "calcium_mg": "mg",
    "vitamin_d_iu": "IU",
    "vitamin_b12_mcg": "mcg",
    "fatigue_score": "0-3 severity",
    "hair_loss_score": "0-3 severity",
    "skin_issues_score": "0-3 severity",
    "muscle_weakness_score": "0-3 severity",
    "mood_changes_score": "0-3 severity",
}

DIETARY_FEATURE_SET = {
    "calories",
    "protein_g",
    "iron_mg",
    "calcium_mg",
    "vitamin_d_iu",
    "vitamin_b12_mcg",
}

SYMPTOM_FEATURE_SET = {
    "fatigue_score",
    "hair_loss_score",
    "skin_issues_score",
    "muscle_weakness_score",
    "mood_changes_score",
}

# Question IDs that represent timeline/duration or open text rather than frequency/severity
DURATION_QUESTION_IDS = {"hair_duration"}
TEXT_QUESTION_IDS = {"skin_other_concerns", "other_custom_text"}
NOT_APPLICABLE_VALUES = {"not applicable", "n/a", "na"}

# Strictly frequency/severity responses mapped cleanly to 0-3
SEVERITY_RESPONSE_SCORE = {
    "never": 0.0,
    "none": 0.0,
    "no": 0.0,
    "no changes": 0.0,
    "minimal": 1.0,
    "rarely": 1.0,
    "mild": 1.0,
    "sometimes": 2.0,
    "moderate": 2.0,
    "slower growth": 2.0,
    "frequently": 3.0,
    "always": 3.0,
    "significant": 3.0,
    "severe": 3.0,
    "increased breakage": 3.0,
    "patchy thinning": 3.0,
}


def _compute_age_from_dob(dob_raw: Any) -> Optional[float]:
    if not dob_raw:
        return None
    try:
        born = date_cls.fromisoformat(str(dob_raw).strip()[:10])
        today = datetime.now(timezone.utc).date()
        years = today.year - born.year - ((today.month, today.day) < (born.month, born.day))
        if 1 <= years <= 120:
            return float(years)
    except ValueError:
        return None
    return None


def _score_symptom_bucket(
    bucket: Any,
    is_selected: bool,
    legacy_items: Optional[List[Dict[str, Any]]] = None,
) -> Tuple[Optional[float], str, Dict[str, Any]]:
    """
    Score a structured symptom bucket using ONLY severity/frequency questions.
    Excludes `hair_duration` and free-text fields from severity `max()`, treats
    `Not applicable` as skipped/N-A rather than `0.0`, and distinguishes explicit denial (`0.0`)
    from unselected/unanswered (`None`).

    Returns `(score, availability_status, extra_context)`.
    """
    merged: Dict[str, Any] = dict(bucket) if isinstance(bucket, dict) else {}
    for item in legacy_items or []:
        if isinstance(item, dict) and item.get("id") and item.get("response") is not None:
            merged.setdefault(str(item["id"]), item["response"])

    extra_context: Dict[str, Any] = {"duration_responses": {}, "text_responses": {}, "not_applicable": []}

    if not is_selected and not merged:
        return None, "unselected_unanswered", extra_context
    if not merged:
        return None, "selected_but_unanswered", extra_context

    scores: List[float] = []
    for q_id, val in merged.items():
        if q_id in DURATION_QUESTION_IDS:
            if isinstance(val, str) and val.strip():
                if val.strip().lower() in NOT_APPLICABLE_VALUES:
                    extra_context["not_applicable"].append(q_id)
                else:
                    extra_context["duration_responses"][q_id] = val.strip()
            continue

        if q_id in TEXT_QUESTION_IDS:
            if isinstance(val, str) and val.strip():
                extra_context["text_responses"][q_id] = val.strip()
            continue

        if isinstance(val, list):
            # Multiselect non-text items (none inside the 5 modeled symptom buckets currently)
            continue

        if isinstance(val, str):
            norm = val.strip().lower()
            if not norm:
                continue
            if norm in NOT_APPLICABLE_VALUES:
                extra_context["not_applicable"].append(q_id)
                continue
            if norm in SEVERITY_RESPONSE_SCORE:
                scores.append(SEVERITY_RESPONSE_SCORE[norm])

    if not scores:
        return None, "selected_but_unanswered", extra_context

    max_val = float(max(scores))
    if max_val == 0.0:
        return 0.0, "explicit_zero", extra_context
    return max_val, "available", extra_context


def _raise_db_error(exc: Exception, user_id: str, action: str) -> None:
    msg = str(exc)
    lower = msg.lower()
    if "pgrst301" in lower or "expected 3 parts in jwt" in lower or "jwt expired" in lower:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication session. Please sign in again.",
        )
    if (
        "pgrst205" in lower
        or "42p01" in lower
        or ("deficiency_predictions" in lower and ("not find" in lower or "does not exist" in lower))
    ):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Database table 'public.deficiency_predictions' has not been created yet in Supabase Cloud. "
                "Please execute `Backend/ml_engine/supabase_schema_additive.sql` in Supabase Dashboard -> SQL Editor."
            ),
        )
    if "22p02" in lower or "invalid input syntax for type uuid" in lower:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid UUID identifier supplied.",
        )
    if "42501" in lower or "row-level security" in lower:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied by Supabase Row Level Security policy.",
        )
    if "23503" in lower or "foreign key" in lower:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Referenced blood report record does not exist or is inaccessible.",
        )
    logger.error(f"[Deficiency] {action} failed for user {user_id}: {msg}")
    raise HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail=f"Failed to {action} deficiency prediction record.",
    )


def _format_prediction_row(row: Dict[str, Any]) -> Dict[str, Any]:
    summary = row.get("summary") or {}
    data_sources = row.get("data_sources") or {}
    imputed_features = row.get("imputed_features") or []

    return {
        "id": row.get("id"),
        "user_id": row.get("user_id"),
        "model_version": row.get("model_version"),
        "result_type": row.get("result_type") or "experimental_predicted_risk_score",
        "clinical_validity": row.get("clinical_validity") or "unvalidated_experimental_baseline",
        "disclaimer": EXPERIMENTAL_DISCLAIMER,
        "analysis_mode": summary.get("analysis_mode"),
        "input_features": row.get("input_features") or {},
        "imputed_features": imputed_features,
        "missing_features": summary.get("missing_features", imputed_features),
        "data_availability": summary.get("data_availability"),
        "prediction_reliability": summary.get("prediction_reliability"),
        "dietary_data_available": summary.get("dietary_data_available"),
        "blood_report_available": summary.get("blood_report_available"),
        "symptom_data_available": summary.get("symptom_data_available"),
        "health_profile_available": summary.get("health_profile_available"),
        "missing_data_sources": summary.get("missing_data_sources") or data_sources.get("missing_data_sources", []),
        "observation_metadata": summary.get("observation_metadata") or data_sources.get("observation_metadata", {}),
        "contextual_data_not_in_ml": summary.get("contextual_data_not_in_ml")
        or data_sources.get("contextual_data_not_in_ml", {}),
        "summary": summary,
        "warnings": row.get("warnings") or [],
        "predictions": row.get("predictions") or {},
        "shap_explanations": row.get("shap_explanations") or {},
        "shap_metadata": row.get("shap_metadata") or {},
        "bayesian_updates": row.get("bayesian_updates") or {},
        "blood_report_id": row.get("blood_report_id"),
        "data_sources": data_sources,
        "created_at": row.get("created_at"),
        "updated_at": row.get("updated_at") or row.get("created_at"),
    }


def _extract_blood_biomarkers_from_report(
    report: Dict[str, Any],
) -> tuple[Dict[str, Any], Dict[str, str], List[str], List[str]]:
    """
    Extract confirmed biomarker values, preserving comparison operators (`<`, `>`),
    preferring top-level `report.units[k]` and falling back strictly to verified
    `confirmed_report_data.biomarkers[k].unit`. Never guesses units or assumes missing markers are normal.
    """
    display_vals = report.get("display_values") or {}
    raw_units = dict(report.get("units") or {})
    confirmed_data = report.get("confirmed_report_data") or {}
    confirmed_biomarkers = (
        confirmed_data.get("biomarkers")
        if isinstance(confirmed_data.get("biomarkers"), dict)
        else {}
    )

    biomarkers: Dict[str, Any] = {}
    units: Dict[str, str] = {}
    missing_unit_markers: List[str] = []
    missing_biomarkers: List[str] = []

    for key in BIOMARKER_KEYS:
        cm = confirmed_biomarkers.get(key) if isinstance(confirmed_biomarkers.get(key), dict) else {}
        disp = display_vals.get(key) or cm.get("display_value")
        raw = report.get(key) if report.get(key) is not None else cm.get("value")
        val = str(disp).strip() if (disp is not None and str(disp).strip()) else raw
        if val is None or val == "":
            missing_biomarkers.append(key)
            continue

        unit_val = str(raw_units.get(key) or cm.get("unit") or "").strip()
        if not unit_val:
            missing_unit_markers.append(key)
            continue

        biomarkers[key] = val
        units[key] = unit_val

    return biomarkers, units, missing_unit_markers, missing_biomarkers


def _determine_data_availability_and_reliability(
    symptom_avail: bool,
    dietary_avail: bool,
    blood_avail: bool,
) -> tuple[str, str]:
    if not symptom_avail and not dietary_avail:
        return "insufficient_data", "insufficient_for_prediction"
    if symptom_avail and dietary_avail and blood_avail:
        return "all_data_available", "multi_source_experimental_unvalidated"
    if symptom_avail and dietary_avail:
        return "symptoms_and_food_diary", "partial_or_observational_experimental"
    if symptom_avail and blood_avail:
        return "symptoms_and_blood_reports", "limited_data_experimental"
    if symptom_avail:
        return "symptoms_only", "limited_data_experimental"
    if dietary_avail and blood_avail:
        return "food_diary_and_blood_reports", "limited_data_experimental"
    return "food_diary_only", "limited_data_experimental"


def _aggregate_food_diary_observation(
    day_records: List[Dict[str, Any]],
    window_type: str,
    start_date: str,
    end_date: str,
    lookback_days: int,
) -> Tuple[Dict[str, Optional[float]], Dict[str, Any], Dict[str, Any], Dict[str, Any], Optional[str]]:
    """
    Compute ML dietary values, full macro availability, full 18-micronutrient availability,
    and day completeness across single-day or multi-day Food Diary records without ever
    silently averaging partial days into complete daily averages or fabricating missing nutrients.
    """
    non_empty_days = [
        d for d in day_records if int((d.get("summary") or {}).get("total_entries", 0) or 0) > 0
    ]
    recorded_dates = [d["date"] for d in non_empty_days]
    total_entries = sum(int((d.get("summary") or {}).get("total_entries", 0) or 0) for d in non_empty_days)

    complete_days: List[Dict[str, Any]] = []
    partial_days: List[Dict[str, Any]] = []
    meals_by_date: Dict[str, List[str]] = {}

    for d in non_empty_days:
        logged_meals = [
            m.get("meal")
            for m in (d.get("meals") or [])
            if m.get("meal") and len(m.get("items") or []) > 0
        ]
        meals_by_date[d["date"]] = logged_meals
        main_count = len([m for m in logged_meals if m in ("Breakfast", "Lunch", "Dinner")])
        if main_count >= 3:
            complete_days.append(d)
        else:
            partial_days.append(d)

    if len(non_empty_days) == 0:
        comp_status = "no_entries_logged"
        comp_warning = (
            f"No Food Diary entries logged for {end_date}"
            + (f" (or recent {lookback_days}-day window {start_date} to {end_date})" if lookback_days > 1 else "")
            + "; dietary intake is unavailable and never treated as zero."
        )
        obs = {
            "window_type": window_type,
            "start_date": start_date,
            "end_date": end_date,
            "lookback_days": lookback_days,
            "recorded_days_count": 0,
            "recorded_dates": [],
            "complete_days_dates": [],
            "partial_days_dates": [],
            "total_entries": 0,
            "logged_meals": [],
            "completeness_status": comp_status,
            "completeness_warning": comp_warning,
            "macro_availability": {},
            "micronutrient_availability": {},
        }
        return {}, obs, {}, {}, comp_warning

    # Select days used for ML feature aggregation:
    # In multi-day lookback, NEVER silently average partial days with complete days:
    # use strictly complete 3-main-meal days if at least 1 complete day exists!
    if lookback_days > 1 and len(complete_days) > 0:
        agg_days = complete_days
        agg_method = "mean_across_complete_days_excluding_partial"
        if len(partial_days) > 0:
            comp_status = "multi_day_mixed_complete_and_partial"
            comp_warning = (
                f"Multi-day window ({start_date} to {end_date}): {len(complete_days)} complete day(s) "
                f"averaged for intake ({[d['date'] for d in complete_days]}); {len(partial_days)} partial day(s) "
                f"({[d['date'] for d in partial_days]}) excluded from averaging to avoid underestimating daily intake."
            )
        else:
            comp_status = "multi_day_complete_days_recorded"
            comp_warning = None
    elif lookback_days > 1:
        # Multi-day lookback, but ALL logged days are partial (<3 main meals)
        agg_days = partial_days
        agg_method = "mean_across_partial_days_no_complete_day"
        comp_status = "multi_day_partial_only"
        comp_warning = (
            f"Multi-day window ({start_date} to {end_date}) contains {len(partial_days)} partial day(s) "
            f"with fewer than 3 main meals and 0 complete days; averaged values underrepresent full 24-hour intake."
        )
    else:
        # Single-day observation
        d0 = non_empty_days[0]
        logged_meals = meals_by_date.get(d0["date"], [])
        agg_days = [d0]
        agg_method = "single_day_total"
        if len(complete_days) >= 1:
            comp_status = "multi_meal_single_day_recorded"
            comp_warning = (
                f"Observation reflects a single day ({d0['date']}) with {total_entries} entries across "
                f"{logged_meals}; individual micronutrient gaps in source foods remain possible."
            )
        else:
            comp_status = "partial_day_intake"
            comp_warning = (
                f"Partial-day Food Diary observation on {d0['date']} "
                f"(logged_meals={logged_meals}, entries={total_entries}). Fewer than all 3 main meals "
                "(Breakfast, Lunch, Dinner) were logged; single-day totals may underrepresent daily intake."
            )

    # Aggregate ALL 7 macros + ALL 18 tracked micronutrients across `agg_days` distinguishing 0.0 from None
    macro_availability: Dict[str, Any] = {}
    micronutrient_availability: Dict[str, Any] = {}
    context_macros: Dict[str, Any] = {}
    context_micros: Dict[str, Any] = {}

    for m_key, m_label, m_unit in MACRO_SPECS:
        vals: List[float] = []
        statuses: List[str] = []
        for d in agg_days:
            s = d["summary"]
            macros_dict = s.get("macros") or {}
            if macros_dict and m_key in macros_dict:
                v = macros_dict[m_key].get("total")
                st = macros_dict[m_key].get("status")
            else:
                v = s.get(m_key)
                st = "available" if v is not None else "unavailable"
            if v is not None and st != "unavailable":
                vals.append(float(v))
                statuses.append(st or "available")

        if vals:
            avg_v = round(sum(vals) / len(vals), 2)
            st_final = "explicit_zero" if avg_v == 0.0 else (
                "partial" if any(x == "partial" for x in statuses) else "available"
            )
            macro_availability[m_key] = {"value": avg_v, "unit": m_unit, "status": st_final, "days_with_data": len(vals)}
            context_macros[m_key] = {"value": avg_v, "unit": m_unit, "status": st_final}
        else:
            macro_availability[m_key] = {"value": None, "unit": m_unit, "status": "unavailable", "days_with_data": 0}
            context_macros[m_key] = {"value": None, "unit": m_unit, "status": "unavailable"}

    for micro_key, micro_label, micro_unit in TRACKED_MICRONUTRIENTS:
        vals = []
        statuses = []
        for d in agg_days:
            micros = (d["summary"].get("micronutrients") or {}).get(micro_key) or {}
            v = micros.get("total")
            st = micros.get("status")
            if v is not None and st != "unavailable":
                vals.append(float(v))
                statuses.append(st or "available")

        if vals:
            avg_v = round(sum(vals) / len(vals), 2)
            st_final = "explicit_zero" if avg_v == 0.0 else (
                "partial" if any(x == "partial" for x in statuses) else "available"
            )
            micronutrient_availability[micro_key] = {
                "label": micro_label,
                "value": avg_v,
                "unit": micro_unit,
                "status": st_final,
                "days_with_data": len(vals),
            }
            context_micros[micro_key] = {"label": micro_label, "value": avg_v, "unit": micro_unit, "status": st_final}
        else:
            micronutrient_availability[micro_key] = {
                "label": micro_label,
                "value": None,
                "unit": micro_unit,
                "status": "unavailable",
                "days_with_data": 0,
            }
            context_micros[micro_key] = {"label": micro_label, "value": None, "unit": micro_unit, "status": "unavailable"}

    ml_dietary: Dict[str, Optional[float]] = {
        "calories": macro_availability["calories"]["value"],
        "protein_g": macro_availability["protein"]["value"],
        "iron_mg": micronutrient_availability["iron"]["value"],
        "calcium_mg": micronutrient_availability["calcium"]["value"],
        "vitamin_d_iu": (
            round(micronutrient_availability["vitamin_d"]["value"] * 40.0, 2)
            if micronutrient_availability["vitamin_d"]["value"] is not None
            else None
        ),
        "vitamin_b12_mcg": micronutrient_availability["vitamin_b12"]["value"],
    }

    flat_logged_meals = sorted({m for ms in meals_by_date.values() for m in ms})
    obs = {
        "window_type": window_type,
        "start_date": start_date,
        "end_date": end_date,
        "lookback_days": lookback_days,
        "recorded_days_count": len(non_empty_days),
        "recorded_dates": recorded_dates,
        "complete_days_dates": [d["date"] for d in complete_days],
        "partial_days_dates": [d["date"] for d in partial_days],
        "aggregation_method": agg_method,
        "total_entries": total_entries,
        "logged_meals": flat_logged_meals,
        "meals_by_date": meals_by_date,
        "completeness_status": comp_status,
        "completeness_warning": comp_warning,
        "macro_availability": macro_availability,
        "micronutrient_availability": micronutrient_availability,
    }
    return ml_dietary, obs, context_macros, context_micros, comp_warning


class DeficiencyService:
    @staticmethod
    def assemble_features(
        payload: Dict[str, Any],
        user: AuthenticatedUser,
    ) -> Dict[str, Any]:
        """
        Collect available features and contextual attributes from Health Profile,
        Food Diary (single or multi-day lookback), Symptom Assessment, and overrides.
        """
        features: Dict[str, Any] = {col: None for col in FEATURE_COLUMNS}
        lineage: Dict[str, Dict[str, Any]] = {
            col: {
                "feature": col,
                "source_module": None,
                "original_value": None,
                "original_unit": MODEL_FEATURE_UNITS.get(col),
                "normalized_value": None,
                "model_unit": MODEL_FEATURE_UNITS.get(col),
                "availability_status": "missing",
                "imputed": True,
            }
            for col in FEATURE_COLUMNS
        }

        contextual_non_ml: Dict[str, Any] = {
            "health_profile": None,
            "food_diary_macros": {},
            "food_diary_micronutrients": {},
            "symptoms_qualitative": {},
        }

        sources: Dict[str, Any] = {
            "profile_loaded": False,
            "health_profile_available": False,
            "health_profile_context": None,
            "food_diary_loaded": False,
            "food_diary_available": False,
            "symptom_assessment_loaded": False,
            "symptom_assessment_available": False,
            "blood_report_available": False,
            "diary_date": payload.get("diary_date"),
            "lookback_days": int(payload.get("lookback_days") or 1),
            "food_diary_observation": None,
            "symptom_observation": None,
            "blood_report_observation": None,
            "priority_order": "explicit_override > saved_user_module > training_median_imputation",
        }

        if payload.get("use_saved_data", True):
            # ------------------------------------------------------------------
            # 1. Health Profile (full context preserved; only age & binary sex in ML)
            # ------------------------------------------------------------------
            try:
                profile = HealthService.get_profile(user)
                if profile:
                    usable_age = (
                        float(profile["age"])
                        if profile.get("age") is not None
                        else _compute_age_from_dob(profile.get("dob"))
                    )
                    gender_raw = str(profile.get("gender") or "").strip()
                    gender_low = gender_raw.lower()

                    has_usable_profile = any(
                        v is not None and v != "" and v != []
                        for v in (
                            usable_age,
                            gender_raw or None,
                            profile.get("height"),
                            profile.get("weight"),
                            profile.get("dietary_preference"),
                            profile.get("health_goal"),
                            profile.get("activity_level"),
                            profile.get("medical_conditions"),
                            profile.get("health_concerns"),
                        )
                    )
                    if has_usable_profile:
                        sources["profile_loaded"] = True
                        sources["health_profile_available"] = True
                        hp_ctx = {
                            "age": int(usable_age) if usable_age is not None else None,
                            "dob": profile.get("dob"),
                            "gender": gender_raw or None,
                            "height_cm": profile.get("height"),
                            "weight_kg": profile.get("weight"),
                            "bmi": profile.get("bmi"),
                            "bmi_category": profile.get("bmi_category"),
                            "dietary_preference": profile.get("dietary_preference"),
                            "health_goal": profile.get("health_goal"),
                            "activity_level": profile.get("activity_level"),
                            "medical_conditions": profile.get("medical_conditions") or [],
                            "health_concerns": profile.get("health_concerns") or [],
                            "allergies": profile.get("food_allergies") or profile.get("allergies") or [],
                            "other_allergy": profile.get("other_allergy"),
                            "restrictions": profile.get("food_restrictions") or profile.get("restrictions") or [],
                            "other_restriction": profile.get("other_restriction"),
                            "additional_information": profile.get("additional_information"),
                            "onboarding_completed": bool(profile.get("onboarding_completed", False)),
                        }
                        sources["health_profile_context"] = hp_ctx
                        contextual_non_ml["health_profile"] = {
                            k: v for k, v in hp_ctx.items() if k not in ("age", "gender")
                        }

                        if usable_age is not None:
                            features["age"] = usable_age
                            age_src = "dob" if profile.get("age") is None else "age"
                            lineage["age"].update(
                                {
                                    "source_module": "health_profile",
                                    "original_value": profile.get(age_src),
                                    "original_unit": "YYYY-MM-DD" if age_src == "dob" else "years",
                                    "normalized_value": usable_age,
                                    "availability_status": "available",
                                    "imputed": False,
                                }
                            )

                        if gender_low == "female":
                            features["gender_female"] = 1.0
                            lineage["gender_female"].update(
                                {
                                    "source_module": "health_profile",
                                    "original_value": gender_raw,
                                    "original_unit": "text",
                                    "normalized_value": 1.0,
                                    "availability_status": "available",
                                    "imputed": False,
                                }
                            )
                        elif gender_low == "male":
                            features["gender_female"] = 0.0
                            lineage["gender_female"].update(
                                {
                                    "source_module": "health_profile",
                                    "original_value": gender_raw,
                                    "original_unit": "text",
                                    "normalized_value": 0.0,
                                    "availability_status": "available",
                                    "imputed": False,
                                }
                            )
                        elif gender_raw:
                            sources["gender_note"] = (
                                f"Profile gender '{gender_raw}' does not map to the binary training column; "
                                "gender_female remains missing (imputed in ML prior) while Bayesian updating "
                                "applies sex-neutral borderline bounds."
                            )
                            lineage["gender_female"]["availability_status"] = "non_binary_or_unmapped"
                            lineage["gender_female"]["original_value"] = gender_raw
            except HTTPException:
                raise
            except Exception as exc:
                logger.warning(f"[Deficiency] Health Profile fetch degraded for user {user.id}: {exc}")

            # ------------------------------------------------------------------
            # 2. Food Diary (single-day or multi-day lookback)
            # ------------------------------------------------------------------
            try:
                diary_date = payload.get("diary_date")
                lookback_days = int(payload.get("lookback_days") or 1)
                if lookback_days <= 1:
                    diary = NutritionService.get_food_diary(user, date_str=diary_date)
                    obs_date = (diary or {}).get("date") or diary_date or datetime.now(timezone.utc).date().isoformat()
                    day_records = [
                        {
                            "date": obs_date,
                            "meals": (diary or {}).get("meals") or [],
                            "summary": (diary or {}).get("summary") or {},
                        }
                    ]
                    win_type, start_dt_str, end_dt_str = "single_day", obs_date, obs_date
                else:
                    rng = NutritionService.get_food_diary_range(
                        user, end_date_str=diary_date, lookback_days=lookback_days
                    )
                    day_records = rng.get("daily_records") or []
                    win_type = "multi_day"
                    start_dt_str = rng.get("start_date")
                    end_dt_str = rng.get("end_date")
                    sources["diary_date"] = end_dt_str

                ml_diet, obs, ctx_macros, ctx_micros, _ = _aggregate_food_diary_observation(
                    day_records=day_records,
                    window_type=win_type,
                    start_date=str(start_dt_str),
                    end_date=str(end_dt_str),
                    lookback_days=lookback_days,
                )
                sources["diary_date"] = end_dt_str
                sources["food_diary_observation"] = obs
                contextual_non_ml["food_diary_macros"] = {
                    k: v for k, v in ctx_macros.items() if k not in ("calories", "protein")
                }
                contextual_non_ml["food_diary_micronutrients"] = {
                    k: v for k, v in ctx_micros.items() if k not in ("iron", "calcium", "vitamin_d", "vitamin_b12")
                }

                if obs.get("total_entries", 0) > 0:
                    sources["food_diary_loaded"] = True
                    sources["food_diary_available"] = True
                    unit_src_map = {
                        "calories": ("calories", "kcal"),
                        "protein_g": ("protein", "g"),
                        "iron_mg": ("iron", "mg"),
                        "calcium_mg": ("calcium", "mg"),
                        "vitamin_d_iu": ("vitamin_d", "mcg"),
                        "vitamin_b12_mcg": ("vitamin_b12", "mcg"),
                    }
                    for feat_key, (src_key, orig_unit) in unit_src_map.items():
                        val = ml_diet.get(feat_key)
                        if feat_key in ("calories", "protein_g"):
                            src_info = (obs.get("macro_availability") or {}).get(src_key) or {}
                        else:
                            src_info = (obs.get("micronutrient_availability") or {}).get(src_key) or {}

                        if val is None or src_info.get("status") == "unavailable":
                            lineage[feat_key]["availability_status"] = "unavailable_in_logged_foods"
                            continue

                        orig_val = src_info.get("value")
                        features[feat_key] = float(val)
                        lineage[feat_key].update(
                            {
                                "source_module": "food_diary",
                                "original_value": orig_val,
                                "original_unit": orig_unit,
                                "normalized_value": float(val),
                                "availability_status": "explicit_zero" if float(val) == 0.0 else (
                                    "partial_in_logged_foods" if src_info.get("status") == "partial" else "available"
                                ),
                                "imputed": False,
                            }
                        )
            except HTTPException:
                raise
            except Exception as exc:
                logger.warning(f"[Deficiency] Food Diary fetch degraded for user {user.id}: {exc}")

            # ------------------------------------------------------------------
            # 3. Symptom Assessment (duration excluded from severity max())
            # ------------------------------------------------------------------
            try:
                assessments = SymptomService.get_assessments(user)
                if assessments:
                    latest = assessments[0]
                    sources["symptom_assessment_loaded"] = True
                    answered_symptoms: List[str] = []
                    unanswered_symptoms: List[str] = []
                    duration_context: Dict[str, Any] = {}
                    text_context: Dict[str, Any] = {}

                    legacy_by_cat: Dict[str, List[Dict[str, Any]]] = {}
                    for item in latest.get("symptoms") or []:
                        if isinstance(item, dict) and item.get("category"):
                            legacy_by_cat.setdefault(str(item["category"]), []).append(item)

                    if latest.get("no_symptoms_reported"):
                        sources["symptom_assessment_available"] = True
                        for sc in sorted(SYMPTOM_FEATURE_SET):
                            features[sc] = 0.0
                            answered_symptoms.append(sc)
                            lineage[sc].update(
                                {
                                    "source_module": "symptom_assessment",
                                    "original_value": "no_symptoms_reported",
                                    "original_unit": "user_confirmation",
                                    "normalized_value": 0.0,
                                    "availability_status": "explicit_zero",
                                    "imputed": False,
                                }
                            )
                    else:
                        selected = set(latest.get("selected_categories") or [])
                        mapping = [
                            ("fatigue", "fatigue_responses", "fatigue_score"),
                            ("hair_loss", "hair_loss_responses", "hair_loss_score"),
                            ("skin_condition", "skin_condition_responses", "skin_issues_score"),
                            ("muscle_weakness", "muscle_weakness_responses", "muscle_weakness_score"),
                            ("mood", "mood_responses", "mood_changes_score"),
                        ]
                        for cat_id, bucket_key, feat_key in mapping:
                            is_sel = cat_id in selected
                            val, avail_stat, extra = _score_symptom_bucket(
                                latest.get(bucket_key),
                                is_sel,
                                legacy_items=legacy_by_cat.get(cat_id),
                            )
                            duration_context.update(extra.get("duration_responses") or {})
                            text_context.update(extra.get("text_responses") or {})

                            if val is not None:
                                features[feat_key] = val
                                answered_symptoms.append(feat_key)
                                lineage[feat_key].update(
                                    {
                                        "source_module": "symptom_assessment",
                                        "original_value": latest.get(bucket_key),
                                        "original_unit": "frequency_severity",
                                        "normalized_value": val,
                                        "availability_status": avail_stat,
                                        "imputed": False,
                                    }
                                )
                            else:
                                unanswered_symptoms.append(feat_key)
                                lineage[feat_key]["availability_status"] = avail_stat

                        sources["symptom_assessment_available"] = len(answered_symptoms) > 0

                    other_sym = latest.get("other_symptoms") or {}
                    notes_txt = (latest.get("additional_notes") or "").strip()
                    qualitative = {
                        "duration_context": duration_context,
                        "skin_text_concerns": text_context,
                        "other_symptoms": other_sym,
                        "additional_notes": notes_txt,
                    }
                    contextual_non_ml["symptoms_qualitative"] = qualitative

                    sources["symptom_observation"] = {
                        "assessment_id": latest.get("id"),
                        "assessment_date": latest.get("assessment_date"),
                        "no_symptoms_reported": bool(latest.get("no_symptoms_reported", False)),
                        "selected_categories": latest.get("selected_categories") or [],
                        "answered_symptom_features": answered_symptoms,
                        "unanswered_symptom_features": unanswered_symptoms,
                        "duration_context": duration_context,
                        "qualitative_context": qualitative,
                    }
            except HTTPException:
                raise
            except Exception as exc:
                logger.warning(f"[Deficiency] Symptom Assessment fetch degraded for user {user.id}: {exc}")

        # ------------------------------------------------------------------
        # 4. Explicit request overrides (strictly validated; override > saved)
        # ------------------------------------------------------------------
        overridden: List[str] = []
        for col in FEATURE_COLUMNS:
            raw_ov = payload.get(col)
            if raw_ov is None or raw_ov == "":
                continue
            try:
                num_ov = float(raw_ov)
            except (TypeError, ValueError) as exc:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"Feature '{col}' must be numeric.",
                ) from exc
            lo, hi = FEATURE_BOUNDS[col]
            if num_ov < lo or num_ov > hi:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"Feature '{col}' value {num_ov} is out of valid range [{lo}, {hi}].",
                )
            features[col] = num_ov
            overridden.append(col)
            lineage[col].update(
                {
                    "source_module": "explicit_override",
                    "original_value": raw_ov,
                    "original_unit": MODEL_FEATURE_UNITS.get(col),
                    "normalized_value": num_ov,
                    "availability_status": "explicit_zero" if num_ov == 0.0 else "available",
                    "imputed": False,
                }
            )
            if col in DIETARY_FEATURE_SET:
                sources["food_diary_available"] = True
            elif col in SYMPTOM_FEATURE_SET:
                sources["symptom_assessment_available"] = True
            elif col in ("age", "gender_female"):
                sources["health_profile_available"] = True

        sources["explicit_overrides"] = overridden
        sources["contextual_data_not_in_ml"] = contextual_non_ml

        try:
            bundle = get_loaded_bundle()
            medians = bundle.get("training_medians") or {}
        except Exception:
            medians = {}

        for col in FEATURE_COLUMNS:
            if lineage[col]["imputed"]:
                lineage[col]["source_module"] = "imputed_training_median"
                lineage[col]["normalized_value"] = medians.get(col)

        return {
            "features": features,
            "sources": sources,
            "feature_lineage": [lineage[c] for c in FEATURE_COLUMNS],
            "contextual_data_not_in_ml": contextual_non_ml,
        }

    @staticmethod
    def _inspect_blood_report_readiness(
        payload: Dict[str, Any], user: AuthenticatedUser
    ) -> Dict[str, Any]:
        """Inspect user's blood reports strictly enforcing processing_status == 'confirmed'."""
        applied_report_id: Optional[str] = payload.get("blood_report_id")
        if not payload.get("include_blood_evidence", True):
            return {
                "available": False,
                "report": None,
                "blood_report_id": None,
                "status_label": "not_requested",
                "skipped_reason": None,
                "missing_biomarkers": list(BIOMARKER_KEYS),
            }

        if applied_report_id:
            target_report = ReportService.get_report_by_id(applied_report_id, user)
            if not target_report:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Blood report '{applied_report_id}' not found.",
                )
            if target_report.get("processing_status") != "confirmed":
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=(
                        f"Blood report '{applied_report_id}' has status "
                        f"'{target_report.get('processing_status')}'. Only user-confirmed "
                        "blood reports ('processing_status == confirmed') may be used for Bayesian updating."
                    ),
                )
            biomarkers, units, missing_units, missing_markers = _extract_blood_biomarkers_from_report(
                target_report
            )
            confirmed_at = (target_report.get("confirmed_report_data") or {}).get("confirmed_at")
            if not biomarkers:
                return {
                    "available": False,
                    "report": target_report,
                    "blood_report_id": applied_report_id,
                    "report_date": target_report.get("report_date"),
                    "laboratory_name": target_report.get("laboratory_name"),
                    "confirmed_at": confirmed_at,
                    "missing_biomarkers": missing_markers,
                    "missing_units": missing_units,
                    "status_label": "confirmed_without_usable_biomarkers",
                    "skipped_reason": (
                        f"Confirmed blood report omitted laboratory units for {', '.join(missing_units)}."
                        if missing_units
                        else "Confirmed blood report contains no supported biomarkers."
                    ),
                }
            return {
                "available": True,
                "report": target_report,
                "blood_report_id": applied_report_id,
                "report_date": target_report.get("report_date"),
                "laboratory_name": target_report.get("laboratory_name"),
                "confirmed_at": confirmed_at,
                "biomarkers": biomarkers,
                "units": units,
                "missing_units": missing_units,
                "missing_biomarkers": missing_markers,
                "status_label": "confirmed_available",
                "skipped_reason": None,
            }

        try:
            reports = ReportService.get_reports(user)
        except HTTPException:
            raise
        except Exception as exc:
            logger.warning(f"[Deficiency] Blood report check degraded for user {user.id}: {exc}")
            reports = []

        confirmed = [r for r in reports if r.get("processing_status") == "confirmed"]
        for cand in confirmed:
            biomarkers, units, missing_units, missing_markers = _extract_blood_biomarkers_from_report(cand)
            if biomarkers:
                return {
                    "available": True,
                    "report": cand,
                    "blood_report_id": cand.get("id"),
                    "report_date": cand.get("report_date"),
                    "laboratory_name": cand.get("laboratory_name"),
                    "confirmed_at": (cand.get("confirmed_report_data") or {}).get("confirmed_at"),
                    "biomarkers": biomarkers,
                    "units": units,
                    "missing_units": missing_units,
                    "missing_biomarkers": missing_markers,
                    "status_label": "confirmed_available",
                    "skipped_reason": None,
                }

        if confirmed:
            return {
                "available": False,
                "report": confirmed[0],
                "blood_report_id": None,
                "report_date": confirmed[0].get("report_date"),
                "laboratory_name": confirmed[0].get("laboratory_name"),
                "missing_biomarkers": list(BIOMARKER_KEYS),
                "status_label": "confirmed_without_usable_biomarkers",
                "skipped_reason": "Confirmed blood report contains no biomarkers with explicit laboratory units.",
            }
        if reports:
            return {
                "available": False,
                "report": None,
                "blood_report_id": None,
                "missing_biomarkers": list(BIOMARKER_KEYS),
                "status_label": "unconfirmed_only",
                "skipped_reason": (
                    "Found unconfirmed blood report drafts only; skipping Bayesian updating "
                    "until user confirms biomarker values."
                ),
            }
        return {
            "available": False,
            "report": None,
            "blood_report_id": None,
            "missing_biomarkers": list(BIOMARKER_KEYS),
            "status_label": "not_provided",
            "skipped_reason": None,
        }

    @staticmethod
    def get_data_readiness(
        user: AuthenticatedUser,
        diary_date: Optional[str] = None,
        lookback_days: int = 1,
    ) -> Dict[str, Any]:
        """Non-mutating pre-flight readiness check across all 4 user modules."""
        assembled = DeficiencyService.assemble_features(
            {"use_saved_data": True, "diary_date": diary_date, "lookback_days": lookback_days},
            user,
        )
        blood_info = DeficiencyService._inspect_blood_report_readiness(
            {"include_blood_evidence": True}, user
        )
        sources = assembled["sources"]
        data_avail, reliability = _determine_data_availability_and_reliability(
            symptom_avail=bool(sources["symptom_assessment_available"]),
            dietary_avail=bool(sources["food_diary_available"]),
            blood_avail=bool(blood_info["available"]),
        )
        missing_sources = [
            name
            for name, avail in (
                ("health_profile", sources["health_profile_available"]),
                ("food_diary", sources["food_diary_available"]),
                ("symptom_assessment", sources["symptom_assessment_available"]),
                ("blood_reports", blood_info["available"]),
            )
            if not avail
        ]
        return {
            "user_id": user.id,
            "can_run_prediction": data_avail != "insufficient_data",
            "data_availability": data_avail,
            "prediction_reliability": reliability,
            "health_profile_available": bool(sources["health_profile_available"]),
            "dietary_data_available": bool(sources["food_diary_available"]),
            "symptom_data_available": bool(sources["symptom_assessment_available"]),
            "blood_report_available": bool(blood_info["available"]),
            "missing_data_sources": missing_sources,
            "blood_report_status": blood_info["status_label"],
            "blood_report_note": blood_info["skipped_reason"],
            "blood_report_observation": {
                "status": blood_info["status_label"],
                "blood_report_id": blood_info.get("blood_report_id"),
                "report_date": blood_info.get("report_date"),
                "laboratory_name": blood_info.get("laboratory_name"),
                "missing_biomarkers": blood_info.get("missing_biomarkers", []),
            },
            "food_diary_observation": sources.get("food_diary_observation"),
            "symptom_observation": sources.get("symptom_observation"),
            "health_profile_context": sources.get("health_profile_context"),
        }

    @staticmethod
    def predict_for_user(payload: Dict[str, Any], user: AuthenticatedUser) -> Dict[str, Any]:
        assembled = DeficiencyService.assemble_features(payload, user)
        features = assembled["features"]
        sources = assembled["sources"]
        feature_lineage = assembled["feature_lineage"]
        contextual_non_ml = assembled["contextual_data_not_in_ml"]

        blood_info = DeficiencyService._inspect_blood_report_readiness(payload, user)
        sources["blood_report_available"] = bool(blood_info["available"])
        sources["blood_report_observation"] = {
            "status": blood_info["status_label"],
            "blood_report_id": blood_info.get("blood_report_id"),
            "report_date": blood_info.get("report_date"),
            "laboratory_name": blood_info.get("laboratory_name"),
            "confirmed_at": blood_info.get("confirmed_at"),
            "available_biomarkers": list((blood_info.get("biomarkers") or {}).keys()),
            "missing_biomarkers": blood_info.get("missing_biomarkers", []),
            "missing_unit_biomarkers": blood_info.get("missing_units", []),
            "skipped_reason": blood_info.get("skipped_reason"),
        }
        if blood_info.get("skipped_reason"):
            sources["blood_evidence_skipped_reason"] = blood_info["skipped_reason"]

        profile_avail = bool(sources["health_profile_available"])
        dietary_avail = bool(sources["food_diary_available"])
        symptom_avail = bool(sources["symptom_assessment_available"])
        blood_avail = bool(blood_info["available"])

        missing_data_sources = [
            name
            for name, avail in (
                ("health_profile", profile_avail),
                ("food_diary", dietary_avail),
                ("symptom_assessment", symptom_avail),
                ("blood_reports", blood_avail),
            )
            if not avail
        ]
        sources["missing_data_sources"] = missing_data_sources

        data_availability, prediction_reliability = _determine_data_availability_and_reliability(
            symptom_avail=symptom_avail,
            dietary_avail=dietary_avail,
            blood_avail=blood_avail,
        )

        # Insufficient information -> HTTP 422
        if data_availability == "insufficient_data":
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "message": (
                        "Insufficient usable health information to compute a deficiency risk estimate. "
                        "Please complete at least a Symptom Assessment or log Food Diary entries first."
                    ),
                    "data_availability": "insufficient_data",
                    "prediction_reliability": "insufficient_for_prediction",
                    "missing_data_sources": missing_data_sources,
                    "required_information": [
                        "Completed Symptom Assessment (or confirmed symptom responses)",
                        "Or logged Food Diary entries for nutritional intake",
                    ],
                },
            )

        try:
            pred_result = predict_deficiency_risks(features)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))

        shap_result: Dict[str, Any] = {}
        if payload.get("include_shap", True):
            shap_result = explain_prediction(features, top_k=5)

        bayesian_result: Dict[str, Any] = {}
        applied_report_id: Optional[str] = blood_info.get("blood_report_id")

        if blood_info["available"]:
            bayesian_result = update_predictions_with_blood_evidence(
                prior_predictions=pred_result["predictions"],
                blood_biomarkers=blood_info["biomarkers"],
                units=blood_info["units"],
                gender_female=features.get("gender_female"),
            )
            bayesian_result["blood_report_id"] = applied_report_id
            bayesian_result["report_date"] = blood_info.get("report_date")
            bayesian_result["laboratory_name"] = blood_info.get("laboratory_name")
            if blood_info.get("missing_units"):
                bayesian_result["skipped_missing_unit_biomarkers"] = blood_info["missing_units"]
            if blood_info.get("missing_biomarkers"):
                bayesian_result["missing_biomarkers"] = blood_info["missing_biomarkers"]
            sources["blood_report_id"] = applied_report_id

        # Comprehensive vs Limited Data Analysis mode classification
        missing_features = list(pred_result.get("imputed_features") or [])
        all_four_present = profile_avail and dietary_avail and symptom_avail and blood_avail
        fd_obs = sources.get("food_diary_observation") or {}
        fd_has_complete_day = len(fd_obs.get("complete_days_dates") or []) > 0
        micros_all_present = all(
            f not in missing_features
            for f in ("calories", "protein_g", "iron_mg", "calcium_mg", "vitamin_d_iu", "vitamin_b12_mcg")
        )
        analysis_mode = (
            "comprehensive_data_analysis"
            if (all_four_present and micros_all_present and (fd_has_complete_day or len(missing_features) == 0))
            else "limited_data_analysis"
        )

        combined_warnings = list(pred_result.get("warnings") or [])
        if data_availability == "symptoms_only":
            combined_warnings.insert(
                0,
                "Symptoms-only analysis: Food Diary and Blood Reports were unavailable. "
                "Dietary intake features were median-imputed and do NOT represent actual food intake; "
                "this model is not a validated symptom-only diagnostic model.",
            )
        elif not dietary_avail:
            combined_warnings.insert(
                0,
                "Food Diary unavailable: Dietary intake features were median-imputed from training averages "
                "and do not reflect your actual diet.",
            )
        elif not micros_all_present:
            missing_diet_micros = [f for f in sorted(DIETARY_FEATURE_SET) if f in missing_features]
            combined_warnings.append(
                f"Incomplete Food Diary nutrients: {', '.join(missing_diet_micros)} unavailable in logged entries "
                "and median-imputed (note: missing Food Diary micronutrients in Supabase require the additive food_diary migration)."
            )

        if not symptom_avail:
            combined_warnings.append(
                "Symptom Assessment unavailable: Symptom severity features were median-imputed rather than treated as symptom-free."
            )
        if not profile_avail:
            combined_warnings.append(
                "Health Profile demographics missing or incomplete: Age/gender features fell back to training medians."
            )
        if not blood_avail and not blood_info.get("skipped_reason"):
            combined_warnings.append(
                "No confirmed Blood Report attached: Predictions reflect dietary/symptom ML baseline without laboratory evidence."
            )
        elif blood_avail and blood_info.get("missing_biomarkers"):
            combined_warnings.append(
                f"Confirmed Blood Report did not include: {', '.join(blood_info['missing_biomarkers'])}; "
                "missing lab biomarkers are not treated as normal."
            )

        if fd_obs.get("completeness_warning") and dietary_avail:
            combined_warnings.append(fd_obs["completeness_warning"])
        if sources.get("blood_evidence_skipped_reason"):
            combined_warnings.append(sources["blood_evidence_skipped_reason"])
        if sources.get("gender_note"):
            combined_warnings.append(sources["gender_note"])

        seen_w = set()
        dedup_warnings: List[str] = []
        for w in combined_warnings:
            if w and w not in seen_w:
                seen_w.add(w)
                dedup_warnings.append(w)

        observation_metadata = {
            "analysis_mode": analysis_mode,
            "data_availability": data_availability,
            "prediction_reliability": prediction_reliability,
            "food_diary": fd_obs,
            "symptom_assessment": sources.get("symptom_observation"),
            "blood_report": sources.get("blood_report_observation"),
            "feature_lineage": feature_lineage,
        }
        sources["observation_metadata"] = observation_metadata

        enriched_summary = {
            **pred_result.get("summary", {}),
            "analysis_mode": analysis_mode,
            "data_availability": data_availability,
            "prediction_reliability": prediction_reliability,
            "health_profile_available": profile_avail,
            "dietary_data_available": dietary_avail,
            "symptom_data_available": symptom_avail,
            "blood_report_available": blood_avail,
            "missing_data_sources": missing_data_sources,
            "missing_features": missing_features,
            "observation_metadata": observation_metadata,
            "contextual_data_not_in_ml": contextual_non_ml,
        }

        shap_metadata = (
            {
                "baseline_type": shap_result.get("baseline_type"),
                "is_causal_evidence": shap_result.get("is_causal_evidence"),
                "disclaimer": shap_result.get("disclaimer"),
            }
            if shap_result
            else {}
        )

        response_data: Dict[str, Any] = {
            **pred_result,
            "analysis_mode": analysis_mode,
            "summary": enriched_summary,
            "data_availability": data_availability,
            "prediction_reliability": prediction_reliability,
            "health_profile_available": profile_avail,
            "dietary_data_available": dietary_avail,
            "symptom_data_available": symptom_avail,
            "blood_report_available": blood_avail,
            "missing_data_sources": missing_data_sources,
            "missing_features": missing_features,
            "observation_metadata": observation_metadata,
            "contextual_data_not_in_ml": contextual_non_ml,
            "warnings": dedup_warnings,
            "user_id": user.id,
            "data_sources": sources,
            "shap_explanations": shap_result.get("explanations", {}),
            "shap_metadata": shap_metadata,
            "bayesian_updates": bayesian_result,
            "blood_report_id": applied_report_id,
            "persisted": False,
        }

        if payload.get("save_result", True):
            now_iso = datetime.now(timezone.utc).isoformat()
            supabase = get_authed_supabase_client(user.access_token)
            db_payload = {
                "user_id": user.id,
                "model_version": pred_result["model_version"],
                "result_type": pred_result["result_type"],
                "clinical_validity": pred_result.get("clinical_validity", "unvalidated_experimental_baseline"),
                "input_features": pred_result["feature_values_used"],
                "imputed_features": pred_result["imputed_features"],
                "summary": enriched_summary,
                "warnings": dedup_warnings,
                "predictions": pred_result["predictions"],
                "shap_explanations": shap_result.get("explanations", {}),
                "shap_metadata": shap_metadata,
                "bayesian_updates": bayesian_result,
                "blood_report_id": applied_report_id,
                "data_sources": sources,
                "created_at": now_iso,
                "updated_at": now_iso,
            }
            try:
                res = supabase.from_("deficiency_predictions").insert([db_payload]).execute()
                if res.data and len(res.data) > 0:
                    saved = _format_prediction_row(res.data[0])
                    response_data["id"] = saved["id"]
                    response_data["created_at"] = saved["created_at"]
                    response_data["updated_at"] = saved["updated_at"]
                    response_data["persisted"] = True
            except Exception as exc:
                _raise_db_error(exc, user.id, "save")

        return response_data

    @staticmethod
    def list_results(user: AuthenticatedUser) -> List[Dict[str, Any]]:
        supabase = get_authed_supabase_client(user.access_token)
        try:
            res = (
                supabase.from_("deficiency_predictions")
                .select("*")
                .eq("user_id", user.id)
                .order("created_at", desc=True)
                .execute()
            )
            return [_format_prediction_row(r) for r in (res.data or [])]
        except Exception as exc:
            _raise_db_error(exc, user.id, "list")
            return []

    @staticmethod
    def get_result_by_id(result_id: str, user: AuthenticatedUser) -> Dict[str, Any]:
        supabase = get_authed_supabase_client(user.access_token)
        try:
            res = (
                supabase.from_("deficiency_predictions")
                .select("*")
                .eq("id", result_id)
                .eq("user_id", user.id)
                .limit(1)
                .execute()
            )
            if not res.data:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Deficiency prediction '{result_id}' not found.",
                )
            return _format_prediction_row(res.data[0])
        except HTTPException:
            raise
        except Exception as exc:
            _raise_db_error(exc, user.id, "fetch")
            raise

    @staticmethod
    def get_explanations(result_id: str, user: AuthenticatedUser) -> Dict[str, Any]:
        record = DeficiencyService.get_result_by_id(result_id, user)
        explanations = record.get("shap_explanations") or {}
        shap_meta = record.get("shap_metadata") or {}
        if not explanations and record.get("input_features"):
            computed = explain_prediction(record["input_features"], top_k=5)
            explanations = computed.get("explanations", {})
            shap_meta = {
                "baseline_type": computed.get("baseline_type"),
                "is_causal_evidence": computed.get("is_causal_evidence"),
                "disclaimer": computed.get("disclaimer"),
            }
        return {
            "prediction_id": record["id"],
            "model_version": record["model_version"],
            "result_type": record["result_type"],
            "shap_metadata": shap_meta,
            "explanations": explanations,
        }

    @staticmethod
    def update_with_blood_evidence(
        payload: Dict[str, Any], user: AuthenticatedUser
    ) -> Dict[str, Any]:
        prediction_id = payload.get("prediction_id")
        blood_report_id = payload.get("blood_report_id")

        if prediction_id:
            record = DeficiencyService.get_result_by_id(prediction_id, user)
            prior_predictions = record["predictions"]
            existing_blood_id = record.get("blood_report_id")
            if payload.get("gender_female") is not None:
                gender_female = payload.get("gender_female")
            elif "gender_female" in (record.get("imputed_features") or []):
                gender_female = None
            else:
                gender_female = record.get("input_features", {}).get("gender_female")
        else:
            saved = DeficiencyService.list_results(user)
            if not saved:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="No saved deficiency prediction found. Run /api/deficiency/predict first or specify prediction_id.",
                )
            record = saved[0]
            prediction_id = record["id"]
            prior_predictions = record["predictions"]
            existing_blood_id = record.get("blood_report_id")
            if payload.get("gender_female") is not None:
                gender_female = payload.get("gender_female")
            elif "gender_female" in (record.get("imputed_features") or []):
                gender_female = None
            else:
                gender_female = record.get("input_features", {}).get("gender_female")

        biomarkers: Dict[str, Any] = dict(payload.get("biomarkers") or {})
        units: Dict[str, str] = dict(payload.get("units") or {})
        persisted_blood_report_id: Optional[str] = (
            blood_report_id if blood_report_id is not None else existing_blood_id
        )
        rep_meta: Dict[str, Any] = {}

        if blood_report_id:
            if existing_blood_id == blood_report_id and not biomarkers:
                return {
                    "prediction_id": prediction_id,
                    "blood_report_id": blood_report_id,
                    "already_applied": True,
                    "bayesian_updates": record.get("bayesian_updates") or {},
                }
            report = ReportService.get_report_by_id(blood_report_id, user)
            if not report:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Blood report '{blood_report_id}' not found.",
                )
            if report.get("processing_status") != "confirmed":
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=(
                        f"Blood report '{blood_report_id}' has status "
                        f"'{report.get('processing_status')}'. Only user-confirmed blood reports "
                        "('processing_status == confirmed') may be used for Bayesian updating."
                    ),
                )
            rep_markers, rep_units, missing_units, missing_markers = _extract_blood_biomarkers_from_report(
                report
            )
            rep_meta = {
                "report_date": report.get("report_date"),
                "laboratory_name": report.get("laboratory_name"),
                "missing_biomarkers": missing_markers,
            }
            for k, v in rep_markers.items():
                biomarkers.setdefault(k, v)
            for k, u in rep_units.items():
                units.setdefault(k, u)
            if not biomarkers and missing_units:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=(
                        f"Confirmed blood report '{blood_report_id}' is missing explicit laboratory "
                        f"units for: {', '.join(missing_units)}."
                    ),
                )

        if not biomarkers:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Provide confirmed blood_report_id or non-empty biomarkers with explicit units for Bayesian updating.",
            )

        try:
            bayesian_res = update_predictions_with_blood_evidence(
                prior_predictions=prior_predictions,
                blood_biomarkers=biomarkers,
                units=units,
                gender_female=gender_female,
            )
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

        bayesian_res["blood_report_id"] = persisted_blood_report_id
        if rep_meta.get("report_date"):
            bayesian_res["report_date"] = rep_meta["report_date"]
        if rep_meta.get("laboratory_name"):
            bayesian_res["laboratory_name"] = rep_meta["laboratory_name"]
        if rep_meta.get("missing_biomarkers"):
            bayesian_res["missing_biomarkers"] = rep_meta["missing_biomarkers"]

        persisted = False

        if payload.get("save_result", True) and prediction_id:
            now_iso = datetime.now(timezone.utc).isoformat()
            supabase = get_authed_supabase_client(user.access_token)
            try:
                (
                    supabase.from_("deficiency_predictions")
                    .update(
                        {
                            "bayesian_updates": bayesian_res,
                            "blood_report_id": persisted_blood_report_id,
                            "updated_at": now_iso,
                        }
                    )
                    .eq("id", prediction_id)
                    .eq("user_id", user.id)
                    .execute()
                )
                persisted = True
            except Exception as exc:
                _raise_db_error(exc, user.id, "update")

        return {
            "prediction_id": prediction_id,
            "blood_report_id": persisted_blood_report_id,
            "persisted": persisted,
            "bayesian_updates": bayesian_res,
        }
