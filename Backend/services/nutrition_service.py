"""
Nutrition & Food Diary Service.
Manages daily meal records, macronutrient aggregates, and dietary targets.
"""

import logging
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone
from services.supabase_service import get_supabase_client, get_demo_user_id

logger = logging.getLogger("vitanex.nutrition")

# Demonstration fallback meals matching frontend INITIAL_FOOD_DIARY
DEMO_MEAL_GROUPS = [
    {
        "meal": "Breakfast",
        "items": [
            {
                "id": "item_1",
                "food_name": "Rolled Oats with Almond Milk",
                "meal_category": "Breakfast",
                "serving": "1 bowl (60g oats)",
                "calories": 280,
                "protein": 10,
                "carbohydrates": 48,
                "fat": 6,
            },
            {
                "id": "item_2",
                "food_name": "Boiled Eggs",
                "meal_category": "Breakfast",
                "serving": "2 large eggs",
                "calories": 140,
                "protein": 12,
                "carbohydrates": 1,
                "fat": 10,
            },
        ],
    },
    {
        "meal": "Lunch",
        "items": [
            {
                "id": "item_3",
                "food_name": "Brown Rice with Steamed Lentils & Spinach",
                "meal_category": "Lunch",
                "serving": "1 medium plate",
                "calories": 420,
                "protein": 18,
                "carbohydrates": 74,
                "fat": 5,
            },
            {
                "id": "item_4",
                "food_name": "Grilled Chicken Breast / Tofu",
                "meal_category": "Lunch",
                "serving": "150g portion",
                "calories": 240,
                "protein": 34,
                "carbohydrates": 0,
                "fat": 4,
            },
        ],
    },
    {
        "meal": "Evening Snack",
        "items": [
            {
                "id": "item_5",
                "food_name": "Roasted Almonds & Green Tea",
                "meal_category": "Evening Snack",
                "serving": "15 almonds + 1 cup",
                "calories": 120,
                "protein": 4,
                "carbohydrates": 4,
                "fat": 10,
            }
        ],
    },
    {
        "meal": "Dinner",
        "items": [
            {
                "id": "item_6",
                "food_name": "Mixed Vegetable Soup with Olive Oil",
                "meal_category": "Dinner",
                "serving": "1 large bowl (350ml)",
                "calories": 210,
                "protein": 6,
                "carbohydrates": 26,
                "fat": 8,
            }
        ],
    },
]


class NutritionService:
    @staticmethod
    def get_food_diary(
        user_id: Optional[str] = None, date_str: Optional[str] = None
    ) -> Dict[str, Any]:
        """Fetch meals for a given date, calculating nutrient totals."""
        uid = user_id or get_demo_user_id()
        supabase = get_supabase_client()

        if supabase:
            try:
                query = supabase.from_("food_diary").select("*").eq("demo_user_id", uid)
                if date_str:
                    query = query.eq("consumption_date", date_str)
                res = query.order("created_at", desc=False).execute()

                if res.data and len(res.data) > 0:
                    # Group items by meal category
                    grouped = {}
                    for row in res.data:
                        cat = row.get("meal_category", "Breakfast")
                        if cat not in grouped:
                            grouped[cat] = []
                        grouped[cat].append(row)

                    meal_groups = [{"meal": k, "items": v} for k, v in grouped.items()]
                    return {"meals": meal_groups, "date": date_str}
            except Exception as exc:
                logger.warning(
                    f"[FoodDiary] Could not query 'food_diary' table ({exc}). Returning demo data."
                )

        # Fallback to demo structure
        return {"meals": DEMO_MEAL_GROUPS, "date": date_str or "today"}

    @staticmethod
    def add_entry(entry_data: Dict[str, Any], user_id: Optional[str] = None) -> Dict[str, Any]:
        """Add a single food item entry."""
        uid = user_id or get_demo_user_id()
        supabase = get_supabase_client()

        now_iso = datetime.now(timezone.utc).isoformat()
        payload = dict(entry_data)
        payload["demo_user_id"] = uid
        payload["created_at"] = now_iso

        if supabase:
            try:
                res = supabase.from_("food_diary").insert([payload]).execute()
                if res.data and len(res.data) > 0:
                    return res.data[0]
            except Exception as exc:
                logger.warning(f"[FoodDiary] Database insert failed: {exc}")

        payload["id"] = f"fd_{int(datetime.now().timestamp())}"
        return payload

    @staticmethod
    def update_entry(
        entry_id: str, entry_data: Dict[str, Any], user_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """Update a food diary item."""
        uid = user_id or get_demo_user_id()
        supabase = get_supabase_client()

        if supabase:
            try:
                res = (
                    supabase.from_("food_diary")
                    .update(entry_data)
                    .eq("id", entry_id)
                    .eq("demo_user_id", uid)
                    .execute()
                )
                if res.data and len(res.data) > 0:
                    return res.data[0]
            except Exception as exc:
                logger.warning(f"[FoodDiary] Database update failed: {exc}")

        return {"id": entry_id, **entry_data}

    @staticmethod
    def delete_entry(entry_id: str, user_id: Optional[str] = None) -> bool:
        """Delete a food diary item."""
        uid = user_id or get_demo_user_id()
        supabase = get_supabase_client()

        if supabase:
            try:
                res = (
                    supabase.from_("food_diary")
                    .delete()
                    .eq("id", entry_id)
                    .eq("demo_user_id", uid)
                    .execute()
                )
                return True
            except Exception as exc:
                logger.warning(f"[FoodDiary] Database delete failed: {exc}")

        return True

