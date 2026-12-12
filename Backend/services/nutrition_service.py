"""
Nutrition & Food Diary Service.

Manages user-owned meal records in `public.food_diary` scoped strictly by
the authenticated user's verified UUID (`user_id = current_user.id`) and JWT RLS.
Computes proportional portion nutrients & daily macro/micronutrient summaries
using the shared `nutrition_calc` utility.
"""

import logging
import re
from datetime import date as date_cls, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from fastapi import HTTPException, status

from services.supabase_service import get_authed_supabase_client
from utils.auth_deps import AuthenticatedUser
from utils.nutrition_calc import (
    calculate_nutrients_for_portion,
    compute_daily_nutrition_summary,
)

logger = logging.getLogger("vitanex.nutrition")

MEAL_ORDER = ["Breakfast", "Lunch", "Snacks", "Dinner"]


def _normalize_meal_display(raw_meal: Optional[str]) -> str:
    clean = (raw_meal or "Breakfast").strip()
    lower = clean.lower()
    if lower in ("snacks", "snack", "evening snack"):
        return "Snacks"
    if lower == "breakfast":
        return "Breakfast"
    if lower == "lunch":
        return "Lunch"
    if lower == "dinner":
        return "Dinner"
    return clean


def _parse_qty_and_unit_from_text(qty_raw: Any) -> tuple[float, str]:
    if isinstance(qty_raw, (int, float)):
        return float(qty_raw), "serving"
    if isinstance(qty_raw, str):
        m = re.match(r"^\s*(\d+(?:\.\d+)?)\s*(g|ml|serving|piece)?\b", qty_raw, re.IGNORECASE)
        if m:
            num = float(m.group(1))
            u = (m.group(2) or "serving").lower()
            return num, u
    return 1.0, "serving"


def _opt_float(val: Any) -> Optional[float]:
    if val is None or val == "":
        return None
    try:
        return round(float(val), 2)
    except (TypeError, ValueError):
        return None


def _extract_micro_or_macro(row: Dict[str, Any], clean_micros: Dict[str, Any], key: str) -> Optional[float]:
    if row.get(key) is not None:
        return _opt_float(row.get(key))
    item = clean_micros.get(key) if isinstance(clean_micros, dict) else None
    if isinstance(item, dict):
        return _opt_float(item.get("amount"))
    return _opt_float(item)


def _strip_internal_reference(micros: Any) -> tuple[Dict[str, Any], Optional[Dict[str, Any]]]:
    if not isinstance(micros, dict):
        return {}, None
    ref = micros.get("_reference") if isinstance(micros.get("_reference"), dict) else None
    clean_micros = {k: v for k, v in micros.items() if k != "_reference"}
    return clean_micros, ref


def _format_entry(row: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize a `public.food_diary` row cleanly without fabricating missing nutrients."""
    meal_type = _normalize_meal_display(row.get("meal_type"))
    parsed_qty, parsed_unit = _parse_qty_and_unit_from_text(row.get("quantity"))
    portion_qty = (
        float(row["portion_quantity"])
        if row.get("portion_quantity") is not None
        else parsed_qty
    )
    unit = (row.get("unit") or parsed_unit or "serving").strip().lower()
    display_serving = row.get("quantity")
    if not display_serving or isinstance(display_serving, (int, float)):
        qty_disp = f"{portion_qty:g}"
        display_serving = f"{qty_disp} {unit}"

    fats_raw = row.get("fats") if row.get("fats") is not None else row.get("fat")
    clean_micros, reference_nutrition = _strip_internal_reference(row.get("micronutrients"))

    return {
        "id": row.get("id"),
        "user_id": row.get("user_id"),
        "food_name": row.get("food_name"),
        "name": row.get("food_name"),
        "food_source": row.get("food_source") or "manual",
        "food_external_id": row.get("food_external_id"),
        "meal_type": meal_type,
        "meal_category": meal_type,
        "quantity": portion_qty,
        "portion_quantity": portion_qty,
        "unit": unit,
        "serving": display_serving,
        "calories": _opt_float(row.get("calories")),
        "protein": _opt_float(row.get("protein")),
        "carbohydrates": _opt_float(row.get("carbohydrates")),
        "carbs": _opt_float(row.get("carbohydrates")),
        "fat": _opt_float(fats_raw),
        "fats": _opt_float(fats_raw),
        "fiber": _extract_micro_or_macro(row, clean_micros, "fiber"),
        "sugar": _extract_micro_or_macro(row, clean_micros, "sugar"),
        "saturated_fat": _extract_micro_or_macro(row, clean_micros, "saturated_fat"),
        "micronutrients": clean_micros,
        "reference_nutrition": reference_nutrition,
        "consumed_at": str(row.get("consumed_at") or "")[:10],
        "consumption_date": str(row.get("consumed_at") or "")[:10],
        "consumed_timestamp": row.get("consumed_timestamp") or row.get("created_at"),
        "planned_occurrence_id": row.get("planned_occurrence_id"),
        "source_meal_plan_id": row.get("source_meal_plan_id"),
        "created_at": row.get("created_at"),
        "updated_at": row.get("updated_at") or row.get("created_at"),
    }


def _is_missing_extended_column_error(err_msg: str) -> bool:
    lower = err_msg.lower()
    return (
        "pgrst204" in lower
        or "42703" in lower
        or "schema cache" in lower
        or "does not exist" in lower
    ) and any(
        col in lower
        for col in (
            "food_source",
            "food_external_id",
            "portion_quantity",
            "micronutrients",
            "consumed_timestamp",
            "updated_at",
            "unit",
            "planned_occurrence_id",
            "source_meal_plan_id",
        )
    )


def _raise_if_schema_or_auth_error(err_msg: str) -> None:
    lower = err_msg.lower()
    if "pgrst301" in lower or "expected 3 parts in jwt" in lower or "jwt expired" in lower:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token. Please sign in again.",
        )
    if "pgrst205" in lower or ("food_diary" in lower and "not find" in lower):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database table 'public.food_diary' is missing in Supabase Cloud.",
        )
    if _is_missing_extended_column_error(err_msg):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "The 'food_diary' table requires the Part 2 non-destructive ALTER TABLE columns "
                "(food_source, food_external_id, unit, portion_quantity, micronutrients, consumed_timestamp, updated_at). "
                "Please run the SQL migration in Supabase Dashboard -> SQL Editor."
            ),
        )


class NutritionService:
    @staticmethod
    def get_food_diary(
        user: AuthenticatedUser, date_str: Optional[str] = None
    ) -> Dict[str, Any]:
        """Fetch authenticated user's meals and full nutritional summary for `date_str`."""
        target_date = (date_str or datetime.now(timezone.utc).date().isoformat())[:10]
        supabase = get_authed_supabase_client(user.access_token)

        try:
            res = (
                supabase.from_("food_diary")
                .select("*")
                .eq("user_id", user.id)
                .eq("consumed_at", target_date)
                .order("created_at", desc=False)
                .execute()
            )
            rows = [_format_entry(r) for r in (res.data or [])]
        except Exception as exc:
            err_msg = str(exc)
            logger.error(f"[FoodDiary] Failed to query food_diary for {user.id}: {err_msg}")
            _raise_if_schema_or_auth_error(err_msg)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to retrieve food diary entries.",
            )

        grouped: Dict[str, List[Dict[str, Any]]] = {m: [] for m in MEAL_ORDER}
        for row in rows:
            cat = row["meal_type"]
            if cat not in grouped:
                grouped[cat] = []
            grouped[cat].append(row)

        meal_groups = [
            {
                "id": f"meal-{cat.lower().replace(' ', '-')}",
                "meal": cat,
                "items": grouped[cat],
            }
            for cat in grouped
            if len(grouped[cat]) > 0
        ]

        summary = compute_daily_nutrition_summary(rows)
        return {
            "date": target_date,
            "entries": rows,
            "meals": meal_groups,
            "summary": summary,
            "totals": {
                "calories": summary["calories"],
                "protein": summary["protein"],
                "carbohydrates": summary["carbohydrates"],
                "fat": summary["fat"],
                "fiber": summary["fiber"],
                "sugar": summary["sugar"],
                "saturated_fat": summary["saturated_fat"],
                "micronutrients": summary["micronutrients"],
                "macros": summary["macros"],
            },
        }

    @staticmethod
    def get_daily_summary(
        user: AuthenticatedUser, date_str: Optional[str] = None
    ) -> Dict[str, Any]:
        """Return only the standardized nutritional summary for a date."""
        diary = NutritionService.get_food_diary(user, date_str=date_str)
        return {
            "date": diary["date"],
            **diary["summary"],
        }

    @staticmethod
    def get_food_diary_range(
        user: AuthenticatedUser,
        end_date_str: Optional[str] = None,
        lookback_days: int = 7,
    ) -> Dict[str, Any]:
        """
        Retrieve authenticated user's `public.food_diary` records across a recent
        window `[end_date - lookback_days + 1 .. end_date]` grouped per calendar day.
        Does NOT fabricate or average empty days.
        """
        lookback = max(1, min(int(lookback_days), 90))
        end_clean = (end_date_str or datetime.now(timezone.utc).date().isoformat())[:10]
        try:
            end_dt = date_cls.fromisoformat(end_clean)
        except ValueError:
            end_dt = datetime.now(timezone.utc).date()
            end_clean = end_dt.isoformat()

        start_dt = end_dt - timedelta(days=lookback - 1)
        start_clean = start_dt.isoformat()

        supabase = get_authed_supabase_client(user.access_token)
        try:
            res = (
                supabase.from_("food_diary")
                .select("*")
                .eq("user_id", user.id)
                .gte("consumed_at", start_clean)
                .lte("consumed_at", end_clean)
                .order("consumed_at", desc=False)
                .order("created_at", desc=False)
                .execute()
            )
            rows = [_format_entry(r) for r in (res.data or [])]
        except Exception as exc:
            err_msg = str(exc)
            logger.error(f"[FoodDiary] Failed range query for {user.id}: {err_msg}")
            _raise_if_schema_or_auth_error(err_msg)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to retrieve multi-day food diary entries.",
            )

        by_date: Dict[str, List[Dict[str, Any]]] = {}
        for row in rows:
            d_key = str(row.get("consumed_at") or end_clean)[:10]
            by_date.setdefault(d_key, []).append(row)

        daily_records: List[Dict[str, Any]] = []
        for d_key in sorted(by_date.keys()):
            day_rows = by_date[d_key]
            grouped: Dict[str, List[Dict[str, Any]]] = {m: [] for m in MEAL_ORDER}
            for r in day_rows:
                cat = r["meal_type"]
                grouped.setdefault(cat, []).append(r)
            meal_groups = [
                {
                    "id": f"meal-{cat.lower().replace(' ', '-')}",
                    "meal": cat,
                    "items": grouped[cat],
                }
                for cat in grouped
                if len(grouped[cat]) > 0
            ]
            daily_records.append(
                {
                    "date": d_key,
                    "entries": day_rows,
                    "meals": meal_groups,
                    "summary": compute_daily_nutrition_summary(day_rows),
                }
            )

        return {
            "start_date": start_clean,
            "end_date": end_clean,
            "lookback_days": lookback,
            "recorded_dates": [d["date"] for d in daily_records],
            "daily_records": daily_records,
            "total_entries": len(rows),
        }

    @staticmethod
    def add_entry(entry_data: Dict[str, Any], user: AuthenticatedUser) -> Dict[str, Any]:
        """
        Calculate proportional nutrients (when reference nutrition is present) and insert
        a food diary entry strictly owned by `user.id`.
        """
        supabase = get_authed_supabase_client(user.access_token)

        meal_type = _normalize_meal_display(
            entry_data.get("meal_type") or entry_data.get("meal_category")
        )
        consumed_at = (
            entry_data.get("consumed_at")
            or entry_data.get("consumption_date")
            or datetime.now(timezone.utc).date().isoformat()
        )[:10]

        portion_qty = float(entry_data["quantity"])
        unit = (entry_data.get("unit") or "serving").strip().lower()
        serving_display = entry_data.get("serving") or f"{portion_qty:g} {unit}"

        reference = entry_data.get("reference_nutrition")
        calories = entry_data.get("calories")
        protein = entry_data.get("protein")
        carbohydrates = entry_data.get("carbohydrates")
        fat = entry_data.get("fat") if entry_data.get("fat") is not None else entry_data.get("fats")
        micros_payload: Dict[str, Any] = dict(entry_data.get("micronutrients") or {})

        if isinstance(reference, dict):
            try:
                calc = calculate_nutrients_for_portion(reference, portion_qty, unit)
            except ValueError as exc:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=str(exc),
                )
            calories = calc["calories"]
            protein = calc["protein"]
            carbohydrates = calc["carbohydrates"]
            fat = calc["fat"]
            micros_payload = dict(calc["micronutrients"])
            for ext_macro in ("fiber", "sugar", "saturated_fat"):
                m_val = calc.get(ext_macro)
                micros_payload[ext_macro] = {
                    "label": ext_macro.replace("_", " ").title(),
                    "amount": m_val,
                    "unit": "g",
                    "available": m_val is not None,
                }
            micros_payload["_reference"] = reference
        elif (entry_data.get("food_source") or "manual") == "manual":
            # Build proportional reference from initial manual entry so future quantity edits scale accurately
            for ext_macro in ("fiber", "sugar", "saturated_fat"):
                if entry_data.get(ext_macro) is not None:
                    micros_payload[ext_macro] = {
                        "label": ext_macro.replace("_", " ").title(),
                        "amount": float(entry_data[ext_macro]),
                        "unit": "g",
                        "available": True,
                    }
            ref_micros_copy = {k: v for k, v in micros_payload.items() if k != "_reference"}
            base_ref = {
                "base_quantity": portion_qty,
                "base_unit": unit,
                "serving_size": 1.0 if unit == "serving" else None,
                "serving_unit": "serving" if unit == "serving" else None,
                "piece_weight": 1.0 if unit == "piece" else None,
                "piece_unit": "piece" if unit == "piece" else None,
                "calories": calories,
                "protein": protein,
                "carbohydrates": carbohydrates,
                "fat": fat,
                "fiber": entry_data.get("fiber"),
                "sugar": entry_data.get("sugar"),
                "saturated_fat": entry_data.get("saturated_fat"),
                "micronutrients": ref_micros_copy,
            }
            micros_payload["_reference"] = base_ref

        now_iso = datetime.now(timezone.utc).isoformat()
        payload = {
            "user_id": user.id,
            "food_name": entry_data["food_name"].strip(),
            "food_source": entry_data.get("food_source") or "manual",
            "food_external_id": entry_data.get("food_external_id"),
            "meal_type": meal_type,
            "quantity": serving_display,
            "portion_quantity": portion_qty,
            "unit": unit,
            "calories": float(calories) if calories is not None else None,
            "protein": float(protein) if protein is not None else None,
            "carbohydrates": float(carbohydrates) if carbohydrates is not None else None,
            "fats": float(fat) if fat is not None else None,
            "fiber": float(calc["fiber"]) if isinstance(reference, dict) and calc.get("fiber") is not None else (
                float(entry_data["fiber"]) if entry_data.get("fiber") is not None else None
            ),
            "sugar": float(calc["sugar"]) if isinstance(reference, dict) and calc.get("sugar") is not None else (
                float(entry_data["sugar"]) if entry_data.get("sugar") is not None else None
            ),
            "saturated_fat": float(calc["saturated_fat"]) if isinstance(reference, dict) and calc.get("saturated_fat") is not None else (
                float(entry_data["saturated_fat"]) if entry_data.get("saturated_fat") is not None else None
            ),
            "micronutrients": micros_payload,
            "consumed_at": consumed_at,
            "consumed_timestamp": now_iso,
            "updated_at": now_iso,
        }
        if entry_data.get("planned_occurrence_id"):
            payload["planned_occurrence_id"] = entry_data["planned_occurrence_id"]
        if entry_data.get("source_meal_plan_id"):
            payload["source_meal_plan_id"] = entry_data["source_meal_plan_id"]

        try:
            res = supabase.from_("food_diary").insert([payload]).execute()
            if res.data and len(res.data) > 0:
                return _format_entry(res.data[0])
            raise RuntimeError("Insert returned empty response.")
        except HTTPException:
            raise
        except Exception as exc:
            err_msg = str(exc)
            if _is_missing_extended_column_error(err_msg):
                logger.warning(
                    f"[FoodDiary] Extended columns missing on public.food_diary; retrying core-column insert for {user.id}."
                )
                core_payload = {
                    "user_id": payload["user_id"],
                    "food_name": payload["food_name"],
                    "meal_type": payload["meal_type"],
                    "quantity": payload["quantity"],
                    "calories": payload["calories"],
                    "protein": payload["protein"],
                    "carbohydrates": payload["carbohydrates"],
                    "fats": payload["fats"],
                    "fiber": payload["fiber"],
                    "sugar": payload["sugar"],
                    "saturated_fat": payload["saturated_fat"],
                    "consumed_at": payload["consumed_at"],
                }
                try:
                    res = supabase.from_("food_diary").insert([core_payload]).execute()
                    if res.data and len(res.data) > 0:
                        formatted = _format_entry(res.data[0])
                        formatted["schema_partial"] = True
                        return formatted
                except Exception as inner_exc:
                    inner_msg = str(inner_exc)
                    logger.error(f"[FoodDiary] Core-column fallback insert failed for {user.id}: {inner_msg}")
                    if "23502" in inner_msg or "not-null constraint" in inner_msg.lower():
                        raise HTTPException(
                            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                            detail="Database schema requires ALTER TABLE migration to store entries with unavailable nutrients.",
                        )
                    _raise_if_schema_or_auth_error(inner_msg)

            logger.error(f"[FoodDiary] Insert failed for {user.id}: {err_msg}")
            _raise_if_schema_or_auth_error(err_msg)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to save food diary entry.",
            )

    @staticmethod
    def update_entry(
        entry_id: str, entry_data: Dict[str, Any], user: AuthenticatedUser
    ) -> Dict[str, Any]:
        """
        Update a food diary item strictly owned by `user.id`.
        Automatically recalculates macro & micronutrients proportionally when quantity or unit
        changes and the entry stores its original reference basis.
        """
        supabase = get_authed_supabase_client(user.access_token)

        try:
            existing_res = (
                supabase.from_("food_diary")
                .select("*")
                .eq("id", entry_id)
                .eq("user_id", user.id)
                .limit(1)
                .execute()
            )
            if not existing_res.data:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Food diary entry not found or access denied.",
                )
            existing_row = existing_res.data[0]
        except HTTPException:
            raise
        except Exception as exc:
            err_msg = str(exc)
            logger.error(f"[FoodDiary] Pre-update lookup failed for {entry_id}: {err_msg}")
            _raise_if_schema_or_auth_error(err_msg)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to locate food diary entry.",
            )

        existing_formatted = _format_entry(existing_row)
        update_payload: Dict[str, Any] = {}

        if entry_data.get("food_name") is not None:
            update_payload["food_name"] = entry_data["food_name"].strip()
        if entry_data.get("meal_type") or entry_data.get("meal_category"):
            update_payload["meal_type"] = _normalize_meal_display(
                entry_data.get("meal_type") or entry_data.get("meal_category")
            )
        if entry_data.get("consumed_at") or entry_data.get("consumption_date"):
            update_payload["consumed_at"] = (
                entry_data.get("consumed_at") or entry_data.get("consumption_date")
            )[:10]

        new_qty = (
            float(entry_data["quantity"])
            if entry_data.get("quantity") is not None
            else existing_formatted["portion_quantity"]
        )
        new_unit = (
            entry_data["unit"].strip().lower()
            if entry_data.get("unit") is not None
            else existing_formatted["unit"]
        )
        qty_or_unit_changed = (
            entry_data.get("quantity") is not None or entry_data.get("unit") is not None
        )

        if qty_or_unit_changed:
            update_payload["portion_quantity"] = new_qty
            update_payload["unit"] = new_unit
            update_payload["quantity"] = entry_data.get("serving") or f"{new_qty:g} {new_unit}"

        explicit_macro_override = any(
            k in entry_data for k in ("calories", "protein", "carbohydrates", "fat", "fats")
        )
        ref = existing_formatted.get("reference_nutrition")

        if qty_or_unit_changed and ref and not explicit_macro_override:
            try:
                calc = calculate_nutrients_for_portion(ref, new_qty, new_unit)
            except ValueError as exc:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=str(exc),
                )
            update_payload["calories"] = calc["calories"]
            update_payload["protein"] = calc["protein"]
            update_payload["carbohydrates"] = calc["carbohydrates"]
            update_payload["fats"] = calc["fat"]
            micros = dict(calc["micronutrients"])
            for ext_macro in ("fiber", "sugar", "saturated_fat"):
                m_val = calc.get(ext_macro)
                micros[ext_macro] = {
                    "label": ext_macro.replace("_", " ").title(),
                    "amount": m_val,
                    "unit": "g",
                    "available": m_val is not None,
                }
            micros["_reference"] = ref
            update_payload["micronutrients"] = micros
        else:
            for field in ("calories", "protein", "carbohydrates"):
                if field in entry_data:
                    val = entry_data[field]
                    update_payload[field] = float(val) if val is not None else None
            if "fat" in entry_data or "fats" in entry_data:
                fat_val = entry_data.get("fat") if "fat" in entry_data else entry_data.get("fats")
                update_payload["fats"] = float(fat_val) if fat_val is not None else None
            if "micronutrients" in entry_data and entry_data["micronutrients"] is not None:
                micros = dict(entry_data["micronutrients"])
                if ref:
                    micros["_reference"] = ref
                update_payload["micronutrients"] = micros

        if not update_payload:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No valid fields provided for update.",
            )

        update_payload["updated_at"] = datetime.now(timezone.utc).isoformat()

        try:
            res = (
                supabase.from_("food_diary")
                .update(update_payload)
                .eq("id", entry_id)
                .eq("user_id", user.id)
                .execute()
            )
            if not res.data:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Food diary entry not found or access denied.",
                )
            return _format_entry(res.data[0])
        except HTTPException:
            raise
        except Exception as exc:
            err_msg = str(exc)
            if _is_missing_extended_column_error(err_msg):
                logger.warning(
                    f"[FoodDiary] Extended columns missing on public.food_diary; retrying core-column update for {entry_id}."
                )
                core_update = {
                    k: v
                    for k, v in update_payload.items()
                    if k in ("food_name", "meal_type", "quantity", "calories", "protein", "carbohydrates", "fats", "consumed_at")
                }
                if core_update:
                    try:
                        res = (
                            supabase.from_("food_diary")
                            .update(core_update)
                            .eq("id", entry_id)
                            .eq("user_id", user.id)
                            .execute()
                        )
                        if res.data:
                            formatted = _format_entry(res.data[0])
                            formatted["schema_partial"] = True
                            return formatted
                    except Exception as inner_exc:
                        _raise_if_schema_or_auth_error(str(inner_exc))

            logger.error(f"[FoodDiary] Update failed for {entry_id}: {err_msg}")
            _raise_if_schema_or_auth_error(err_msg)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to update food diary entry.",
            )

    @staticmethod
    def delete_entry(entry_id: str, user: AuthenticatedUser) -> bool:
        """Delete a food diary item strictly owned by `user.id`."""
        supabase = get_authed_supabase_client(user.access_token)

        try:
            res = (
                supabase.from_("food_diary")
                .delete()
                .eq("id", entry_id)
                .eq("user_id", user.id)
                .execute()
            )
            if not res.data:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Food diary entry not found or access denied.",
                )
            # If this food entry was linked to a scheduled meal occurrence, revert occurrence cleanly
            try:
                occ_res = (
                    supabase.from_("meal_plan_occurrences")
                    .select("id, is_modified")
                    .eq("food_diary_entry_id", entry_id)
                    .eq("user_id", user.id)
                    .execute()
                )
                for occ in occ_res.data or []:
                    reverted_status = "modified" if occ.get("is_modified") else "planned"
                    (
                        supabase.from_("meal_plan_occurrences")
                        .update(
                            {
                                "status": reverted_status,
                                "food_diary_entry_id": None,
                                "completed_at": None,
                                "updated_at": datetime.now(timezone.utc).isoformat(),
                            }
                        )
                        .eq("id", occ["id"])
                        .eq("user_id", user.id)
                        .execute()
                    )
            except Exception as sync_exc:
                logger.debug(f"[FoodDiary] Non-fatal occurrence unlink check for {entry_id}: {sync_exc}")
            return True
        except HTTPException:
            raise
        except Exception as exc:
            logger.error(f"[FoodDiary] Delete failed for {entry_id}: {exc}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to delete food diary entry.",
            )
