"""
External Food Database Integration Service (USDA FoodData Central & OpenFoodFacts).

Strictly routes external lookups through FastAPI so `USDA_API_KEY` stays confidential
on the backend (`Backend/.env`) and raw vendor payloads are normalized cleanly without
fabricating missing nutrients or merging incompatible serving bases.
"""

import asyncio
import logging
import os
import re
from typing import Any, Dict, List, Optional, Tuple
import httpx
from fastapi import HTTPException, status

from data.food_composition_db import search_curated_foods, get_curated_food_by_id
from ml_engine.recommendation.food_reference_db import (
    build_unified_food_catalog,
    is_food_compatible,
)
from utils.nutrition_calc import TRACKED_MICRONUTRIENTS

logger = logging.getLogger("vitanex.foods")

USDA_SEARCH_URL = "https://api.nal.usda.gov/fdc/v1/foods/search"
USDA_DETAIL_URL = "https://api.nal.usda.gov/fdc/v1/food/{fdc_id}"
OFF_SEARCH_URL = "https://search.openfoodfacts.org/search"
OFF_PRODUCT_URL = "https://world.openfoodfacts.org/api/v2/product/{barcode}.json"

HTTP_HEADERS = {"User-Agent": "VitanexAI/2.0 (support@vitanex.local)"}

# USDA Nutrient Numbers -> internal micronutrient keys + expected unit
USDA_MICRO_MAP: Dict[str, Tuple[str, str]] = {
    "301": ("calcium", "mg"),        # Calcium, Ca (mg)
    "303": ("iron", "mg"),           # Iron, Fe (mg)
    "304": ("magnesium", "mg"),      # Magnesium, Mg (mg)
    "306": ("potassium", "mg"),      # Potassium, K (mg)
    "307": ("sodium", "mg"),         # Sodium, Na (mg)
    "309": ("zinc", "mg"),           # Zinc, Zn (mg)
    "305": ("phosphorus", "mg"),     # Phosphorus, P (mg)
    "320": ("vitamin_a", "mcg"),     # Vitamin A, RAE (ug)
    "404": ("vitamin_b1", "mg"),     # Thiamin / Vitamin B1 (mg)
    "405": ("vitamin_b2", "mg"),     # Riboflavin / Vitamin B2 (mg)
    "406": ("vitamin_b3", "mg"),     # Niacin / Vitamin B3 (mg)
    "415": ("vitamin_b6", "mg"),     # Vitamin B-6 (mg)
    "418": ("vitamin_b12", "mcg"),   # Vitamin B-12 (ug)
    "401": ("vitamin_c", "mg"),      # Vitamin C (mg)
    "328": ("vitamin_d", "mcg"),     # Vitamin D (D2 + D3) (ug)
    "323": ("vitamin_e", "mg"),      # Vitamin E (mg)
    "430": ("vitamin_k", "mcg"),     # Vitamin K (ug)
    "417": ("folate", "mcg"),        # Folate, total (ug)
}

# OpenFoodFacts _100g keys are standardized in grams (g) except energy
OFF_MICRO_G_TO_UNIT: Dict[str, Tuple[str, str, float]] = {
    "calcium": ("calcium", "mg", 1_000.0),
    "iron": ("iron", "mg", 1_000.0),
    "magnesium": ("magnesium", "mg", 1_000.0),
    "potassium": ("potassium", "mg", 1_000.0),
    "sodium": ("sodium", "mg", 1_000.0),
    "zinc": ("zinc", "mg", 1_000.0),
    "phosphorus": ("phosphorus", "mg", 1_000.0),
    "vitamin-a": ("vitamin_a", "mcg", 1_000_000.0),
    "vitamin-b1": ("vitamin_b1", "mg", 1_000.0),
    "vitamin-b2": ("vitamin_b2", "mg", 1_000.0),
    "vitamin-pp": ("vitamin_b3", "mg", 1_000.0),
    "vitamin-b6": ("vitamin_b6", "mg", 1_000.0),
    "vitamin-b12": ("vitamin_b12", "mcg", 1_000_000.0),
    "vitamin-c": ("vitamin_c", "mg", 1_000.0),
    "vitamin-d": ("vitamin_d", "mcg", 1_000_000.0),
    "vitamin-e": ("vitamin_e", "mg", 1_000.0),
    "vitamin-k": ("vitamin_k", "mcg", 1_000_000.0),
    "vitamin-b9": ("folate", "mcg", 1_000_000.0),
}

PIECE_MODIFIERS = ("piece", "egg", "slice", "apple", "banana", "orange", "patty", "fillet", "unit", "each", "bar", "cookie", "biscuit")


def _clean_tag_text(raw: Any) -> Optional[str]:
    if not raw:
        return None
    if isinstance(raw, list):
        items = [_clean_tag_text(i) for i in raw]
        joined = ", ".join([i for i in items if i])
        return joined or None
    text = str(raw).strip()
    if ":" in text and text.split(":", 1)[0].lower() in ("xx", "en", "fr", "es", "de"):
        text = text.split(":", 1)[1]
    return text.strip() or None


def _empty_micros() -> Dict[str, Dict[str, Any]]:
    return {
        key: {
            "label": label,
            "amount": None,
            "unit": unit,
            "available": False,
        }
        for key, label, unit in TRACKED_MICRONUTRIENTS
    }


def _opt_float(val: Any) -> Optional[float]:
    if val is None or val == "":
        return None
    try:
        num = float(val)
        return num if num >= 0 else None
    except (TypeError, ValueError):
        return None


def _normalize_usda_unit(unit_raw: Optional[str]) -> Optional[str]:
    if not unit_raw:
        return None
    u = str(unit_raw).strip().lower()
    if u in ("g", "grm", "gram", "grams"):
        return "g"
    if u in ("ml", "mlt", "milliliter", "milliliters", "millilitre", "millilitres"):
        return "ml"
    return u


def _build_supported_units(
    base_unit: str,
    serving_size: Optional[float],
    serving_unit: Optional[str],
    piece_weight: Optional[float],
) -> List[str]:
    units: List[str] = []
    if base_unit in ("g", "ml"):
        units.append(base_unit)
    elif serving_unit in ("g", "ml") and serving_size:
        units.append(serving_unit)

    if (serving_size and serving_unit == base_unit) or base_unit == "serving":
        units.append("serving")
    if piece_weight and piece_weight > 0:
        units.append("piece")

    return units or [base_unit]


def normalize_usda_food(raw: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    fdc_id = raw.get("fdcId")
    name = (raw.get("description") or "").strip()
    if not fdc_id or not name:
        return None

    data_type = raw.get("dataType") or "USDA"
    brand = (raw.get("brandOwner") or raw.get("brandName") or "").strip() or None

    # USDA search / detail foodNutrients come per 100g (or 100ml for liquid branded items)
    serving_size = _opt_float(raw.get("servingSize"))
    serving_unit_norm = _normalize_usda_unit(raw.get("servingSizeUnit"))
    household_serving = (raw.get("householdServingFullText") or "").strip()

    base_unit = "ml" if serving_unit_norm == "ml" else "g"
    base_quantity = 100.0

    # Extract piece weight if USDA foodPortions has a discrete piece/each measure
    piece_weight: Optional[float] = None
    piece_desc: Optional[str] = None
    for portion in raw.get("foodPortions") or raw.get("foodMeasures") or []:
        gw = _opt_float(portion.get("gramWeight"))
        desc = (
            portion.get("portionDescription")
            or portion.get("disseminationText")
            or portion.get("modifier")
            or (portion.get("measureUnit") or {}).get("name")
            or ""
        ).lower()
        if gw and gw > 0 and base_unit == "g":
            if any(token in desc for token in PIECE_MODIFIERS):
                piece_weight = gw
                piece_desc = desc.strip()
                break

    if not piece_weight and household_serving and serving_size and serving_unit_norm == base_unit:
        if any(token in household_serving.lower() for token in PIECE_MODIFIERS):
            piece_weight = serving_size
            piece_desc = household_serving

    calories: Optional[float] = None
    protein: Optional[float] = None
    carbohydrates: Optional[float] = None
    fat: Optional[float] = None
    fiber: Optional[float] = None
    sugar: Optional[float] = None
    saturated_fat: Optional[float] = None
    micros = _empty_micros()

    for fn in raw.get("foodNutrients") or []:
        nutrient_meta = fn.get("nutrient") if isinstance(fn.get("nutrient"), dict) else {}
        num = str(fn.get("nutrientNumber") or nutrient_meta.get("number") or "").strip()
        unit_name = str(fn.get("unitName") or nutrient_meta.get("unitName") or "").strip().lower()
        val = _opt_float(fn.get("value") if "value" in fn else fn.get("amount"))
        if val is None:
            continue

        if num in ("208", "957", "958") and unit_name == "kcal":
            if calories is None or num == "208":
                calories = round(val, 4)
        elif num == "203" and unit_name == "g":
            protein = round(val, 4)
        elif num == "205" and unit_name == "g":
            carbohydrates = round(val, 4)
        elif num == "204" and unit_name == "g":
            fat = round(val, 4)
        elif num == "291" and unit_name == "g":
            fiber = round(val, 4)
        elif num == "269" and unit_name == "g":
            sugar = round(val, 4)
        elif num == "606" and unit_name == "g":
            saturated_fat = round(val, 4)
        elif num in USDA_MICRO_MAP:
            m_key, expected_unit = USDA_MICRO_MAP[num]
            normalized_unit = "mcg" if unit_name in ("ug", "µg", "mcg") else unit_name
            if normalized_unit == expected_unit:
                micros[m_key] = {
                    "label": micros[m_key]["label"],
                    "amount": round(val, 4),
                    "unit": expected_unit,
                    "available": True,
                }

    # Format human serving description
    serving_desc = None
    if household_serving and serving_size and serving_unit_norm:
        serving_desc = f"{household_serving} ({serving_size:g} {serving_unit_norm})"
    elif serving_size and serving_unit_norm:
        serving_desc = f"{serving_size:g} {serving_unit_norm}"
    elif serving_unit_norm is None and piece_weight and piece_desc:
        serving_size = piece_weight
        serving_unit_norm = "g"
        serving_desc = f"1 {piece_desc} ({piece_weight:g} g)"

    supported_units = _build_supported_units(
        base_unit=base_unit,
        serving_size=serving_size if serving_unit_norm == base_unit else None,
        serving_unit=serving_unit_norm,
        piece_weight=piece_weight,
    )

    category_val = raw.get("foodCategory")
    if isinstance(category_val, dict):
        category_val = category_val.get("description")

    return {
        "food_id": f"usda:{fdc_id}",
        "external_id": str(fdc_id),
        "source_food_id": str(fdc_id),
        "source": "usda",
        "source_label": "USDA FoodData Central",
        "category": category_val or data_type,
        "description": raw.get("additionalDescriptions") or raw.get("ingredients") or None,
        "data_type": data_type,
        "name": name,
        "brand": brand,
        "base_quantity": base_quantity,
        "base_unit": base_unit,
        "serving_size": serving_size if serving_unit_norm == base_unit else None,
        "serving_unit": serving_unit_norm if serving_unit_norm == base_unit else None,
        "serving_description": serving_desc or f"{int(base_quantity)} {base_unit}",
        "piece_weight": piece_weight,
        "piece_unit": base_unit if piece_weight else None,
        "piece_description": piece_desc,
        "density_g_per_ml": None,
        "supported_units": supported_units,
        "calories": calories,
        "protein": protein,
        "carbohydrates": carbohydrates,
        "fat": fat,
        "fiber": fiber,
        "sugar": sugar,
        "saturated_fat": saturated_fat,
        "micronutrients": micros,
    }


def _parse_off_serving(raw: Dict[str, Any]) -> Tuple[Optional[float], Optional[str], Optional[str]]:
    sq = _opt_float(raw.get("serving_quantity"))
    su = _normalize_usda_unit(raw.get("serving_quantity_unit"))
    s_text = (raw.get("serving_size") or "").strip() or None
    if (sq is None or su not in ("g", "ml")) and s_text:
        m = re.search(r"(\d+(?:\.\d+)?)\s*(g|ml)\b", s_text, re.IGNORECASE)
        if m:
            sq = float(m.group(1))
            su = m.group(2).lower()
    return sq, su, s_text


def normalize_off_food(raw: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    code = str(raw.get("code") or "").strip()
    name = (raw.get("product_name_en") or raw.get("product_name") or raw.get("generic_name") or "").strip()
    if not code or not name:
        return None

    brand = _clean_tag_text(raw.get("brands"))
    nutriments = raw.get("nutriments") or {}
    if not isinstance(nutriments, dict):
        nutriments = {}

    data_per = str(raw.get("nutrition_data_per") or "100g").strip().lower()
    serving_qty, serving_unit, serving_desc = _parse_off_serving(raw)
    prod_qty_unit = _normalize_usda_unit(raw.get("product_quantity_unit"))

    if data_per == "100ml" or (serving_unit == "ml" and "100g" not in data_per) or prod_qty_unit == "ml":
        base_unit = "ml"
        base_quantity = 100.0
        suffix = "_100g"
    elif data_per == "serving":
        base_unit = "serving"
        base_quantity = 1.0
        suffix = "_serving"
    else:
        base_unit = "g"
        base_quantity = 100.0
        suffix = "_100g"

    def pick_macro(base_key: str) -> Optional[float]:
        val = _opt_float(nutriments.get(f"{base_key}{suffix}"))
        if val is None and suffix == "_100g" and data_per == "100ml":
            val = _opt_float(nutriments.get(f"{base_key}_100ml"))
        return round(val, 4) if val is not None else None

    calories = pick_macro("energy-kcal")
    if calories is None:
        kj_val = _opt_float(nutriments.get(f"energy-kj{suffix}"))
        if kj_val is not None:
            calories = round(kj_val / 4.184, 4)

    protein = pick_macro("proteins")
    carbohydrates = pick_macro("carbohydrates")
    fat = pick_macro("fat")
    fiber = pick_macro("fiber")
    sugar = pick_macro("sugars")
    saturated_fat = pick_macro("saturated-fat")

    # Skip empty/uninformative OpenFoodFacts entries missing all core macros
    if calories is None and protein is None and carbohydrates is None and fat is None:
        return None

    micros = _empty_micros()
    for off_key, (m_key, target_unit, factor) in OFF_MICRO_G_TO_UNIT.items():
        raw_val = _opt_float(nutriments.get(f"{off_key}{suffix}"))
        if raw_val is not None:
            converted = raw_val * factor
            micros[m_key] = {
                "label": micros[m_key]["label"],
                "amount": round(converted, 4),
                "unit": target_unit,
                "available": True,
            }

    piece_weight = None
    piece_desc = None
    if serving_desc and serving_qty and serving_unit == base_unit:
        if any(tok in serving_desc.lower() for tok in PIECE_MODIFIERS):
            piece_weight = serving_qty
            piece_desc = serving_desc

    supported_units = _build_supported_units(
        base_unit=base_unit,
        serving_size=serving_qty if serving_unit == base_unit else None,
        serving_unit=serving_unit,
        piece_weight=piece_weight,
    )

    return {
        "food_id": f"off:{code}",
        "external_id": code,
        "source_food_id": code,
        "source": "openfoodfacts",
        "source_label": "OpenFoodFacts",
        "category": _clean_tag_text(raw.get("categories")) or "Packaged Product",
        "description": _clean_tag_text(raw.get("generic_name")),
        "ingredients_text": (raw.get("ingredients_text") or "").strip() or None,
        "allergens": [
            str(tag).split(":", 1)[-1].strip().lower()
            for tag in (raw.get("allergens_tags") or [])
            if tag
        ],
        "data_type": "Packaged Product",
        "name": name,
        "brand": brand,
        "base_quantity": base_quantity,
        "base_unit": base_unit,
        "serving_size": serving_qty if serving_unit == base_unit else None,
        "serving_unit": serving_unit if serving_unit == base_unit else None,
        "serving_description": serving_desc or (
            "1 serving" if base_unit == "serving" else f"{int(base_quantity)} {base_unit}"
        ),
        "piece_weight": piece_weight,
        "piece_unit": base_unit if piece_weight else None,
        "piece_description": piece_desc,
        "density_g_per_ml": None,
        "supported_units": supported_units,
        "calories": calories,
        "protein": protein,
        "carbohydrates": carbohydrates,
        "fat": fat,
        "fiber": fiber,
        "sugar": sugar,
        "saturated_fat": saturated_fat,
        "micronutrients": micros,
    }


def _relevance_score(item: Dict[str, Any], query_lower: str) -> tuple:
    """Rank exact/prefix matches and curated/whole-food entries ahead of noisy branded matches."""
    name_lower = (item.get("name") or "").strip().lower()
    exact = 0 if name_lower == query_lower else 1
    prefix = 0 if name_lower.startswith(query_lower) else 1
    word_prefix = 0 if any(tok.startswith(query_lower) for tok in re.split(r"[\s,()-]+", name_lower)) else 1
    is_curated = 0 if item.get("source") == "ifct" or str(item.get("food_id") or "").startswith(("ifct:", "usda:egg_", "usda:chicken_", "usda:banana_", "usda:apple_", "usda:potato_", "usda:oats_", "usda:almonds_")) else 1
    data_type = (item.get("data_type") or "").lower()
    is_whole_food = 0 if any(t in data_type for t in ("foundation", "sr legacy", "survey")) else 1
    has_calories = 0 if item.get("calories") is not None else 1
    return (exact, prefix, word_prefix, is_curated, is_whole_food, has_calories, len(name_lower))


class FoodSearchService:
    @staticmethod
    async def search_foods(
        query: str,
        source: Optional[str] = None,
        limit: int = 10,
        respect_profile: bool = False,
        dietary_preference: Optional[str] = None,
        allergies: Optional[List[str]] = None,
        restrictions: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        clean_q = (query or "").strip()
        if len(clean_q) < 2:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Please enter at least 2 characters to search foods.",
            )

        selected_source = (source or "all").strip().lower()
        want_ifct = selected_source in ("all", "ifct", "curated")
        want_usda = selected_source in ("all", "usda")
        want_off = selected_source in ("all", "openfoodfacts", "off")
        if not want_ifct and not want_usda and not want_off:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid food source filter. Use 'all', 'ifct', 'usda', or 'openfoodfacts'.",
            )

        usda_key = (os.getenv("USDA_API_KEY") or "").strip()
        max_total = max(4, min(limit, 25))
        per_source = max(8 if respect_profile else 6, min(max_total * (2 if respect_profile else 1), 16))
        results: List[Dict[str, Any]] = []
        source_status: Dict[str, Any] = {}

        if selected_source in ("all", "ifct", "curated", "usda"):
            curated_matches = search_curated_foods(
                clean_q,
                source_filter="ifct" if selected_source == "ifct" else selected_source,
                limit=per_source,
            )
            results.extend(curated_matches)
            if respect_profile or selected_source in ("all", "ifct", "curated"):
                seen_ids = {item["food_id"] for item in results}
                q_tokens = [t for t in clean_q.lower().split() if t]
                for ref_item in build_unified_food_catalog():
                    if ref_item["food_id"] in seen_ids:
                        continue
                    searchable = f"{ref_item.get('name', '').lower()} {ref_item.get('category', '').lower()} {ref_item.get('description', '').lower()}"
                    if all(tok in searchable for tok in q_tokens):
                        results.append(ref_item)
                        seen_ids.add(ref_item["food_id"])
            if results:
                source_status["composition_db"] = {
                    "status": "ok",
                    "count": len(results),
                    "message": f"Found {len(results)} verified IFCT/USDA items",
                }

        async with httpx.AsyncClient(timeout=10.0, headers=HTTP_HEADERS) as client:
            async def fetch_usda() -> List[Dict[str, Any]]:
                if not want_usda:
                    return []
                if not usda_key:
                    source_status["usda"] = {
                        "status": "unconfigured",
                        "count": 0,
                        "message": "USDA_API_KEY is not configured in Backend/.env.",
                    }
                    return []
                try:
                    resp = await client.post(
                        USDA_SEARCH_URL,
                        params={"api_key": usda_key},
                        json={
                            "query": clean_q,
                            "pageSize": per_source,
                            "dataType": [
                                "Foundation",
                                "SR Legacy",
                                "Survey (FNDDS)",
                                "Branded",
                            ],
                        },
                    )
                    if resp.status_code == 429:
                        source_status["usda"] = {
                            "status": "rate_limited",
                            "count": 0,
                            "message": "USDA API rate limit reached. Please retry shortly.",
                        }
                        return []
                    if resp.status_code >= 400:
                        source_status["usda"] = {
                            "status": "error",
                            "count": 0,
                            "message": f"USDA API returned status {resp.status_code}.",
                        }
                        return []
                    payload = resp.json()
                    usda_items = [
                        norm
                        for f in (payload.get("foods") or [])
                        if (norm := normalize_usda_food(f)) is not None
                    ]
                    source_status["usda"] = {
                        "status": "ok",
                        "count": len(usda_items),
                        "message": f"Found {len(usda_items)} items",
                    }
                    return usda_items
                except Exception as exc:
                    logger.warning(f"[FoodSearch] USDA request error: {exc}")
                    source_status["usda"] = {
                        "status": "error",
                        "count": 0,
                        "message": "Could not reach USDA FoodData Central API.",
                    }
                    return []

            async def fetch_off() -> List[Dict[str, Any]]:
                if not want_off:
                    return []
                try:
                    resp = await client.get(
                        OFF_SEARCH_URL,
                        params={
                            "q": clean_q,
                            "page_size": per_source,
                        },
                    )
                    if resp.status_code == 429:
                        source_status["openfoodfacts"] = {
                            "status": "rate_limited",
                            "count": 0,
                            "message": "OpenFoodFacts rate limit reached. Please retry shortly.",
                        }
                        return []
                    if resp.status_code >= 400:
                        source_status["openfoodfacts"] = {
                            "status": "error",
                            "count": 0,
                            "message": f"OpenFoodFacts returned status {resp.status_code}.",
                        }
                        return []
                    payload = resp.json()
                    off_items = [
                        norm
                        for hit in (payload.get("hits") or [])
                        if (norm := normalize_off_food(hit)) is not None
                    ]
                    source_status["openfoodfacts"] = {
                        "status": "ok",
                        "count": len(off_items),
                        "message": f"Found {len(off_items)} items",
                    }
                    return off_items
                except Exception as exc:
                    logger.warning(f"[FoodSearch] OpenFoodFacts request error: {exc}")
                    source_status["openfoodfacts"] = {
                        "status": "error",
                        "count": 0,
                        "message": "Could not reach OpenFoodFacts API.",
                    }
                    return []

            usda_items, off_items = await asyncio.gather(fetch_usda(), fetch_off())
            results.extend(usda_items)
            results.extend(off_items)

        # If every queried source errored with network/rate-limit failure and none succeeded
        active_statuses = [v.get("status") for v in source_status.values() if v.get("status") != "unconfigured"]
        if active_statuses and all(st in ("error", "rate_limited") for st in active_statuses) and not results:
            if "rate_limited" in active_statuses:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Food database rate limit reached. Please wait a moment and try again.",
                )
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="External food databases are temporarily unreachable. Please try again.",
            )

        q_lower = clean_q.lower()
        excluded_count = 0
        if respect_profile:
            catalog_tags = {f["food_id"]: f for f in build_unified_food_catalog()}
            compatible_results: List[Dict[str, Any]] = []
            for item in results:
                tag_ref = catalog_tags.get(item.get("food_id"))
                check_target = item
                if tag_ref and not item.get("diet_classes"):
                    check_target = {
                        **item,
                        "diet_classes": tag_ref.get("diet_classes") or [],
                        "allergens": tag_ref.get("allergens") or item.get("allergens") or [],
                        "restrictions": tag_ref.get("restrictions") or [],
                    }
                ok, _reason = is_food_compatible(
                    check_target,
                    dietary_preference=dietary_preference,
                    allergies=allergies,
                    restrictions=restrictions,
                )
                if ok:
                    compatible_results.append(item)
                else:
                    excluded_count += 1
            results = compatible_results

        results.sort(key=lambda item: _relevance_score(item, q_lower))
        results = results[:max_total]

        return {
            "query": clean_q,
            "source_filter": selected_source,
            "total_results": len(results),
            "results": results,
            "source_status": source_status,
            "profile_filtering": {
                "applied": bool(respect_profile),
                "excluded_count": excluded_count,
                "dietary_preference": dietary_preference if respect_profile else None,
            },
        }

    @staticmethod
    async def get_food_details(food_id: str) -> Dict[str, Any]:
        raw_id = (food_id or "").strip()
        if not raw_id:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Food ID is required.")

        curated_hit = get_curated_food_by_id(raw_id)
        if curated_hit:
            return curated_hit
        for ref_item in build_unified_food_catalog():
            if ref_item["food_id"].lower() == raw_id.lower():
                return ref_item

        if ":" in raw_id:
            prefix, external_id = raw_id.split(":", 1)
            source = prefix.strip().lower()
        else:
            external_id = raw_id
            # Standard barcodes >= 8 digits -> OpenFoodFacts unless explicitly usda
            source = "openfoodfacts" if len(external_id) >= 8 and external_id.isdigit() else "usda"

        if source in ("off", "openfoodfacts"):
            try:
                async with httpx.AsyncClient(timeout=12.0, headers=HTTP_HEADERS) as client:
                    resp = await client.get(OFF_PRODUCT_URL.format(barcode=external_id))
                    if resp.status_code == 404:
                        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Food item not found in OpenFoodFacts.")
                    if resp.status_code == 429:
                        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="OpenFoodFacts rate limit reached.")
                    if resp.status_code >= 400:
                        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Failed to fetch OpenFoodFacts product details.")
                    data = resp.json()
                    if data.get("status") == 0 or not data.get("product"):
                        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Food item not found in OpenFoodFacts.")
                    norm = normalize_off_food(data["product"])
                    if not norm:
                        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Product lacks usable nutritional data.")
                    return norm
            except HTTPException:
                raise
            except Exception as exc:
                logger.error(f"[FoodDetails] OpenFoodFacts error for {external_id}: {exc}")
                raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="OpenFoodFacts API is unreachable.")

        if source == "usda":
            usda_key = (os.getenv("USDA_API_KEY") or "").strip()
            if not usda_key:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="USDA_API_KEY is not configured in Backend/.env.",
                )
            try:
                async with httpx.AsyncClient(timeout=12.0, headers=HTTP_HEADERS) as client:
                    resp = await client.get(
                        USDA_DETAIL_URL.format(fdc_id=external_id),
                        params={"api_key": usda_key},
                    )
                    if resp.status_code == 404:
                        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Food item not found in USDA database.")
                    if resp.status_code == 429:
                        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="USDA API rate limit reached.")
                    if resp.status_code >= 400:
                        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Failed to fetch USDA food details.")
                    norm = normalize_usda_food(resp.json())
                    if not norm:
                        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Food record lacks usable nutritional data.")
                    return norm
            except HTTPException:
                raise
            except Exception as exc:
                logger.error(f"[FoodDetails] USDA error for {external_id}: {exc}")
                raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="USDA API is unreachable.")

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported food source prefix. Use 'usda:<id>' or 'off:<barcode>'.",
        )

