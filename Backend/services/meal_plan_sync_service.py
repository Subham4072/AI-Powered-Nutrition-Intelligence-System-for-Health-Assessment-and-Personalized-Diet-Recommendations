"""
7-Day Meal Plan Activation, Recurring Date Scheduling & Food Diary Synchronization Service.

Core architectural guarantees:
1. Strict Planned vs. Consumed separation:
   - Activating a plan (`POST /api/meal-plans/{plan_id}/activate`) schedules the 7-day plan
     across recurring calendar cycles `(local_date - activation_start_date) % 7` WITHOUT creating
     Food Diary consumption entries or duplicating meal plans every 7 days.
   - Only user confirmation (`Mark as Eaten` -> `/consume`) creates a linked `public.food_diary` entry
     via `NutritionService.add_entry`, enforcing idempotency (`planned_occurrence_id`).
   - Skipped meals never contribute to actual intake or completed adherence counts.
2. Timezone & Date Accuracy:
   - Uses user-supplied / stored IANA timezone (`ZoneInfo`) to resolve the active plan day.
   - Handles pre-activation (`upcoming`) dates safely without exposing future schedules as active.
3. Dated Occurrences & Scoped Customization:
   - Each date keeps independent status (`planned`, `completed`, `skipped`, `modified`) in
     `public.meal_plan_occurrences`. Week 1 Monday Completed never auto-completes Week 2 Monday.
   - Customizations support `"this_date"` (override stored strictly on `meal_plan_occurrences`) OR
     `"future_repetitions"` (updates recurring `meal_plan_items` template without mutating
     historical consumed entries).
4. Replacement Plan Integrity:
   - Activating a replacement plan deactivates the prior active plan (`is_active = False`) while
     preserving all historical `meal_plans`, `food_diary`, and `progress_snapshots` records.
"""

from __future__ import annotations

import logging
from datetime import date as date_cls, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from fastapi import HTTPException, status

from ml_engine.recommendation.food_reference_db import (
    build_unified_food_catalog,
    is_food_compatible,
)
from schemas.food_diary import CANONICAL_MEAL_MAP
from services.meal_planner_service import (
    MEAL_TEMPLATE_CATALOG,
    MealPlannerService,
    _aggregate_day_nutrition,
    _compute_template_nutrition,
    _resolve_plan_constraints,
    resolve_and_compute_meal_ingredients,
)
from services.nutrition_service import NutritionService
from services.recipe_service import RecipeService
from services.supabase_service import get_authed_supabase_client
from services.weeks5_6_db_utils import raise_weeks5_6_db_error
from utils.auth_deps import AuthenticatedUser
from utils.nutrition_calc import TRACKED_MICRONUTRIENTS

logger = logging.getLogger("vitanex.meal_plan_sync")


def resolve_local_date(
    date_str: Optional[str] = None,
    tz_name: Optional[str] = None,
) -> Tuple[date_cls, str]:
    """
    Resolve YYYY-MM-DD local date cleanly in the supplied IANA timezone (defaulting safely to UTC).
    """
    clean_tz = (tz_name or "UTC").strip() or "UTC"
    try:
        tz = ZoneInfo(clean_tz)
    except (ZoneInfoNotFoundError, Exception):
        tz = timezone.utc
        clean_tz = "UTC"

    if date_str:
        clean_d = str(date_str).strip()[:10]
        try:
            return date_cls.fromisoformat(clean_d), clean_tz
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid date format. Expected YYYY-MM-DD.",
            )

    local_now = datetime.now(timezone.utc).astimezone(tz)
    return local_now.date(), clean_tz


def _map_slot_to_diary_category(meal_slot: str) -> str:
    clean = (meal_slot or "Snacks").strip().lower()
    return CANONICAL_MEAL_MAP.get(clean, "Snacks")


def _compute_planned_day_nutrition(resolved_meals: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Sum verified planned macros & micronutrients cleanly using existing `_aggregate_day_nutrition`."""
    agg = _aggregate_day_nutrition(resolved_meals)
    macros = agg["macros"]
    micros = agg["micronutrients"]
    return {
        "calories": macros.get("calories"),
        "protein": macros.get("protein"),
        "carbohydrates": macros.get("carbohydrates"),
        "fat": macros.get("fat"),
        "fiber": macros.get("fiber"),
        "sugar": macros.get("sugar"),
        "saturated_fat": macros.get("saturated_fat"),
        "macros": {
            mk: {
                "total": macros.get(mk),
                "status": "available" if macros.get(mk) is not None else "unavailable",
            }
            for mk in ("calories", "protein", "carbohydrates", "fat", "fiber", "sugar", "saturated_fat")
        },
        "micronutrients": micros,
    }


def _merge_occurrence_with_template(
    occ_row: Dict[str, Any],
    template_item: Dict[str, Any],
    diary_entry_ids: Optional[set] = None,
) -> Dict[str, Any]:
    """Combine recurring `meal_plan_items` template with any per-date override in `meal_plan_occurrences`."""
    is_mod = bool(occ_row.get("is_modified"))
    dish_name = occ_row.get("override_dish_name") if is_mod and occ_row.get("override_dish_name") else template_item["dish_name"]
    ingredients = occ_row.get("override_ingredients") if is_mod and occ_row.get("override_ingredients") is not None else template_item["ingredients"]
    nutrients = occ_row.get("override_nutritional_totals") if is_mod and occ_row.get("override_nutritional_totals") is not None else template_item["nutritional_totals"]
    micros = occ_row.get("override_micronutrient_totals") if is_mod and occ_row.get("override_micronutrient_totals") is not None else template_item["micronutrient_totals"]
    recipe_data = occ_row.get("override_recipe_data") if is_mod and occ_row.get("override_recipe_data") is not None else template_item["recipe_data"]

    linked_diary_id = occ_row.get("food_diary_entry_id")
    status_val = occ_row.get("status") or "planned"
    if linked_diary_id and diary_entry_ids is not None and linked_diary_id not in diary_entry_ids:
        linked_diary_id = None
        if status_val == "completed":
            status_val = "modified" if is_mod else "planned"

    return {
        "occurrence_id": occ_row.get("id"),
        "id": occ_row.get("id"),
        "meal_plan_id": occ_row.get("meal_plan_id") or template_item.get("meal_plan_id"),
        "meal_plan_item_id": template_item.get("id"),
        "occurrence_date": str(occ_row.get("occurrence_date") or "")[:10],
        "day_number": int(occ_row.get("day_number") or template_item.get("day_number") or 1),
        "meal_slot": occ_row.get("meal_slot") or template_item.get("meal_slot"),
        "slot_order": int(occ_row.get("slot_order") or template_item.get("slot_order") or 1),
        "diary_category": _map_slot_to_diary_category(occ_row.get("meal_slot") or template_item.get("meal_slot")),
        "status": status_val,
        "is_modified": is_mod,
        "dish_name": dish_name,
        "ingredients": ingredients or [],
        "nutritional_totals": nutrients or {},
        "micronutrient_totals": micros or {},
        "target_nutrients_addressed": template_item.get("target_nutrients_addressed") or [],
        "recipe_data": recipe_data or {},
        "food_diary_entry_id": linked_diary_id,
        "completed_at": occ_row.get("completed_at"),
        "notes": occ_row.get("notes"),
    }


def _build_diary_payload_from_meal(
    resolved_meal: Dict[str, Any],
    servings_consumed: float = 1.0,
) -> Dict[str, Any]:
    """
    Build a proportional Food Diary `FoodDiaryCreate` dict from a resolved planned meal
    using ONLY verified nutrient sums without converting missing values (`None`) to zero.
    """
    scale = float(servings_consumed or 1.0)
    nt = resolved_meal.get("nutritional_totals") or {}
    mt = resolved_meal.get("micronutrient_totals") or {}

    def _scaled_opt(val: Any, dec: int = 2) -> Optional[float]:
        if val is None:
            return None
        return round(float(val) * scale, dec)

    base_micros: Dict[str, Any] = {}
    scaled_micros: Dict[str, Any] = {}
    for m_key, m_label, m_unit in TRACKED_MICRONUTRIENTS:
        m_obj = mt.get(m_key)
        raw_amt = m_obj.get("amount") if isinstance(m_obj, dict) else m_obj
        is_avail = (m_obj.get("available", True) if isinstance(m_obj, dict) else True) and raw_amt is not None
        if is_avail:
            base_micros[m_key] = {"label": m_label, "amount": round(float(raw_amt), 3), "unit": m_unit, "available": True}
            scaled_micros[m_key] = {"label": m_label, "amount": round(float(raw_amt) * scale, 2), "unit": m_unit, "available": True}
        else:
            base_micros[m_key] = {"label": m_label, "amount": None, "unit": m_unit, "available": False}
            scaled_micros[m_key] = {"label": m_label, "amount": None, "unit": m_unit, "available": False}

    reference_nutrition = {
        "base_quantity": 1.0,
        "base_unit": "serving",
        "serving_size": 1.0,
        "serving_unit": "serving",
        "serving_description": "1 planned meal serving",
        "calories": nt.get("calories"),
        "protein": nt.get("protein"),
        "carbohydrates": nt.get("carbohydrates"),
        "fat": nt.get("fat"),
        "fiber": nt.get("fiber"),
        "sugar": nt.get("sugar"),
        "saturated_fat": nt.get("saturated_fat"),
        "micronutrients": base_micros,
    }

    return {
        "food_name": resolved_meal["dish_name"],
        "food_source": "meal_plan",
        "food_external_id": str(resolved_meal["meal_plan_item_id"]),
        "meal_type": resolved_meal["diary_category"],
        "meal_category": resolved_meal["diary_category"],
        "quantity": round(scale, 2),
        "portion_quantity": round(scale, 2),
        "unit": "serving",
        "serving": f"{scale:g} serving",
        "calories": _scaled_opt(nt.get("calories"), 1),
        "protein": _scaled_opt(nt.get("protein"), 1),
        "carbohydrates": _scaled_opt(nt.get("carbohydrates"), 1),
        "fat": _scaled_opt(nt.get("fat"), 1),
        "fiber": _scaled_opt(nt.get("fiber"), 1),
        "sugar": _scaled_opt(nt.get("sugar"), 1),
        "saturated_fat": _scaled_opt(nt.get("saturated_fat"), 1),
        "micronutrients": scaled_micros,
        "reference_nutrition": reference_nutrition,
        "consumed_at": resolved_meal["occurrence_date"],
        "consumption_date": resolved_meal["occurrence_date"],
        "planned_occurrence_id": resolved_meal["occurrence_id"],
        "source_meal_plan_id": resolved_meal["meal_plan_id"],
    }


def _compute_dated_adherence_summary(
    plan_row: Dict[str, Any],
    occ_rows_for_plan: List[Dict[str, Any]],
    ref_local_date: date_cls,
    day_meals: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Calculate dated occurrence adherence strictly:
      Adherence = Completed Scheduled Meals / Eligible Scheduled Meals * 100
    Never counts future scheduled meals as missed, nor skipped meals as consumed.
    """
    act_str = str(plan_row.get("activation_start_date") or "")[:10]
    eligible_meals = 0
    if act_str:
        try:
            act_dt = date_cls.fromisoformat(act_str)
            if ref_local_date >= act_dt:
                days_elapsed = (ref_local_date - act_dt).days + 1
                eligible_meals = days_elapsed * 5
        except ValueError:
            pass

    eligible_occs = [
        o for o in occ_rows_for_plan
        if str(o.get("occurrence_date") or "")[:10] <= ref_local_date.isoformat()
        and (not act_str or str(o.get("occurrence_date") or "")[:10] >= act_str)
    ]
    completed_total = sum(1 for o in eligible_occs if o.get("status") == "completed")
    skipped_total = sum(1 for o in eligible_occs if o.get("status") == "skipped")

    today_completed = sum(1 for m in day_meals if m.get("status") == "completed")
    today_skipped = sum(1 for m in day_meals if m.get("status") == "skipped")
    today_modified = sum(1 for m in day_meals if m.get("status") == "modified" or m.get("is_modified"))
    today_planned = sum(1 for m in day_meals if m.get("status") in ("planned", "modified"))

    cycle_adherence_pct = (
        round((completed_total / eligible_meals) * 100.0, 1)
        if eligible_meals > 0
        else 0.0
    )
    today_adherence_pct = (
        round((today_completed / len(day_meals)) * 100.0, 1)
        if day_meals
        else 0.0
    )

    return {
        "eligible_scheduled_meals": eligible_meals,
        "completed_meals": completed_total,
        "skipped_meals": skipped_total,
        "adherence_percentage": cycle_adherence_pct,
        "today_total_meals": len(day_meals),
        "today_completed": today_completed,
        "today_skipped": today_skipped,
        "today_modified": today_modified,
        "today_remaining_planned": today_planned,
        "today_adherence_percentage": today_adherence_pct,
    }


class MealPlanSyncService:
    @staticmethod
    def activate_plan(
        plan_id: str,
        payload: Dict[str, Any],
        user: AuthenticatedUser,
    ) -> Dict[str, Any]:
        """
        One-click activation of a validated 7-day meal plan for recurring scheduling in Food Diary.
        Idempotent when the same plan is already active (`already_active=True`).
        """
        plan = MealPlannerService.get_plan_by_id(plan_id, user)
        days = plan.get("days") or []
        all_items = [m for d in days for m in (d.get("meals") or [])]
        if len(days) != 7 or len(all_items) < 35:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Only complete 7-day meal plans (7 days × 5 meals) can be activated.",
            )

        # Resolve user timezone & activation date
        local_today, clean_tz = resolve_local_date(
            date_str=payload.get("activation_start_date"),
            tz_name=payload.get("timezone"),
        )
        act_date_iso = local_today.isoformat()
        now_iso = datetime.now(timezone.utc).isoformat()
        supabase = get_authed_supabase_client(user.access_token)

        # Idempotency check if this exact plan is already active
        if plan.get("is_active"):
            schedule_info = MealPlanSyncService.get_active_plan(
                user, date_str=act_date_iso, tz_name=plan.get("user_timezone") or clean_tz
            )
            return {
                "already_active": True,
                "message": "This meal plan is already active.",
                "plan": schedule_info,
            }

        # Check if another plan is currently active for this user
        try:
            active_res = (
                supabase.from_("meal_plans")
                .select("id, plan_title, activation_start_date, is_active")
                .eq("user_id", user.id)
                .eq("is_active", True)
                .execute()
            )
        except Exception as exc:
            raise_weeks5_6_db_error(exc, "meal_plans", user.id, "check active plan")
            active_res = None

        other_active = [r for r in (active_res.data or []) if r.get("id") != plan_id] if active_res else []
        if other_active and not payload.get("replace_existing", False):
            prev = other_active[0]
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "active_plan_exists",
                    "message": (
                        f"'{prev.get('plan_title')}' is currently active (started {prev.get('activation_start_date')}). "
                        "Confirm replacing your active plan to switch without deleting historical Food Diary entries."
                    ),
                    "active_plan_id": prev.get("id"),
                    "active_plan_title": prev.get("plan_title"),
                    "activation_start_date": prev.get("activation_start_date"),
                },
            )

        # Deactivate prior active plan(s) cleanly WITHOUT deleting historical occurrences or diary logs
        for prev in other_active:
            try:
                (
                    supabase.from_("meal_plans")
                    .update(
                        {
                            "is_active": False,
                            "status": "inactive",
                            "deactivated_at": now_iso,
                            "updated_at": now_iso,
                        }
                    )
                    .eq("id", prev["id"])
                    .eq("user_id", user.id)
                    .execute()
                )
            except Exception as exc:
                raise_weeks5_6_db_error(exc, "meal_plans", user.id, "deactivate prior plan")

        # Activate target plan
        try:
            (
                supabase.from_("meal_plans")
                .update(
                    {
                        "is_active": True,
                        "status": "active",
                        "activation_start_date": act_date_iso,
                        "activated_at": now_iso,
                        "deactivated_at": None,
                        "user_timezone": clean_tz,
                        "updated_at": now_iso,
                    }
                )
                .eq("id", plan_id)
                .eq("user_id", user.id)
                .execute()
            )
        except Exception as exc:
            raise_weeks5_6_db_error(exc, "meal_plans", user.id, "activate meal plan")

        schedule_info = MealPlanSyncService.get_active_plan(
            user, date_str=act_date_iso, tz_name=clean_tz
        )
        return {
            "already_active": False,
            "replaced_previous": len(other_active) > 0,
            "message": "7-Day Meal Plan activated and synchronized with your Food Diary.",
            "plan": schedule_info,
        }

    @staticmethod
    def deactivate_plan(plan_id: str, user: AuthenticatedUser) -> Dict[str, Any]:
        """Deactivate a plan cleanly while preserving all history."""
        _ = MealPlannerService.get_plan_by_id(plan_id, user)
        now_iso = datetime.now(timezone.utc).isoformat()
        supabase = get_authed_supabase_client(user.access_token)
        try:
            (
                supabase.from_("meal_plans")
                .update(
                    {
                        "is_active": False,
                        "status": "inactive",
                        "deactivated_at": now_iso,
                        "updated_at": now_iso,
                    }
                )
                .eq("id", plan_id)
                .eq("user_id", user.id)
                .execute()
            )
            return MealPlannerService.get_plan_by_id(plan_id, user)
        except Exception as exc:
            raise_weeks5_6_db_error(exc, "meal_plans", user.id, "deactivate meal plan")
            raise

    @staticmethod
    def get_active_plan(
        user: AuthenticatedUser,
        date_str: Optional[str] = None,
        tz_name: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        """Retrieve user's currently active meal plan plus deterministic cycle/day metadata for `date_str`."""
        supabase = get_authed_supabase_client(user.access_token)
        try:
            res = (
                supabase.from_("meal_plans")
                .select("*")
                .eq("user_id", user.id)
                .eq("is_active", True)
                .order("activated_at", desc=True)
                .limit(1)
                .execute()
            )
        except Exception as exc:
            raise_weeks5_6_db_error(exc, "meal_plans", user.id, "fetch active plan")
            return None

        if not res.data:
            return None

        plan_row = res.data[0]
        effective_tz = tz_name or plan_row.get("user_timezone") or "UTC"
        target_dt, resolved_tz = resolve_local_date(date_str=date_str, tz_name=effective_tz)

        full_plan = MealPlannerService.get_plan_by_id(plan_row["id"], user)
        act_str = str(plan_row.get("activation_start_date") or plan_row.get("start_date") or "")[:10]
        act_dt = date_cls.fromisoformat(act_str)
        delta_days = (target_dt - act_dt).days

        if delta_days < 0:
            full_plan["schedule_context"] = {
                "target_date": target_dt.isoformat(),
                "timezone": resolved_tz,
                "activation_start_date": act_dt.isoformat(),
                "schedule_state": "upcoming",
                "days_until_start": abs(delta_days),
                "cycle_number": 0,
                "active_day_number": None,
                "next_scheduled_date": act_dt.isoformat(),
                "next_scheduled_day_number": 1,
            }
        else:
            day_num = (delta_days % 7) + 1
            cycle_num = (delta_days // 7) + 1
            tomorrow_dt = target_dt + timedelta(days=1)
            next_day_num = ((delta_days + 1) % 7) + 1
            full_plan["schedule_context"] = {
                "target_date": target_dt.isoformat(),
                "timezone": resolved_tz,
                "activation_start_date": act_dt.isoformat(),
                "schedule_state": "active",
                "days_until_start": 0,
                "cycle_number": cycle_num,
                "active_day_number": day_num,
                "next_scheduled_date": tomorrow_dt.isoformat(),
                "next_scheduled_day_number": next_day_num,
            }

        return full_plan

    @staticmethod
    def get_planned_meals_for_date(
        user: AuthenticatedUser,
        date_str: Optional[str] = None,
        tz_name: Optional[str] = None,
        create_if_missing: bool = True,
    ) -> Dict[str, Any]:
        """
        Resolve the 5 recurring planned meals for `date_str` (with per-date overrides & statuses).
        Idempotently ensures `meal_plan_occurrences` rows exist when `create_if_missing=True` and
        date >= `activation_start_date`.
        """
        active_plan = MealPlanSyncService.get_active_plan(user, date_str=date_str, tz_name=tz_name)
        if not active_plan:
            target_dt, resolved_tz = resolve_local_date(date_str=date_str, tz_name=tz_name)
            return {
                "has_active_plan": False,
                "schedule_state": "no_active_plan",
                "date": target_dt.isoformat(),
                "timezone": resolved_tz,
                "active_plan": None,
                "day_number": None,
                "cycle_number": None,
                "planned_meals": [],
                "planned_nutrition": _compute_planned_day_nutrition([]),
                "adherence": None,
            }

        ctx = active_plan["schedule_context"]
        target_iso = ctx["target_date"]
        target_dt = date_cls.fromisoformat(target_iso)

        plan_summary_meta = {
            "id": active_plan["id"],
            "plan_title": active_plan["plan_title"],
            "activation_start_date": ctx["activation_start_date"],
            "user_timezone": ctx["timezone"],
            "activated_at": active_plan.get("activated_at"),
            "target_nutrients": active_plan.get("target_nutrients") or [],
            "profile_snapshot": active_plan.get("profile_snapshot") or {},
        }

        if ctx["schedule_state"] == "upcoming":
            day1_preview = next((d for d in active_plan["days"] if int(d["day_number"]) == 1), None)
            return {
                "has_active_plan": True,
                "schedule_state": "upcoming",
                "date": target_iso,
                "timezone": ctx["timezone"],
                "active_plan": plan_summary_meta,
                "schedule_context": ctx,
                "day_number": None,
                "cycle_number": 0,
                "planned_meals": [],
                "upcoming_day1_preview": (day1_preview or {}).get("meals") or [],
                "planned_nutrition": _compute_planned_day_nutrition([]),
                "adherence": None,
            }

        day_num = int(ctx["active_day_number"])
        day_obj = next((d for d in active_plan["days"] if int(d["day_number"]) == day_num), None)
        template_meals = sorted((day_obj or {}).get("meals") or [], key=lambda m: int(m.get("slot_order") or 1))
        template_by_item_id = {m["id"]: m for m in template_meals}

        supabase = get_authed_supabase_client(user.access_token)
        try:
            occ_res = (
                supabase.from_("meal_plan_occurrences")
                .select("*")
                .eq("user_id", user.id)
                .eq("meal_plan_id", active_plan["id"])
                .eq("occurrence_date", target_iso)
                .order("slot_order", desc=False)
                .execute()
            )
            occ_rows = list(occ_res.data or [])
        except Exception as exc:
            raise_weeks5_6_db_error(exc, "meal_plan_occurrences", user.id, "fetch occurrences")
            occ_rows = []

        existing_item_ids = {r.get("meal_plan_item_id") for r in occ_rows}
        missing_templates = [m for m in template_meals if m["id"] not in existing_item_ids]

        if missing_templates and create_if_missing:
            now_iso = datetime.now(timezone.utc).isoformat()
            to_insert = [
                {
                    "user_id": user.id,
                    "meal_plan_id": active_plan["id"],
                    "meal_plan_item_id": tmpl["id"],
                    "occurrence_date": target_iso,
                    "day_number": day_num,
                    "meal_slot": tmpl["meal_slot"],
                    "slot_order": int(tmpl.get("slot_order") or 1),
                    "status": "planned",
                    "is_modified": False,
                    "created_at": now_iso,
                    "updated_at": now_iso,
                }
                for tmpl in missing_templates
            ]
            try:
                ins_res = supabase.from_("meal_plan_occurrences").insert(to_insert).execute()
                if ins_res.data:
                    occ_rows.extend(ins_res.data)
            except Exception as exc:
                err_low = str(exc).lower()
                if "23505" in err_low or "duplicate" in err_low or "unique" in err_low:
                    # Race-safe re-read
                    occ_res = (
                        supabase.from_("meal_plan_occurrences")
                        .select("*")
                        .eq("user_id", user.id)
                        .eq("meal_plan_id", active_plan["id"])
                        .eq("occurrence_date", target_iso)
                        .order("slot_order", desc=False)
                        .execute()
                    )
                    occ_rows = list(occ_res.data or [])
                else:
                    raise_weeks5_6_db_error(exc, "meal_plan_occurrences", user.id, "create occurrences")

        # Verify whether any referenced food_diary_entry_id still exists
        linked_ids = {r.get("food_diary_entry_id") for r in occ_rows if r.get("food_diary_entry_id")}
        existing_diary_ids: Optional[set] = None
        if linked_ids:
            try:
                fd_res = (
                    supabase.from_("food_diary")
                    .select("id")
                    .eq("user_id", user.id)
                    .eq("consumed_at", target_iso)
                    .execute()
                )
                existing_diary_ids = {r["id"] for r in (fd_res.data or [])}
            except Exception:
                existing_diary_ids = None

        occ_by_item_id = {r.get("meal_plan_item_id"): r for r in occ_rows}
        resolved_meals: List[Dict[str, Any]] = []
        for tmpl in template_meals:
            occ_row = occ_by_item_id.get(tmpl["id"]) or {
                "id": None,
                "meal_plan_id": active_plan["id"],
                "meal_plan_item_id": tmpl["id"],
                "occurrence_date": target_iso,
                "day_number": day_num,
                "meal_slot": tmpl["meal_slot"],
                "slot_order": tmpl.get("slot_order"),
                "status": "planned",
                "is_modified": False,
            }
            resolved_meals.append(_merge_occurrence_with_template(occ_row, tmpl, existing_diary_ids))

        # Fetch all occurrences up to local today for eligible adherence calc
        today_local, _ = resolve_local_date(date_str=None, tz_name=ctx["timezone"])
        ref_dt = min(today_local, target_dt) if target_dt <= today_local else today_local
        try:
            all_occ_res = (
                supabase.from_("meal_plan_occurrences")
                .select("id, occurrence_date, status, is_modified")
                .eq("user_id", user.id)
                .eq("meal_plan_id", active_plan["id"])
                .execute()
            )
            all_occ_rows = all_occ_res.data or []
        except Exception:
            all_occ_rows = occ_rows

        adherence = _compute_dated_adherence_summary(active_plan, all_occ_rows, ref_dt, resolved_meals)
        planned_nutrition = _compute_planned_day_nutrition(resolved_meals)

        return {
            "has_active_plan": True,
            "schedule_state": "active",
            "date": target_iso,
            "timezone": ctx["timezone"],
            "active_plan": plan_summary_meta,
            "schedule_context": ctx,
            "day_number": day_num,
            "cycle_number": ctx["cycle_number"],
            "planned_meals": resolved_meals,
            "planned_nutrition": planned_nutrition,
            "adherence": adherence,
        }

    @staticmethod
    def _get_owned_occurrence(occurrence_id: str, user: AuthenticatedUser) -> Tuple[Dict[str, Any], Dict[str, Any], Dict[str, Any]]:
        """Fetch occurrence row, parent active/owned plan, and underlying meal_plan_items template."""
        supabase = get_authed_supabase_client(user.access_token)
        try:
            occ_res = (
                supabase.from_("meal_plan_occurrences")
                .select("*")
                .eq("id", occurrence_id)
                .eq("user_id", user.id)
                .limit(1)
                .execute()
            )
        except Exception as exc:
            raise_weeks5_6_db_error(exc, "meal_plan_occurrences", user.id, "fetch occurrence")
            raise

        if not occ_res.data:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Scheduled meal occurrence '{occurrence_id}' not found.",
            )
        occ_row = occ_res.data[0]
        plan = MealPlannerService.get_plan_by_id(occ_row["meal_plan_id"], user)
        tmpl_item = next(
            (m for d in plan["days"] for m in d["meals"] if m["id"] == occ_row["meal_plan_item_id"]),
            None,
        )
        if not tmpl_item:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Underlying meal plan item no longer exists.",
            )
        return occ_row, plan, tmpl_item

    @staticmethod
    def consume_planned_meal(
        occurrence_id: str,
        payload: Dict[str, Any],
        user: AuthenticatedUser,
    ) -> Dict[str, Any]:
        """
        Confirm eating a planned meal (`Mark as Eaten`): creates ONE verified `public.food_diary`
        entry linked to `occurrence_id`. Idempotent against double clicks!
        """
        occ_row, plan, tmpl_item = MealPlanSyncService._get_owned_occurrence(occurrence_id, user)
        supabase = get_authed_supabase_client(user.access_token)

        # Duplicate check 1: occurrence already has linked food_diary_entry_id that exists
        existing_fd_id = occ_row.get("food_diary_entry_id")
        if existing_fd_id:
            fd_check = (
                supabase.from_("food_diary")
                .select("*")
                .eq("id", existing_fd_id)
                .eq("user_id", user.id)
                .limit(1)
                .execute()
            )
            if fd_check.data:
                resolved_existing = _merge_occurrence_with_template(occ_row, tmpl_item, {existing_fd_id})
                return {
                    "already_recorded": True,
                    "message": "This meal has already been recorded.",
                    "occurrence": resolved_existing,
                    "diary_entry": fd_check.data[0],
                }

        # Duplicate check 2: check food_diary directly by planned_occurrence_id (if migration active)
        try:
            fd_dup = (
                supabase.from_("food_diary")
                .select("*")
                .eq("planned_occurrence_id", occurrence_id)
                .eq("user_id", user.id)
                .limit(1)
                .execute()
            )
            if fd_dup.data:
                linked_id = fd_dup.data[0]["id"]
                now_iso = datetime.now(timezone.utc).isoformat()
                (
                    supabase.from_("meal_plan_occurrences")
                    .update({"status": "completed", "food_diary_entry_id": linked_id, "completed_at": now_iso, "updated_at": now_iso})
                    .eq("id", occurrence_id)
                    .eq("user_id", user.id)
                    .execute()
                )
                occ_row["status"] = "completed"
                occ_row["food_diary_entry_id"] = linked_id
                return {
                    "already_recorded": True,
                    "message": "This meal has already been recorded.",
                    "occurrence": _merge_occurrence_with_template(occ_row, tmpl_item, {linked_id}),
                    "diary_entry": fd_dup.data[0],
                }
        except Exception:
            pass

        resolved = _merge_occurrence_with_template(occ_row, tmpl_item)
        servings = float(payload.get("servings_consumed") or 1.0)
        diary_payload = _build_diary_payload_from_meal(resolved, servings_consumed=servings)

        created_entry = NutritionService.add_entry(diary_payload, user)
        now_iso = datetime.now(timezone.utc).isoformat()

        try:
            upd = (
                supabase.from_("meal_plan_occurrences")
                .update(
                    {
                        "status": "completed",
                        "food_diary_entry_id": created_entry["id"],
                        "completed_at": now_iso,
                        "notes": payload.get("notes") or occ_row.get("notes"),
                        "updated_at": now_iso,
                    }
                )
                .eq("id", occurrence_id)
                .eq("user_id", user.id)
                .execute()
            )
            updated_occ = upd.data[0] if upd.data else {**occ_row, "status": "completed", "food_diary_entry_id": created_entry["id"]}
        except Exception as exc:
            # Roll back inserted diary entry if occurrence update fails
            try:
                NutritionService.delete_entry(created_entry["id"], user)
            except Exception:
                pass
            raise_weeks5_6_db_error(exc, "meal_plan_occurrences", user.id, "confirm meal consumption")
            raise

        return {
            "already_recorded": False,
            "message": f"Logged '{resolved['dish_name']}' to {resolved['diary_category']} in your Food Diary.",
            "occurrence": _merge_occurrence_with_template(updated_occ, tmpl_item, {created_entry["id"]}),
            "diary_entry": created_entry,
        }

    @staticmethod
    def skip_planned_meal(occurrence_id: str, user: AuthenticatedUser) -> Dict[str, Any]:
        """Mark a dated meal occurrence as skipped. Removes linked diary entry if previously logged so actual intake stays exact."""
        occ_row, _plan, tmpl_item = MealPlanSyncService._get_owned_occurrence(occurrence_id, user)
        supabase = get_authed_supabase_client(user.access_token)

        linked_id = occ_row.get("food_diary_entry_id")
        if linked_id:
            try:
                NutritionService.delete_entry(linked_id, user)
            except HTTPException as exc:
                if exc.status_code != status.HTTP_404_NOT_FOUND:
                    raise

        now_iso = datetime.now(timezone.utc).isoformat()
        try:
            upd = (
                supabase.from_("meal_plan_occurrences")
                .update(
                    {
                        "status": "skipped",
                        "food_diary_entry_id": None,
                        "completed_at": None,
                        "updated_at": now_iso,
                    }
                )
                .eq("id", occurrence_id)
                .eq("user_id", user.id)
                .execute()
            )
            updated_occ = upd.data[0] if upd.data else {**occ_row, "status": "skipped", "food_diary_entry_id": None}
            return {
                "message": f"Marked {tmpl_item['meal_slot']} on {occ_row['occurrence_date']} as skipped.",
                "occurrence": _merge_occurrence_with_template(updated_occ, tmpl_item),
            }
        except Exception as exc:
            raise_weeks5_6_db_error(exc, "meal_plan_occurrences", user.id, "skip planned meal")
            raise

    @staticmethod
    def get_occurrence_alternatives(occurrence_id: str, user: AuthenticatedUser) -> Dict[str, Any]:
        """Reuse `MealPlannerService.get_meal_alternatives` strictly for an occurrence's slot & constraints."""
        occ_row, plan, tmpl_item = MealPlanSyncService._get_owned_occurrence(occurrence_id, user)
        alt_data = MealPlannerService.get_meal_alternatives(plan["id"], tmpl_item["id"], user)
        alt_data["occurrence_id"] = occurrence_id
        alt_data["occurrence_date"] = str(occ_row.get("occurrence_date") or "")[:10]
        alt_data["current_meal"] = _merge_occurrence_with_template(occ_row, tmpl_item)
        return alt_data

    @staticmethod
    async def modify_planned_meal(
        occurrence_id: str,
        payload: Dict[str, Any],
        user: AuthenticatedUser,
    ) -> Dict[str, Any]:
        """
        Modify a planned meal via suggestion (`replacement_template_id`) or manual ingredient edits (`ingredients`).
        Supports `scope='this_date'` (date-specific override) or `scope='future_repetitions'` (updates recurring template
        without altering historical consumption).
        """
        scope = (payload.get("scope") or "this_date").strip().lower()
        if scope not in ("this_date", "future_repetitions"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Customization scope must be 'this_date' or 'future_repetitions'.",
            )

        occ_row, plan, tmpl_item = MealPlanSyncService._get_owned_occurrence(occurrence_id, user)
        dietary_pref, allergies, restrictions = _resolve_plan_constraints(plan, user)
        portion_scale = float((plan.get("daily_targets") or {}).get("portion_scale") or 1.0)
        food_by_id = {f["food_id"]: f for f in build_unified_food_catalog()}

        requested_tid = (payload.get("replacement_template_id") or "").strip() or None
        raw_ingredients = payload.get("ingredients")

        if not requested_tid and not raw_ingredients:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Provide either 'replacement_template_id' or updated 'ingredients'.",
            )

        new_dish_name: str
        new_ingredients: List[Dict[str, Any]]
        new_macros: Dict[str, Any]
        new_micros: Dict[str, Any]
        new_recipe_data: Dict[str, Any]
        new_targets_addressed = list(tmpl_item.get("target_nutrients_addressed") or [])

        if requested_tid:
            tmpl_match = next((t for t in MEAL_TEMPLATE_CATALOG if t["template_id"] == requested_tid), None)
            if not tmpl_match:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Template '{requested_tid}' not found.")
            if tmpl_match["slot"].lower() != tmpl_item["meal_slot"].lower():
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Template '{tmpl_match['dish_name']}' is for '{tmpl_match['slot']}', not '{tmpl_item['meal_slot']}'.",
                )
            for ing in tmpl_match["ingredients"]:
                f_obj = food_by_id.get(ing["food_id"])
                ok, reason = is_food_compatible(
                    f_obj or {"name": ing["food_id"]},
                    dietary_preference=dietary_pref,
                    allergies=allergies,
                    restrictions=restrictions,
                )
                if not f_obj or not ok:
                    raise HTTPException(
                        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                        detail=f"Alternative violates dietary or allergy restrictions ({reason}).",
                    )

            calc = _compute_template_nutrition(tmpl_match, food_by_id, portion_scale=portion_scale)
            recipe_meta = RecipeService.get_recipe_details(
                tmpl_match["dish_name"],
                dietary_preference=dietary_pref,
                allergies=allergies,
                restrictions=restrictions,
                prefer_external=False,
            )
            new_dish_name = (payload.get("dish_name") or "").strip() or tmpl_match["dish_name"]
            new_ingredients = calc["ingredients"]
            new_macros = calc["nutritional_totals"]
            new_micros = calc["micronutrient_totals"]
            new_targets_addressed = list(tmpl_match["target_nutrients"])
            new_recipe_data = {
                "template_id": tmpl_match["template_id"],
                "recipe_id": recipe_meta.get("recipe_id"),
                "source": recipe_meta.get("source"),
                "source_label": recipe_meta.get("source_label"),
                "prep_time_minutes": recipe_meta.get("prep_time_minutes"),
                "servings": recipe_meta.get("servings"),
                "steps": recipe_meta.get("steps") or [],
                "source_url": recipe_meta.get("source_url"),
            }
        else:
            calc = await resolve_and_compute_meal_ingredients(
                raw_ingredients=raw_ingredients,
                dietary_pref=dietary_pref,
                allergies=allergies,
                restrictions=restrictions,
                food_by_id=food_by_id,
            )
            new_dish_name = (payload.get("dish_name") or "").strip() or occ_row.get("override_dish_name") or tmpl_item["dish_name"]
            new_ingredients = calc["ingredients"]
            new_macros = calc["nutritional_totals"]
            new_micros = calc["micronutrient_totals"]
            new_recipe_data = dict(occ_row.get("override_recipe_data") or tmpl_item.get("recipe_data") or {})
            new_recipe_data["customized"] = True
            new_recipe_data["customized_at"] = datetime.now(timezone.utc).isoformat()

        now_iso = datetime.now(timezone.utc).isoformat()
        supabase = get_authed_supabase_client(user.access_token)

        if scope == "this_date":
            new_status = occ_row.get("status") if occ_row.get("status") == "completed" else "modified"
            try:
                upd = (
                    supabase.from_("meal_plan_occurrences")
                    .update(
                        {
                            "override_dish_name": new_dish_name,
                            "override_ingredients": new_ingredients,
                            "override_nutritional_totals": new_macros,
                            "override_micronutrient_totals": new_micros,
                            "override_recipe_data": new_recipe_data,
                            "is_modified": True,
                            "status": new_status,
                            "notes": payload.get("notes"),
                            "updated_at": now_iso,
                        }
                    )
                    .eq("id", occurrence_id)
                    .eq("user_id", user.id)
                    .execute()
                )
                updated_occ = upd.data[0] if upd.data else occ_row
                return {
                    "scope": "this_date",
                    "message": f"Updated meal for {occ_row['occurrence_date']} only. Future cycles remain unchanged.",
                    "occurrence": _merge_occurrence_with_template(updated_occ, tmpl_item),
                }
            except Exception as exc:
                raise_weeks5_6_db_error(exc, "meal_plan_occurrences", user.id, "modify occurrence")
                raise

        # scope == "future_repetitions": update recurring meal_plan_items template cleanly,
        # clear any pending date-specific override on this occurrence while preserving already completed diary history!
        try:
            (
                supabase.from_("meal_plan_items")
                .update(
                    {
                        "dish_name": new_dish_name,
                        "ingredients": new_ingredients,
                        "nutritional_totals": new_macros,
                        "micronutrient_totals": new_micros,
                        "target_nutrients_addressed": new_targets_addressed,
                        "recipe_data": new_recipe_data,
                        "updated_at": now_iso,
                    }
                )
                .eq("id", tmpl_item["id"])
                .eq("meal_plan_id", plan["id"])
                .eq("user_id", user.id)
                .execute()
            )
            if occ_row.get("status") != "completed":
                (
                    supabase.from_("meal_plan_occurrences")
                    .update(
                        {
                            "override_dish_name": None,
                            "override_ingredients": None,
                            "override_nutritional_totals": None,
                            "override_micronutrient_totals": None,
                            "override_recipe_data": None,
                            "is_modified": False,
                            "status": "planned",
                            "updated_at": now_iso,
                        }
                    )
                    .eq("id", occurrence_id)
                    .eq("user_id", user.id)
                    .execute()
                )
            refreshed = MealPlanSyncService.get_planned_meals_for_date(
                user, date_str=str(occ_row["occurrence_date"])[:10], tz_name=plan.get("user_timezone"), create_if_missing=False
            )
            updated_item = next(
                (m for m in refreshed["planned_meals"] if m["meal_plan_item_id"] == tmpl_item["id"]),
                None,
            )
            return {
                "scope": "future_repetitions",
                "message": "Updated recurring meal template for today and future 7-day repetitions without altering past consumption.",
                "occurrence": updated_item,
            }
        except Exception as exc:
            raise_weeks5_6_db_error(exc, "meal_plan_items", user.id, "update recurring template")
            raise

    @staticmethod
    def get_nutrition_comparison(
        user: AuthenticatedUser,
        date_str: Optional[str] = None,
        tz_name: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Compute separate Planned Nutrition (from active meal plan) vs. Actual Consumption
        (from `public.food_diary`) for `date_str` without fabricating missing values or zero-filling.
        """
        planned = MealPlanSyncService.get_planned_meals_for_date(
            user, date_str=date_str, tz_name=tz_name, create_if_missing=False
        )
        clean_date = planned["date"]
        diary = NutritionService.get_food_diary(user, date_str=clean_date)
        entries_count = len(diary.get("entries") or [])
        has_actual_entries = entries_count > 0

        actual_totals = diary.get("totals") or {}
        actual_summary = diary.get("summary") or {}
        planned_nut = planned.get("planned_nutrition") or {}

        comparison_metrics: List[Dict[str, Any]] = []
        macro_specs = [
            ("calories", "Calories", "kcal"),
            ("protein", "Protein", "g"),
            ("carbohydrates", "Carbohydrates", "g"),
            ("fat", "Fat", "g"),
            ("fiber", "Fiber", "g"),
        ]
        for key, label, unit in macro_specs:
            p_val = planned_nut.get(key)
            a_val = actual_totals.get(key) if has_actual_entries else None
            comparison_metrics.append(
                {
                    "key": key,
                    "label": label,
                    "unit": unit,
                    "planned": p_val,
                    "actual": a_val,
                    "actual_status": (actual_summary.get("macros") or {}).get(key, {}).get("status", "no_data")
                    if has_actual_entries
                    else "no_data",
                }
            )

        micro_specs = [
            ("iron", "Iron", "mg"),
            ("calcium", "Calcium", "mg"),
            ("vitamin_d", "Vitamin D", "mcg"),
            ("vitamin_b12", "Vitamin B12", "mcg"),
            ("vitamin_c", "Vitamin C", "mg"),
            ("zinc", "Zinc", "mg"),
            ("magnesium", "Magnesium", "mg"),
            ("folate", "Folate (B9)", "mcg"),
            ("vitamin_a", "Vitamin A", "mcg"),
        ]
        for key, label, unit in micro_specs:
            p_micro = (planned_nut.get("micronutrients") or {}).get(key) or {}
            a_micro = (actual_summary.get("micronutrients") or {}).get(key) or {}
            p_val = p_micro.get("amount") if p_micro.get("available") else None
            a_val = a_micro.get("total") if (has_actual_entries and a_micro.get("status") != "unavailable") else None
            comparison_metrics.append(
                {
                    "key": key,
                    "label": label,
                    "unit": unit,
                    "planned": p_val,
                    "actual": a_val,
                    "actual_status": a_micro.get("status", "no_data") if has_actual_entries else "no_data",
                }
            )

        return {
            "date": clean_date,
            "timezone": planned.get("timezone") or "UTC",
            "has_active_plan": planned["has_active_plan"],
            "schedule_state": planned["schedule_state"],
            "active_plan": planned.get("active_plan"),
            "schedule_context": planned.get("schedule_context"),
            "day_number": planned.get("day_number"),
            "cycle_number": planned.get("cycle_number"),
            "has_actual_entries": has_actual_entries,
            "actual_entries_count": entries_count,
            "planned_meals": planned.get("planned_meals") or [],
            "planned_nutrition": planned_nut,
            "actual_nutrition": {
                "has_entries": has_actual_entries,
                "entries_count": entries_count,
                "calories": actual_totals.get("calories") if has_actual_entries else None,
                "protein": actual_totals.get("protein") if has_actual_entries else None,
                "carbohydrates": actual_totals.get("carbohydrates") if has_actual_entries else None,
                "fat": actual_totals.get("fat") if has_actual_entries else None,
                "fiber": actual_totals.get("fiber") if has_actual_entries else None,
                "macros": actual_summary.get("macros") or {},
                "micronutrients": actual_summary.get("micronutrients") or {},
            },
            "adherence_summary": planned.get("adherence"),
            "comparison": comparison_metrics,
        }

