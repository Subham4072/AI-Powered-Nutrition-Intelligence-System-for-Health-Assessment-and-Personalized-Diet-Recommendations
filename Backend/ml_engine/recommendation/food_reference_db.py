"""
Deficiency-to-Food Nutritional Reference Database (ICMR-IFCT / USDA SR Legacy).

Design Principles:
1. Strictly separated from ML training records.
2. Uses real ICMR-IFCT & USDA SR Legacy per-100g composition data, reusing
   `CURATED_FOODS_DB` where available and adding verified Indian/whole foods needed
   to cover all 10 supported nutrients (`iron`, `vitamin_d`, `vitamin_b12`,
   `calcium`, `protein`, `vitamin_c`, `zinc`, `magnesium`, `folate_b9`, `vitamin_a`).
3. Missing nutrient data stays `None` (`unavailable`) — NEVER converted to zero.
4. Enforces HARD exclusions for allergies and strict dietary compatibility
   (e.g., Vegetarian strictly excludes eggs/fish/meat; Vegan excludes dairy/eggs/meat).
"""

from __future__ import annotations

import copy
import re
from typing import Any, Dict, List, Optional, Set, Tuple

from data.food_composition_db import CURATED_FOODS_DB, _make_micros

SUPPORTED_DEFICIENCY_NUTRIENTS: List[str] = [
    "iron",
    "vitamin_d",
    "vitamin_b12",
    "calcium",
    "protein",
    "vitamin_c",
    "zinc",
    "magnesium",
    "folate_b9",
    "vitamin_a",
]

NUTRIENT_METADATA: Dict[str, Dict[str, Any]] = {
    "iron": {
        "nutrient_key": "iron",
        "prediction_key": "def_iron",
        "label": "Iron",
        "micro_key": "iron",
        "unit": "mg",
        "reference_note": "General educational reference range (8–18 mg/day depending on age/sex; consult clinician for therapeutic dosing).",
        "pairing_tip": "Pair plant-based (non-heme) iron sources like spinach, lentils, or poha with Vitamin C (lemon, amla, orange) and avoid tea/coffee immediately around iron-rich meals.",
        "caution_note": "If iron deficiency is suspected or confirmed via ferritin/hemoglobin, food sources complement — but do not replace — medical evaluation.",
    },
    "vitamin_d": {
        "nutrient_key": "vitamin_d",
        "prediction_key": "def_vitamin_d",
        "label": "Vitamin D",
        "micro_key": "vitamin_d",
        "unit": "mcg",
        "reference_note": "General educational reference (~15 mcg / 600 IU/day); sunlight exposure and fortified foods are primary contributors.",
        "pairing_tip": "Consume Vitamin D sources alongside healthy dietary fats (such as nuts, seeds, or dairy fat) to support fat-soluble absorption.",
        "caution_note": "Dietary intake alone rarely corrects moderate-to-severe Vitamin D deficiency; confirm 25-OH Vitamin D blood levels with a healthcare provider.",
    },
    "vitamin_b12": {
        "nutrient_key": "vitamin_b12",
        "prediction_key": "def_vitamin_b12",
        "label": "Vitamin B12",
        "micro_key": "vitamin_b12",
        "unit": "mcg",
        "reference_note": "General educational reference (~2.4 mcg/day for adults).",
        "pairing_tip": "Dairy (curd, milk, paneer), eggs, fish, or B12-fortified foods supply bioavailable cobalamin.",
        "caution_note": "Unfortified plant foods naturally contain 0 mcg Vitamin B12. Vegan diets require B12-fortified foods or clinician-guided supplementation.",
    },
    "calcium": {
        "nutrient_key": "calcium",
        "prediction_key": "def_calcium",
        "label": "Calcium",
        "micro_key": "calcium",
        "unit": "mg",
        "reference_note": "General educational reference (~1000 mg/day for adults).",
        "pairing_tip": "Combine calcium-rich staples (ragi, curd, milk, sesame, paneer, leafy greens) with adequate Vitamin D to support calcium utilization.",
        "caution_note": "Spread calcium-rich foods across meals rather than taking very large iron and calcium loads together if optimizing iron absorption.",
    },
    "protein": {
        "nutrient_key": "protein",
        "prediction_key": "def_protein",
        "label": "Protein",
        "micro_key": "protein",
        "unit": "g",
        "reference_note": "General baseline reference (~0.8–1.2+ g/kg body weight depending on activity and goal).",
        "pairing_tip": "Distribute protein evenly across Breakfast, Lunch, Snacks, and Dinner using dal-grain combinations, paneer, curd, soy, eggs, or lean meat.",
        "caution_note": "Individuals with kidney conditions should verify target protein ranges with their physician.",
    },
    "vitamin_c": {
        "nutrient_key": "vitamin_c",
        "prediction_key": "def_vitamin_c",
        "label": "Vitamin C",
        "micro_key": "vitamin_c",
        "unit": "mg",
        "reference_note": "General educational reference (~75–90 mg/day for adults).",
        "pairing_tip": "Include fresh raw fruits like amla, guava, and citrus; prolonged high-heat cooking reduces heat-sensitive Vitamin C.",
        "caution_note": None,
    },
    "zinc": {
        "nutrient_key": "zinc",
        "prediction_key": "def_zinc",
        "label": "Zinc",
        "micro_key": "zinc",
        "unit": "mg",
        "reference_note": "General educational reference (~8–11 mg/day for adults).",
        "pairing_tip": "Soak or sprout legumes, seeds, and whole grains (like chickpeas, moong, and pumpkin seeds) to reduce phytates and improve zinc bioavailability.",
        "caution_note": None,
    },
    "magnesium": {
        "nutrient_key": "magnesium",
        "prediction_key": "def_magnesium",
        "label": "Magnesium",
        "micro_key": "magnesium",
        "unit": "mg",
        "reference_note": "General educational reference (~310–420 mg/day depending on age/sex).",
        "pairing_tip": "Prioritize whole foods such as pumpkin seeds, almonds, spinach, oats, ragi, and legumes.",
        "caution_note": None,
    },
    "folate_b9": {
        "nutrient_key": "folate_b9",
        "prediction_key": "def_folate_b9",
        "label": "Folate (Vitamin B9)",
        "micro_key": "folate",
        "unit": "mcg",
        "reference_note": "General educational reference (~400 mcg DFE/day for adults).",
        "pairing_tip": "Eat dark leafy greens, moong/toor dal, chickpeas, and kidney beans; gentle steaming preserves more folate than prolonged boiling.",
        "caution_note": None,
    },
    "vitamin_a": {
        "nutrient_key": "vitamin_a",
        "prediction_key": "def_vitamin_a",
        "label": "Vitamin A",
        "micro_key": "vitamin_a",
        "unit": "mcg",
        "reference_note": "General educational reference (~700–900 mcg RAE/day for adults).",
        "pairing_tip": "Pair beta-carotene-rich carrots, spinach, and sweet potato with a small amount of cooking oil or nuts/seeds to aid carotenoid absorption.",
        "caution_note": None,
    },
}

# Dietary & allergen metadata attached to curated base IDs (plus extended Indian/whole foods below)
_BASE_DIETARY_TAGS: Dict[str, Dict[str, Any]] = {
    "ifct:rice_cooked": {"diet_classes": ["vegan", "vegetarian", "eggetarian", "pescatarian", "non_vegetarian"], "allergens": [], "restrictions": ["gluten_free", "low_sodium"], "meal_roles": ["lunch", "dinner"]},
    "ifct:brown_rice_cooked": {"diet_classes": ["vegan", "vegetarian", "eggetarian", "pescatarian", "non_vegetarian"], "allergens": [], "restrictions": ["gluten_free", "low_sodium"], "meal_roles": ["lunch", "dinner"]},
    "ifct:roti_chapati": {"diet_classes": ["vegan", "vegetarian", "eggetarian", "pescatarian", "non_vegetarian"], "allergens": ["gluten", "wheat"], "restrictions": [], "meal_roles": ["lunch", "dinner", "breakfast"]},
    "ifct:dal_toor_cooked": {"diet_classes": ["vegan", "vegetarian", "eggetarian", "pescatarian", "non_vegetarian"], "allergens": [], "restrictions": ["gluten_free"], "meal_roles": ["lunch", "dinner"]},
    "ifct:moong_dal_cooked": {"diet_classes": ["vegan", "vegetarian", "eggetarian", "pescatarian", "non_vegetarian"], "allergens": [], "restrictions": ["gluten_free"], "meal_roles": ["lunch", "dinner", "breakfast"]},
    "ifct:chickpeas_cooked": {"diet_classes": ["vegan", "vegetarian", "eggetarian", "pescatarian", "non_vegetarian"], "allergens": [], "restrictions": ["gluten_free"], "meal_roles": ["lunch", "dinner", "snack"]},
    "ifct:idli": {"diet_classes": ["vegan", "vegetarian", "eggetarian", "pescatarian", "non_vegetarian"], "allergens": [], "restrictions": ["gluten_free"], "meal_roles": ["breakfast", "snack"]},
    "ifct:dosa_plain": {"diet_classes": ["vegan", "vegetarian", "eggetarian", "pescatarian", "non_vegetarian"], "allergens": [], "restrictions": ["gluten_free"], "meal_roles": ["breakfast", "dinner"]},
    "ifct:poha_cooked": {"diet_classes": ["vegan", "vegetarian", "eggetarian", "pescatarian", "non_vegetarian"], "allergens": [], "restrictions": ["gluten_free"], "meal_roles": ["breakfast", "snack"]},
    "ifct:upma_cooked": {"diet_classes": ["vegan", "vegetarian", "eggetarian", "pescatarian", "non_vegetarian"], "allergens": ["gluten", "wheat"], "restrictions": [], "meal_roles": ["breakfast", "snack"]},
    "ifct:paneer": {"diet_classes": ["vegetarian", "eggetarian", "pescatarian", "non_vegetarian"], "allergens": ["dairy", "milk", "lactose"], "restrictions": ["gluten_free"], "meal_roles": ["lunch", "dinner", "snack"]},
    "ifct:milk_cow": {"diet_classes": ["vegetarian", "eggetarian", "pescatarian", "non_vegetarian"], "allergens": ["dairy", "milk", "lactose"], "restrictions": ["gluten_free"], "meal_roles": ["breakfast", "snack"]},
    "ifct:curd_dahi": {"diet_classes": ["vegetarian", "eggetarian", "pescatarian", "non_vegetarian"], "allergens": ["dairy", "milk", "lactose"], "restrictions": ["gluten_free"], "meal_roles": ["breakfast", "lunch", "snack", "dinner"]},
    "usda:egg_boiled": {"diet_classes": ["eggetarian", "pescatarian", "non_vegetarian"], "allergens": ["egg", "eggs"], "restrictions": ["gluten_free"], "meal_roles": ["breakfast", "snack", "lunch"]},
    "usda:chicken_breast_cooked": {"diet_classes": ["non_vegetarian"], "allergens": ["poultry", "chicken"], "restrictions": ["gluten_free"], "meal_roles": ["lunch", "dinner"]},
    "ifct:rohu_fish_cooked": {"diet_classes": ["pescatarian", "non_vegetarian"], "allergens": ["fish", "seafood"], "restrictions": ["gluten_free"], "meal_roles": ["lunch", "dinner"]},
    "usda:banana_raw": {"diet_classes": ["vegan", "vegetarian", "eggetarian", "pescatarian", "non_vegetarian"], "allergens": [], "restrictions": ["gluten_free", "low_sodium"], "meal_roles": ["breakfast", "snack"]},
    "usda:apple_raw": {"diet_classes": ["vegan", "vegetarian", "eggetarian", "pescatarian", "non_vegetarian"], "allergens": [], "restrictions": ["gluten_free", "low_sodium"], "meal_roles": ["breakfast", "snack"]},
    "usda:potato_boiled": {"diet_classes": ["vegan", "vegetarian", "eggetarian", "pescatarian", "non_vegetarian"], "allergens": [], "restrictions": ["gluten_free"], "meal_roles": ["lunch", "dinner"]},
    "ifct:spinach_raw": {"diet_classes": ["vegan", "vegetarian", "eggetarian", "pescatarian", "non_vegetarian"], "allergens": [], "restrictions": ["gluten_free", "low_sodium"], "meal_roles": ["lunch", "dinner", "breakfast"]},
    "ifct:tomato_raw": {"diet_classes": ["vegan", "vegetarian", "eggetarian", "pescatarian", "non_vegetarian"], "allergens": [], "restrictions": ["gluten_free", "low_sodium"], "meal_roles": ["breakfast", "lunch", "dinner"]},
    "ifct:onion_raw": {"diet_classes": ["vegan", "vegetarian", "eggetarian", "pescatarian", "non_vegetarian"], "allergens": [], "restrictions": ["gluten_free", "low_sodium"], "meal_roles": ["breakfast", "lunch", "dinner"]},
    "usda:oats_rolled_raw": {"diet_classes": ["vegan", "vegetarian", "eggetarian", "pescatarian", "non_vegetarian"], "allergens": [], "restrictions": ["low_sodium"], "meal_roles": ["breakfast", "snack"]},
    "usda:almonds_raw": {"diet_classes": ["vegan", "vegetarian", "eggetarian", "pescatarian", "non_vegetarian"], "allergens": ["tree_nut", "nuts", "almond", "almonds"], "restrictions": ["gluten_free", "low_sodium"], "meal_roles": ["breakfast", "snack"]},
}

# Verified additional IFCT / USDA SR Legacy whole foods completing all 10 nutrients
# (Sources: ICMR-NIN IFCT 2017, USDA FoodData Central SR Legacy, FSSAI +F Standard)
EXTRA_VERIFIED_FOODS: List[Dict[str, Any]] = [
    {
        "food_id": "ifct:ragi_flour_roti",
        "external_id": "ragi_flour_roti",
        "source": "ifct",
        "source_label": "ICMR-IFCT 2017 Reference",
        "source_food_id": "IFCT-A004",
        "category": "Millets & Whole Grains",
        "description": "Finger millet (Ragi / Nachni) flatbread prepared with whole ragi flour and water.",
        "name": "Ragi / Finger Millet Roti",
        "diet_classes": ["vegan", "vegetarian", "eggetarian", "pescatarian", "non_vegetarian"],
        "allergens": [],
        "restrictions": ["gluten_free"],
        "meal_roles": ["breakfast", "lunch", "dinner"],
        "base_quantity": 100.0,
        "base_unit": "g",
        "serving_size": 80.0,
        "serving_unit": "g",
        "serving_description": "2 medium ragi rotis (80 g)",
        "calories": 260.0,
        "protein": 7.3,
        "carbohydrates": 52.0,
        "fat": 1.9,
        "fiber": 8.2,
        "sugar": None,
        "saturated_fat": None,
        "micronutrients": _make_micros(
            calcium=344.0, iron=3.9, magnesium=114.0, potassium=350.0, sodium=5.0,
            zinc=2.3, phosphorus=210.0, vitamin_a=0.0, vitamin_b1=0.32, vitamin_b2=0.14,
            vitamin_b3=1.1, vitamin_b6=None, vitamin_b12=0.0, vitamin_c=0.0,
            vitamin_d=0.0, vitamin_e=None, vitamin_k=None, folate=34.0,
        ),
    },
    {
        "food_id": "ifct:rajma_cooked",
        "external_id": "rajma_cooked",
        "source": "ifct",
        "source_label": "USDA / IFCT Reference",
        "source_food_id": "16033",
        "category": "Pulses & Legumes",
        "description": "Boiled red kidney beans (Rajma) cooked without heavy cream.",
        "name": "Kidney Beans (Rajma), Boiled",
        "diet_classes": ["vegan", "vegetarian", "eggetarian", "pescatarian", "non_vegetarian"],
        "allergens": [],
        "restrictions": ["gluten_free"],
        "meal_roles": ["lunch", "dinner"],
        "base_quantity": 100.0,
        "base_unit": "g",
        "serving_size": 150.0,
        "serving_unit": "g",
        "serving_description": "1 medium katori cooked rajma (150 g)",
        "calories": 127.0,
        "protein": 8.7,
        "carbohydrates": 22.8,
        "fat": 0.5,
        "fiber": 6.4,
        "sugar": 0.3,
        "saturated_fat": 0.1,
        "micronutrients": _make_micros(
            calcium=35.0, iron=2.22, magnesium=42.0, potassium=403.0, sodium=2.0,
            zinc=1.0, phosphorus=138.0, vitamin_a=0.0, vitamin_b1=0.16, vitamin_b2=0.06,
            vitamin_b3=0.58, vitamin_b6=0.12, vitamin_b12=0.0, vitamin_c=1.2,
            vitamin_d=0.0, vitamin_e=0.03, vitamin_k=8.4, folate=130.0,
        ),
    },
    {
        "food_id": "usda:tofu_firm",
        "external_id": "tofu_firm",
        "source": "usda",
        "source_label": "USDA SR Legacy",
        "source_food_id": "16427",
        "category": "Soy & Plant Protein",
        "description": "Calcium-set firm tofu (soybean curd).",
        "name": "Tofu / Soy Paneer (Calcium-Set Firm)",
        "diet_classes": ["vegan", "vegetarian", "eggetarian", "pescatarian", "non_vegetarian"],
        "allergens": ["soy", "soya", "soybean"],
        "restrictions": ["gluten_free", "lactose_free"],
        "meal_roles": ["lunch", "dinner", "snack"],
        "base_quantity": 100.0,
        "base_unit": "g",
        "serving_size": 100.0,
        "serving_unit": "g",
        "serving_description": "1/2 cup cubed tofu (100 g)",
        "calories": 144.0,
        "protein": 17.3,
        "carbohydrates": 2.8,
        "fat": 8.7,
        "fiber": 2.3,
        "sugar": 0.6,
        "saturated_fat": 1.3,
        "micronutrients": _make_micros(
            calcium=350.0, iron=2.66, magnesium=58.0, potassium=237.0, sodium=14.0,
            zinc=1.57, phosphorus=190.0, vitamin_a=0.0, vitamin_b1=0.16, vitamin_b2=0.10,
            vitamin_b3=0.38, vitamin_b6=0.09, vitamin_b12=0.0, vitamin_c=0.2,
            vitamin_d=0.0, vitamin_e=None, vitamin_k=2.4, folate=29.0,
        ),
    },
    {
        "food_id": "usda:soybeans_cooked",
        "external_id": "soybeans_cooked",
        "source": "usda",
        "source_label": "USDA SR Legacy",
        "source_food_id": "16109",
        "category": "Soy & Plant Protein",
        "description": "Mature boiled soybeans without added salt.",
        "name": "Soybeans, Boiled",
        "diet_classes": ["vegan", "vegetarian", "eggetarian", "pescatarian", "non_vegetarian"],
        "allergens": ["soy", "soya", "soybean"],
        "restrictions": ["gluten_free"],
        "meal_roles": ["lunch", "dinner", "snack"],
        "base_quantity": 100.0,
        "base_unit": "g",
        "serving_size": 90.0,
        "serving_unit": "g",
        "serving_description": "1/2 cup boiled soybeans (90 g)",
        "calories": 172.0,
        "protein": 18.2,
        "carbohydrates": 8.4,
        "fat": 9.0,
        "fiber": 6.0,
        "sugar": 3.0,
        "saturated_fat": 1.3,
        "micronutrients": _make_micros(
            calcium=102.0, iron=5.14, magnesium=86.0, potassium=515.0, sodium=1.0,
            zinc=1.15, phosphorus=245.0, vitamin_a=0.0, vitamin_b1=0.16, vitamin_b2=0.29,
            vitamin_b3=0.40, vitamin_b6=0.23, vitamin_b12=0.0, vitamin_c=1.7,
            vitamin_d=0.0, vitamin_e=0.35, vitamin_k=19.2, folate=54.0,
        ),
    },
    {
        "food_id": "ifct:amla_raw",
        "external_id": "amla_raw",
        "source": "ifct",
        "source_label": "ICMR-IFCT 2017 Reference",
        "source_food_id": "IFCT-E027",
        "category": "Fruits",
        "description": "Fresh Indian gooseberry (Amla), exceptionally rich natural Vitamin C source.",
        "name": "Amla (Indian Gooseberry), Fresh",
        "diet_classes": ["vegan", "vegetarian", "eggetarian", "pescatarian", "non_vegetarian"],
        "allergens": [],
        "restrictions": ["gluten_free", "low_sodium"],
        "meal_roles": ["breakfast", "snack"],
        "base_quantity": 100.0,
        "base_unit": "g",
        "serving_size": 35.0,
        "serving_unit": "g",
        "serving_description": "1 medium fresh amla (35 g)",
        "calories": 44.0,
        "protein": 0.9,
        "carbohydrates": 10.2,
        "fat": 0.6,
        "fiber": 4.3,
        "sugar": None,
        "saturated_fat": None,
        "micronutrients": _make_micros(
            calcium=25.0, iron=0.31, magnesium=10.0, potassium=198.0, sodium=1.0,
            zinc=0.12, phosphorus=27.0, vitamin_a=15.0, vitamin_b1=0.04, vitamin_b2=0.03,
            vitamin_b3=0.30, vitamin_b6=0.08, vitamin_b12=0.0, vitamin_c=252.0,
            vitamin_d=0.0, vitamin_e=0.17, vitamin_k=None, folate=6.0,
        ),
    },
    {
        "food_id": "usda:guava_raw",
        "external_id": "guava_raw",
        "source": "usda",
        "source_label": "USDA / IFCT Reference",
        "source_food_id": "09139",
        "category": "Fruits",
        "description": "Fresh common guava (Amrood), rich in Vitamin C and dietary fiber.",
        "name": "Guava (Amrood), Fresh",
        "diet_classes": ["vegan", "vegetarian", "eggetarian", "pescatarian", "non_vegetarian"],
        "allergens": [],
        "restrictions": ["gluten_free", "low_sodium"],
        "meal_roles": ["breakfast", "snack"],
        "base_quantity": 100.0,
        "base_unit": "g",
        "serving_size": 100.0,
        "serving_unit": "g",
        "serving_description": "1 medium guava (100 g)",
        "calories": 68.0,
        "protein": 2.55,
        "carbohydrates": 14.3,
        "fat": 0.95,
        "fiber": 5.4,
        "sugar": 8.9,
        "saturated_fat": 0.27,
        "micronutrients": _make_micros(
            calcium=18.0, iron=0.26, magnesium=22.0, potassium=417.0, sodium=2.0,
            zinc=0.23, phosphorus=40.0, vitamin_a=31.0, vitamin_b1=0.07, vitamin_b2=0.04,
            vitamin_b3=1.08, vitamin_b6=0.11, vitamin_b12=0.0, vitamin_c=228.3,
            vitamin_d=0.0, vitamin_e=0.73, vitamin_k=2.6, folate=49.0,
        ),
    },
    {
        "food_id": "usda:orange_raw",
        "external_id": "orange_raw",
        "source": "usda",
        "source_label": "USDA SR Legacy",
        "source_food_id": "09200",
        "category": "Fruits",
        "description": "Fresh whole orange sections, providing Vitamin C and folate.",
        "name": "Orange, Fresh",
        "diet_classes": ["vegan", "vegetarian", "eggetarian", "pescatarian", "non_vegetarian"],
        "allergens": [],
        "restrictions": ["gluten_free", "low_sodium"],
        "meal_roles": ["breakfast", "snack"],
        "base_quantity": 100.0,
        "base_unit": "g",
        "serving_size": 130.0,
        "serving_unit": "g",
        "serving_description": "1 medium orange (130 g)",
        "calories": 47.0,
        "protein": 0.94,
        "carbohydrates": 11.8,
        "fat": 0.12,
        "fiber": 2.4,
        "sugar": 9.35,
        "saturated_fat": 0.02,
        "micronutrients": _make_micros(
            calcium=40.0, iron=0.10, magnesium=10.0, potassium=181.0, sodium=0.0,
            zinc=0.07, phosphorus=14.0, vitamin_a=11.0, vitamin_b1=0.09, vitamin_b2=0.04,
            vitamin_b3=0.28, vitamin_b6=0.06, vitamin_b12=0.0, vitamin_c=53.2,
            vitamin_d=0.0, vitamin_e=0.18, vitamin_k=0.0, folate=30.0,
        ),
    },
    {
        "food_id": "usda:lemon_juice_raw",
        "external_id": "lemon_juice_raw",
        "source": "usda",
        "source_label": "USDA SR Legacy",
        "source_food_id": "09152",
        "category": "Citrus & Condiments",
        "description": "Freshly squeezed lemon juice for pairing with non-heme iron meals.",
        "name": "Fresh Lemon Juice",
        "diet_classes": ["vegan", "vegetarian", "eggetarian", "pescatarian", "non_vegetarian"],
        "allergens": [],
        "restrictions": ["gluten_free", "low_sodium"],
        "meal_roles": ["lunch", "dinner", "snack"],
        "base_quantity": 100.0,
        "base_unit": "g",
        "serving_size": 15.0,
        "serving_unit": "g",
        "serving_description": "1 tbsp fresh lemon juice (15 g)",
        "calories": 22.0,
        "protein": 0.35,
        "carbohydrates": 6.9,
        "fat": 0.24,
        "fiber": 0.3,
        "sugar": 2.52,
        "saturated_fat": 0.03,
        "micronutrients": _make_micros(
            calcium=6.0, iron=0.08, magnesium=6.0, potassium=103.0, sodium=1.0,
            zinc=0.05, phosphorus=8.0, vitamin_a=0.0, vitamin_b1=0.02, vitamin_b2=0.02,
            vitamin_b3=0.09, vitamin_b6=0.05, vitamin_b12=0.0, vitamin_c=38.7,
            vitamin_d=0.0, vitamin_e=0.15, vitamin_k=0.0, folate=20.0,
        ),
    },
    {
        "food_id": "usda:pumpkin_seeds",
        "external_id": "pumpkin_seeds",
        "source": "usda",
        "source_label": "USDA SR Legacy",
        "source_food_id": "12014",
        "category": "Nuts & Seeds",
        "description": "Roasted/dried unsalted pumpkin seed kernels (Pepitas), dense in magnesium, zinc, and iron.",
        "name": "Pumpkin Seeds (Unsalted Kernels)",
        "diet_classes": ["vegan", "vegetarian", "eggetarian", "pescatarian", "non_vegetarian"],
        "allergens": [],
        "restrictions": ["gluten_free", "low_sodium"],
        "meal_roles": ["breakfast", "snack"],
        "base_quantity": 100.0,
        "base_unit": "g",
        "serving_size": 20.0,
        "serving_unit": "g",
        "serving_description": "2 tbsp pumpkin seeds (20 g)",
        "calories": 559.0,
        "protein": 30.2,
        "carbohydrates": 10.7,
        "fat": 49.0,
        "fiber": 6.0,
        "sugar": 1.4,
        "saturated_fat": 8.7,
        "micronutrients": _make_micros(
            calcium=46.0, iron=8.82, magnesium=592.0, potassium=809.0, sodium=7.0,
            zinc=7.81, phosphorus=1233.0, vitamin_a=1.0, vitamin_b1=0.27, vitamin_b2=0.15,
            vitamin_b3=4.99, vitamin_b6=0.14, vitamin_b12=0.0, vitamin_c=1.9,
            vitamin_d=0.0, vitamin_e=2.18, vitamin_k=7.3, folate=58.0,
        ),
    },
    {
        "food_id": "usda:sesame_seeds",
        "external_id": "sesame_seeds",
        "source": "usda",
        "source_label": "USDA / IFCT Reference",
        "source_food_id": "12023",
        "category": "Nuts & Seeds",
        "description": "Whole sesame seeds (Til), rich plant source of calcium, iron, zinc, and magnesium.",
        "name": "Sesame Seeds (Til)",
        "diet_classes": ["vegan", "vegetarian", "eggetarian", "pescatarian", "non_vegetarian"],
        "allergens": ["sesame", "seeds"],
        "restrictions": ["gluten_free", "low_sodium"],
        "meal_roles": ["breakfast", "snack", "lunch"],
        "base_quantity": 100.0,
        "base_unit": "g",
        "serving_size": 15.0,
        "serving_unit": "g",
        "serving_description": "1.5 tbsp sesame seeds (15 g)",
        "calories": 573.0,
        "protein": 17.7,
        "carbohydrates": 23.4,
        "fat": 49.7,
        "fiber": 11.8,
        "sugar": 0.3,
        "saturated_fat": 7.0,
        "micronutrients": _make_micros(
            calcium=975.0, iron=14.55, magnesium=351.0, potassium=468.0, sodium=11.0,
            zinc=7.75, phosphorus=629.0, vitamin_a=0.0, vitamin_b1=0.79, vitamin_b2=0.25,
            vitamin_b3=4.52, vitamin_b6=0.79, vitamin_b12=0.0, vitamin_c=0.0,
            vitamin_d=0.0, vitamin_e=0.25, vitamin_k=0.0, folate=97.0,
        ),
    },
    {
        "food_id": "usda:carrots_raw",
        "external_id": "carrots_raw",
        "source": "usda",
        "source_label": "USDA SR Legacy",
        "source_food_id": "11124",
        "category": "Vegetables",
        "description": "Fresh carrots (Gajar), rich in provitamin A carotenoids.",
        "name": "Carrots (Gajar), Fresh",
        "diet_classes": ["vegan", "vegetarian", "eggetarian", "pescatarian", "non_vegetarian"],
        "allergens": [],
        "restrictions": ["gluten_free", "low_sodium"],
        "meal_roles": ["snack", "lunch", "dinner"],
        "base_quantity": 100.0,
        "base_unit": "g",
        "serving_size": 80.0,
        "serving_unit": "g",
        "serving_description": "1 medium carrot (80 g)",
        "calories": 41.0,
        "protein": 0.93,
        "carbohydrates": 9.58,
        "fat": 0.24,
        "fiber": 2.8,
        "sugar": 4.74,
        "saturated_fat": 0.04,
        "micronutrients": _make_micros(
            calcium=33.0, iron=0.30, magnesium=12.0, potassium=320.0, sodium=69.0,
            zinc=0.24, phosphorus=35.0, vitamin_a=835.0, vitamin_b1=0.07, vitamin_b2=0.06,
            vitamin_b3=0.98, vitamin_b6=0.14, vitamin_b12=0.0, vitamin_c=5.9,
            vitamin_d=0.0, vitamin_e=0.66, vitamin_k=13.2, folate=19.0,
        ),
    },
    {
        "food_id": "usda:sweet_potato_baked",
        "external_id": "sweet_potato_baked",
        "source": "usda",
        "source_label": "USDA SR Legacy",
        "source_food_id": "11508",
        "category": "Vegetables & Tubers",
        "description": "Cooked/roasted sweet potato (Shakarkand) with high Vitamin A carotenoid content.",
        "name": "Sweet Potato (Shakarkand), Cooked",
        "diet_classes": ["vegan", "vegetarian", "eggetarian", "pescatarian", "non_vegetarian"],
        "allergens": [],
        "restrictions": ["gluten_free", "low_sodium"],
        "meal_roles": ["snack", "lunch", "dinner"],
        "base_quantity": 100.0,
        "base_unit": "g",
        "serving_size": 120.0,
        "serving_unit": "g",
        "serving_description": "1 medium roasted sweet potato (120 g)",
        "calories": 90.0,
        "protein": 2.01,
        "carbohydrates": 20.7,
        "fat": 0.15,
        "fiber": 3.3,
        "sugar": 6.48,
        "saturated_fat": 0.05,
        "micronutrients": _make_micros(
            calcium=38.0, iron=0.69, magnesium=27.0, potassium=475.0, sodium=36.0,
            zinc=0.32, phosphorus=54.0, vitamin_a=961.0, vitamin_b1=0.11, vitamin_b2=0.11,
            vitamin_b3=1.49, vitamin_b6=0.29, vitamin_b12=0.0, vitamin_c=19.6,
            vitamin_d=0.0, vitamin_e=0.71, vitamin_k=2.3, folate=6.0,
        ),
    },
    {
        "food_id": "fssai:toned_milk_fortified",
        "external_id": "toned_milk_fortified",
        "source": "ifct",
        "source_label": "FSSAI +F Standard",
        "source_food_id": "IND014",
        "category": "Dairy Beverages",
        "description": "FSSAI +F Vitamin D fortified toned milk providing Calcium, Vitamin B12, and Vitamin D.",
        "name": "Fortified Toned Milk (+F Vitamin D)",
        "diet_classes": ["vegetarian", "eggetarian", "pescatarian", "non_vegetarian"],
        "allergens": ["dairy", "milk", "lactose"],
        "restrictions": ["gluten_free"],
        "meal_roles": ["breakfast", "snack"],
        "base_quantity": 100.0,
        "base_unit": "g",
        "serving_size": 200.0,
        "serving_unit": "g",
        "serving_description": "1 glass fortified milk (200 g)",
        "calories": 62.0,
        "protein": 3.2,
        "carbohydrates": 4.8,
        "fat": 3.4,
        "fiber": 0.0,
        "sugar": 4.8,
        "saturated_fat": 2.1,
        "micronutrients": _make_micros(
            calcium=120.0, iron=0.05, magnesium=11.0, potassium=145.0, sodium=44.0,
            zinc=0.4, phosphorus=95.0, vitamin_a=55.0, vitamin_b1=0.04, vitamin_b2=0.16,
            vitamin_b3=0.1, vitamin_b6=0.04, vitamin_b12=0.5, vitamin_c=1.0,
            vitamin_d=1.12, vitamin_e=None, vitamin_k=None, folate=5.0,
        ),
    },
    {
        "food_id": "usda:soy_milk_fortified",
        "external_id": "soy_milk_fortified",
        "source": "usda",
        "source_label": "USDA SR Legacy (Fortified)",
        "source_food_id": "16222",
        "category": "Plant Beverages",
        "description": "Unsweetened calcium-, B12-, and Vitamin D-fortified soy beverage (dairy-free option).",
        "name": "Fortified Soy Milk (Unsweetened)",
        "diet_classes": ["vegan", "vegetarian", "eggetarian", "pescatarian", "non_vegetarian"],
        "allergens": ["soy", "soya", "soybean"],
        "restrictions": ["gluten_free", "lactose_free"],
        "meal_roles": ["breakfast", "snack"],
        "base_quantity": 100.0,
        "base_unit": "g",
        "serving_size": 240.0,
        "serving_unit": "g",
        "serving_description": "1 cup fortified soy milk (240 g)",
        "calories": 33.0,
        "protein": 2.86,
        "carbohydrates": 1.6,
        "fat": 1.61,
        "fiber": 0.5,
        "sugar": 0.4,
        "saturated_fat": 0.21,
        "micronutrients": _make_micros(
            calcium=123.0, iron=0.42, magnesium=15.0, potassium=122.0, sodium=37.0,
            zinc=0.25, phosphorus=43.0, vitamin_a=55.0, vitamin_b1=0.03, vitamin_b2=0.20,
            vitamin_b3=0.22, vitamin_b6=0.03, vitamin_b12=1.23, vitamin_c=0.0,
            vitamin_d=1.23, vitamin_e=None, vitamin_k=None, folate=10.0,
        ),
    },
    {
        "food_id": "usda:mushrooms_uv_cooked",
        "external_id": "mushrooms_uv_cooked",
        "source": "usda",
        "source_label": "USDA SR Legacy (UV-Exposed)",
        "source_food_id": "11998",
        "category": "Vegetables & Fungi",
        "description": "UV-exposed button/portobello mushrooms providing plant-based Vitamin D2.",
        "name": "Mushrooms (UV-Exposed), Cooked",
        "diet_classes": ["vegan", "vegetarian", "eggetarian", "pescatarian", "non_vegetarian"],
        "allergens": ["mushroom"],
        "restrictions": ["gluten_free", "lactose_free"],
        "meal_roles": ["lunch", "dinner", "breakfast"],
        "base_quantity": 100.0,
        "base_unit": "g",
        "serving_size": 85.0,
        "serving_unit": "g",
        "serving_description": "1/2 cup sauteed UV-exposed mushrooms (85 g)",
        "calories": 28.0,
        "protein": 2.17,
        "carbohydrates": 5.29,
        "fat": 0.47,
        "fiber": 2.2,
        "sugar": 2.36,
        "saturated_fat": 0.06,
        "micronutrients": _make_micros(
            calcium=6.0, iron=1.74, magnesium=12.0, potassium=356.0, sodium=2.0,
            zinc=0.87, phosphorus=87.0, vitamin_a=0.0, vitamin_b1=0.07, vitamin_b2=0.30,
            vitamin_b3=4.46, vitamin_b6=0.09, vitamin_b12=0.04, vitamin_c=4.0,
            vitamin_d=11.1, vitamin_e=0.01, vitamin_k=0.0, folate=23.0,
        ),
    },
    {
        "food_id": "usda:besan_gram_flour",
        "external_id": "besan_gram_flour",
        "source": "usda",
        "source_label": "USDA SR Legacy (Chickpea Flour)",
        "source_food_id": "16157",
        "category": "Pulses & Flours",
        "description": "Chickpea flour (Besan), rich in plant protein, iron, folate, magnesium, and zinc.",
        "name": "Besan (Chickpea / Gram Flour)",
        "diet_classes": ["vegan", "vegetarian", "eggetarian", "pescatarian", "non_vegetarian"],
        "allergens": [],
        "restrictions": ["gluten_free", "lactose_free", "low_sodium"],
        "meal_roles": ["breakfast", "snack", "lunch", "dinner"],
        "base_quantity": 100.0,
        "base_unit": "g",
        "serving_size": 50.0,
        "serving_unit": "g",
        "serving_description": "1/2 cup besan flour for 2 chillas (50 g)",
        "calories": 387.0,
        "protein": 22.39,
        "carbohydrates": 57.82,
        "fat": 6.69,
        "fiber": 10.8,
        "sugar": 10.84,
        "saturated_fat": 0.69,
        "micronutrients": _make_micros(
            calcium=45.0, iron=4.86, magnesium=166.0, potassium=846.0, sodium=64.0,
            zinc=2.81, phosphorus=318.0, vitamin_a=2.0, vitamin_b1=0.49, vitamin_b2=0.11,
            vitamin_b3=1.76, vitamin_b6=0.49, vitamin_b12=0.0, vitamin_c=0.0,
            vitamin_d=0.0, vitamin_e=0.83, vitamin_k=9.1, folate=437.0,
        ),
    },
]


def build_unified_food_catalog() -> List[Dict[str, Any]]:
    """
    Combine `CURATED_FOODS_DB` (enriched with explicit dietary/allergen metadata)
    and `EXTRA_VERIFIED_FOODS` into a unified read-only nutrient reference list.
    """
    catalog: List[Dict[str, Any]] = []
    seen_ids: Set[str] = set()

    for base_item in CURATED_FOODS_DB:
        item = copy.deepcopy(base_item)
        fid = item["food_id"]
        tags = _BASE_DIETARY_TAGS.get(
            fid,
            {
                "diet_classes": ["vegan", "vegetarian", "eggetarian", "pescatarian", "non_vegetarian"],
                "allergens": [],
                "restrictions": [],
                "meal_roles": ["lunch", "dinner"],
            },
        )
        item["diet_classes"] = list(tags["diet_classes"])
        item["allergens"] = list(tags["allergens"])
        item["restrictions"] = list(tags["restrictions"])
        item["meal_roles"] = list(tags["meal_roles"])
        catalog.append(item)
        seen_ids.add(fid)

    for extra_item in EXTRA_VERIFIED_FOODS:
        if extra_item["food_id"] not in seen_ids:
            catalog.append(copy.deepcopy(extra_item))
            seen_ids.add(extra_item["food_id"])

    return catalog


# Mapping of nutrient_key -> prioritized verified food IDs (before allergy/diet filtering)
NUTRIENT_PRIMARY_FOOD_IDS: Dict[str, List[str]] = {
    "iron": [
        "ifct:spinach_raw",
        "ifct:poha_cooked",
        "ifct:ragi_flour_roti",
        "ifct:dal_toor_cooked",
        "ifct:chickpeas_cooked",
        "ifct:rajma_cooked",
        "usda:pumpkin_seeds",
        "usda:sesame_seeds",
        "usda:soybeans_cooked",
        "usda:egg_boiled",
        "usda:chicken_breast_cooked",
    ],
    "vitamin_d": [
        "fssai:toned_milk_fortified",
        "usda:soy_milk_fortified",
        "usda:egg_boiled",
        "ifct:rohu_fish_cooked",
        "ifct:curd_dahi",
        "usda:mushrooms_uv_cooked",
    ],
    "vitamin_b12": [
        "ifct:rohu_fish_cooked",
        "usda:egg_boiled",
        "ifct:milk_cow",
        "fssai:toned_milk_fortified",
        "ifct:curd_dahi",
        "ifct:paneer",
        "usda:soy_milk_fortified",
        "usda:chicken_breast_cooked",
    ],
    "calcium": [
        "ifct:ragi_flour_roti",
        "usda:sesame_seeds",
        "usda:tofu_firm",
        "ifct:paneer",
        "ifct:curd_dahi",
        "ifct:milk_cow",
        "fssai:toned_milk_fortified",
        "usda:soy_milk_fortified",
        "ifct:spinach_raw",
        "usda:almonds_raw",
    ],
    "protein": [
        "usda:chicken_breast_cooked",
        "ifct:paneer",
        "usda:soybeans_cooked",
        "usda:tofu_firm",
        "ifct:rohu_fish_cooked",
        "usda:egg_boiled",
        "ifct:dal_toor_cooked",
        "ifct:moong_dal_cooked",
        "ifct:chickpeas_cooked",
        "ifct:rajma_cooked",
        "usda:pumpkin_seeds",
    ],
    "vitamin_c": [
        "ifct:amla_raw",
        "usda:guava_raw",
        "usda:orange_raw",
        "usda:lemon_juice_raw",
        "ifct:spinach_raw",
        "ifct:tomato_raw",
        "usda:sweet_potato_baked",
    ],
    "zinc": [
        "usda:pumpkin_seeds",
        "usda:sesame_seeds",
        "usda:almonds_raw",
        "ifct:ragi_flour_roti",
        "ifct:paneer",
        "usda:chicken_breast_cooked",
        "usda:egg_boiled",
        "ifct:chickpeas_cooked",
        "usda:tofu_firm",
        "ifct:dal_toor_cooked",
    ],
    "magnesium": [
        "usda:pumpkin_seeds",
        "usda:sesame_seeds",
        "usda:almonds_raw",
        "usda:oats_rolled_raw",
        "ifct:ragi_flour_roti",
        "ifct:spinach_raw",
        "usda:soybeans_cooked",
        "ifct:rajma_cooked",
        "ifct:brown_rice_cooked",
    ],
    "folate_b9": [
        "ifct:spinach_raw",
        "ifct:rajma_cooked",
        "ifct:chickpeas_cooked",
        "ifct:dal_toor_cooked",
        "ifct:moong_dal_cooked",
        "usda:sesame_seeds",
        "usda:pumpkin_seeds",
        "usda:guava_raw",
        "usda:orange_raw",
    ],
    "vitamin_a": [
        "usda:sweet_potato_baked",
        "usda:carrots_raw",
        "ifct:spinach_raw",
        "usda:egg_boiled",
        "ifct:milk_cow",
        "fssai:toned_milk_fortified",
        "usda:soy_milk_fortified",
        "ifct:tomato_raw",
    ],
}

_ALLERGY_SYNONYMS: Dict[str, Set[str]] = {
    "peanut": {"peanut", "peanuts", "groundnut", "groundnuts"},
    "dairy": {"dairy", "milk", "lactose", "paneer", "curd", "yogurt", "dahi", "cheese", "butter", "ghee", "whey", "casein"},
    "egg": {"egg", "eggs", "omelette", "boiled egg"},
    "fish": {"fish", "seafood", "rohu", "salmon", "tuna", "prawn", "shrimp", "shellfish"},
    "soy": {"soy", "soya", "soybean", "soybeans", "tofu", "edamame"},
    "tree_nut": {"nut", "nuts", "tree_nut", "tree nuts", "almond", "almonds", "walnut", "cashew", "pistachio"},
    "gluten": {"gluten", "wheat", "roti", "chapati", "semolina", "rava", "upma", "barley", "rye"},
    "sesame": {"sesame", "til", "tahini"},
    "poultry": {"chicken", "poultry", "meat"},
}


def normalize_diet_class(dietary_preference: Optional[str]) -> str:
    raw = (dietary_preference or "").strip().lower()
    if not raw or raw in ("none", "balanced", "all", "unspecified", "mixed"):
        return "non_vegetarian"
    if "vegan" in raw:
        return "vegan"
    if "egg" in raw:
        return "eggetarian"
    if "pescatarian" in raw or "fish" in raw:
        return "pescatarian"
    if "veg" in raw and "non" not in raw:
        return "vegetarian"
    return "non_vegetarian"


def normalize_allergy_tokens(allergies: Optional[List[str]]) -> Set[str]:
    tokens: Set[str] = set()
    for entry in allergies or []:
        if not entry:
            continue
        for part in re.split(r"[,;/]+", str(entry).lower()):
            cleaned = part.strip()
            if cleaned and cleaned not in ("none", "no", "n/a", "nil"):
                tokens.add(cleaned)
    return tokens


def is_food_compatible(
    food: Dict[str, Any],
    dietary_preference: Optional[str] = None,
    allergies: Optional[List[str]] = None,
    restrictions: Optional[List[str]] = None,
    extra_text_ingredients: Optional[List[str]] = None,
) -> Tuple[bool, Optional[str]]:
    """
    Strictly check whether `food` is safe & permitted under user dietary class,
    allergies, and restrictions. Allergies are HARD exclusions.
    Supports both tagged reference catalog foods and untagged external USDA/OpenFoodFacts items.
    """
    diet_class = normalize_diet_class(dietary_preference)
    allowed_diets = set(food.get("diet_classes") or [])
    if allowed_diets and diet_class not in allowed_diets:
        return False, f"excluded_by_diet:{diet_class}"

    user_allergies = normalize_allergy_tokens(allergies)
    user_restrictions = normalize_allergy_tokens(restrictions)
    combined_exclusions = user_allergies | user_restrictions

    # Build searchable tokens from food name, description, ingredients & explicit ingredients
    food_allergens = {str(a).lower().strip() for a in (food.get("allergens") or [])}
    searchable_parts = [
        str(food.get("name") or "").lower(),
        str(food.get("description") or "").lower(),
        str(food.get("ingredients_text") or "").lower(),
        " ".join(str(x).lower() for x in (extra_text_ingredients or [])),
    ]
    raw_searchable = " ".join(searchable_parts)
    # Remove negative marketing modifiers ("dairy-free", "gluten-free") so they never trigger false allergen hits
    searchable_text = re.sub(
        r"\b(dairy|milk|lactose|gluten|wheat|nut|peanut|soy|egg|fish|meat)[-\s]+free\b",
        " ",
        raw_searchable,
    )
    # Remove plant-based substitutes ("soy milk"/"almond milk"/"oat milk"/"vegan cheese"/"eggless")
    dairy_searchable_text = re.sub(
        r"\b(soy|soya|almond|oat|coconut|rice)\s+milk\b|\b(peanut|almond|cashew|cocoa|shea|nut)\s+butter\b|\bvegan\s+(cheese|butter|yogurt|curd|cream|milk)\b",
        " ",
        searchable_text,
    )

    # When food is an external USDA / OpenFoodFacts item (no explicit diet_classes),
    # enforce strict dietary preference exclusion rules from name, category & ingredients.
    if not allowed_diets and diet_class != "non_vegetarian":
        category_l = re.sub(
            r"\bdairy\s+and\s+egg(\s+products)?\b",
            " dairy_category ",
            str(food.get("category") or "").lower(),
        )
        diet_scan_text = f"{searchable_text} {category_l}"
        diet_scan_text = re.sub(
            r"\b(plant[-\s]+based|vegan|vegetarian|mock|imitation|meatless|eggless)\s+[a-z]+\b",
            " ",
            diet_scan_text,
        )
        dairy_diet_scan = re.sub(
            r"\b(soy|soya|almond|oat|coconut|rice)\s+milk\b|\b(peanut|almond|cashew|cocoa|shea|nut)\s+butter\b",
            " ",
            dairy_searchable_text + f" {category_l}",
        )
        meat_tokens = {
            "chicken", "beef", "pork", "mutton", "lamb", "turkey", "duck", "bacon",
            "ham", "sausage", "salami", "pepperoni", "meat", "poultry", "veal",
            "venison", "goat", "keema", "gelatin", "lard",
        }
        fish_tokens = {
            "fish", "salmon", "tuna", "rohu", "katla", "hilsa", "cod", "tilapia",
            "mackerel", "sardine", "prawn", "prawns", "shrimp", "crab", "lobster",
            "shellfish", "seafood", "anchovy", "anchovies",
        }
        egg_tokens = {"egg", "eggs", "omelette", "mayonnaise", "albumen"}
        dairy_tokens = _ALLERGY_SYNONYMS["dairy"] | {"yoghurt", "lassi", "buttermilk", "khoya", "mawa", "chhena", "skimmed milk", "whole milk"}

        if diet_class in ("vegan", "vegetarian", "eggetarian", "pescatarian"):
            if "poultry" in food_allergens or any(re.search(rf"\b{re.escape(w)}\b", diet_scan_text) for w in meat_tokens):
                return False, f"excluded_by_diet:{diet_class}"
        if diet_class in ("vegan", "vegetarian", "eggetarian"):
            if "fish" in food_allergens or any(re.search(rf"\b{re.escape(w)}\b", diet_scan_text) for w in fish_tokens):
                return False, f"excluded_by_diet:{diet_class}"
        if diet_class in ("vegan", "vegetarian"):
            if "egg" in food_allergens or any(re.search(rf"\b{re.escape(w)}\b", searchable_text) for w in egg_tokens):
                return False, f"excluded_by_diet:{diet_class}"
        if diet_class == "vegan":
            if (
                "dairy" in food_allergens
                or any(re.search(rf"\b{re.escape(w)}\b", dairy_diet_scan) for w in dairy_tokens)
                or re.search(r"\bhoney\b", diet_scan_text)
            ):
                return False, f"excluded_by_diet:{diet_class}"

    _SPECIFIC_ALLERGEN_SYNONYMS: Dict[str, Set[str]] = {
        "almond": {"almond", "almonds"},
        "almonds": {"almond", "almonds"},
        "walnut": {"walnut", "walnuts"},
        "cashew": {"cashew", "cashews"},
        "pistachio": {"pistachio", "pistachios"},
    }

    # Restriction checks such as lactose-free / gluten-free / low-sodium / vegetarian sub-rules
    for excl in combined_exclusions:
        normalized_excl = excl.replace("-", "_").replace(" ", "_")
        if normalized_excl in ("lactose_free", "dairy_free", "no_dairy", "milk_free", "dairy", "milk", "lactose"):
            if "dairy" in food_allergens or any(
                re.search(rf"\b{re.escape(w)}\b", dairy_searchable_text) for w in _ALLERGY_SYNONYMS["dairy"]
            ):
                return False, f"excluded_by_restriction:{excl}" if "free" in normalized_excl or "no_" in normalized_excl else f"excluded_by_allergy:{excl}"
        elif normalized_excl in ("gluten_free", "no_gluten", "wheat_free", "celiac"):
            if "gluten" in food_allergens or any(
                re.search(rf"\b{re.escape(w)}\b", searchable_text) for w in _ALLERGY_SYNONYMS["gluten"]
            ):
                return False, f"excluded_by_restriction:{excl}"
        elif normalized_excl in ("nut_free", "no_nuts", "peanut_free", "tree_nut_free"):
            if any(k in food_allergens for k in ("peanut", "tree_nut", "almond", "nuts")) or any(
                re.search(rf"\b{re.escape(w)}\b", searchable_text)
                for w in (_ALLERGY_SYNONYMS["peanut"] | _ALLERGY_SYNONYMS["tree_nut"])
            ):
                return False, f"excluded_by_allergy:{excl}"
        elif normalized_excl in ("soy_free", "no_soy", "soya_free"):
            if "soy" in food_allergens or any(
                re.search(rf"\b{re.escape(w)}\b", searchable_text) for w in _ALLERGY_SYNONYMS["soy"]
            ):
                return False, f"excluded_by_allergy:{excl}"
        elif normalized_excl in ("egg_free", "no_egg", "no_eggs"):
            if "egg" in food_allergens or any(
                re.search(rf"\b{re.escape(w)}\b", searchable_text) for w in _ALLERGY_SYNONYMS["egg"]
            ):
                return False, f"excluded_by_allergy:{excl}"
        elif normalized_excl in ("no_seafood", "fish_free", "shellfish_free"):
            if "fish" in food_allergens or any(
                re.search(rf"\b{re.escape(w)}\b", searchable_text) for w in _ALLERGY_SYNONYMS["fish"]
            ):
                return False, f"excluded_by_allergy:{excl}"
        elif normalized_excl in ("no_chicken", "no_poultry", "no_meat"):
            if "poultry" in food_allergens or any(
                re.search(rf"\b{re.escape(w)}\b", searchable_text) for w in _ALLERGY_SYNONYMS["poultry"]
            ):
                return False, f"excluded_by_restriction:{excl}"
        elif excl in _SPECIFIC_ALLERGEN_SYNONYMS:
            spec_tokens = _SPECIFIC_ALLERGEN_SYNONYMS[excl]
            if (food_allergens & spec_tokens) or any(
                re.search(rf"\b{re.escape(tok)}\b", searchable_text) for tok in spec_tokens
            ):
                return False, f"excluded_by_allergy:{excl}"
        else:
            # Group synonym expansion for broad allergen groups (e.g., "peanut", "soy", "tree nuts", "fish", "gluten", "sesame")
            matched_group = False
            for group_tokens in _ALLERGY_SYNONYMS.values():
                if excl in group_tokens:
                    matched_group = True
                    if (food_allergens & group_tokens) or any(
                        re.search(rf"\b{re.escape(tok)}\b", searchable_text) for tok in group_tokens
                    ):
                        return False, f"excluded_by_allergy:{excl}"
            if not matched_group:
                if re.search(rf"\b{re.escape(excl)}\b", searchable_text) or excl in food_allergens:
                    return False, f"excluded_by_allergy:{excl}"

    return True, None


def get_nutrient_value_per_100g(food: Dict[str, Any], nutrient_key: str) -> Optional[float]:
    """
    Read nutrient amount per 100 g WITHOUT converting unavailable (`None`) to zero.
    """
    if nutrient_key == "protein":
        val = food.get("protein")
        return float(val) if val is not None else None
    meta = NUTRIENT_METADATA.get(nutrient_key)
    micro_key = meta["micro_key"] if meta else nutrient_key
    micros = food.get("micronutrients") or {}
    entry = micros.get(micro_key)
    if isinstance(entry, dict):
        if entry.get("available") is False:
            return None
        val = entry.get("amount")
        return float(val) if val is not None else None
    return float(entry) if entry is not None else None

