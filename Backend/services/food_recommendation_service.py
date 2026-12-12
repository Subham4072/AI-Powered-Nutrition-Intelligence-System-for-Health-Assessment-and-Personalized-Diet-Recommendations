"""
Deficiency-to-Food Recommendation Engine Service.

Maps a user's latest saved deficiency prediction (prioritizing Bayesian posterior
risks when confirmed blood reports were applied, else experimental ML risk probabilities)
plus verified Health Profile constraints (dietary preference, hard allergy & restriction
exclusions) to real ICMR-IFCT & USDA SR Legacy whole foods.

Strictly preserves existing `GET /api/recommendations` educational guidance via
`RecommendationService` and persists personalized runs to `public.food_recommendations`.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from fastapi import HTTPException, status

from ml_engine.config import EXPERIMENTAL_DISCLAIMER, TARGET_COLUMNS, TARGET_METADATA
from ml_engine.recommendation.food_reference_db import (
    NUTRIENT_METADATA,
    NUTRIENT_PRIMARY_FOOD_IDS,
    SUPPORTED_DEFICIENCY_NUTRIENTS,
    build_unified_food_catalog,
    get_nutrient_value_per_100g,
    is_food_compatible,
    normalize_allergy_tokens,
    normalize_diet_class,
)
from services.deficiency_service import DeficiencyService
from services.health_service import HealthService
from services.supabase_service import get_authed_supabase_client
from services.weeks5_6_db_utils import raise_weeks5_6_db_error
from utils.auth_deps import AuthenticatedUser

logger = logging.getLogger("vitanex.recommendations")


def _extract_effective_deficiency_risks(prediction_record: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    Extract ordered nutrient risk list from a saved deficiency prediction record,
    preferring Bayesian posterior probabilities when available without altering clinical caveats.
    """
    preds = prediction_record.get("predictions") or {}
    bayes_updated = ((prediction_record.get("bayesian_updates") or {}).get("updated_predictions")) or {}
    items: List[Dict[str, Any]] = []

    for def_key in TARGET_COLUMNS:
        meta = TARGET_METADATA.get(def_key, {})
        nutrient_key = meta.get("nutrient_key")
        if nutrient_key not in NUTRIENT_METADATA:
            continue

        ml_entry = preds.get(def_key) or {}
        bay_entry = bayes_updated.get(def_key) or {}

        bay_applied = bool(bay_entry.get("bayesian_applied"))
        raw_prob = (
            bay_entry.get("posterior_probability")
            if bay_applied and bay_entry.get("posterior_probability") is not None
            else ml_entry.get("risk_probability")
        )
        prob = float(raw_prob) if raw_prob is not None else 0.0
        pct = round(prob * 100.0, 1)

        tier = (
            bay_entry.get("posterior_risk_tier")
            if bay_applied and bay_entry.get("posterior_risk_tier")
            else ml_entry.get("risk_tier")
        ) or ("High" if pct >= 60 else ("Moderate" if pct >= 35 else "Low"))

        flagged = bool(
            bay_entry.get("posterior_predicted_deficient")
            if bay_applied and "posterior_predicted_deficient" in bay_entry
            else ml_entry.get("predicted_deficient")
        )

        items.append(
            {
                "nutrient_key": nutrient_key,
                "prediction_key": def_key,
                "label": NUTRIENT_METADATA[nutrient_key]["label"],
                "unit": NUTRIENT_METADATA[nutrient_key]["unit"],
                "risk_probability": round(prob, 4),
                "risk_percentage": pct,
                "risk_tier": tier,
                "predicted_deficient": flagged,
                "probability_source": "bayesian_posterior_experimental" if bay_applied else "ml_baseline_experimental",
                "feature_basis": meta.get("feature_basis"),
            }
        )

    items.sort(key=lambda x: (1 if x["predicted_deficient"] else 0, x["risk_probability"]), reverse=True)
    return items


def _scale_serving_value(per_100g: Optional[float], serving_g: float) -> Optional[float]:
    if per_100g is None:
        return None
    return round((float(per_100g) * float(serving_g)) / 100.0, 2)


def _format_recommended_food(
    food: Dict[str, Any],
    nutrient_key: str,
    risk_info: Optional[Dict[str, Any]],
    also_supports: List[str],
) -> Dict[str, Any]:
    serving_g = float(food.get("serving_size") or 100.0)
    per_100g = get_nutrient_value_per_100g(food, nutrient_key)
    per_serving = _scale_serving_value(per_100g, serving_g)
    n_meta = NUTRIENT_METADATA[nutrient_key]

    cal_100 = food.get("calories")
    pro_100 = food.get("protein")
    carb_100 = food.get("carbohydrates")
    fat_100 = food.get("fat")

    if risk_info:
        pct = risk_info.get("risk_percentage")
        tier = risk_info.get("risk_tier")
        reason = (
            f"Prioritized for {n_meta['label']} ({tier} experimental risk: {pct}%). "
            f"Provides {per_serving if per_serving is not None else 'unavailable'} {n_meta['unit']} "
            f"per {food.get('serving_description') or f'{serving_g:g} g'}."
        )
    else:
        reason = (
            f"Verified whole-food source of {n_meta['label']} "
            f"({per_serving if per_serving is not None else 'unavailable'} {n_meta['unit']} per serving)."
        )

    return {
        "food_id": food["food_id"],
        "name": food["name"],
        "category": food.get("category"),
        "description": food.get("description"),
        "source": food.get("source"),
        "source_label": food.get("source_label"),
        "source_food_id": food.get("source_food_id"),
        "serving_g": serving_g,
        "serving_description": food.get("serving_description") or f"{serving_g:g} g",
        "target_nutrient_key": nutrient_key,
        "target_nutrient_label": n_meta["label"],
        "target_nutrient_unit": n_meta["unit"],
        "target_nutrient_per_100g": round(per_100g, 2) if per_100g is not None else None,
        "target_nutrient_per_serving": per_serving,
        "nutritional_availability": "available" if per_100g is not None else "unavailable",
        "calories_per_serving": _scale_serving_value(cal_100, serving_g),
        "protein_per_serving": _scale_serving_value(pro_100, serving_g),
        "carbohydrates_per_serving": _scale_serving_value(carb_100, serving_g),
        "fat_per_serving": _scale_serving_value(fat_100, serving_g),
        "target_nutrients_addressed": sorted(set([nutrient_key] + also_supports)),
        "diet_classes": food.get("diet_classes") or [],
        "allergens": food.get("allergens") or [],
        "reason": reason,
    }


class FoodRecommendationService:
    @staticmethod
    def list_curated_foods(
        nutrient: Optional[str] = None,
        dietary_preference: Optional[str] = None,
        allergies: Optional[List[str]] = None,
        restrictions: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Browse verified whole foods filtered by nutrient and safety constraints."""
        catalog = build_unified_food_catalog()
        clean_nutrient = (nutrient or "").strip().lower() or None
        if clean_nutrient == "folate":
            clean_nutrient = "folate_b9"
        if clean_nutrient and clean_nutrient not in NUTRIENT_METADATA:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unsupported nutrient filter '{nutrient}'. Supported: {', '.join(SUPPORTED_DEFICIENCY_NUTRIENTS)}",
            )

        compatible: List[Dict[str, Any]] = []
        excluded_count = 0
        for item in catalog:
            ok, _ = is_food_compatible(
                item,
                dietary_preference=dietary_preference,
                allergies=allergies,
                restrictions=restrictions,
            )
            if not ok:
                excluded_count += 1
                continue

            if clean_nutrient:
                val_100 = get_nutrient_value_per_100g(item, clean_nutrient)
                if val_100 is None or val_100 <= 0:
                    continue
                item_copy = dict(item)
                item_copy["highlighted_nutrient"] = {
                    "key": clean_nutrient,
                    "label": NUTRIENT_METADATA[clean_nutrient]["label"],
                    "per_100g": round(val_100, 2),
                    "per_serving": _scale_serving_value(val_100, float(item.get("serving_size") or 100.0)),
                    "unit": NUTRIENT_METADATA[clean_nutrient]["unit"],
                }
                compatible.append(item_copy)
            else:
                compatible.append(item)

        if clean_nutrient:
            compatible.sort(
                key=lambda x: x["highlighted_nutrient"]["per_100g"],
                reverse=True,
            )

        return {
            "total": len(compatible),
            "excluded_by_constraints": excluded_count,
            "applied_constraints": {
                "dietary_preference": dietary_preference,
                "diet_class": normalize_diet_class(dietary_preference),
                "allergies": sorted(normalize_allergy_tokens(allergies)),
                "restrictions": sorted(normalize_allergy_tokens(restrictions)),
                "nutrient": clean_nutrient,
            },
            "foods": compatible,
        }

    @staticmethod
    def generate_recommendations(
        payload: Dict[str, Any],
        user: AuthenticatedUser,
    ) -> Dict[str, Any]:
        """
        Generate personalized deficiency-to-food recommendations from the user's latest
        saved deficiency prediction + Health Profile dietary/allergy constraints.
        """
        profile: Dict[str, Any] = {}
        try:
            profile = HealthService.get_profile(user) or {}
        except Exception as exc:
            logger.warning(f"[Recommendations] Could not read profile for {user.id}: {exc}")

        dietary_pref = payload.get("dietary_preference") or profile.get("dietary_preference")
        allergies = payload.get("allergies") if payload.get("allergies") is not None else (profile.get("allergies") or [])
        restrictions = payload.get("restrictions") if payload.get("restrictions") is not None else (profile.get("restrictions") or [])
        medical_conditions = profile.get("medical_conditions") or []
        diet_class = normalize_diet_class(dietary_pref)

        prediction_id = payload.get("prediction_id")
        prediction_record: Optional[Dict[str, Any]] = None
        if prediction_id:
            prediction_record = DeficiencyService.get_result_by_id(prediction_id, user)
        else:
            try:
                history = DeficiencyService.list_results(user)
                if history:
                    prediction_record = history[0]
            except HTTPException:
                raise
            except Exception:
                prediction_record = None

        warnings: List[str] = []
        target_nutrients_detail: List[Dict[str, Any]] = []
        is_personalized = False

        if prediction_record:
            is_personalized = True
            ranked_risks = _extract_effective_deficiency_risks(prediction_record)
            explicit_filter = payload.get("target_nutrients")
            if explicit_filter:
                wanted = {("folate_b9" if x == "folate" else x) for x in explicit_filter}
                selected_risks = [r for r in ranked_risks if r["nutrient_key"] in wanted]
            else:
                elevated = [
                    r for r in ranked_risks
                    if r["predicted_deficient"] or r["risk_percentage"] >= 35.0
                ]
                selected_risks = elevated[:6] if elevated else ranked_risks[:4]
                if not elevated:
                    warnings.append(
                        "No nutrient showed >=35% experimental risk in your latest analysis; "
                        "highlighting top relative priorities for balanced preventive nutrition."
                    )
            target_nutrients_detail = selected_risks
        else:
            warnings.append(
                "No saved Deficiency Analysis found yet. Showing general whole-food recommendations filtered by your profile constraints. "
                "Run a Deficiency Analysis to personalize nutrient priorities."
            )
            default_keys = payload.get("target_nutrients") or ["iron", "protein", "calcium", "vitamin_d", "vitamin_c"]
            for nk in default_keys:
                clean_k = "folate_b9" if nk == "folate" else nk
                if clean_k in NUTRIENT_METADATA:
                    target_nutrients_detail.append(
                        {
                            "nutrient_key": clean_k,
                            "prediction_key": NUTRIENT_METADATA[clean_k]["prediction_key"],
                            "label": NUTRIENT_METADATA[clean_k]["label"],
                            "unit": NUTRIENT_METADATA[clean_k]["unit"],
                            "risk_probability": None,
                            "risk_percentage": None,
                            "risk_tier": "Baseline Reference",
                            "predicted_deficient": False,
                            "probability_source": "no_prediction_available",
                        }
                    )

        if not profile.get("dietary_preference"):
            warnings.append("Dietary preference is not specified on your Health Profile; showing broad whole-food options while enforcing any listed allergies.")

        # Build safe food catalog respecting HARD exclusions
        catalog = build_unified_food_catalog()
        food_by_id = {f["food_id"]: f for f in catalog}
        safe_foods: List[Dict[str, Any]] = []
        excluded_log: List[Dict[str, str]] = []

        for item in catalog:
            ok, reason = is_food_compatible(
                item,
                dietary_preference=dietary_pref,
                allergies=allergies,
                restrictions=restrictions,
            )
            if ok:
                safe_foods.append(item)
            elif reason:
                excluded_log.append({"food_name": item["name"], "reason": reason})

        safe_by_id = {f["food_id"]: f for f in safe_foods}

        # Map each target nutrient -> top safe verified foods (sorted by primary list + highest nutrient density)
        nutrient_food_map: Dict[str, List[Dict[str, Any]]] = {}
        flat_foods_by_id: Dict[str, Dict[str, Any]] = {}
        pairing_tips: List[Dict[str, Any]] = []
        target_keys = [t["nutrient_key"] for t in target_nutrients_detail]

        for t_info in target_nutrients_detail:
            nk = t_info["nutrient_key"]
            n_meta = NUTRIENT_METADATA[nk]
            primary_ids = NUTRIENT_PRIMARY_FOOD_IDS.get(nk, [])

            candidates: List[Tuple[float, Dict[str, Any]]] = []
            seen_candidates = set()

            for fid in primary_ids:
                f = safe_by_id.get(fid)
                if f:
                    val = get_nutrient_value_per_100g(f, nk)
                    if val is not None and val > 0:
                        candidates.append((float(val), f))
                        seen_candidates.add(fid)

            # Supplement with other safe catalog items rich in `nk` if fewer than 4 matches remain
            if len(candidates) < 4:
                extra_pool: List[Tuple[float, Dict[str, Any]]] = []
                for f in safe_foods:
                    if f["food_id"] in seen_candidates:
                        continue
                    val = get_nutrient_value_per_100g(f, nk)
                    if val is not None and val > 0:
                        extra_pool.append((float(val), f))
                extra_pool.sort(key=lambda p: p[0], reverse=True)
                candidates.extend(extra_pool[: max(0, 4 - len(candidates))])

            # Order candidates strictly by nutrient content per serving/100g
            candidates.sort(key=lambda p: p[0], reverse=True)
            chosen_for_nk: List[Dict[str, Any]] = []

            for _, f in candidates[:5]:
                other_targets = [
                    ok_nk for ok_nk in target_keys
                    if ok_nk != nk and (get_nutrient_value_per_100g(f, ok_nk) or 0) > 0
                ]
                formatted = _format_recommended_food(f, nk, t_info if is_personalized else None, other_targets)
                chosen_for_nk.append(formatted)

                if f["food_id"] not in flat_foods_by_id:
                    flat_foods_by_id[f["food_id"]] = dict(formatted)
                else:
                    existing_targets = set(flat_foods_by_id[f["food_id"]]["target_nutrients_addressed"])
                    existing_targets.update(formatted["target_nutrients_addressed"])
                    flat_foods_by_id[f["food_id"]]["target_nutrients_addressed"] = sorted(existing_targets)

            nutrient_food_map[nk] = chosen_for_nk

            if nk == "vitamin_b12" and diet_class == "vegan" and len(chosen_for_nk) <= 1:
                warnings.append(
                    "Under Vegan + allergy constraints, reliable unfortified plant sources of Vitamin B12 do not exist. "
                    "Consult a healthcare provider about B12-fortified foods or clinical supplementation."
                )

            if nk == "vitamin_b12" and not chosen_for_nk:
                warnings.append(
                    "No Vitamin B12 foods remained after applying your Vegan and allergy/restriction exclusions. "
                    "Please review B12-fortified options or supplementation with a clinician."
                )

            pairing_tips.append(
                {
                    "nutrient_key": nk,
                    "label": n_meta["label"],
                    "pairing_tip": n_meta["pairing_tip"],
                    "reference_note": n_meta["reference_note"],
                    "caution_note": n_meta.get("caution_note"),
                }
            )

        if any("diabetes" in str(c).lower() for c in medical_conditions):
            warnings.append(
                "Medical condition note (Diabetes): Pair carbohydrates with fiber and protein, and monitor sweet fruit portions individually."
            )

        recommended_foods = list(flat_foods_by_id.values())
        dietary_constraints_obj = {
            "dietary_preference": dietary_pref or "Not specified",
            "diet_class": diet_class,
            "allergies": sorted(normalize_allergy_tokens(allergies)),
            "restrictions": sorted(normalize_allergy_tokens(restrictions)),
            "excluded_foods_count": len(excluded_log),
        }

        now_iso = datetime.now(timezone.utc).isoformat()
        disclaimer = (
            f"{EXPERIMENTAL_DISCLAIMER} Recommended foods come from ICMR-IFCT & USDA reference tables "
            "and support dietary wellness planning only."
        )

        response_obj: Dict[str, Any] = {
            "id": None,
            "user_id": user.id,
            "prediction_id": prediction_record.get("id") if prediction_record else None,
            "is_personalized": is_personalized,
            "persisted": False,
            "target_nutrients": target_nutrients_detail,
            "dietary_constraints": dietary_constraints_obj,
            "recommended_foods": recommended_foods,
            "nutrient_food_map": nutrient_food_map,
            "pairing_tips": pairing_tips,
            "warnings": warnings,
            "disclaimer": disclaimer,
            "created_at": now_iso,
        }

        if payload.get("save_result", True):
            supabase = get_authed_supabase_client(user.access_token)
            insert_row = {
                "user_id": user.id,
                "prediction_id": response_obj["prediction_id"],
                "target_nutrients": target_nutrients_detail,
                "dietary_constraints": dietary_constraints_obj,
                "recommended_foods": recommended_foods,
                "nutrient_food_map": nutrient_food_map,
                "pairing_tips": pairing_tips,
                "warnings": warnings,
                "is_personalized": is_personalized,
                "disclaimer": disclaimer,
                "created_at": now_iso,
                "updated_at": now_iso,
            }
            try:
                res = supabase.from_("food_recommendations").insert([insert_row]).execute()
                if res.data:
                    response_obj["id"] = res.data[0].get("id")
                    response_obj["created_at"] = res.data[0].get("created_at") or now_iso
                    response_obj["persisted"] = True
            except Exception as exc:
                raise_weeks5_6_db_error(exc, "food_recommendations", user.id, "save")

        return response_obj

    @staticmethod
    def get_latest(user: AuthenticatedUser) -> Optional[Dict[str, Any]]:
        supabase = get_authed_supabase_client(user.access_token)
        try:
            res = (
                supabase.from_("food_recommendations")
                .select("*")
                .eq("user_id", user.id)
                .order("created_at", desc=True)
                .limit(1)
                .execute()
            )
            return res.data[0] if res.data else None
        except Exception as exc:
            raise_weeks5_6_db_error(exc, "food_recommendations", user.id, "fetch latest")
            return None

    @staticmethod
    def get_history(user: AuthenticatedUser) -> List[Dict[str, Any]]:
        supabase = get_authed_supabase_client(user.access_token)
        try:
            res = (
                supabase.from_("food_recommendations")
                .select("*")
                .eq("user_id", user.id)
                .order("created_at", desc=True)
                .limit(25)
                .execute()
            )
            return res.data or []
        except Exception as exc:
            raise_weeks5_6_db_error(exc, "food_recommendations", user.id, "list history")
            return []

