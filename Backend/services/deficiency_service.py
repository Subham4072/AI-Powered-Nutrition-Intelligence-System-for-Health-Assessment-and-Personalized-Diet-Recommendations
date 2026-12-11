"""
Deficiency Detection, SHAP Explainability & Bayesian Evidence FastAPI Service.

Coordinates:
1. Optional multi-source feature assembly from existing Supabase-backed services
   (`HealthService`, `NutritionService`, `SymptomService`, `ReportService`) plus
   optional explicit overrides, tracking full per-feature lineage and units.
2. Strict optional-input handling across Scenarios A–E:
   - Scenario A: Symptoms only (Food Diary unavailable -> median-imputed with warnings)
   - Scenario B: Symptoms + Food Diary (partial vs multi-meal day tracked; zero != missing)
   - Scenario C: Symptoms + Confirmed Blood Reports (dietary unavailable + Bayesian prior update)
   - Scenario D: All data available
   - Scenario E: Insufficient usable data -> HTTP 422 Unprocessable Entity (no fabricated analysis)
3. Multi-label Random Forest baseline inference + TreeSHAP attribution + experimental
   heuristic Bayesian blood-biomarker updating.
4. Row-level persistence strictly scoped by `user_id = current_user.id` in `public.deficiency_predictions`.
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
from services.health_service import HealthService
from services.nutrition_service import NutritionService
from services.report_service import ReportService
from services.supabase_service import get_authed_supabase_client
from services.symptom_service import SymptomService
from utils.auth_deps import AuthenticatedUser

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

SEVERITY_RESPONSE_SCORE = {
    "never": 0.0,
    "none": 0.0,
    "no": 0.0,
    "minimal": 1.0,
    "rarely": 1.0,
    "less than one week": 1.0,
    "mild": 1.0,
    "sometimes": 2.0,
    "moderate": 2.0,
    "1–4 weeks": 2.0,
    "1-4 weeks": 2.0,
    "slower growth": 2.0,
    "frequently": 3.0,
    "always": 3.0,
    "significant": 3.0,
    "severe": 3.0,
    "increased breakage": 3.0,
    "patchy thinning": 3.0,
    "1–3 months": 3.0,
    "1-3 months": 3.0,
    "more than 3 months": 3.0,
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
    bucket: Any, is_selected: bool
) -> Tuple[Optional[float], str]:
    """
    Score a structured symptom bucket without fabricating denials for unselected categories.

    Returns `(score, availability_status)`:
    - Unselected category without explicit answers -> `(None, "unselected_unanswered")`
    - Selected category with no answered questions -> `(None, "selected_but_unanswered")`
    - Answered with only "Never"/"None" -> `(0.0, "explicit_zero")`
    - Answered with severity -> `(max_score, "available")`
    """
    has_bucket_dict = isinstance(bucket, dict) and len(bucket) > 0
    if not is_selected and not has_bucket_dict:
        return None, "unselected_unanswered"
    if not has_bucket_dict:
        return None, "selected_but_unanswered"

    scores: List[float] = []
    for val in bucket.values():
        if isinstance(val, list):
            if val:
                scores.append(2.0)
        elif isinstance(val, str):
            norm = val.strip().lower()
            if norm in SEVERITY_RESPONSE_SCORE:
                scores.append(SEVERITY_RESPONSE_SCORE[norm])

    if not scores:
        return None, "selected_but_unanswered"
    max_val = float(max(scores))
    if max_val == 0.0:
        return 0.0, "explicit_zero"
    return max_val, "available"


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
) -> tuple[Dict[str, Any], Dict[str, str], List[str]]:
    display_vals = report.get("display_values") or {}
    raw_units = dict(report.get("units") or {})
    biomarkers: Dict[str, Any] = {}
    units: Dict[str, str] = {}
    missing_unit_markers: List[str] = []

    for key in ("hemoglobin", "vitamin_d", "vitamin_b12", "serum_iron", "calcium"):
        disp = display_vals.get(key)
        raw = report.get(key)
        val = str(disp).strip() if (disp is not None and str(disp).strip()) else raw
        if val is None:
            continue
        unit_val = str(raw_units.get(key) or "").strip()
        if not unit_val:
            missing_unit_markers.append(key)
            continue
        biomarkers[key] = val
        units[key] = unit_val

    return biomarkers, units, missing_unit_markers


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


class DeficiencyService:
    @staticmethod
    def assemble_features(
        payload: Dict[str, Any],
        user: AuthenticatedUser,
    ) -> Dict[str, Any]:
        """
        Collect available features from Health Profile, Food Diary, Symptom Assessment,
        and explicit overrides with strict lineage, unit, and optionality tracking.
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
            "food_diary_observation": None,
            "symptom_observation": None,
            "blood_report_observation": None,
            "priority_order": "explicit_override > saved_user_module > training_median_imputation",
        }

        if payload.get("use_saved_data", True):
            # ------------------------------------------------------------------
            # 1. Health Profile (age / dob, gender, demographic context)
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
                        v is not None and v != ""
                        for v in (
                            usable_age,
                            gender_raw or None,
                            profile.get("height"),
                            profile.get("weight"),
                            profile.get("dietary_preference"),
                        )
                    )
                    if has_usable_profile:
                        sources["profile_loaded"] = True
                        sources["health_profile_available"] = True
                        sources["health_profile_context"] = {
                            "age": int(usable_age) if usable_age is not None else None,
                            "dob": profile.get("dob"),
                            "gender": gender_raw or None,
                            "height_cm": profile.get("height"),
                            "weight_kg": profile.get("weight"),
                            "bmi": profile.get("bmi"),
                            "dietary_preference": profile.get("dietary_preference"),
                            "health_goal": profile.get("health_goal"),
                            "activity_level": profile.get("activity_level"),
                            "health_concerns": profile.get("health_concerns") or [],
                            "onboarding_completed": bool(profile.get("onboarding_completed", False)),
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
            # 2. Food Diary (optional; zero intake never fabricated from empty diary)
            # ------------------------------------------------------------------
            try:
                diary_date = payload.get("diary_date")
                diary = NutritionService.get_food_diary(user, date_str=diary_date)
                summary = (diary or {}).get("summary") or {}
                obs_date = (diary or {}).get("date") or diary_date
                sources["diary_date"] = obs_date
                total_entries = int(summary.get("total_entries", 0) or 0)
                logged_meals = [
                    m.get("meal")
                    for m in ((diary or {}).get("meals") or [])
                    if m.get("meal") and len(m.get("items") or []) > 0
                ]
                main_meals_logged = len([m for m in logged_meals if m in ("Breakfast", "Lunch", "Dinner")])

                if total_entries == 0:
                    comp_status = "no_entries_logged"
                    comp_warning = (
                        f"No Food Diary entries logged for observation date {obs_date}; "
                        "dietary intake is unavailable (never treated as zero intake)."
                    )
                elif main_meals_logged < 3:
                    comp_status = "partial_day_intake"
                    comp_warning = (
                        f"Partial-day Food Diary observation on {obs_date} "
                        f"(logged_meals={logged_meals}, entries={total_entries}). Fewer than all 3 main meals "
                        "(Breakfast, Lunch, Dinner) were logged; single-day totals may underrepresent daily intake."
                    )
                else:
                    comp_status = "multi_meal_single_day_recorded"
                    comp_warning = (
                        f"Observation reflects a single day ({obs_date}) with {total_entries} entries across "
                        f"{logged_meals}; individual micronutrient gaps in source foods remain possible."
                    )

                nutrient_availability: Dict[str, Any] = {}
                if total_entries > 0:
                    sources["food_diary_loaded"] = True
                    sources["food_diary_available"] = True
                    macros_meta = summary.get("macros") or {}
                    micros = summary.get("micronutrients") or {}

                    def _set_dietary(
                        feat_key: str,
                        raw_val: Any,
                        orig_unit: str,
                        macro_or_micro_status: Optional[str],
                        multiplier: float = 1.0,
                    ) -> None:
                        nutrient_availability[feat_key] = macro_or_micro_status or (
                            "available" if raw_val is not None else "unavailable"
                        )
                        if raw_val is None or macro_or_micro_status == "unavailable":
                            lineage[feat_key]["availability_status"] = "unavailable_in_logged_foods"
                            return
                        orig_num = float(raw_val)
                        norm_num = round(orig_num * multiplier, 2)
                        features[feat_key] = norm_num
                        lineage[feat_key].update(
                            {
                                "source_module": "food_diary",
                                "original_value": orig_num,
                                "original_unit": orig_unit,
                                "normalized_value": norm_num,
                                "availability_status": "explicit_zero" if orig_num == 0.0 else (
                                    "partial_in_logged_foods" if macro_or_micro_status == "partial" else "available"
                                ),
                                "imputed": False,
                            }
                        )

                    cal_info = macros_meta.get("calories") or {}
                    prot_info = macros_meta.get("protein") or {}
                    # Backward-compatible support for summaries without detailed macros dict
                    cal_val = cal_info.get("total") if macros_meta else summary.get("calories")
                    cal_stat = cal_info.get("status") if macros_meta else ("available" if cal_val is not None else "unavailable")
                    prot_val = prot_info.get("total") if macros_meta else summary.get("protein")
                    prot_stat = prot_info.get("status") if macros_meta else ("available" if prot_val is not None else "unavailable")

                    _set_dietary("calories", cal_val, "kcal", cal_stat)
                    _set_dietary("protein_g", prot_val, "g", prot_stat)

                    iron_info = micros.get("iron") or {}
                    calc_info = micros.get("calcium") or {}
                    vitd_info = micros.get("vitamin_d") or {}
                    vitb12_info = micros.get("vitamin_b12") or {}

                    _set_dietary("iron_mg", iron_info.get("total"), iron_info.get("unit") or "mg", iron_info.get("status"))
                    _set_dietary("calcium_mg", calc_info.get("total"), calc_info.get("unit") or "mg", calc_info.get("status"))
                    _set_dietary(
                        "vitamin_d_iu",
                        vitd_info.get("total"),
                        vitd_info.get("unit") or "mcg",
                        vitd_info.get("status"),
                        multiplier=40.0,  # 1 mcg Vitamin D = 40 IU
                    )
                    _set_dietary("vitamin_b12_mcg", vitb12_info.get("total"), vitb12_info.get("unit") or "mcg", vitb12_info.get("status"))

                sources["food_diary_observation"] = {
                    "window_type": "single_day",
                    "date": obs_date,
                    "total_entries": total_entries,
                    "logged_meals": logged_meals,
                    "main_meals_logged_count": main_meals_logged,
                    "completeness_status": comp_status,
                    "completeness_warning": comp_warning,
                    "nutrient_availability": nutrient_availability,
                }
            except HTTPException:
                raise
            except Exception as exc:
                logger.warning(f"[Deficiency] Food Diary fetch degraded for user {user.id}: {exc}")

            # ------------------------------------------------------------------
            # 3. Symptom Assessment (unselected != denied unless explicitly confirmed)
            # ------------------------------------------------------------------
            try:
                assessments = SymptomService.get_assessments(user)
                if assessments:
                    latest = assessments[0]
                    sources["symptom_assessment_loaded"] = True
                    answered_symptoms: List[str] = []
                    unanswered_symptoms: List[str] = []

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
                            val, avail_stat = _score_symptom_bucket(latest.get(bucket_key), is_sel)
                            if val is not None:
                                features[feat_key] = val
                                answered_symptoms.append(feat_key)
                                lineage[feat_key].update(
                                    {
                                        "source_module": "symptom_assessment",
                                        "original_value": latest.get(bucket_key),
                                        "original_unit": "frequency_response",
                                        "normalized_value": val,
                                        "availability_status": avail_stat,
                                        "imputed": False,
                                    }
                                )
                            else:
                                unanswered_symptoms.append(feat_key)
                                lineage[feat_key]["availability_status"] = avail_stat

                        sources["symptom_assessment_available"] = len(answered_symptoms) > 0

                    sources["symptom_observation"] = {
                        "assessment_id": latest.get("id"),
                        "assessment_date": latest.get("assessment_date"),
                        "no_symptoms_reported": bool(latest.get("no_symptoms_reported", False)),
                        "selected_categories": latest.get("selected_categories") or [],
                        "answered_symptom_features": answered_symptoms,
                        "unanswered_symptom_features": unanswered_symptoms,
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

        # Fill training medians strictly for metadata reporting on imputed features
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
            biomarkers, units, missing_units = _extract_blood_biomarkers_from_report(target_report)
            if not biomarkers:
                return {
                    "available": False,
                    "report": target_report,
                    "blood_report_id": applied_report_id,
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
                "biomarkers": biomarkers,
                "units": units,
                "missing_units": missing_units,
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
            biomarkers, units, missing_units = _extract_blood_biomarkers_from_report(cand)
            if biomarkers:
                return {
                    "available": True,
                    "report": cand,
                    "blood_report_id": cand.get("id"),
                    "biomarkers": biomarkers,
                    "units": units,
                    "missing_units": missing_units,
                    "status_label": "confirmed_available",
                    "skipped_reason": None,
                }

        if confirmed:
            return {
                "available": False,
                "report": confirmed[0],
                "blood_report_id": None,
                "status_label": "confirmed_without_usable_biomarkers",
                "skipped_reason": "Confirmed blood report contains no biomarkers with explicit laboratory units.",
            }
        if reports:
            return {
                "available": False,
                "report": None,
                "blood_report_id": None,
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
            "status_label": "not_provided",
            "skipped_reason": None,
        }

    @staticmethod
    def get_data_readiness(
        user: AuthenticatedUser, diary_date: Optional[str] = None
    ) -> Dict[str, Any]:
        """Non-mutating pre-flight readiness check of what user modules are available."""
        assembled = DeficiencyService.assemble_features(
            {"use_saved_data": True, "diary_date": diary_date}, user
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

        blood_info = DeficiencyService._inspect_blood_report_readiness(payload, user)
        sources["blood_report_available"] = bool(blood_info["available"])
        sources["blood_report_observation"] = {
            "status": blood_info["status_label"],
            "blood_report_id": blood_info.get("blood_report_id"),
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

        # Scenario E: Insufficient information -> do NOT fabricate an all-imputed prediction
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
            if blood_info.get("missing_units"):
                bayesian_result["skipped_missing_unit_biomarkers"] = blood_info["missing_units"]
            sources["blood_report_id"] = applied_report_id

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

        obs_info = sources.get("food_diary_observation") or {}
        if obs_info.get("completeness_warning") and dietary_avail:
            combined_warnings.append(obs_info["completeness_warning"])
        if sources.get("blood_evidence_skipped_reason"):
            combined_warnings.append(sources["blood_evidence_skipped_reason"])
        if sources.get("gender_note"):
            combined_warnings.append(sources["gender_note"])

        # Deduplicate warnings preserving order
        seen_w = set()
        dedup_warnings: List[str] = []
        for w in combined_warnings:
            if w and w not in seen_w:
                seen_w.add(w)
                dedup_warnings.append(w)

        missing_features = list(pred_result.get("imputed_features") or [])
        observation_metadata = {
            "data_availability": data_availability,
            "prediction_reliability": prediction_reliability,
            "food_diary": obs_info,
            "symptom_assessment": sources.get("symptom_observation"),
            "blood_report": sources.get("blood_report_observation"),
            "feature_lineage": feature_lineage,
        }
        sources["observation_metadata"] = observation_metadata

        enriched_summary = {
            **pred_result.get("summary", {}),
            "data_availability": data_availability,
            "prediction_reliability": prediction_reliability,
            "health_profile_available": profile_avail,
            "dietary_data_available": dietary_avail,
            "symptom_data_available": symptom_avail,
            "blood_report_available": blood_avail,
            "missing_data_sources": missing_data_sources,
            "missing_features": missing_features,
            "observation_metadata": observation_metadata,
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
            rep_markers, rep_units, missing_units = _extract_blood_biomarkers_from_report(report)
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
