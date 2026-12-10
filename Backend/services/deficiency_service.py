"""
Deficiency Detection, SHAP Explainability & Bayesian Evidence FastAPI Service.

Coordinates:
1. User-scoped feature assembly from Supabase (`profiles`, `food_diary`, `symptom_assessments`)
   plus explicit request overrides without storing or trusting client `user_id`.
2. Multi-label Random Forest inference (`ml_engine.prediction.prediction_service`).
3. Local TreeSHAP factor explanations (`ml_engine.explainability.shap_explainer`).
4. Bayesian probability updating from confirmed `blood_reports` (`ml_engine.bayesian`).
5. Row-level persistence strictly scoped by `user_id = current_user.id` in `public.deficiency_predictions`.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, status

from ml_engine.bayesian.probability_updating import update_predictions_with_blood_evidence
from ml_engine.config import EXPERIMENTAL_DISCLAIMER, FEATURE_COLUMNS
from ml_engine.explainability.shap_explainer import explain_prediction
from ml_engine.prediction.prediction_service import predict_deficiency_risks
from services.health_service import HealthService
from services.nutrition_service import NutritionService
from services.report_service import ReportService
from services.supabase_service import get_authed_supabase_client
from services.symptom_service import SymptomService
from utils.auth_deps import AuthenticatedUser

logger = logging.getLogger("vitanex.deficiency")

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


def _score_symptom_bucket(bucket: Any, is_selected: bool) -> Optional[float]:
    if not is_selected:
        return 0.0
    if not isinstance(bucket, dict) or len(bucket) == 0:
        return None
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
        return None
    return float(max(scores))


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
    return {
        "id": row.get("id"),
        "user_id": row.get("user_id"),
        "model_version": row.get("model_version"),
        "result_type": row.get("result_type") or "experimental_predicted_risk_score",
        "clinical_validity": row.get("clinical_validity") or "unvalidated_experimental_baseline",
        "disclaimer": EXPERIMENTAL_DISCLAIMER,
        "input_features": row.get("input_features") or {},
        "imputed_features": row.get("imputed_features") or [],
        "summary": row.get("summary") or {},
        "warnings": row.get("warnings") or [],
        "predictions": row.get("predictions") or {},
        "shap_explanations": row.get("shap_explanations") or {},
        "shap_metadata": row.get("shap_metadata") or {},
        "bayesian_updates": row.get("bayesian_updates") or {},
        "blood_report_id": row.get("blood_report_id"),
        "data_sources": row.get("data_sources") or {},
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


class DeficiencyService:
    @staticmethod
    def assemble_features(
        payload: Dict[str, Any],
        user: AuthenticatedUser,
    ) -> tuple[Dict[str, Any], Dict[str, Any]]:
        """
        Assemble model features from saved user tables (`profiles`, `food_diary`,
        `symptom_assessments`) plus explicit overrides in `payload`.
        """
        features: Dict[str, Any] = {col: None for col in FEATURE_COLUMNS}
        sources: Dict[str, Any] = {
            "profile_loaded": False,
            "food_diary_loaded": False,
            "symptom_assessment_loaded": False,
            "diary_date": payload.get("diary_date"),
            "food_diary_observation": None,
        }

        if payload.get("use_saved_data", True):
            # 1. Profile demographics
            try:
                profile = HealthService.get_profile(user)
                if profile:
                    sources["profile_loaded"] = True
                    if profile.get("age") is not None:
                        features["age"] = float(profile["age"])
                    gender = str(profile.get("gender") or "").strip().lower()
                    if gender == "female":
                        features["gender_female"] = 1.0
                    elif gender in ("male",):
                        features["gender_female"] = 0.0
                    elif gender:
                        sources["gender_note"] = (
                            f"Profile gender '{profile.get('gender')}' does not map to binary training indicator; "
                            "ML feature gender_female left missing/imputed while Bayesian layer applies sex-neutral rules."
                        )
            except Exception:
                pass

            # 2. Food diary nutritional summary & completeness assessment (never treat 0 entries as 0 intake)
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
                        f"No food diary entries logged for observation date {obs_date}; "
                        "dietary intake features remain missing and will use training-median imputation."
                    )
                elif main_meals_logged < 3 and total_entries < 3:
                    comp_status = "partial_day_intake"
                    comp_warning = (
                        f"Partial-day food diary detected for {obs_date} "
                        f"(logged_meals={logged_meals}, entries={total_entries}). Totals do NOT reflect a "
                        "complete 24-hour diet; interpret nutritional deficiency risk scores with caution."
                    )
                else:
                    comp_status = "complete_day_estimated"
                    comp_warning = None

                sources["food_diary_observation"] = {
                    "window_type": "single_day",
                    "date": obs_date,
                    "total_entries": total_entries,
                    "logged_meals": logged_meals,
                    "completeness_status": comp_status,
                    "completeness_warning": comp_warning,
                }

                if total_entries > 0:
                    sources["food_diary_loaded"] = True
                    if summary.get("calories") is not None:
                        features["calories"] = float(summary["calories"])
                    if summary.get("protein") is not None:
                        features["protein_g"] = float(summary["protein"])
                    micros = summary.get("micronutrients") or {}
                    iron_tot = (micros.get("iron") or {}).get("total")
                    calc_tot = (micros.get("calcium") or {}).get("total")
                    vitd_mcg = (micros.get("vitamin_d") or {}).get("total")
                    vitb12_mcg = (micros.get("vitamin_b12") or {}).get("total")
                    if iron_tot is not None:
                        features["iron_mg"] = float(iron_tot)
                    if calc_tot is not None:
                        features["calcium_mg"] = float(calc_tot)
                    if vitd_mcg is not None:
                        # `nutrition_calc` stores Vitamin D in mcg; ML feature uses IU (1 mcg = 40 IU)
                        features["vitamin_d_iu"] = round(float(vitd_mcg) * 40.0, 2)
                    if vitb12_mcg is not None:
                        features["vitamin_b12_mcg"] = float(vitb12_mcg)
            except Exception:
                pass

            # 3. Latest symptom assessment scores
            try:
                assessments = SymptomService.get_assessments(user)
                if assessments:
                    latest = assessments[0]
                    sources["symptom_assessment_loaded"] = True
                    sources["symptom_assessment_id"] = latest.get("id")
                    if latest.get("no_symptoms_reported"):
                        for sc in (
                            "fatigue_score",
                            "hair_loss_score",
                            "skin_issues_score",
                            "muscle_weakness_score",
                            "mood_changes_score",
                        ):
                            features[sc] = 0.0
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
                            val = _score_symptom_bucket(latest.get(bucket_key), is_sel)
                            if val is not None:
                                features[feat_key] = val
            except Exception:
                pass

        # Apply explicit overrides cleanly
        overridden: List[str] = []
        for col in FEATURE_COLUMNS:
            if payload.get(col) is not None:
                features[col] = float(payload[col])
                overridden.append(col)
        sources["explicit_overrides"] = overridden

        return features, sources

    @staticmethod
    def predict_for_user(payload: Dict[str, Any], user: AuthenticatedUser) -> Dict[str, Any]:
        features, sources = DeficiencyService.assemble_features(payload, user)
        try:
            pred_result = predict_deficiency_risks(features)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

        shap_result: Dict[str, Any] = {}
        if payload.get("include_shap", True):
            shap_result = explain_prediction(features, top_k=5)

        bayesian_result: Dict[str, Any] = {}
        applied_report_id: Optional[str] = payload.get("blood_report_id")

        if payload.get("include_blood_evidence"):
            target_report: Optional[Dict[str, Any]] = None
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
            else:
                reports = ReportService.get_reports(user)
                confirmed = [r for r in reports if r.get("processing_status") == "confirmed"]
                if confirmed:
                    target_report = confirmed[0]
                    applied_report_id = target_report.get("id")
                elif reports:
                    sources["blood_evidence_skipped_reason"] = (
                        "Found unconfirmed blood report drafts only; skipping Bayesian updating "
                        "until user confirms biomarker values."
                    )

            if target_report:
                biomarkers, units, missing_units = _extract_blood_biomarkers_from_report(target_report)
                if biomarkers:
                    raw_gender = features.get("gender_female")
                    bayesian_result = update_predictions_with_blood_evidence(
                        prior_predictions=pred_result["predictions"],
                        blood_biomarkers=biomarkers,
                        units=units,
                        gender_female=raw_gender,
                    )
                    bayesian_result["blood_report_id"] = applied_report_id
                    if missing_units:
                        bayesian_result["skipped_missing_unit_biomarkers"] = missing_units
                    sources["blood_report_id"] = applied_report_id
                elif missing_units:
                    sources["blood_evidence_skipped_reason"] = (
                        f"Confirmed blood report omitted laboratory units for {', '.join(missing_units)}."
                    )

        combined_warnings = list(pred_result.get("warnings") or [])
        obs_info = sources.get("food_diary_observation") or {}
        if obs_info.get("completeness_warning"):
            combined_warnings.append(obs_info["completeness_warning"])
        if sources.get("blood_evidence_skipped_reason"):
            combined_warnings.append(sources["blood_evidence_skipped_reason"])
        if sources.get("gender_note"):
            combined_warnings.append(sources["gender_note"])

        response_data: Dict[str, Any] = {
            **pred_result,
            "warnings": combined_warnings,
            "user_id": user.id,
            "data_sources": sources,
            "shap_explanations": shap_result.get("explanations", {}),
            "shap_metadata": (
                {
                    "baseline_type": shap_result.get("baseline_type"),
                    "is_causal_evidence": shap_result.get("is_causal_evidence"),
                    "disclaimer": shap_result.get("disclaimer"),
                }
                if shap_result
                else {}
            ),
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
                "summary": pred_result.get("summary", {}),
                "warnings": combined_warnings,
                "predictions": pred_result["predictions"],
                "shap_explanations": shap_result.get("explanations", {}),
                "shap_metadata": response_data["shap_metadata"],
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
                # Do not treat training-median imputed male value as known gender in Bayesian layer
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

