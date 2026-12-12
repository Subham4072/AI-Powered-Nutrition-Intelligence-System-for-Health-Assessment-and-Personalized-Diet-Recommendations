"""
Personalized 7-Day Meal Planner Service.

Generates, persists, updates, and tracks 7-day x 5-meal personalized nutrition plans:
  Breakfast | Morning Snack | Lunch | Evening Snack | Dinner

Nutritional integrity rules:
- Every meal's macros and micronutrients are computed strictly by summing verified
  per-100g ingredient quantities (`CURATED_FOODS_DB` + `EXTRA_VERIFIED_FOODS`).
- Unavailable (`None`) ingredient nutrient values remain marked `unavailable` or
  `partial` — NEVER fabricated as zero.
- Allergies & dietary classes (`Vegan`, `Vegetarian != Eggetarian`, `Pescatarian`, etc.)
  act as HARD exclusions on every ingredient in every meal.
- Single-meal replacement & single-day regeneration preserve all untouched items.
- Adherence formula: `completed / total_scheduled * 100` (`skipped` tracked separately).
"""

from __future__ import annotations

import logging
from datetime import date as date_cls, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
from fastapi import HTTPException, status

from data.food_composition_db import get_curated_food_by_id
from ml_engine.config import EXPERIMENTAL_DISCLAIMER
from ml_engine.recommendation.food_reference_db import (
    NUTRIENT_METADATA,
    build_unified_food_catalog,
    get_nutrient_value_per_100g,
    is_food_compatible,
    normalize_allergy_tokens,
    normalize_diet_class,
)
from services.deficiency_service import DeficiencyService
from services.food_recommendation_service import _extract_effective_deficiency_risks
from services.food_search_service import FoodSearchService
from services.health_service import HealthService
from services.recipe_service import RecipeService
from services.supabase_service import get_authed_supabase_client
from services.weeks5_6_db_utils import raise_weeks5_6_db_error
from utils.auth_deps import AuthenticatedUser
from utils.nutrition_calc import TRACKED_MICRONUTRIENTS, compute_scale_factor

logger = logging.getLogger("vitanex.meal_planner")

MEAL_SLOTS: List[Tuple[str, int]] = [
    ("Breakfast", 1),
    ("Morning Snack", 2),
    ("Lunch", 3),
    ("Evening Snack", 4),
    ("Dinner", 5),
]

# Meal templates composed strictly of verified food_ids from `build_unified_food_catalog()`
MEAL_TEMPLATE_CATALOG: List[Dict[str, Any]] = [
    # --- BREAKFAST ---
    {
        "template_id": "bf_poha_lemon_seeds",
        "slot": "Breakfast",
        "dish_name": "Iron-Rich Vegetable Poha with Fresh Lemon & Pumpkin Seeds",
        "target_nutrients": ["iron", "vitamin_c", "magnesium", "zinc"],
        "ingredients": [
            {"food_id": "ifct:poha_cooked", "grams": 180},
            {"food_id": "ifct:spinach_raw", "grams": 40},
            {"food_id": "ifct:tomato_raw", "grams": 40},
            {"food_id": "usda:lemon_juice_raw", "grams": 15},
            {"food_id": "usda:pumpkin_seeds", "grams": 15},
        ],
    },
    {
        "template_id": "bf_oats_milk_almonds",
        "slot": "Breakfast",
        "dish_name": "Warm Rolled Oats with Fortified Milk, Banana & Almonds",
        "target_nutrients": ["vitamin_d", "vitamin_b12", "calcium", "magnesium", "protein"],
        "ingredients": [
            {"food_id": "usda:oats_rolled_raw", "grams": 45},
            {"food_id": "fssai:toned_milk_fortified", "grams": 200},
            {"food_id": "usda:banana_raw", "grams": 100},
            {"food_id": "usda:almonds_raw", "grams": 15},
        ],
    },
    {
        "template_id": "bf_vegan_oats_soy_seeds",
        "slot": "Breakfast",
        "dish_name": "Dairy-Free Rolled Oats with Fortified Soy Milk & Pumpkin Seeds",
        "target_nutrients": ["vitamin_d", "vitamin_b12", "calcium", "magnesium", "iron"],
        "ingredients": [
            {"food_id": "usda:oats_rolled_raw", "grams": 45},
            {"food_id": "usda:soy_milk_fortified", "grams": 240},
            {"food_id": "usda:banana_raw", "grams": 100},
            {"food_id": "usda:pumpkin_seeds", "grams": 15},
        ],
    },
    {
        "template_id": "bf_idli_moong_dal",
        "slot": "Breakfast",
        "dish_name": "Steamed Idli with Spinach & Moong Dal Broth",
        "target_nutrients": ["protein", "folate_b9", "iron", "magnesium"],
        "ingredients": [
            {"food_id": "ifct:idli", "grams": 150},
            {"food_id": "ifct:moong_dal_cooked", "grams": 130},
            {"food_id": "ifct:spinach_raw", "grams": 45},
            {"food_id": "ifct:tomato_raw", "grams": 40},
        ],
    },
    {
        "template_id": "bf_dosa_sesame_sambar",
        "slot": "Breakfast",
        "dish_name": "Crisp Plain Dosa with Toor Dal & Tomato",
        "target_nutrients": ["protein", "iron", "folate_b9"],
        "ingredients": [
            {"food_id": "ifct:dosa_plain", "grams": 140},
            {"food_id": "ifct:dal_toor_cooked", "grams": 120},
            {"food_id": "ifct:tomato_raw", "grams": 50},
        ],
    },
    {
        "template_id": "bf_ragi_roti_eggs_spinach",
        "slot": "Breakfast",
        "dish_name": "Boiled Eggs & Spinach with Ragi Millet Roti",
        "target_nutrients": ["protein", "vitamin_d", "vitamin_b12", "calcium", "iron", "vitamin_a"],
        "ingredients": [
            {"food_id": "usda:egg_boiled", "grams": 100},
            {"food_id": "ifct:ragi_flour_roti", "grams": 80},
            {"food_id": "ifct:spinach_raw", "grams": 60},
            {"food_id": "ifct:tomato_raw", "grams": 40},
        ],
    },
    {
        "template_id": "bf_ragi_roti_sesame_banana",
        "slot": "Breakfast",
        "dish_name": "Ragi Millet Roti & Sesame with Fresh Orange",
        "target_nutrients": ["calcium", "iron", "vitamin_c", "magnesium"],
        "ingredients": [
            {"food_id": "ifct:ragi_flour_roti", "grams": 80},
            {"food_id": "usda:sesame_seeds", "grams": 15},
            {"food_id": "usda:orange_raw", "grams": 130},
        ],
    },
    {
        "template_id": "bf_upma_curd_plate",
        "slot": "Breakfast",
        "dish_name": "Vegetable Rava Upma with Plain Curd",
        "target_nutrients": ["calcium", "vitamin_b12", "protein"],
        "ingredients": [
            {"food_id": "ifct:upma_cooked", "grams": 160},
            {"food_id": "ifct:curd_dahi", "grams": 120},
            {"food_id": "ifct:tomato_raw", "grams": 40},
        ],
    },
    {
        "template_id": "bf_besan_chilla_spinach",
        "slot": "Breakfast",
        "dish_name": "Savory Besan Chilla (Chickpea Crepe) with Spinach & Tomato",
        "target_nutrients": ["protein", "iron", "folate_b9", "magnesium", "zinc"],
        "ingredients": [
            {"food_id": "usda:besan_gram_flour", "grams": 60},
            {"food_id": "ifct:spinach_raw", "grams": 50},
            {"food_id": "ifct:tomato_raw", "grams": 40},
            {"food_id": "ifct:onion_raw", "grams": 30},
        ],
    },

    # --- MORNING SNACK ---
    {
        "template_id": "ms_guava_amla_citrus",
        "slot": "Morning Snack",
        "dish_name": "Fresh Guava, Orange & Amla Vitamin C Plate",
        "target_nutrients": ["vitamin_c", "folate_b9"],
        "ingredients": [
            {"food_id": "usda:guava_raw", "grams": 100},
            {"food_id": "usda:orange_raw", "grams": 100},
            {"food_id": "ifct:amla_raw", "grams": 25},
        ],
    },
    {
        "template_id": "ms_pumpkin_seeds_apple",
        "slot": "Morning Snack",
        "dish_name": "Crisp Apple Slices with Roasted Pumpkin Seeds",
        "target_nutrients": ["zinc", "magnesium", "iron"],
        "ingredients": [
            {"food_id": "usda:apple_raw", "grams": 150},
            {"food_id": "usda:pumpkin_seeds", "grams": 20},
        ],
    },
    {
        "template_id": "ms_fortified_milk_almonds",
        "slot": "Morning Snack",
        "dish_name": "Warm Fortified Toned Milk with Raw Almonds",
        "target_nutrients": ["vitamin_d", "vitamin_b12", "calcium", "magnesium", "vitamin_a"],
        "ingredients": [
            {"food_id": "fssai:toned_milk_fortified", "grams": 200},
            {"food_id": "usda:almonds_raw", "grams": 15},
        ],
    },
    {
        "template_id": "ms_carrot_orange_seeds",
        "slot": "Morning Snack",
        "dish_name": "Fresh Carrot Sticks, Orange & Pumpkin Seeds",
        "target_nutrients": ["vitamin_a", "vitamin_c", "zinc", "magnesium"],
        "ingredients": [
            {"food_id": "usda:carrots_raw", "grams": 80},
            {"food_id": "usda:orange_raw", "grams": 130},
            {"food_id": "usda:pumpkin_seeds", "grams": 15},
        ],
    },
    {
        "template_id": "ms_banana_sesame",
        "slot": "Morning Snack",
        "dish_name": "Fresh Banana with Roasted Sesame & Pumpkin Seeds",
        "target_nutrients": ["calcium", "magnesium", "iron", "zinc"],
        "ingredients": [
            {"food_id": "usda:banana_raw", "grams": 120},
            {"food_id": "usda:sesame_seeds", "grams": 10},
            {"food_id": "usda:pumpkin_seeds", "grams": 15},
        ],
    },

    # --- LUNCH ---
    {
        "template_id": "lu_palak_dal_roti",
        "slot": "Lunch",
        "dish_name": "Spinach Toor Dal (Palak Dal) with Whole Wheat Roti & Lemon",
        "target_nutrients": ["iron", "protein", "folate_b9", "magnesium", "vitamin_c"],
        "ingredients": [
            {"food_id": "ifct:dal_toor_cooked", "grams": 180},
            {"food_id": "ifct:spinach_raw", "grams": 80},
            {"food_id": "ifct:roti_chapati", "grams": 80},
            {"food_id": "ifct:tomato_raw", "grams": 50},
            {"food_id": "usda:lemon_juice_raw", "grams": 15},
        ],
    },
    {
        "template_id": "lu_ragi_palak_paneer",
        "slot": "Lunch",
        "dish_name": "Ragi Finger Millet Roti with Spinach & Paneer",
        "target_nutrients": ["calcium", "protein", "iron", "vitamin_b12", "magnesium"],
        "ingredients": [
            {"food_id": "ifct:ragi_flour_roti", "grams": 80},
            {"food_id": "ifct:paneer", "grams": 80},
            {"food_id": "ifct:spinach_raw", "grams": 80},
            {"food_id": "ifct:tomato_raw", "grams": 50},
        ],
    },
    {
        "template_id": "lu_ragi_tofu_spinach",
        "slot": "Lunch",
        "dish_name": "Ragi Millet Roti with Spinach, Tofu & Sesame",
        "target_nutrients": ["calcium", "protein", "iron", "folate_b9", "magnesium"],
        "ingredients": [
            {"food_id": "ifct:ragi_flour_roti", "grams": 80},
            {"food_id": "usda:tofu_firm", "grams": 100},
            {"food_id": "ifct:spinach_raw", "grams": 80},
            {"food_id": "usda:sesame_seeds", "grams": 10},
        ],
    },
    {
        "template_id": "lu_chana_brown_rice",
        "slot": "Lunch",
        "dish_name": "Spiced Chickpea (Chana) & Spinach Brown Rice Bowl",
        "target_nutrients": ["iron", "protein", "folate_b9", "zinc", "magnesium"],
        "ingredients": [
            {"food_id": "ifct:chickpeas_cooked", "grams": 160},
            {"food_id": "ifct:brown_rice_cooked", "grams": 150},
            {"food_id": "ifct:spinach_raw", "grams": 70},
            {"food_id": "ifct:tomato_raw", "grams": 50},
            {"food_id": "usda:lemon_juice_raw", "grams": 15},
        ],
    },
    {
        "template_id": "lu_rohu_fish_rice_spinach",
        "slot": "Lunch",
        "dish_name": "Pan-Seared Rohu Fish with Steamed Rice & Lemon Spinach",
        "target_nutrients": ["vitamin_d", "vitamin_b12", "protein", "iron", "vitamin_a"],
        "ingredients": [
            {"food_id": "ifct:rohu_fish_cooked", "grams": 140},
            {"food_id": "ifct:rice_cooked", "grams": 150},
            {"food_id": "ifct:spinach_raw", "grams": 75},
            {"food_id": "usda:lemon_juice_raw", "grams": 15},
        ],
    },
    {
        "template_id": "lu_chicken_brown_rice",
        "slot": "Lunch",
        "dish_name": "Herb-Grilled Chicken Breast with Brown Rice & Spinach",
        "target_nutrients": ["protein", "zinc", "iron", "vitamin_b12", "magnesium"],
        "ingredients": [
            {"food_id": "usda:chicken_breast_cooked", "grams": 140},
            {"food_id": "ifct:brown_rice_cooked", "grams": 150},
            {"food_id": "ifct:spinach_raw", "grams": 75},
            {"food_id": "usda:lemon_juice_raw", "grams": 15},
        ],
    },
    {
        "template_id": "lu_rajma_rice_salad",
        "slot": "Lunch",
        "dish_name": "Rajma (Kidney Beans) Masala with Steamed Rice & Carrot Salad",
        "target_nutrients": ["folate_b9", "protein", "iron", "vitamin_a", "magnesium"],
        "ingredients": [
            {"food_id": "ifct:rajma_cooked", "grams": 160},
            {"food_id": "ifct:rice_cooked", "grams": 150},
            {"food_id": "usda:carrots_raw", "grams": 60},
            {"food_id": "usda:lemon_juice_raw", "grams": 15},
        ],
    },

    # --- EVENING SNACK ---
    {
        "template_id": "es_sweet_potato_carrot",
        "slot": "Evening Snack",
        "dish_name": "Roasted Sweet Potato & Carrot Chaat with Pumpkin Seeds",
        "target_nutrients": ["vitamin_a", "vitamin_c", "magnesium", "zinc"],
        "ingredients": [
            {"food_id": "usda:sweet_potato_baked", "grams": 120},
            {"food_id": "usda:carrots_raw", "grams": 70},
            {"food_id": "usda:pumpkin_seeds", "grams": 15},
            {"food_id": "usda:lemon_juice_raw", "grams": 15},
        ],
    },
    {
        "template_id": "es_curd_almonds_guava",
        "slot": "Evening Snack",
        "dish_name": "Plain Curd Bowl with Sliced Guava & Almonds",
        "target_nutrients": ["calcium", "vitamin_b12", "vitamin_d", "vitamin_c", "magnesium"],
        "ingredients": [
            {"food_id": "ifct:curd_dahi", "grams": 150},
            {"food_id": "usda:guava_raw", "grams": 90},
            {"food_id": "usda:almonds_raw", "grams": 12},
        ],
    },
    {
        "template_id": "es_chickpea_lemon_chat",
        "slot": "Evening Snack",
        "dish_name": "Spiced Boiled Chana Sundal with Tomato, Onion & Lemon",
        "target_nutrients": ["protein", "iron", "folate_b9", "zinc", "vitamin_c"],
        "ingredients": [
            {"food_id": "ifct:chickpeas_cooked", "grams": 110},
            {"food_id": "ifct:tomato_raw", "grams": 40},
            {"food_id": "ifct:onion_raw", "grams": 30},
            {"food_id": "usda:lemon_juice_raw", "grams": 15},
        ],
    },
    {
        "template_id": "es_boiled_egg_carrot",
        "slot": "Evening Snack",
        "dish_name": "Hard-Boiled Egg with Carrot Sticks",
        "target_nutrients": ["protein", "vitamin_d", "vitamin_b12", "vitamin_a"],
        "ingredients": [
            {"food_id": "usda:egg_boiled", "grams": 50},
            {"food_id": "usda:carrots_raw", "grams": 80},
        ],
    },
    {
        "template_id": "es_poha_tea_snack",
        "slot": "Evening Snack",
        "dish_name": "Light Lemon Poha with Fresh Amla",
        "target_nutrients": ["iron", "vitamin_c"],
        "ingredients": [
            {"food_id": "ifct:poha_cooked", "grams": 110},
            {"food_id": "usda:lemon_juice_raw", "grams": 10},
            {"food_id": "ifct:amla_raw", "grams": 25},
        ],
    },

    # --- DINNER ---
    {
        "template_id": "dn_moong_dal_ragi_carrots",
        "slot": "Dinner",
        "dish_name": "Moong Dal with Ragi Roti & Steamed Carrots",
        "target_nutrients": ["calcium", "protein", "iron", "vitamin_a", "folate_b9", "magnesium"],
        "ingredients": [
            {"food_id": "ifct:moong_dal_cooked", "grams": 170},
            {"food_id": "ifct:ragi_flour_roti", "grams": 80},
            {"food_id": "usda:carrots_raw", "grams": 70},
            {"food_id": "ifct:spinach_raw", "grams": 50},
        ],
    },
    {
        "template_id": "dn_mushroom_dal_rice",
        "slot": "Dinner",
        "dish_name": "Sauteed UV-Mushrooms & Spinach with Toor Dal and Rice",
        "target_nutrients": ["vitamin_d", "iron", "folate_b9", "protein"],
        "ingredients": [
            {"food_id": "usda:mushrooms_uv_cooked", "grams": 90},
            {"food_id": "ifct:dal_toor_cooked", "grams": 150},
            {"food_id": "ifct:rice_cooked", "grams": 130},
            {"food_id": "ifct:spinach_raw", "grams": 60},
        ],
    },
    {
        "template_id": "dn_soybean_spinach_roti",
        "slot": "Dinner",
        "dish_name": "High-Protein Soybean & Spinach Curry with Whole Wheat Roti",
        "target_nutrients": ["protein", "iron", "calcium", "magnesium", "folate_b9"],
        "ingredients": [
            {"food_id": "usda:soybeans_cooked", "grams": 110},
            {"food_id": "ifct:spinach_raw", "grams": 75},
            {"food_id": "ifct:tomato_raw", "grams": 50},
            {"food_id": "ifct:roti_chapati", "grams": 80},
        ],
    },
    {
        "template_id": "dn_paneer_carrot_curd",
        "slot": "Dinner",
        "dish_name": "Light Stir-Fried Paneer, Spinach & Carrots with Curd",
        "target_nutrients": ["protein", "calcium", "vitamin_b12", "vitamin_a", "zinc"],
        "ingredients": [
            {"food_id": "ifct:paneer", "grams": 90},
            {"food_id": "ifct:spinach_raw", "grams": 75},
            {"food_id": "usda:carrots_raw", "grams": 60},
            {"food_id": "ifct:curd_dahi", "grams": 100},
        ],
    },
    {
        "template_id": "dn_egg_spinach_roti",
        "slot": "Dinner",
        "dish_name": "Boiled Eggs & Garlic Spinach with Whole Wheat Chapati",
        "target_nutrients": ["protein", "vitamin_d", "vitamin_b12", "iron", "vitamin_a"],
        "ingredients": [
            {"food_id": "usda:egg_boiled", "grams": 100},
            {"food_id": "ifct:spinach_raw", "grams": 80},
            {"food_id": "ifct:tomato_raw", "grams": 50},
            {"food_id": "ifct:roti_chapati", "grams": 80},
        ],
    },
    {
        "template_id": "dn_fish_sweet_potato",
        "slot": "Dinner",
        "dish_name": "Steamed Rohu Fish with Roasted Sweet Potato & Spinach",
        "target_nutrients": ["vitamin_d", "vitamin_b12", "protein", "vitamin_a"],
        "ingredients": [
            {"food_id": "ifct:rohu_fish_cooked", "grams": 130},
            {"food_id": "usda:sweet_potato_baked", "grams": 120},
            {"food_id": "ifct:spinach_raw", "grams": 75},
        ],
    },
    {
        "template_id": "dn_chicken_sweet_potato",
        "slot": "Dinner",
        "dish_name": "Grilled Chicken Breast with Sweet Potato & Spinach",
        "target_nutrients": ["protein", "vitamin_a", "zinc", "vitamin_b12"],
        "ingredients": [
            {"food_id": "usda:chicken_breast_cooked", "grams": 130},
            {"food_id": "usda:sweet_potato_baked", "grams": 120},
            {"food_id": "ifct:spinach_raw", "grams": 75},
        ],
    },
    {
        "template_id": "dn_rajma_potato_spinach",
        "slot": "Dinner",
        "dish_name": "Warm Rajma, Boiled Potato & Spinach Bowl (Gluten-Free)",
        "target_nutrients": ["folate_b9", "protein", "iron", "magnesium", "vitamin_c"],
        "ingredients": [
            {"food_id": "ifct:rajma_cooked", "grams": 150},
            {"food_id": "usda:potato_boiled", "grams": 100},
            {"food_id": "ifct:spinach_raw", "grams": 70},
            {"food_id": "usda:lemon_juice_raw", "grams": 15},
        ],
    },
]


def _compute_daily_targets_safe(profile: Dict[str, Any]) -> Tuple[Dict[str, Any], List[str]]:
    """Compute realistic nutrition targets when weight/goal exist; otherwise return transparent neutral baseline."""
    warnings: List[str] = []
    weight = profile.get("weight")
    goal = (profile.get("health_goal") or "").lower()

    if not weight or float(weight) <= 0:
        warnings.append(
            "Height/weight not configured in Health Profile; using conservative neutral adult baseline targets (2000 kcal, 75g protein)."
        )
        return {
            "calories": 2000,
            "protein": 75,
            "carbohydrates": 250,
            "fat": 65,
            "portion_scale": 1.0,
            "basis": "conservative_neutral_baseline",
        }, warnings

    w = float(weight)
    base_cal = round(w * 30)
    if "loss" in goal:
        calories = max(1400, base_cal - 350)
        portion_scale = 0.90
    elif "gain" in goal or "muscle" in goal:
        calories = base_cal + 300
        portion_scale = 1.15
    else:
        calories = base_cal
        portion_scale = 1.0

    protein = round(w * (1.6 if "muscle" in goal or "gain" in goal else 1.2))
    fat = round((calories * 0.25) / 9)
    carbs = max(60, round((calories - (protein * 4 + fat * 9)) / 4))

    if not profile.get("health_goal"):
        warnings.append("Health goal not selected; using weight-based balanced maintenance calorie target.")

    return {
        "calories": calories,
        "protein": protein,
        "carbohydrates": carbs,
        "fat": fat,
        "portion_scale": portion_scale,
        "basis": "profile_weight_and_goal",
    }, warnings


def _compute_template_nutrition(
    template: Dict[str, Any],
    food_by_id: Dict[str, Dict[str, Any]],
    portion_scale: float = 1.0,
) -> Dict[str, Any]:
    """
    Calculate verified ingredient-level macros and micronutrients without fabricating
    missing nutrients (`None` remains `unavailable` or `partial`).
    """
    ingredient_rows: List[Dict[str, Any]] = []
    macro_keys = ["calories", "protein", "carbohydrates", "fat", "fiber", "sugar", "saturated_fat"]

    macro_sums: Dict[str, float] = {k: 0.0 for k in macro_keys}
    macro_avail: Dict[str, int] = {k: 0 for k in macro_keys}

    micro_sums: Dict[str, float] = {k: 0.0 for k, _, _ in TRACKED_MICRONUTRIENTS}
    micro_avail: Dict[str, int] = {k: 0 for k, _, _ in TRACKED_MICRONUTRIENTS}

    total_ingredients = len(template["ingredients"])

    for ing_spec in template["ingredients"]:
        f = food_by_id.get(ing_spec["food_id"])
        if not f:
            continue
        scaled_g = round(float(ing_spec["grams"]) * portion_scale, 1)
        factor = scaled_g / 100.0

        cal_v = float(f["calories"]) * factor if f.get("calories") is not None else None
        pro_v = float(f["protein"]) * factor if f.get("protein") is not None else None

        ingredient_rows.append(
            {
                "food_id": f["food_id"],
                "name": f["name"],
                "grams": scaled_g,
                "unit": "g",
                "source_label": f.get("source_label"),
                "calories": round(cal_v, 1) if cal_v is not None else None,
                "protein": round(pro_v, 1) if pro_v is not None else None,
            }
        )

        for mk in macro_keys:
            raw_m = f.get(mk)
            if raw_m is not None:
                macro_sums[mk] += float(raw_m) * factor
                macro_avail[mk] += 1

        f_micros = f.get("micronutrients") or {}
        for m_key, _, _ in TRACKED_MICRONUTRIENTS:
            m_obj = f_micros.get(m_key)
            val = m_obj.get("amount") if isinstance(m_obj, dict) else m_obj
            is_ok = (m_obj.get("available", True) if isinstance(m_obj, dict) else True) and val is not None
            if is_ok:
                micro_sums[m_key] += float(val) * factor
                micro_avail[m_key] += 1

    macros_out: Dict[str, Any] = {}
    for mk in macro_keys:
        cnt = macro_avail[mk]
        if cnt == 0:
            macros_out[mk] = None
        else:
            macros_out[mk] = round(macro_sums[mk], 1)

    macros_out["_availability"] = {
        mk: ("complete" if macro_avail[mk] == total_ingredients else ("partial" if macro_avail[mk] > 0 else "unavailable"))
        for mk in macro_keys
    }

    micros_out: Dict[str, Any] = {}
    for m_key, m_label, m_unit in TRACKED_MICRONUTRIENTS:
        cnt = micro_avail[m_key]
        status_str = "complete" if cnt == total_ingredients else ("partial" if cnt > 0 else "unavailable")
        micros_out[m_key] = {
            "label": m_label,
            "unit": m_unit,
            "amount": round(micro_sums[m_key], 2) if cnt > 0 else None,
            "available": cnt > 0,
            "status": status_str,
        }

    return {
        "ingredients": ingredient_rows,
        "nutritional_totals": macros_out,
        "micronutrient_totals": micros_out,
    }


async def resolve_and_compute_meal_ingredients(
    raw_ingredients: List[Dict[str, Any]],
    dietary_pref: Optional[str],
    allergies: List[str],
    restrictions: List[str],
    food_by_id: Optional[Dict[str, Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """
    Resolve ingredient records from the verified IFCT/curated catalog OR live USDA/OpenFoodFacts
    APIs (`FoodSearchService.get_food_details`), enforce authoritative dietary/allergy validation,
    scale macros & micronutrients without fabricating missing values, and return computed totals.
    """
    catalog_map = food_by_id if food_by_id is not None else {f["food_id"]: f for f in build_unified_food_catalog()}
    ext_cache: Dict[str, Dict[str, Any]] = {}

    macro_keys = ["calories", "protein", "carbohydrates", "fat", "fiber", "sugar", "saturated_fat"]
    macro_sums: Dict[str, float] = {k: 0.0 for k in macro_keys}
    macro_avail: Dict[str, int] = {k: 0 for k in macro_keys}
    micro_sums: Dict[str, float] = {k: 0.0 for k, _, _ in TRACKED_MICRONUTRIENTS}
    micro_avail: Dict[str, int] = {k: 0 for k, _, _ in TRACKED_MICRONUTRIENTS}

    ingredient_rows: List[Dict[str, Any]] = []
    total_ingredients = len(raw_ingredients)

    for entry in raw_ingredients:
        fid = str(entry.get("food_id") or "").strip()
        if not fid:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Every ingredient must include a valid food_id.",
            )

        food_obj = catalog_map.get(fid) or get_curated_food_by_id(fid) or ext_cache.get(fid)
        if not food_obj:
            if ":" in fid and fid.split(":", 1)[0].lower() in ("usda", "off", "openfoodfacts"):
                try:
                    food_obj = await FoodSearchService.get_food_details(fid)
                    ext_cache[fid] = food_obj
                except HTTPException as exc:
                    if exc.status_code == status.HTTP_404_NOT_FOUND:
                        raise HTTPException(
                            status_code=status.HTTP_400_BAD_REQUEST,
                            detail=f"Ingredient '{fid}' was not found in the verified nutrition databases.",
                        )
                    raise
            else:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Ingredient '{fid}' is not present in the verified nutrition catalog.",
                )

        ok, reason = is_food_compatible(
            food_obj,
            dietary_preference=dietary_pref,
            allergies=allergies,
            restrictions=restrictions,
        )
        if not ok:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Ingredient '{food_obj.get('name', fid)}' conflicts with your dietary or allergy rules ({reason}).",
            )

        raw_qty = entry.get("quantity") if entry.get("quantity") is not None else entry.get("grams")
        unit = str(entry.get("unit") or food_obj.get("base_unit") or "g").strip().lower()
        if raw_qty is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Quantity for '{food_obj.get('name', fid)}' is required.",
            )
        try:
            qty_val = float(raw_qty)
        except (TypeError, ValueError):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid numeric quantity for '{food_obj.get('name', fid)}'.",
            )
        if qty_val <= 0 or qty_val > 2000:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Ingredient quantity for '{food_obj.get('name', fid)}' must be between 0 and 2000.",
            )

        try:
            factor = compute_scale_factor(
                consumed_quantity=qty_val,
                consumed_unit=unit,
                base_quantity=float(food_obj.get("base_quantity") or 100.0),
                base_unit=str(food_obj.get("base_unit") or "g"),
                serving_size=food_obj.get("serving_size"),
                serving_unit=food_obj.get("serving_unit"),
                piece_weight=food_obj.get("piece_weight"),
                piece_unit=food_obj.get("piece_unit"),
                density_g_per_ml=food_obj.get("density_g_per_ml"),
            )
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

        cal_v = float(food_obj["calories"]) * factor if food_obj.get("calories") is not None else None
        pro_v = float(food_obj["protein"]) * factor if food_obj.get("protein") is not None else None

        f_micros = food_obj.get("micronutrients") or {}
        compact_micro_ref = {}
        for m_key, m_label, m_unit in TRACKED_MICRONUTRIENTS:
            m_obj = f_micros.get(m_key)
            val = m_obj.get("amount") if isinstance(m_obj, dict) else m_obj
            is_ok = (m_obj.get("available", True) if isinstance(m_obj, dict) else True) and val is not None
            if is_ok:
                micro_sums[m_key] += float(val) * factor
                micro_avail[m_key] += 1
                compact_micro_ref[m_key] = {"label": m_label, "amount": float(val), "unit": m_unit, "available": True}
            else:
                compact_micro_ref[m_key] = {"label": m_label, "amount": None, "unit": m_unit, "available": False}

        for mk in macro_keys:
            raw_m = food_obj.get(mk)
            if raw_m is not None:
                macro_sums[mk] += float(raw_m) * factor
                macro_avail[mk] += 1

        clean_qty = round(qty_val, 2)
        ingredient_rows.append(
            {
                "food_id": food_obj["food_id"],
                "name": food_obj["name"],
                "grams": clean_qty,
                "quantity": clean_qty,
                "unit": unit,
                "source": food_obj.get("source"),
                "source_label": food_obj.get("source_label"),
                "calories": round(cal_v, 1) if cal_v is not None else None,
                "protein": round(pro_v, 1) if pro_v is not None else None,
                "nutrition_ref": {
                    "food_id": food_obj["food_id"],
                    "name": food_obj["name"],
                    "source": food_obj.get("source"),
                    "source_label": food_obj.get("source_label"),
                    "base_quantity": food_obj.get("base_quantity") or 100.0,
                    "base_unit": food_obj.get("base_unit") or "g",
                    "serving_size": food_obj.get("serving_size"),
                    "serving_unit": food_obj.get("serving_unit"),
                    "piece_weight": food_obj.get("piece_weight"),
                    "piece_unit": food_obj.get("piece_unit"),
                    "density_g_per_ml": food_obj.get("density_g_per_ml"),
                    "supported_units": food_obj.get("supported_units") or [food_obj.get("base_unit") or "g"],
                    "calories": food_obj.get("calories"),
                    "protein": food_obj.get("protein"),
                    "carbohydrates": food_obj.get("carbohydrates"),
                    "fat": food_obj.get("fat"),
                    "fiber": food_obj.get("fiber"),
                    "sugar": food_obj.get("sugar"),
                    "saturated_fat": food_obj.get("saturated_fat"),
                    "micronutrients": compact_micro_ref,
                },
            }
        )

    macros_out: Dict[str, Any] = {
        mk: (round(macro_sums[mk], 1) if macro_avail[mk] > 0 else None)
        for mk in macro_keys
    }
    macros_out["_availability"] = {
        mk: ("complete" if macro_avail[mk] == total_ingredients else ("partial" if macro_avail[mk] > 0 else "unavailable"))
        for mk in macro_keys
    }

    micros_out: Dict[str, Any] = {}
    for m_key, m_label, m_unit in TRACKED_MICRONUTRIENTS:
        cnt = micro_avail[m_key]
        status_str = "complete" if cnt == total_ingredients else ("partial" if cnt > 0 else "unavailable")
        micros_out[m_key] = {
            "label": m_label,
            "unit": m_unit,
            "amount": round(micro_sums[m_key], 2) if cnt > 0 else None,
            "available": cnt > 0,
            "status": status_str,
        }

    return {
        "ingredients": ingredient_rows,
        "nutritional_totals": macros_out,
        "micronutrient_totals": micros_out,
    }


def _aggregate_day_nutrition(day_items: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Sum verified nutrition across the 5 meal slots of a day cleanly without double counting."""
    macro_keys = ["calories", "protein", "carbohydrates", "fat", "fiber", "sugar", "saturated_fat"]
    sums = {k: 0.0 for k in macro_keys}
    counts = {k: 0 for k in macro_keys}

    micro_sums = {k: 0.0 for k, _, _ in TRACKED_MICRONUTRIENTS}
    micro_counts = {k: 0 for k, _, _ in TRACKED_MICRONUTRIENTS}

    for item in day_items:
        nt = item.get("nutritional_totals") or {}
        for mk in macro_keys:
            if nt.get(mk) is not None:
                sums[mk] += float(nt[mk])
                counts[mk] += 1
        mt = item.get("micronutrient_totals") or {}
        for m_key, _, _ in TRACKED_MICRONUTRIENTS:
            m_obj = mt.get(m_key)
            if isinstance(m_obj, dict) and m_obj.get("amount") is not None:
                micro_sums[m_key] += float(m_obj["amount"])
                micro_counts[m_key] += 1

    day_macros = {mk: (round(sums[mk], 1) if counts[mk] > 0 else None) for mk in macro_keys}
    day_micros = {}
    for m_key, m_label, m_unit in TRACKED_MICRONUTRIENTS:
        c = micro_counts[m_key]
        day_micros[m_key] = {
            "label": m_label,
            "unit": m_unit,
            "amount": round(micro_sums[m_key], 2) if c > 0 else None,
            "available": c > 0,
            "status": "complete" if c == len(day_items) else ("partial" if c > 0 else "unavailable"),
        }

    return {"macros": day_macros, "micronutrients": day_micros}


def _filter_templates_for_user(
    slot: str,
    food_by_id: Dict[str, Dict[str, Any]],
    dietary_preference: Optional[str],
    allergies: List[str],
    restrictions: List[str],
    target_nutrients: List[str],
) -> List[Dict[str, Any]]:
    """Return all safe templates for `slot` where EVERY ingredient passes hard diet/allergy checks."""
    safe: List[Tuple[int, Dict[str, Any]]] = []
    target_set = set(target_nutrients)

    for tmpl in MEAL_TEMPLATE_CATALOG:
        if tmpl["slot"] != slot:
            continue

        all_ok = True
        for ing in tmpl["ingredients"]:
            food_item = food_by_id.get(ing["food_id"])
            if not food_item:
                all_ok = False
                break
            ok, _ = is_food_compatible(
                food_item,
                dietary_preference=dietary_preference,
                allergies=allergies,
                restrictions=restrictions,
            )
            if not ok:
                all_ok = False
                break

        if not all_ok:
            continue

        overlap = len(set(tmpl["target_nutrients"]) & target_set)
        safe.append((overlap, tmpl))

    safe.sort(key=lambda pair: pair[0], reverse=True)
    return [pair[1] for pair in safe]


def _build_meal_item_dict(
    plan_id: str,
    user_id: str,
    day_number: int,
    scheduled_date: str,
    slot_name: str,
    slot_order: int,
    template: Dict[str, Any],
    food_by_id: Dict[str, Dict[str, Any]],
    portion_scale: float,
    dietary_pref: Optional[str],
    allergies: List[str],
    restrictions: List[str],
) -> Dict[str, Any]:
    calc = _compute_template_nutrition(template, food_by_id, portion_scale=portion_scale)
    recipe_meta = RecipeService.get_recipe_details(
        template["dish_name"],
        dietary_preference=dietary_pref,
        allergies=allergies,
        restrictions=restrictions,
        prefer_external=False,
    )
    now_iso = datetime.now(timezone.utc).isoformat()
    return {
        "meal_plan_id": plan_id,
        "user_id": user_id,
        "day_number": day_number,
        "scheduled_date": scheduled_date,
        "meal_slot": slot_name,
        "slot_order": slot_order,
        "dish_name": template["dish_name"],
        "ingredients": calc["ingredients"],
        "nutritional_totals": calc["nutritional_totals"],
        "micronutrient_totals": calc["micronutrient_totals"],
        "target_nutrients_addressed": list(template["target_nutrients"]),
        "recipe_data": {
            "template_id": template["template_id"],
            "recipe_id": recipe_meta.get("recipe_id"),
            "source": recipe_meta.get("source"),
            "source_label": recipe_meta.get("source_label"),
            "prep_time_minutes": recipe_meta.get("prep_time_minutes"),
            "servings": recipe_meta.get("servings"),
            "steps": recipe_meta.get("steps") or [],
            "source_url": recipe_meta.get("source_url"),
        },
        "adherence_status": "pending",
        "completed_at": None,
        "notes": None,
        "created_at": now_iso,
        "updated_at": now_iso,
    }


def _compute_adherence_summary(items: List[Dict[str, Any]]) -> Dict[str, Any]:
    total = len(items)
    completed = sum(1 for i in items if i.get("adherence_status") == "completed")
    skipped = sum(1 for i in items if i.get("adherence_status") == "skipped")
    pending = sum(1 for i in items if i.get("adherence_status") not in ("completed", "skipped"))
    pct = round((completed / total) * 100.0, 1) if total > 0 else 0.0

    by_day: Dict[int, Dict[str, Any]] = {}
    for item in items:
        d = int(item.get("day_number") or 1)
        bucket = by_day.setdefault(d, {"day_number": d, "scheduled_date": item.get("scheduled_date"), "completed": 0, "skipped": 0, "pending": 0, "total": 0})
        bucket["total"] += 1
        st = item.get("adherence_status")
        if st == "completed":
            bucket["completed"] += 1
        elif st == "skipped":
            bucket["skipped"] += 1
        else:
            bucket["pending"] += 1

    for b in by_day.values():
        b["adherence_percentage"] = round((b["completed"] / b["total"]) * 100.0, 1) if b["total"] > 0 else 0.0

    return {
        "total_scheduled_meals": total,
        "completed_meals": completed,
        "skipped_meals": skipped,
        "pending_meals": pending,
        "adherence_percentage": pct,
        "by_day": [by_day[k] for k in sorted(by_day.keys())],
    }


def _structure_plan_response(plan_row: Dict[str, Any], item_rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    items_sorted = sorted(item_rows, key=lambda r: (int(r.get("day_number") or 1), int(r.get("slot_order") or 1)))
    days_map: Dict[int, List[Dict[str, Any]]] = {}
    for item in items_sorted:
        days_map.setdefault(int(item["day_number"]), []).append(item)

    days_list: List[Dict[str, Any]] = []
    for d_num in sorted(days_map.keys()):
        d_items = days_map[d_num]
        days_list.append(
            {
                "day_number": d_num,
                "scheduled_date": d_items[0].get("scheduled_date"),
                "meals": d_items,
                "daily_nutrition": _aggregate_day_nutrition(d_items),
            }
        )

    adherence = _compute_adherence_summary(items_sorted)
    return {
        "id": plan_row.get("id"),
        "user_id": plan_row.get("user_id"),
        "prediction_id": plan_row.get("prediction_id"),
        "recommendation_id": plan_row.get("recommendation_id"),
        "plan_title": plan_row.get("plan_title"),
        "start_date": plan_row.get("start_date"),
        "end_date": plan_row.get("end_date"),
        "status": plan_row.get("status"),
        "is_active": bool(plan_row.get("is_active", False)),
        "activation_start_date": plan_row.get("activation_start_date"),
        "activated_at": plan_row.get("activated_at"),
        "deactivated_at": plan_row.get("deactivated_at"),
        "user_timezone": plan_row.get("user_timezone") or "UTC",
        "profile_snapshot": plan_row.get("profile_snapshot") or {},
        "daily_targets": plan_row.get("daily_targets") or {},
        "target_nutrients": plan_row.get("target_nutrients") or [],
        "nutrition_summary": plan_row.get("nutrition_summary") or {},
        "warnings": plan_row.get("warnings") or [],
        "disclaimer": plan_row.get("disclaimer") or EXPERIMENTAL_DISCLAIMER,
        "adherence": adherence,
        "days": days_list,
        "created_at": plan_row.get("created_at"),
        "updated_at": plan_row.get("updated_at"),
    }


def _find_target_meal_item(
    plan: Dict[str, Any],
    meal_item_id: Optional[str] = None,
    day_number: Optional[int] = None,
    meal_slot: Optional[str] = None,
) -> Dict[str, Any]:
    """Locate a single scheduled meal inside a plan or raise 404."""
    for d in plan.get("days") or []:
        for m in d.get("meals") or []:
            if meal_item_id and m.get("id") == meal_item_id:
                return m
            if not meal_item_id and day_number and meal_slot:
                if (
                    int(m["day_number"]) == int(day_number)
                    and m["meal_slot"].lower() == meal_slot.strip().lower()
                ):
                    return m
    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="Specified meal slot not found in this meal plan.",
    )


def _extract_meal_macro_micro_comparison(
    orig_item: Dict[str, Any],
    alt_macros: Dict[str, Any],
    alt_micros: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """Build transparent nutrient-by-nutrient diff keeping unavailable (`None`) distinct."""
    orig_macros = orig_item.get("nutritional_totals") or {}
    orig_micros = orig_item.get("micronutrient_totals") or {}

    specs = [
        ("calories", "Calories", "kcal", "macro"),
        ("protein", "Protein", "g", "macro"),
        ("carbohydrates", "Carbohydrates", "g", "macro"),
        ("fat", "Fat", "g", "macro"),
        ("fiber", "Fiber", "g", "macro"),
        ("iron", "Iron", "mg", "micro"),
        ("calcium", "Calcium", "mg", "micro"),
        ("vitamin_d", "Vitamin D", "mcg", "micro"),
        ("vitamin_b12", "Vitamin B12", "mcg", "micro"),
        ("vitamin_c", "Vitamin C", "mg", "micro"),
        ("zinc", "Zinc", "mg", "micro"),
        ("magnesium", "Magnesium", "mg", "micro"),
        ("folate", "Folate (B9)", "mcg", "micro"),
        ("vitamin_a", "Vitamin A", "mcg", "micro"),
    ]
    rows: List[Dict[str, Any]] = []
    for key, label, unit, kind in specs:
        if kind == "macro":
            o_val = orig_macros.get(key)
            a_val = alt_macros.get(key)
        else:
            o_obj = orig_micros.get(key)
            a_obj = alt_micros.get(key)
            o_val = o_obj.get("amount") if isinstance(o_obj, dict) else None
            a_val = a_obj.get("amount") if isinstance(a_obj, dict) else None

        delta = (
            round(float(a_val) - float(o_val), 2)
            if (o_val is not None and a_val is not None)
            else None
        )
        rows.append(
            {
                "key": key,
                "label": label,
                "unit": unit,
                "original": o_val,
                "alternative": a_val,
                "delta": delta,
            }
        )
    return rows


def _sync_plan_nutrition_summary(supabase, plan_id: str, user_id: str) -> Dict[str, Any]:
    """Recompute plan-level weekly calorie/protein averages from persisted meal_plan_items."""
    res_items = (
        supabase.from_("meal_plan_items")
        .select("*")
        .eq("meal_plan_id", plan_id)
        .eq("user_id", user_id)
        .execute()
    )
    all_items = res_items.data or []
    by_day: Dict[int, List[Dict[str, Any]]] = {}
    for row in all_items:
        by_day.setdefault(int(row.get("day_number") or 1), []).append(row)

    day_cals: List[float] = []
    day_pros: List[float] = []
    for d_items in by_day.values():
        agg = _aggregate_day_nutrition(d_items)
        if agg["macros"]["calories"] is not None:
            day_cals.append(agg["macros"]["calories"])
        if agg["macros"]["protein"] is not None:
            day_pros.append(agg["macros"]["protein"])

    summary = {
        "avg_daily_calories": round(sum(day_cals) / len(day_cals), 1) if day_cals else None,
        "avg_daily_protein_g": round(sum(day_pros) / len(day_pros), 1) if day_pros else None,
        "total_meals_scheduled": len(all_items),
    }
    now_iso = datetime.now(timezone.utc).isoformat()
    (
        supabase.from_("meal_plans")
        .update({"nutrition_summary": summary, "updated_at": now_iso})
        .eq("id", plan_id)
        .eq("user_id", user_id)
        .execute()
    )
    return summary


def _resolve_plan_constraints(plan: Dict[str, Any], user: AuthenticatedUser) -> Tuple[Optional[str], List[str], List[str]]:
    """Use saved plan constraints merged with live Health Profile allergies/restrictions for strict safety."""
    prof_snap = plan.get("profile_snapshot") or {}
    dietary_pref = prof_snap.get("dietary_preference")
    allergies = list(prof_snap.get("allergies") or [])
    restrictions = list(prof_snap.get("restrictions") or [])
    try:
        live_profile = HealthService.get_profile(user) or {}
        if not dietary_pref and live_profile.get("dietary_preference"):
            dietary_pref = live_profile.get("dietary_preference")
        allergies = sorted(set(allergies) | set(live_profile.get("allergies") or []))
        restrictions = sorted(set(restrictions) | set(live_profile.get("restrictions") or []))
    except Exception:
        pass
    return dietary_pref, allergies, restrictions


class MealPlannerService:
    @staticmethod
    def generate_plan(payload: Dict[str, Any], user: AuthenticatedUser) -> Dict[str, Any]:
        """Generate and persist a personalized 7-day x 5-meal plan in Supabase."""
        profile: Dict[str, Any] = {}
        try:
            profile = HealthService.get_profile(user) or {}
        except Exception as exc:
            logger.warning(f"[MealPlanner] Could not fetch profile for {user.id}: {exc}")

        dietary_pref = payload.get("dietary_preference") or profile.get("dietary_preference")
        allergies = list(payload.get("allergies") if payload.get("allergies") is not None else (profile.get("allergies") or []))
        restrictions = list(payload.get("restrictions") if payload.get("restrictions") is not None else (profile.get("restrictions") or []))
        diet_class = normalize_diet_class(dietary_pref)

        daily_targets, target_warnings = _compute_daily_targets_safe(profile)
        warnings: List[str] = list(target_warnings)
        portion_scale = float(daily_targets.get("portion_scale") or 1.0)
        if dietary_pref is None:
            warnings.append("Dietary preference was not specified in Health Profile; generated balanced whole-food meals respecting any saved allergies.")

        # Target nutrients from latest saved prediction or explicit parameter
        prediction_id = payload.get("prediction_id")
        prediction_record: Optional[Dict[str, Any]] = None
        if prediction_id:
            prediction_record = DeficiencyService.get_result_by_id(prediction_id, user)
        else:
            try:
                hist = DeficiencyService.list_results(user)
                if hist:
                    prediction_record = hist[0]
            except HTTPException:
                raise
            except Exception:
                prediction_record = None

        if payload.get("target_nutrients"):
            target_nutrients = [("folate_b9" if x == "folate" else x) for x in payload["target_nutrients"]]
        elif prediction_record:
            risks = _extract_effective_deficiency_risks(prediction_record)
            elevated = [r["nutrient_key"] for r in risks if r["predicted_deficient"] or r["risk_percentage"] >= 35.0]
            target_nutrients = elevated[:5] if elevated else [r["nutrient_key"] for r in risks[:4]]
        else:
            target_nutrients = ["iron", "protein", "calcium", "vitamin_c", "magnesium"]
            warnings.append("No saved Deficiency Analysis found; targeting general micronutrient variety until an analysis is run.")

        start_str = (payload.get("start_date") or datetime.now(timezone.utc).date().isoformat())[:10]
        try:
            start_dt = date_cls.fromisoformat(start_str)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid start_date format. Use YYYY-MM-DD.",
            )
        end_dt = start_dt + timedelta(days=6)

        catalog = build_unified_food_catalog()
        food_by_id = {f["food_id"]: f for f in catalog}

        # Pre-filter compatible templates per slot
        slot_pools: Dict[str, List[Dict[str, Any]]] = {}
        for slot_name, _ in MEAL_SLOTS:
            pool = _filter_templates_for_user(
                slot_name,
                food_by_id=food_by_id,
                dietary_preference=dietary_pref,
                allergies=allergies,
                restrictions=restrictions,
                target_nutrients=target_nutrients,
            )
            if not pool:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=(
                        f"No safe verified meal templates found for '{slot_name}' under your dietary "
                        f"preference ('{dietary_pref}') and allergy/restriction exclusions. "
                        "Please review your restrictions or consult a clinical dietitian."
                    ),
                )
            slot_pools[slot_name] = pool

        now_iso = datetime.now(timezone.utc).isoformat()
        profile_snapshot = {
            "dietary_preference": dietary_pref or "Not specified",
            "diet_class": diet_class,
            "allergies": sorted(normalize_allergy_tokens(allergies)),
            "restrictions": sorted(normalize_allergy_tokens(restrictions)),
            "health_goal": profile.get("health_goal"),
            "weight": profile.get("weight"),
        }

        disclaimer = (
            f"{EXPERIMENTAL_DISCLAIMER} Meal plan nutrition values sum verified IFCT/USDA ingredient records; "
            "unavailable micronutrients remain flagged rather than estimated."
        )

        # Assemble 35 meals rotating across safe templates
        temp_items: List[Dict[str, Any]] = []
        for day_num in range(1, 8):
            sched_date = (start_dt + timedelta(days=day_num - 1)).isoformat()
            for slot_name, slot_order in MEAL_SLOTS:
                pool = slot_pools[slot_name]
                chosen_tmpl = pool[(day_num - 1) % len(pool)]
                temp_items.append(
                    _build_meal_item_dict(
                        plan_id="pending",
                        user_id=user.id,
                        day_number=day_num,
                        scheduled_date=sched_date,
                        slot_name=slot_name,
                        slot_order=slot_order,
                        template=chosen_tmpl,
                        food_by_id=food_by_id,
                        portion_scale=portion_scale,
                        dietary_pref=dietary_pref,
                        allergies=allergies,
                        restrictions=restrictions,
                    )
                )

        # Compute weekly macro averages from verified day totals
        day_cals = []
        day_pros = []
        for d_num in range(1, 8):
            d_agg = _aggregate_day_nutrition([x for x in temp_items if x["day_number"] == d_num])
            if d_agg["macros"]["calories"] is not None:
                day_cals.append(d_agg["macros"]["calories"])
            if d_agg["macros"]["protein"] is not None:
                day_pros.append(d_agg["macros"]["protein"])

        nutrition_summary = {
            "avg_daily_calories": round(sum(day_cals) / len(day_cals), 1) if day_cals else None,
            "avg_daily_protein_g": round(sum(day_pros) / len(day_pros), 1) if day_pros else None,
            "total_meals_scheduled": len(temp_items),
        }

        plan_title = payload.get("plan_title") or (
            f"7-Day {diet_class.replace('_', ' ').title()} Deficiency-Targeted Meal Plan"
        )

        plan_insert = {
            "user_id": user.id,
            "prediction_id": prediction_record.get("id") if prediction_record else None,
            "recommendation_id": payload.get("recommendation_id"),
            "plan_title": plan_title,
            "start_date": start_dt.isoformat(),
            "end_date": end_dt.isoformat(),
            "status": "draft",
            "profile_snapshot": profile_snapshot,
            "daily_targets": daily_targets,
            "target_nutrients": target_nutrients,
            "nutrition_summary": nutrition_summary,
            "warnings": warnings,
            "disclaimer": disclaimer,
            "created_at": now_iso,
            "updated_at": now_iso,
        }

        supabase = get_authed_supabase_client(user.access_token)
        try:
            res_plan = supabase.from_("meal_plans").insert([plan_insert]).execute()
            if not res_plan.data:
                raise RuntimeError("Empty response inserting meal_plans.")
            saved_plan = res_plan.data[0]
            plan_id = saved_plan["id"]

            for item in temp_items:
                item["meal_plan_id"] = plan_id

            res_items = supabase.from_("meal_plan_items").insert(temp_items).execute()
            saved_items = res_items.data or temp_items
            return _structure_plan_response(saved_plan, saved_items)
        except HTTPException:
            raise
        except Exception as exc:
            raise_weeks5_6_db_error(exc, "meal_plans", user.id, "save")
            raise

    @staticmethod
    def get_plan_by_id(plan_id: str, user: AuthenticatedUser) -> Dict[str, Any]:
        supabase = get_authed_supabase_client(user.access_token)
        try:
            res_plan = (
                supabase.from_("meal_plans")
                .select("*")
                .eq("id", plan_id)
                .eq("user_id", user.id)
                .limit(1)
                .execute()
            )
            if not res_plan.data:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Meal plan '{plan_id}' not found.",
                )
            plan_row = res_plan.data[0]
            res_items = (
                supabase.from_("meal_plan_items")
                .select("*")
                .eq("meal_plan_id", plan_id)
                .eq("user_id", user.id)
                .order("day_number", desc=False)
                .order("slot_order", desc=False)
                .execute()
            )
            return _structure_plan_response(plan_row, res_items.data or [])
        except HTTPException:
            raise
        except Exception as exc:
            raise_weeks5_6_db_error(exc, "meal_plans", user.id, "fetch")
            raise

    @staticmethod
    def get_latest_plan(user: AuthenticatedUser) -> Optional[Dict[str, Any]]:
        supabase = get_authed_supabase_client(user.access_token)
        try:
            res_plan = (
                supabase.from_("meal_plans")
                .select("*")
                .eq("user_id", user.id)
                .order("created_at", desc=True)
                .limit(1)
                .execute()
            )
            if not res_plan.data:
                return None
            plan_row = res_plan.data[0]
            res_items = (
                supabase.from_("meal_plan_items")
                .select("*")
                .eq("meal_plan_id", plan_row["id"])
                .eq("user_id", user.id)
                .order("day_number", desc=False)
                .order("slot_order", desc=False)
                .execute()
            )
            return _structure_plan_response(plan_row, res_items.data or [])
        except Exception as exc:
            raise_weeks5_6_db_error(exc, "meal_plans", user.id, "fetch latest")
            return None

    @staticmethod
    def list_history(user: AuthenticatedUser) -> List[Dict[str, Any]]:
        supabase = get_authed_supabase_client(user.access_token)
        try:
            res = (
                supabase.from_("meal_plans")
                .select("*")
                .eq("user_id", user.id)
                .order("created_at", desc=True)
                .limit(20)
                .execute()
            )
            return res.data or []
        except Exception as exc:
            raise_weeks5_6_db_error(exc, "meal_plans", user.id, "list history")
            return []

    @staticmethod
    def get_meal_alternatives(
        plan_id: str,
        meal_item_id: str,
        user: AuthenticatedUser,
    ) -> Dict[str, Any]:
        """
        Return verified, diet- & allergy-safe alternative meal options for a single scheduled
        meal slot with transparent side-by-side nutritional comparison, PLUS the safe ingredient
        catalog for ingredient-level customization.
        """
        plan = MealPlannerService.get_plan_by_id(plan_id, user)
        target_item = _find_target_meal_item(plan, meal_item_id=meal_item_id)

        dietary_pref, allergies, restrictions = _resolve_plan_constraints(plan, user)
        portion_scale = float((plan.get("daily_targets") or {}).get("portion_scale") or 1.0)
        plan_targets = plan.get("target_nutrients") or []
        orig_targets = target_item.get("target_nutrients_addressed") or plan_targets

        catalog = build_unified_food_catalog()
        food_by_id = {f["food_id"]: f for f in catalog}

        # Filter safe templates for this meal slot, prioritizing overlap with original meal & plan goals
        pool = _filter_templates_for_user(
            target_item["meal_slot"],
            food_by_id=food_by_id,
            dietary_preference=dietary_pref,
            allergies=allergies,
            restrictions=restrictions,
            target_nutrients=orig_targets,
        )
        current_tid = (target_item.get("recipe_data") or {}).get("template_id")

        alternatives_out: List[Dict[str, Any]] = []
        orig_target_set = set(orig_targets)
        plan_target_set = set(plan_targets)

        ranked_pool: List[Tuple[Tuple[int, int], Dict[str, Any]]] = []
        for tmpl in pool:
            if tmpl["template_id"] == current_tid or tmpl["dish_name"] == target_item["dish_name"]:
                continue
            t_set = set(tmpl.get("target_nutrients") or [])
            ranked_pool.append(((len(t_set & orig_target_set), len(t_set & plan_target_set)), tmpl))

        ranked_pool.sort(key=lambda p: p[0], reverse=True)

        for _, tmpl in ranked_pool:
            calc = _compute_template_nutrition(tmpl, food_by_id, portion_scale=portion_scale)
            recipe_meta = RecipeService.get_recipe_details(
                tmpl["dish_name"],
                dietary_preference=dietary_pref,
                allergies=allergies,
                restrictions=restrictions,
                prefer_external=False,
            )
            shared = sorted(set(tmpl.get("target_nutrients") or []) & (orig_target_set | plan_target_set))
            explanation = (
                f"Supports {', '.join(shared).replace('_', ' ')} while strictly matching your dietary preferences."
                if shared
                else "Balanced alternative matching your dietary and allergy profile."
            )
            alternatives_out.append(
                {
                    "template_id": tmpl["template_id"],
                    "meal_slot": tmpl["slot"],
                    "dish_name": tmpl["dish_name"],
                    "ingredients": calc["ingredients"],
                    "nutritional_totals": calc["nutritional_totals"],
                    "micronutrient_totals": calc["micronutrient_totals"],
                    "target_nutrients_addressed": list(tmpl["target_nutrients"]),
                    "prep_time_minutes": recipe_meta.get("prep_time_minutes"),
                    "explanation": explanation,
                    "comparison": _extract_meal_macro_micro_comparison(
                        target_item, calc["nutritional_totals"], calc["micronutrient_totals"]
                    ),
                }
            )

        # Build strict allergy- & diet-safe ingredient catalog for "Edit Ingredients"
        compatible_ingredients: List[Dict[str, Any]] = []
        for food in catalog:
            ok, _ = is_food_compatible(
                food,
                dietary_preference=dietary_pref,
                allergies=allergies,
                restrictions=restrictions,
            )
            if not ok:
                continue
            f_micros = food.get("micronutrients") or {}
            compatible_ingredients.append(
                {
                    "food_id": food["food_id"],
                    "name": food["name"],
                    "category": food.get("category"),
                    "source_label": food.get("source_label"),
                    "default_grams": float(food.get("serving_size") or 100.0),
                    "calories_per_100g": food.get("calories"),
                    "protein_per_100g": food.get("protein"),
                    "carbohydrates_per_100g": food.get("carbohydrates"),
                    "fat_per_100g": food.get("fat"),
                    "fiber_per_100g": food.get("fiber"),
                    "micronutrients_per_100g": {
                        k: (v.get("amount") if isinstance(v, dict) and v.get("available", True) else None)
                        for k, v in f_micros.items()
                    },
                }
            )

        return {
            "plan_id": plan_id,
            "meal_item_id": meal_item_id,
            "meal_slot": target_item["meal_slot"],
            "day_number": target_item["day_number"],
            "current_meal": target_item,
            "alternatives": alternatives_out,
            "compatible_ingredients": compatible_ingredients,
            "constraints": {
                "dietary_preference": dietary_pref or "Not specified",
                "allergies": allergies,
                "restrictions": restrictions,
            },
        }

    @staticmethod
    def replace_single_meal(
        plan_id: str,
        payload: Dict[str, Any],
        user: AuthenticatedUser,
    ) -> Dict[str, Any]:
        """
        Replace ONE scheduled meal inside `plan_id` with a user-selected or next safe alternative,
        leaving all 34 other meals and their adherence statuses completely intact.
        """
        plan = MealPlannerService.get_plan_by_id(plan_id, user)
        target_item = _find_target_meal_item(
            plan,
            meal_item_id=payload.get("meal_item_id"),
            day_number=payload.get("day_number"),
            meal_slot=payload.get("meal_slot"),
        )

        dietary_pref, allergies, restrictions = _resolve_plan_constraints(plan, user)
        portion_scale = float((plan.get("daily_targets") or {}).get("portion_scale") or 1.0)
        target_nutrients = plan.get("target_nutrients") or []

        food_by_id = {f["food_id"]: f for f in build_unified_food_catalog()}
        requested_tid = (payload.get("replacement_template_id") or "").strip() or None

        if requested_tid:
            tmpl_match = next((t for t in MEAL_TEMPLATE_CATALOG if t["template_id"] == requested_tid), None)
            if not tmpl_match:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Requested replacement meal template '{requested_tid}' was not found.",
                )
            if tmpl_match["slot"].lower() != target_item["meal_slot"].lower():
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Template '{tmpl_match['dish_name']}' is for '{tmpl_match['slot']}', not '{target_item['meal_slot']}'.",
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
                        detail=f"Selected replacement meal violates your dietary or allergy restrictions ({reason or 'incompatible ingredient'}).",
                    )
            chosen = tmpl_match
        else:
            pool = _filter_templates_for_user(
                target_item["meal_slot"],
                food_by_id=food_by_id,
                dietary_preference=dietary_pref,
                allergies=allergies,
                restrictions=restrictions,
                target_nutrients=target_nutrients,
            )
            current_tid = (target_item.get("recipe_data") or {}).get("template_id")
            alternatives = [
                t for t in pool
                if t["template_id"] != current_tid and t["dish_name"] != target_item["dish_name"]
            ]
            if not alternatives:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"No alternative safe template exists for '{target_item['meal_slot']}' under your current dietary/allergy restrictions.",
                )
            chosen = alternatives[0]

        replacement = _build_meal_item_dict(
            plan_id=plan_id,
            user_id=user.id,
            day_number=int(target_item["day_number"]),
            scheduled_date=target_item["scheduled_date"],
            slot_name=target_item["meal_slot"],
            slot_order=int(target_item["slot_order"]),
            template=chosen,
            food_by_id=food_by_id,
            portion_scale=portion_scale,
            dietary_pref=dietary_pref,
            allergies=allergies,
            restrictions=restrictions,
        )

        now_iso = datetime.now(timezone.utc).isoformat()
        update_fields = {
            "dish_name": replacement["dish_name"],
            "ingredients": replacement["ingredients"],
            "nutritional_totals": replacement["nutritional_totals"],
            "micronutrient_totals": replacement["micronutrient_totals"],
            "target_nutrients_addressed": replacement["target_nutrients_addressed"],
            "recipe_data": replacement["recipe_data"],
            "adherence_status": "pending",
            "completed_at": None,
            "updated_at": now_iso,
        }

        supabase = get_authed_supabase_client(user.access_token)
        try:
            (
                supabase.from_("meal_plan_items")
                .update(update_fields)
                .eq("id", target_item["id"])
                .eq("meal_plan_id", plan_id)
                .eq("user_id", user.id)
                .execute()
            )
            _sync_plan_nutrition_summary(supabase, plan_id, user.id)
            return MealPlannerService.get_plan_by_id(plan_id, user)
        except Exception as exc:
            raise_weeks5_6_db_error(exc, "meal_plan_items", user.id, "replace meal")
            raise

    @staticmethod
    async def update_meal_ingredients(
        plan_id: str,
        meal_item_id: str,
        payload: Dict[str, Any],
        user: AuthenticatedUser,
    ) -> Dict[str, Any]:
        """
        Customize ingredients & quantities of ONE scheduled meal (`PATCH`), resolving verified
        IFCT/USDA/OpenFoodFacts items, enforcing authoritative allergy/diet constraints,
        recalculating verified macros & micronutrients, preserving all other meals, and updating summaries.
        """
        plan = MealPlannerService.get_plan_by_id(plan_id, user)
        target_item = _find_target_meal_item(plan, meal_item_id=meal_item_id)

        raw_ingredients = payload.get("ingredients") or []
        if not raw_ingredients:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="At least one ingredient is required.",
            )

        dietary_pref, allergies, restrictions = _resolve_plan_constraints(plan, user)
        calc = await resolve_and_compute_meal_ingredients(
            raw_ingredients=raw_ingredients,
            dietary_pref=dietary_pref,
            allergies=allergies,
            restrictions=restrictions,
        )

        custom_name = (payload.get("dish_name") or "").strip() or target_item["dish_name"]
        existing_recipe_data = dict(target_item.get("recipe_data") or {})
        existing_recipe_data["customized"] = True
        existing_recipe_data["customized_at"] = datetime.now(timezone.utc).isoformat()

        now_iso = datetime.now(timezone.utc).isoformat()
        update_fields: Dict[str, Any] = {
            "dish_name": custom_name,
            "ingredients": calc["ingredients"],
            "nutritional_totals": calc["nutritional_totals"],
            "micronutrient_totals": calc["micronutrient_totals"],
            "recipe_data": existing_recipe_data,
            "updated_at": now_iso,
        }
        if not payload.get("preserve_completion_status", True):
            update_fields["adherence_status"] = "pending"
            update_fields["completed_at"] = None

        supabase = get_authed_supabase_client(user.access_token)
        try:
            res = (
                supabase.from_("meal_plan_items")
                .update(update_fields)
                .eq("id", target_item["id"])
                .eq("meal_plan_id", plan_id)
                .eq("user_id", user.id)
                .execute()
            )
            if not res.data:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Meal item not found or access denied.",
                )
            _sync_plan_nutrition_summary(supabase, plan_id, user.id)
            updated_plan = MealPlannerService.get_plan_by_id(plan_id, user)
            updated_meal = _find_target_meal_item(updated_plan, meal_item_id=meal_item_id)
            return {
                "updated_meal": updated_meal,
                "meal_plan": updated_plan,
            }
        except HTTPException:
            raise
        except Exception as exc:
            raise_weeks5_6_db_error(exc, "meal_plan_items", user.id, "update meal ingredients")
            raise

    @staticmethod
    def regenerate_day(plan_id: str, day_number: int, user: AuthenticatedUser) -> Dict[str, Any]:
        """Regenerate all 5 slots of ONE day while preserving all other days intact."""
        if not (1 <= int(day_number) <= 7):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="day_number must be between 1 and 7.")

        plan = MealPlannerService.get_plan_by_id(plan_id, user)
        prof_snap = plan.get("profile_snapshot") or {}
        dietary_pref = prof_snap.get("dietary_preference")
        allergies = prof_snap.get("allergies") or []
        restrictions = prof_snap.get("restrictions") or []
        portion_scale = float((plan.get("daily_targets") or {}).get("portion_scale") or 1.0)
        target_nutrients = plan.get("target_nutrients") or []

        target_day_obj = next((d for d in plan["days"] if int(d["day_number"]) == int(day_number)), None)
        if not target_day_obj:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Day {day_number} not found in plan.")

        food_by_id = {f["food_id"]: f for f in build_unified_food_catalog()}
        supabase = get_authed_supabase_client(user.access_token)
        now_iso = datetime.now(timezone.utc).isoformat()

        for m in target_day_obj["meals"]:
            pool = _filter_templates_for_user(
                m["meal_slot"],
                food_by_id=food_by_id,
                dietary_preference=dietary_pref,
                allergies=allergies,
                restrictions=restrictions,
                target_nutrients=target_nutrients,
            )
            cur_tid = (m.get("recipe_data") or {}).get("template_id")
            alts = [t for t in pool if t["template_id"] != cur_tid] or pool
            chosen = alts[(day_number + int(m["slot_order"])) % len(alts)]
            replacement = _build_meal_item_dict(
                plan_id=plan_id,
                user_id=user.id,
                day_number=int(day_number),
                scheduled_date=m["scheduled_date"],
                slot_name=m["meal_slot"],
                slot_order=int(m["slot_order"]),
                template=chosen,
                food_by_id=food_by_id,
                portion_scale=portion_scale,
                dietary_pref=dietary_pref,
                allergies=allergies,
                restrictions=restrictions,
            )
            try:
                (
                    supabase.from_("meal_plan_items")
                    .update(
                        {
                            "dish_name": replacement["dish_name"],
                            "ingredients": replacement["ingredients"],
                            "nutritional_totals": replacement["nutritional_totals"],
                            "micronutrient_totals": replacement["micronutrient_totals"],
                            "target_nutrients_addressed": replacement["target_nutrients_addressed"],
                            "recipe_data": replacement["recipe_data"],
                            "adherence_status": "pending",
                            "completed_at": None,
                            "updated_at": now_iso,
                        }
                    )
                    .eq("id", m["id"])
                    .eq("meal_plan_id", plan_id)
                    .eq("user_id", user.id)
                    .execute()
                )
            except Exception as exc:
                raise_weeks5_6_db_error(exc, "meal_plan_items", user.id, "regenerate day")

        return MealPlannerService.get_plan_by_id(plan_id, user)

    @staticmethod
    def mark_meal_completion(
        plan_id: str,
        payload: Dict[str, Any],
        user: AuthenticatedUser,
    ) -> Dict[str, Any]:
        """Update a single scheduled meal's status (`completed` / `skipped` / `pending`)."""
        new_status = (payload.get("status") or "").strip().lower()
        if new_status not in ("completed", "skipped", "pending"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Status must be 'completed', 'skipped', or 'pending'.",
            )

        meal_item_id = payload.get("meal_item_id")
        if not meal_item_id:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="meal_item_id is required.")

        now_iso = datetime.now(timezone.utc).isoformat()
        update_doc = {
            "adherence_status": new_status,
            "completed_at": now_iso if new_status == "completed" else None,
            "notes": payload.get("notes"),
            "updated_at": now_iso,
        }

        supabase = get_authed_supabase_client(user.access_token)
        try:
            res = (
                supabase.from_("meal_plan_items")
                .update(update_doc)
                .eq("id", meal_item_id)
                .eq("meal_plan_id", plan_id)
                .eq("user_id", user.id)
                .execute()
            )
            if not res.data:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Meal plan item not found or access denied.",
                )
            return MealPlannerService.get_plan_by_id(plan_id, user)
        except HTTPException:
            raise
        except Exception as exc:
            raise_weeks5_6_db_error(exc, "meal_plan_items", user.id, "update meal adherence")
            raise

