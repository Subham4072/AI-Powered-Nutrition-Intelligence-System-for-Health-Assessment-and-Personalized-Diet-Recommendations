"""
Nutrition & Food Diary Service.

Strictly manages user-owned meal records in `public.food_diary` scoped by
the authenticated user's verified UUID (`user_id = current_user.id`).
Zero demonstration/hardcoded fallback meals are returned.
"""

import logging
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone
from fastapi import HTTPException, status
from services.supabase_service import get_authed_supabase_client
from utils.auth_deps import AuthenticatedUser

logger = logging.getLogger("vitanex.nutrition")

MEAL_ORDER = ["Breakfast", "Lunch", "Evening Snack", "Dinner"]


def _format_entry(row: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize database row fields for frontend compatibility."""
    meal_type = row.get("meal_type") or "Breakfast"
    quantity = row.get("quantity") or row.get("serving") or "1 serving"
    fats_val = row.get("fats") if row.get("fats") is not None else row.get("fat")
    return {
        "id": row.get("id"),
        "user_id": row.get("user_id"),
        "food_name": row.get("food_name"),
        "name": row.get("food_name"),
        "meal_type": meal_type,
        "meal_category": meal_type,
        "quantity": quantity,
        "serving": quantity,
        "calories": float(row.get("calories") or 0),
        "protein": float(row.get("protein") or 0),
        "carbohydrates": float(row.get("carbohydrates") or 0),
        "carbs": float(row.get("carbohydrates") or 0),
        "fats": float(fats_val or 0),
        "fat": float(fats_val or 0),
        "consumed_at": row.get("consumed_at"),
        "consumption_date": row.get("consumed_at"),
        "created_at": row.get("created_at"),
    }


def compute_totals(entries: List[Dict[str, Any]]) -> Dict[str, float]:
    """Calculate exact nutritional totals from saved food diary records."""
    totals = {"calories": 0.0, "protein": 0.0, "carbohydrates": 0.0, "fat": 0.0}
    for item in entries:
        totals["calories"] += float(item.get("calories") or 0)
        totals["protein"] += float(item.get("protein") or 0)
        totals["carbohydrates"] += float(item.get("carbohydrates") or 0)
        totals["fat"] += float(item.get("fats") if item.get("fats") is not None else (item.get("fat") or 0))
    return {k: round(v, 1) for k, v in totals.items()}


class NutritionService:
    @staticmethod
    def get_food_diary(
        user: AuthenticatedUser, date_str: Optional[str] = None
    ) -> Dict[str, Any]:
        """Fetch authenticated user's meals for a specific date from `public.food_diary`."""
        target_date = date_str or datetime.now(timezone.utc).date().isoformat()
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
            if "PGRST205" in err_msg or "not find" in err_msg.lower():
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Database table 'public.food_diary' is missing in Supabase Cloud.",
                )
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

        return {
            "date": target_date,
            "entries": rows,
            "meals": meal_groups,
            "totals": compute_totals(rows),
        }

    @staticmethod
    def add_entry(entry_data: Dict[str, Any], user: AuthenticatedUser) -> Dict[str, Any]:
        """Insert a food diary entry owned by the authenticated user."""
        supabase = get_authed_supabase_client(user.access_token)

        meal_type = (entry_data.get("meal_type") or entry_data.get("meal_category") or "Breakfast").strip()
        consumed_at = (
            entry_data.get("consumed_at")
            or entry_data.get("consumption_date")
            or datetime.now(timezone.utc).date().isoformat()
        )
        quantity = (entry_data.get("quantity") or entry_data.get("serving") or "1 serving").strip()
        fats_val = entry_data.get("fats") if entry_data.get("fats") is not None else entry_data.get("fat")

        payload = {
            "user_id": user.id,
            "food_name": entry_data["food_name"].strip(),
            "meal_type": meal_type,
            "quantity": quantity,
            "calories": float(entry_data.get("calories") or 0),
            "protein": float(entry_data.get("protein") or 0),
            "carbohydrates": float(entry_data.get("carbohydrates") or 0),
            "fats": float(fats_val or 0),
            "consumed_at": consumed_at,
        }

        try:
            res = supabase.from_("food_diary").insert([payload]).execute()
            if res.data and len(res.data) > 0:
                return _format_entry(res.data[0])
            raise RuntimeError("Insert returned empty response.")
        except Exception as exc:
            err_msg = str(exc)
            logger.error(f"[FoodDiary] Insert failed for {user.id}: {err_msg}")
            if "PGRST205" in err_msg or "not find" in err_msg.lower():
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Database table 'public.food_diary' is missing in Supabase Cloud.",
                )
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to save food diary entry.",
            )

    @staticmethod
    def update_entry(
        entry_id: str, entry_data: Dict[str, Any], user: AuthenticatedUser
    ) -> Dict[str, Any]:
        """Update a food diary item strictly owned by the authenticated user."""
        supabase = get_authed_supabase_client(user.access_token)

        update_payload: Dict[str, Any] = {}
        if "food_name" in entry_data and entry_data["food_name"] is not None:
            update_payload["food_name"] = entry_data["food_name"].strip()
        if entry_data.get("meal_type") or entry_data.get("meal_category"):
            update_payload["meal_type"] = (
                entry_data.get("meal_type") or entry_data.get("meal_category")
            ).strip()
        if entry_data.get("quantity") is not None or entry_data.get("serving") is not None:
            update_payload["quantity"] = (
                entry_data.get("quantity") or entry_data.get("serving")
            ).strip()
        for num_field in ("calories", "protein", "carbohydrates"):
            if num_field in entry_data and entry_data[num_field] is not None:
                update_payload[num_field] = float(entry_data[num_field])
        if entry_data.get("fats") is not None or entry_data.get("fat") is not None:
            fats_val = entry_data.get("fats") if entry_data.get("fats") is not None else entry_data.get("fat")
            update_payload["fats"] = float(fats_val)
        if entry_data.get("consumed_at") or entry_data.get("consumption_date"):
            update_payload["consumed_at"] = (
                entry_data.get("consumed_at") or entry_data.get("consumption_date")
            )

        if not update_payload:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No valid fields provided for update.",
            )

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
            logger.error(f"[FoodDiary] Update failed for {entry_id}: {exc}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to update food diary entry.",
            )

    @staticmethod
    def delete_entry(entry_id: str, user: AuthenticatedUser) -> bool:
        """Delete a food diary item strictly owned by the authenticated user."""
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
            return True
        except HTTPException:
            raise
        except Exception as exc:
            logger.error(f"[FoodDiary] Delete failed for {entry_id}: {exc}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to delete food diary entry.",
            )
