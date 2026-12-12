"""
Recipe Recommendation & Verification Service.

Integrates the open TheMealDB JSON API server-side (optional `MEALDB_API_BASE_URL`
and `MEALDB_API_KEY` environment variables, defaulting to public v1/1 endpoint) with
a verified internal Vitanex Indian/whole-food preparation catalog fallback when external
recipes are unreachable, rate-limited, or incompatible with user allergies/dietary rules.

Guarantees:
- Never exposes external API keys to the frontend.
- Never invents external source URLs or unverified third-party claims.
- Enforces hard allergy and dietary exclusions across BOTH external and internal recipes.
"""

from __future__ import annotations

import logging
import os
import re
from typing import Any, Dict, List, Optional, Tuple

import httpx

from ml_engine.recommendation.food_reference_db import is_food_compatible

logger = logging.getLogger("vitanex.recipes")

DEFAULT_MEALDB_BASE = "https://www.themealdb.com/api/json/v1"
HTTP_TIMEOUT_SECONDS = 5.0


# Curated internal Indian & whole-food home-style recipes mapped cleanly to verified ingredients
CURATED_INTERNAL_RECIPES: List[Dict[str, Any]] = [
    {
        "recipe_id": "vitanex:poha_lemon_seeds",
        "title": "Iron-Rich Vegetable Poha with Fresh Lemon & Pumpkin Seeds",
        "aliases": ["poha", "vegetable poha", "poha with lemon", "sprouted poha"],
        "prep_time_minutes": 18,
        "servings": 1,
        "diet_classes": ["vegan", "vegetarian", "eggetarian", "pescatarian", "non_vegetarian"],
        "allergens": [],
        "target_nutrients": ["iron", "vitamin_c", "magnesium", "zinc"],
        "ingredients": [
            {"name": "Poha, Cooked", "quantity": 180, "unit": "g"},
            {"name": "Spinach (Palak), Raw", "quantity": 40, "unit": "g"},
            {"name": "Onion, Raw", "quantity": 40, "unit": "g"},
            {"name": "Tomato, Raw", "quantity": 40, "unit": "g"},
            {"name": "Fresh Lemon Juice", "quantity": 15, "unit": "g"},
            {"name": "Pumpkin Seeds (Unsalted Kernels)", "quantity": 15, "unit": "g"},
        ],
        "steps": [
            "Rinse flattened rice (poha) gently in water for 30 seconds and drain completely so grains remain fluffy.",
            "Saute finely chopped onions and chopped spinach leaves in 1 tsp cooking oil until softened (about 3 minutes).",
            "Add chopped tomatoes, turmeric, and rinsed poha; toss gently on low heat for 3-4 minutes until heated through.",
            "Turn off heat and immediately squeeze fresh lemon juice over the poha so Vitamin C helps support non-heme iron absorption.",
            "Top with dry-roasted unsalted pumpkin seeds before serving warm.",
        ],
    },
    {
        "recipe_id": "vitanex:palak_toor_dal_roti",
        "title": "Spinach Toor Dal (Palak Dal) with Whole Wheat Roti",
        "aliases": ["dal", "toor dal", "palak dal", "spinach dal", "dal roti"],
        "prep_time_minutes": 25,
        "servings": 1,
        "diet_classes": ["vegan", "vegetarian", "eggetarian", "pescatarian", "non_vegetarian"],
        "allergens": ["gluten", "wheat"],
        "target_nutrients": ["iron", "protein", "folate_b9", "magnesium"],
        "ingredients": [
            {"name": "Toor Dal, Cooked", "quantity": 180, "unit": "g"},
            {"name": "Spinach (Palak), Raw", "quantity": 75, "unit": "g"},
            {"name": "Tomato, Raw", "quantity": 50, "unit": "g"},
            {"name": "Fresh Lemon Juice", "quantity": 10, "unit": "g"},
            {"name": "Roti / Chapati (Whole Wheat)", "quantity": 80, "unit": "g"},
        ],
        "steps": [
            "Simmer cooked toor dal with finely chopped tomatoes, cumin, and turmeric over medium-low heat for 6-8 minutes.",
            "Fold in washed and chopped spinach leaves; cook gently for 3-4 minutes just until wilted to preserve folate.",
            "Finish with fresh lemon juice off the heat and serve hot with warm whole-wheat chapatis.",
        ],
    },
    {
        "recipe_id": "vitanex:ragi_roti_palak_paneer",
        "title": "Ragi Finger Millet Roti with Spinach & Paneer",
        "aliases": ["ragi roti", "ragi", "palak paneer", "calcium ragi meal"],
        "prep_time_minutes": 25,
        "servings": 1,
        "diet_classes": ["vegetarian", "eggetarian", "pescatarian", "non_vegetarian"],
        "allergens": ["dairy", "milk", "lactose"],
        "target_nutrients": ["calcium", "protein", "iron", "vitamin_b12", "magnesium"],
        "ingredients": [
            {"name": "Ragi / Finger Millet Roti", "quantity": 80, "unit": "g"},
            {"name": "Spinach (Palak), Raw", "quantity": 80, "unit": "g"},
            {"name": "Paneer (Cottage Cheese)", "quantity": 75, "unit": "g"},
            {"name": "Tomato, Raw", "quantity": 50, "unit": "g"},
            {"name": "Onion, Raw", "quantity": 40, "unit": "g"},
        ],
        "steps": [
            "Blanch spinach briefly and puree with sauteed onion and tomato paste.",
            "Simmer light spice seasoning in the spinach puree for 5 minutes and fold in cubed paneer for 3 minutes.",
            "Knead ragi flour with warm water, flatten into discs, and roast on a hot tawa until cooked through.",
            "Serve warm ragi rotis alongside the palak paneer.",
        ],
    },
    {
        "recipe_id": "vitanex:ragi_tofu_spinach",
        "title": "Ragi Finger Millet Roti with Spinach & Firm Tofu (Dairy-Free)",
        "aliases": ["ragi tofu", "tofu spinach", "dairy free calcium meal", "vegan ragi"],
        "prep_time_minutes": 25,
        "servings": 1,
        "diet_classes": ["vegan", "vegetarian", "eggetarian", "pescatarian", "non_vegetarian"],
        "allergens": ["soy", "soya", "soybean"],
        "target_nutrients": ["calcium", "protein", "iron", "folate_b9", "magnesium"],
        "ingredients": [
            {"name": "Ragi / Finger Millet Roti", "quantity": 80, "unit": "g"},
            {"name": "Tofu / Soy Paneer (Calcium-Set Firm)", "quantity": 100, "unit": "g"},
            {"name": "Spinach (Palak), Raw", "quantity": 80, "unit": "g"},
            {"name": "Tomato, Raw", "quantity": 50, "unit": "g"},
            {"name": "Sesame Seeds (Til)", "quantity": 10, "unit": "g"},
        ],
        "steps": [
            "Saute cubed calcium-set tofu gently with turmeric and cumin for 4 minutes until lightly golden.",
            "Add chopped tomato and spinach leaves; wilt gently for 3-4 minutes until tender.",
            "Toast sesame seeds briefly and sprinkle over the tofu-spinach stir-fry.",
            "Serve alongside freshly cooked gluten-free ragi rotis.",
        ],
    },
    {
        "recipe_id": "vitanex:chana_rajma_rice_bowl",
        "title": "Spiced Chickpea (Chana) & Spinach Brown Rice Bowl",
        "aliases": ["chickpea", "chana", "rajma", "rice bowl", "chana masala"],
        "prep_time_minutes": 22,
        "servings": 1,
        "diet_classes": ["vegan", "vegetarian", "eggetarian", "pescatarian", "non_vegetarian"],
        "allergens": [],
        "target_nutrients": ["iron", "protein", "folate_b9", "zinc", "magnesium"],
        "ingredients": [
            {"name": "Chickpeas (Chana), Boiled", "quantity": 150, "unit": "g"},
            {"name": "Brown Rice, Cooked", "quantity": 150, "unit": "g"},
            {"name": "Spinach (Palak), Raw", "quantity": 60, "unit": "g"},
            {"name": "Tomato, Raw", "quantity": 50, "unit": "g"},
            {"name": "Fresh Lemon Juice", "quantity": 15, "unit": "g"},
        ],
        "steps": [
            "Simmer boiled chickpeas with chopped tomato, ginger, and roasted cumin for 8 minutes.",
            "Fold in fresh spinach leaves for 2 minutes until just tender.",
            "Serve over steamed brown rice and drizzle fresh lemon juice over the bowl before eating.",
        ],
    },
    {
        "recipe_id": "vitanex:oats_milk_seeds_banana",
        "title": "Warm Oats Bowl with Fortified Milk, Almonds & Pumpkin Seeds",
        "aliases": ["oats", "oatmeal", "oats milk", "fortified milk oats"],
        "prep_time_minutes": 10,
        "servings": 1,
        "diet_classes": ["vegetarian", "eggetarian", "pescatarian", "non_vegetarian"],
        "allergens": ["dairy", "milk", "lactose", "tree_nut", "nuts", "almond"],
        "target_nutrients": ["vitamin_d", "vitamin_b12", "calcium", "magnesium", "zinc", "protein"],
        "ingredients": [
            {"name": "Rolled Oats, Dry", "quantity": 45, "unit": "g"},
            {"name": "Fortified Toned Milk (+F Vitamin D)", "quantity": 200, "unit": "g"},
            {"name": "Banana, Raw", "quantity": 100, "unit": "g"},
            {"name": "Pumpkin Seeds (Unsalted Kernels)", "quantity": 15, "unit": "g"},
            {"name": "Almonds, Raw", "quantity": 12, "unit": "g"},
        ],
        "steps": [
            "Heat fortified milk in a saucepan and stir in rolled oats; simmer on low for 5-6 minutes until creamy.",
            "Transfer to a serving bowl and top with sliced fresh banana.",
            "Garnish with crushed raw almonds and pumpkin seeds for magnesium and zinc.",
        ],
    },
    {
        "recipe_id": "vitanex:vegan_oats_soy_seeds",
        "title": "Dairy-Free Rolled Oats with Fortified Soy Milk & Pumpkin Seeds",
        "aliases": ["vegan oats", "soy milk oats", "dairy free oats"],
        "prep_time_minutes": 10,
        "servings": 1,
        "diet_classes": ["vegan", "vegetarian", "eggetarian", "pescatarian", "non_vegetarian"],
        "allergens": ["soy", "soya", "soybean"],
        "target_nutrients": ["vitamin_d", "vitamin_b12", "calcium", "magnesium", "iron"],
        "ingredients": [
            {"name": "Rolled Oats, Dry", "quantity": 45, "unit": "g"},
            {"name": "Fortified Soy Milk (Unsweetened)", "quantity": 240, "unit": "g"},
            {"name": "Banana, Raw", "quantity": 100, "unit": "g"},
            {"name": "Pumpkin Seeds (Unsalted Kernels)", "quantity": 15, "unit": "g"},
            {"name": "Sesame Seeds (Til)", "quantity": 10, "unit": "g"},
        ],
        "steps": [
            "Simmer rolled oats in fortified soy milk over medium-low heat for 5-6 minutes.",
            "Top with sliced banana, pumpkin seeds, and sesame seeds for calcium and B12.",
        ],
    },
    {
        "recipe_id": "vitanex:eggs_spinach_roti",
        "title": "Protein-Rich Boiled Eggs & Garlic Spinach with Chapati",
        "aliases": ["egg", "boiled egg", "eggs", "spinach eggs"],
        "prep_time_minutes": 15,
        "servings": 1,
        "diet_classes": ["eggetarian", "pescatarian", "non_vegetarian"],
        "allergens": ["egg", "eggs", "gluten", "wheat"],
        "target_nutrients": ["protein", "vitamin_d", "vitamin_b12", "iron", "vitamin_a"],
        "ingredients": [
            {"name": "Egg, Whole (Hard-Boiled)", "quantity": 100, "unit": "g"},
            {"name": "Spinach (Palak), Raw", "quantity": 80, "unit": "g"},
            {"name": "Tomato, Raw", "quantity": 50, "unit": "g"},
            {"name": "Roti / Chapati (Whole Wheat)", "quantity": 80, "unit": "g"},
        ],
        "steps": [
            "Boil whole eggs for 9-10 minutes, cool briefly in cold water, peel and slice.",
            "Saute tomato and spinach leaves lightly with garlic and black pepper for 3 minutes.",
            "Serve seasoned spinach and sliced eggs alongside warm whole wheat chapatis.",
        ],
    },
    {
        "recipe_id": "vitanex:rohu_fish_rice_greens",
        "title": "Lightly Spiced Pan-Seared Rohu Fish with Rice & Spinach",
        "aliases": ["rohu fish", "fish", "fish rice", "rohu"],
        "prep_time_minutes": 25,
        "servings": 1,
        "diet_classes": ["pescatarian", "non_vegetarian"],
        "allergens": ["fish", "seafood"],
        "target_nutrients": ["vitamin_d", "vitamin_b12", "protein", "vitamin_a"],
        "ingredients": [
            {"name": "Fish (Rohu / Lean Fillet), Cooked", "quantity": 130, "unit": "g"},
            {"name": "White Rice, Cooked", "quantity": 150, "unit": "g"},
            {"name": "Spinach (Palak), Raw", "quantity": 75, "unit": "g"},
            {"name": "Fresh Lemon Juice", "quantity": 10, "unit": "g"},
        ],
        "steps": [
            "Rub fish fillets lightly with turmeric, salt, and cumin; pan-sear with minimal oil for 4 minutes per side until flaky.",
            "Steam or lightly saute spinach leaves for 2 minutes on the side.",
            "Serve with steamed rice and a squeeze of fresh lemon.",
        ],
    },
    {
        "recipe_id": "vitanex:chicken_spinach_rice",
        "title": "Herb-Grilled Chicken Breast with Steamed Brown Rice & Spinach",
        "aliases": ["chicken", "chicken breast", "chicken rice"],
        "prep_time_minutes": 25,
        "servings": 1,
        "diet_classes": ["non_vegetarian"],
        "allergens": ["poultry", "chicken"],
        "target_nutrients": ["protein", "zinc", "iron", "vitamin_b12"],
        "ingredients": [
            {"name": "Chicken Breast, Cooked (Skinless)", "quantity": 140, "unit": "g"},
            {"name": "Brown Rice, Cooked", "quantity": 150, "unit": "g"},
            {"name": "Spinach (Palak), Raw", "quantity": 75, "unit": "g"},
            {"name": "Fresh Lemon Juice", "quantity": 10, "unit": "g"},
        ],
        "steps": [
            "Season chicken breast with black pepper, turmeric, and garlic; grill or pan-cook 6-7 minutes per side until internal temp reaches 74°C.",
            "Saute spinach briefly in the warm pan drippings and serve over steamed brown rice with lemon.",
        ],
    },
    {
        "recipe_id": "vitanex:sweet_potato_carrot_chaat",
        "title": "Roasted Sweet Potato & Carrot Salad with Pumpkin Seeds",
        "aliases": ["sweet potato", "carrot", "vitamin a snack", "sweet potato chaat"],
        "prep_time_minutes": 20,
        "servings": 1,
        "diet_classes": ["vegan", "vegetarian", "eggetarian", "pescatarian", "non_vegetarian"],
        "allergens": [],
        "target_nutrients": ["vitamin_a", "vitamin_c", "magnesium", "zinc"],
        "ingredients": [
            {"name": "Sweet Potato (Shakarkand), Cooked", "quantity": 120, "unit": "g"},
            {"name": "Carrots (Gajar), Fresh", "quantity": 75, "unit": "g"},
            {"name": "Pumpkin Seeds (Unsalted Kernels)", "quantity": 15, "unit": "g"},
            {"name": "Fresh Lemon Juice", "quantity": 15, "unit": "g"},
        ],
        "steps": [
            "Cube cooked sweet potato and combine with grated or thinly sliced fresh carrots.",
            "Toss with 1/2 tsp olive or mustard oil (fat improves carotenoid absorption), fresh lemon juice, and roasted cumin.",
            "Top with crunchy pumpkin seeds.",
        ],
    },
    {
        "recipe_id": "vitanex:guava_amla_citrus_snack",
        "title": "Fresh Guava, Orange & Amla Vitamin C Plate",
        "aliases": ["guava", "amla", "orange", "vitamin c fruit"],
        "prep_time_minutes": 5,
        "servings": 1,
        "diet_classes": ["vegan", "vegetarian", "eggetarian", "pescatarian", "non_vegetarian"],
        "allergens": [],
        "target_nutrients": ["vitamin_c", "folate_b9"],
        "ingredients": [
            {"name": "Guava (Amrood), Fresh", "quantity": 100, "unit": "g"},
            {"name": "Orange, Fresh", "quantity": 100, "unit": "g"},
            {"name": "Amla (Indian Gooseberry), Fresh", "quantity": 25, "unit": "g"},
        ],
        "steps": [
            "Wash and slice fresh guava, peel orange segments, and thinly slice deseeded fresh amla.",
            "Eat fresh without heating so heat-sensitive Vitamin C stays intact.",
        ],
    },
    {
        "recipe_id": "vitanex:idli_moong_dal",
        "title": "Steamed Idli with Light Moong Dal & Tomato Broth",
        "aliases": ["idli", "moong dal", "south indian breakfast", "idli dal"],
        "prep_time_minutes": 18,
        "servings": 1,
        "diet_classes": ["vegan", "vegetarian", "eggetarian", "pescatarian", "non_vegetarian"],
        "allergens": [],
        "target_nutrients": ["protein", "folate_b9", "iron"],
        "ingredients": [
            {"name": "Idli (Steamed)", "quantity": 150, "unit": "g"},
            {"name": "Moong Dal, Cooked", "quantity": 120, "unit": "g"},
            {"name": "Tomato, Raw", "quantity": 40, "unit": "g"},
            {"name": "Spinach (Palak), Raw", "quantity": 40, "unit": "g"},
        ],
        "steps": [
            "Warm steamed idlis for 4-5 minutes.",
            "Simmer cooked moong dal with chopped tomato and spinach leaves for 5 minutes to form a light vegetable dal.",
            "Serve warm idlis dipped in the spinach-tomato moong dal.",
        ],
    },
    {
        "recipe_id": "vitanex:besan_chilla_spinach",
        "title": "Savory Besan Chilla (Chickpea Crepe) with Spinach & Tomato",
        "aliases": ["besan chilla", "besan", "chickpea pancake", "chilla"],
        "prep_time_minutes": 15,
        "servings": 1,
        "diet_classes": ["vegan", "vegetarian", "eggetarian", "pescatarian", "non_vegetarian"],
        "allergens": [],
        "target_nutrients": ["protein", "iron", "folate_b9", "magnesium", "zinc"],
        "ingredients": [
            {"name": "Besan (Chickpea / Gram Flour)", "quantity": 60, "unit": "g"},
            {"name": "Spinach (Palak), Raw", "quantity": 50, "unit": "g"},
            {"name": "Tomato, Raw", "quantity": 40, "unit": "g"},
            {"name": "Onion, Raw", "quantity": 30, "unit": "g"},
        ],
        "steps": [
            "Whisk besan (chickpea flour) with water, turmeric, and cumin into a smooth, lump-free batter.",
            "Fold in finely chopped spinach, tomato, and onion.",
            "Spread thinly onto a hot lightly greased tawa and cook 2-3 minutes per side until golden crisp.",
        ],
    },
]


def _mealdb_base_and_key() -> Tuple[str, str]:
    base = (os.getenv("MEALDB_API_BASE_URL") or DEFAULT_MEALDB_BASE).rstrip("/")
    key = (os.getenv("MEALDB_API_KEY") or "1").strip() or "1"
    return base, key


def _extract_mealdb_ingredients(meal_obj: Dict[str, Any]) -> List[Dict[str, str]]:
    items: List[Dict[str, str]] = []
    for idx in range(1, 21):
        ing = (meal_obj.get(f"strIngredient{idx}") or "").strip()
        meas = (meal_obj.get(f"strMeasure{idx}") or "").strip()
        if ing:
            items.append({"name": ing, "measure": meas or "to taste"})
    return items


def _split_instructions(raw_text: Optional[str]) -> List[str]:
    if not raw_text:
        return []
    lines = [re.sub(r"^\s*(step\s*\d+[:.)\-]?\s*|\d+[.)]\s*)", "", ln, flags=re.I).strip()
             for ln in re.split(r"\r?\n+", raw_text)]
    return [ln for ln in lines if len(ln) > 4]


def _estimate_diet_and_allergens_from_ingredients(ingredients: List[str]) -> Tuple[List[str], List[str]]:
    text = " ".join(i.lower() for i in ingredients)
    allergens: List[str] = []
    has_meat = any(w in text for w in ("chicken", "beef", "pork", "lamb", "mutton", "turkey", "bacon", "ham"))
    has_fish = any(w in text for w in ("fish", "salmon", "tuna", "prawn", "shrimp", "cod", "mackerel", "crab"))
    has_egg = any(re.search(r"\beggs?\b", text) for _ in [0])
    has_dairy = any(w in text for w in ("milk", "butter", "cream", "cheese", "paneer", "yogurt", "curd", "ghee"))

    if has_dairy:
        allergens.extend(["dairy", "milk", "lactose"])
    if has_egg:
        allergens.extend(["egg", "eggs"])
    if has_fish:
        allergens.extend(["fish", "seafood"])
    if has_meat:
        allergens.append("poultry")
    if any(w in text for w in ("peanut", "groundnut")):
        allergens.append("peanut")
    if any(w in text for w in ("almond", "walnut", "cashew", "pecan", "pistachio", "hazelnut")):
        allergens.append("tree_nut")
    if any(w in text for w in ("wheat", "flour", "bread", "pasta", "semolina", "barley", "soy sauce")):
        allergens.append("gluten")
    if any(w in text for w in ("soy", "tofu", "edamame")):
        allergens.append("soy")
    if any(w in text for w in ("sesame", "tahini")):
        allergens.append("sesame")

    if has_meat:
        diet_classes = ["non_vegetarian"]
    elif has_fish:
        diet_classes = ["pescatarian", "non_vegetarian"]
    elif has_egg:
        diet_classes = ["eggetarian", "pescatarian", "non_vegetarian"]
    elif has_dairy:
        diet_classes = ["vegetarian", "eggetarian", "pescatarian", "non_vegetarian"]
    else:
        diet_classes = ["vegan", "vegetarian", "eggetarian", "pescatarian", "non_vegetarian"]

    return diet_classes, sorted(set(allergens))


class RecipeService:
    @staticmethod
    def fetch_external_mealdb(query: str) -> Dict[str, Any]:
        """
        Query TheMealDB open recipe API server-side with timeout & rate-limit handling.
        Returns normalized status rather than crashing on transient network errors.
        """
        q = (query or "").strip()
        if not q:
            return {"status": "empty_query", "meals": [], "error": None}

        base, key = _mealdb_base_and_key()
        url = f"{base}/{key}/search.php"
        try:
            with httpx.Client(timeout=HTTP_TIMEOUT_SECONDS) as client:
                resp = client.get(url, params={"s": q})
                if resp.status_code == 429:
                    logger.warning("[RecipeService] TheMealDB rate limit (429) reached.")
                    return {"status": "rate_limited", "meals": [], "error": "External recipe API rate limit reached."}
                resp.raise_for_status()
                body = resp.json() or {}
                raw_meals = body.get("meals") or []
                return {"status": "ok", "meals": raw_meals, "error": None}
        except httpx.TimeoutException:
            logger.warning(f"[RecipeService] Timeout fetching TheMealDB recipe for '{q}'.")
            return {"status": "timeout", "meals": [], "error": "External recipe API timed out."}
        except Exception as exc:
            logger.warning(f"[RecipeService] External recipe lookup unavailable for '{q}': {exc}")
            return {"status": "unavailable", "meals": [], "error": "External recipe service unavailable."}

    @staticmethod
    def find_curated_recipe(
        query: str,
        dietary_preference: Optional[str] = None,
        allergies: Optional[List[str]] = None,
        restrictions: Optional[List[str]] = None,
    ) -> Optional[Dict[str, Any]]:
        """Find best diet- and allergy-safe curated recipe matching `query`."""
        q_lower = (query or "").strip().lower()
        q_tokens = {t for t in re.split(r"[\s,()\-/]+", q_lower) if len(t) >= 3}

        best_score = -1
        best_recipe: Optional[Dict[str, Any]] = None

        for rec in CURATED_INTERNAL_RECIPES:
            ing_names = [i["name"] for i in rec["ingredients"]]
            ok, _ = is_food_compatible(
                {
                    "name": rec["title"],
                    "description": " ".join(ing_names),
                    "category": "curated_recipe",
                    "diet_classes": rec["diet_classes"],
                    "allergens": rec["allergens"],
                },
                dietary_preference=dietary_preference,
                allergies=allergies,
                restrictions=restrictions,
                extra_text_ingredients=ing_names,
            )
            if not ok:
                continue

            haystack = " ".join([rec["title"].lower(), " ".join(rec["aliases"]), " ".join(i.lower() for i in ing_names)])
            if q_lower and q_lower in haystack:
                score = 100
            else:
                score = sum(1 for tok in q_tokens if tok in haystack)

            if score > best_score:
                best_score = score
                best_recipe = rec

        if best_score <= 0 or not best_recipe:
            return None

        return {
            "recipe_id": best_recipe["recipe_id"],
            "title": best_recipe["title"],
            "source": "vitanex_curated",
            "source_label": "Vitanex Verified Nutrition Kitchen Guide",
            "source_url": None,
            "image_url": None,
            "prep_time_minutes": best_recipe["prep_time_minutes"],
            "servings": best_recipe["servings"],
            "target_nutrients": list(best_recipe["target_nutrients"]),
            "ingredients": list(best_recipe["ingredients"]),
            "steps": list(best_recipe["steps"]),
            "diet_classes": list(best_recipe["diet_classes"]),
            "allergens": list(best_recipe["allergens"]),
            "fallback_used": False,
        }

    @staticmethod
    def get_recipe_details(
        dish_name: str,
        dietary_preference: Optional[str] = None,
        allergies: Optional[List[str]] = None,
        restrictions: Optional[List[str]] = None,
        prefer_external: bool = False,
    ) -> Dict[str, Any]:
        """
        Resolve a diet/allergy-safe recipe with verified steps & ingredient list.
        By default checks curated Indian-meal guide first for dish parity, or external API when
        `prefer_external=True` and filters external matches strictly against allergies/diet.
        """
        curated = RecipeService.find_curated_recipe(
            dish_name,
            dietary_preference=dietary_preference,
            allergies=allergies,
            restrictions=restrictions,
        )
        if curated and not prefer_external:
            return curated

        # Query external TheMealDB API safely
        ext_res = RecipeService.fetch_external_mealdb(dish_name)
        if ext_res["status"] == "ok" and ext_res["meals"]:
            for raw_meal in ext_res["meals"]:
                ingredients = _extract_mealdb_ingredients(raw_meal)
                ing_names = [i["name"] for i in ingredients]
                diet_classes, allergens = _estimate_diet_and_allergens_from_ingredients(ing_names)
                ok, _ = is_food_compatible(
                    {
                        "name": raw_meal.get("strMeal") or dish_name,
                        "description": raw_meal.get("strCategory") or "",
                        "category": raw_meal.get("strArea") or "",
                        "diet_classes": diet_classes,
                        "allergens": allergens,
                    },
                    dietary_preference=dietary_preference,
                    allergies=allergies,
                    restrictions=restrictions,
                    extra_text_ingredients=ing_names,
                )
                if not ok:
                    continue

                steps = _split_instructions(raw_meal.get("strInstructions"))
                if not steps:
                    continue

                meal_id = str(raw_meal.get("idMeal") or "")
                ext_url = (raw_meal.get("strSource") or "").strip() or (
                    f"https://www.themealdb.com/meal/{meal_id}" if meal_id else None
                )
                return {
                    "recipe_id": f"themealdb:{meal_id}",
                    "title": raw_meal.get("strMeal") or dish_name,
                    "source": "themealdb",
                    "source_label": "TheMealDB Open Recipe API",
                    "source_url": ext_url,
                    "image_url": raw_meal.get("strMealThumb"),
                    "prep_time_minutes": None,
                    "servings": 1,
                    "ingredients": ingredients,
                    "steps": steps,
                    "diet_classes": diet_classes,
                    "allergens": allergens,
                    "fallback_used": False,
                }

        # Fallback to curated verified recipe when external API failed, timed out, or had no safe match
        if curated:
            curated["fallback_used"] = True
            if ext_res.get("error"):
                curated["external_status_note"] = ext_res["error"]
            return curated

        return {
            "recipe_id": None,
            "title": dish_name,
            "source": "unavailable",
            "source_label": "No safe verified recipe match found",
            "source_url": None,
            "image_url": None,
            "prep_time_minutes": None,
            "servings": 1,
            "ingredients": [],
            "steps": [],
            "fallback_used": False,
            "status": "no_match",
            "external_status_note": ext_res.get("error"),
        }

    @staticmethod
    def search_recipes(
        query: str,
        dietary_preference: Optional[str] = None,
        allergies: Optional[List[str]] = None,
        restrictions: Optional[List[str]] = None,
        include_external: bool = True,
    ) -> Dict[str, Any]:
        """Search verified internal and (optionally) external recipes respecting safety constraints."""
        q_lower = (query or "").strip().lower()
        results: List[Dict[str, Any]] = []
        seen_titles = set()

        for rec in CURATED_INTERNAL_RECIPES:
            ing_names = [i["name"] for i in rec["ingredients"]]
            ok, _ = is_food_compatible(
                {
                    "name": rec["title"],
                    "description": " ".join(ing_names),
                    "category": "curated_recipe",
                    "diet_classes": rec["diet_classes"],
                    "allergens": rec["allergens"],
                },
                dietary_preference=dietary_preference,
                allergies=allergies,
                restrictions=restrictions,
                extra_text_ingredients=ing_names,
            )
            if not ok:
                continue

            haystack = " ".join([
                rec["title"].lower(),
                " ".join(rec["aliases"]),
                " ".join(rec["target_nutrients"]),
                " ".join(n.lower() for n in ing_names),
            ])
            if not q_lower or q_lower in haystack or any(w in haystack for w in q_lower.split() if len(w) >= 3):
                results.append(
                    {
                        "recipe_id": rec["recipe_id"],
                        "title": rec["title"],
                        "source": "vitanex_curated",
                        "source_label": "Vitanex Verified Nutrition Kitchen Guide",
                        "source_url": None,
                        "image_url": None,
                        "prep_time_minutes": rec["prep_time_minutes"],
                        "servings": rec["servings"],
                        "target_nutrients": rec["target_nutrients"],
                        "ingredients": rec["ingredients"],
                        "steps": rec["steps"],
                    }
                )
                seen_titles.add(rec["title"].lower())

        external_status = "skipped"
        external_note = None
        if include_external and q_lower:
            ext_res = RecipeService.fetch_external_mealdb(q_lower)
            external_status = ext_res["status"]
            external_note = ext_res.get("error")
            if ext_res["status"] == "ok":
                for raw_meal in ext_res["meals"][:8]:
                    title = (raw_meal.get("strMeal") or "").strip()
                    if not title or title.lower() in seen_titles:
                        continue
                    ingredients = _extract_mealdb_ingredients(raw_meal)
                    ing_names = [i["name"] for i in ingredients]
                    diet_classes, allergens = _estimate_diet_and_allergens_from_ingredients(ing_names)
                    ok, _ = is_food_compatible(
                        {
                            "name": title,
                            "description": raw_meal.get("strCategory") or "",
                            "category": raw_meal.get("strArea") or "",
                            "diet_classes": diet_classes,
                            "allergens": allergens,
                        },
                        dietary_preference=dietary_preference,
                        allergies=allergies,
                        restrictions=restrictions,
                        extra_text_ingredients=ing_names,
                    )
                    if not ok:
                        continue
                    steps = _split_instructions(raw_meal.get("strInstructions"))
                    if not steps:
                        continue
                    meal_id = str(raw_meal.get("idMeal") or "")
                    results.append(
                        {
                            "recipe_id": f"themealdb:{meal_id}",
                            "title": title,
                            "source": "themealdb",
                            "source_label": "TheMealDB Open Recipe API",
                            "source_url": (raw_meal.get("strSource") or "").strip()
                            or f"https://www.themealdb.com/meal/{meal_id}",
                            "image_url": raw_meal.get("strMealThumb"),
                            "prep_time_minutes": None,
                            "servings": 1,
                            "target_nutrients": [],
                            "ingredients": ingredients,
                            "steps": steps,
                        }
                    )
                    seen_titles.add(title.lower())

        return {
            "query": query,
            "total": len(results),
            "external_status": external_status,
            "external_note": external_note,
            "recipes": results,
        }

