"""
Shared Portion, Unit Conversion, and Nutritional Summary Calculation Utility.

Supports:
- Macronutrients: Energy (kcal), Protein (g), Total Carbohydrates (g), Total Fat (g),
  Dietary Fiber (g), Total Sugar (g), Saturated Fat (g).
- Micronutrients (18): Calcium, Iron, Magnesium, Potassium, Sodium, Zinc, Phosphorus,
  Vitamin A, Vitamin B1 (Thiamine), Vitamin B2 (Riboflavin), Vitamin B3 (Niacin),
  Vitamin B6, Vitamin B12, Vitamin C, Vitamin D, Vitamin E, Vitamin K, Folate.

Rules:
- Avoids intermediate rounding; preserves exact unrounded intermediate math during scaling
  and daily aggregation, rounding only for storage/display precision (`round(..., 2)` or `3`).
- Distinguishes explicit `0.0` nutrients from unavailable (`None`) nutrients.
- Never silently treats millilitres (`ml`) as grams (`g`) unless the food record specifies an
  explicit `density_g_per_ml`.
"""

from typing import Any, Dict, List, Optional, Tuple

SUPPORTED_UNITS = ("g", "ml", "serving", "piece")

MACRO_SPECS: List[Tuple[str, str, str]] = [
    ("calories", "Calories", "kcal"),
    ("protein", "Protein", "g"),
    ("carbohydrates", "Total Carbohydrates", "g"),
    ("fat", "Total Fat", "g"),
    ("fiber", "Dietary Fiber", "g"),
    ("sugar", "Total Sugar", "g"),
    ("saturated_fat", "Saturated Fat", "g"),
]

TRACKED_MICRONUTRIENTS: List[Tuple[str, str, str]] = [
    ("calcium", "Calcium", "mg"),
    ("iron", "Iron", "mg"),
    ("magnesium", "Magnesium", "mg"),
    ("potassium", "Potassium", "mg"),
    ("sodium", "Sodium", "mg"),
    ("zinc", "Zinc", "mg"),
    ("phosphorus", "Phosphorus", "mg"),
    ("vitamin_a", "Vitamin A", "mcg"),
    ("vitamin_b1", "Vitamin B1 (Thiamine)", "mg"),
    ("vitamin_b2", "Vitamin B2 (Riboflavin)", "mg"),
    ("vitamin_b3", "Vitamin B3 (Niacin)", "mg"),
    ("vitamin_b6", "Vitamin B6", "mg"),
    ("vitamin_b12", "Vitamin B12", "mcg"),
    ("vitamin_c", "Vitamin C", "mg"),
    ("vitamin_d", "Vitamin D", "mcg"),
    ("vitamin_e", "Vitamin E", "mg"),
    ("vitamin_k", "Vitamin K", "mcg"),
    ("folate", "Folate", "mcg"),
]


def _round_display(value: float, decimals: int = 2) -> float:
    rounded = round(float(value), decimals)
    return 0.0 if rounded == -0.0 else rounded


def _to_optional_float(val: Any) -> Optional[float]:
    if val is None or val == "":
        return None
    try:
        num = float(val)
        return num if num >= 0 else None
    except (TypeError, ValueError):
        return None


def _norm_unit_token(u: str) -> str:
    clean = (u or "").strip().lower().replace("µ", "u").replace("μ", "u")
    return "mcg" if clean in ("ug", "mcg") else clean


def compute_scale_factor(
    consumed_quantity: float,
    consumed_unit: str,
    base_quantity: float,
    base_unit: str,
    serving_size: Optional[float] = None,
    serving_unit: Optional[str] = None,
    piece_weight: Optional[float] = None,
    piece_unit: Optional[str] = None,
    density_g_per_ml: Optional[float] = None,
) -> float:
    """
    Convert consumed quantity/unit into a multiplier against the food's reference basis.
    - Returns `0.0` cleanly when `consumed_quantity == 0`.
    - Uses `density_g_per_ml` ONLY when explicitly provided; otherwise rejects `ml <-> g`.
    """
    if consumed_quantity is None or float(consumed_quantity) < 0:
        raise ValueError("Consumed quantity must be non-negative.")
    if base_quantity is None or float(base_quantity) <= 0:
        raise ValueError("Food reference base quantity must be positive.")

    qty = float(consumed_quantity)
    if qty == 0.0:
        return 0.0

    unit = (consumed_unit or "").strip().lower()
    b_qty = float(base_quantity)
    b_unit = (base_unit or "g").strip().lower()

    if unit not in SUPPORTED_UNITS:
        raise ValueError(f"Unsupported quantity unit '{consumed_unit}'. Allowed: g, ml, serving, piece.")

    if unit == b_unit:
        return qty / b_qty

    density = _to_optional_float(density_g_per_ml)

    if unit == "serving":
        if serving_size and float(serving_size) > 0:
            s_unit = (serving_unit or b_unit).strip().lower()
            s_qty = float(serving_size)
            if s_unit == b_unit:
                return (qty * s_qty) / b_qty
            if s_unit == "ml" and b_unit == "g" and density and density > 0:
                return (qty * s_qty * density) / b_qty
            if s_unit == "g" and b_unit == "ml" and density and density > 0:
                return (qty * (s_qty / density)) / b_qty
        if b_unit == "serving":
            return qty / b_qty
        raise ValueError("Standard serving size in compatible units is unavailable for this food.")

    if unit == "piece":
        if piece_weight and float(piece_weight) > 0:
            p_unit = (piece_unit or b_unit).strip().lower()
            if p_unit == b_unit:
                return (qty * float(piece_weight)) / b_qty
        raise ValueError("Per-piece weight information is not available for this food item.")

    if unit == "g":
        if b_unit == "ml" and density and density > 0:
            return (qty / density) / b_qty
        if b_unit == "serving" and serving_size and float(serving_size) > 0 and (serving_unit or "").lower() == "g":
            return qty / float(serving_size)
        raise ValueError("Gram-based calculation is not supported when the food basis is in millilitres without density data.")

    if unit == "ml":
        if b_unit == "g" and density and density > 0:
            return (qty * density) / b_qty
        if b_unit == "serving" and serving_size and float(serving_size) > 0 and (serving_unit or "").lower() == "ml":
            return qty / float(serving_size)
        raise ValueError("Millilitre calculation is only available for liquid foods with a millilitre basis or verified density.")

    raise ValueError(f"Cannot convert '{unit}' to reference basis '{b_unit}'.")


def calculate_nutrients_for_portion(
    reference: Dict[str, Any],
    consumed_quantity: float,
    consumed_unit: str,
) -> Dict[str, Any]:
    """
    Scale all macronutrients and 18 micronutrients proportionally from a food's reference basis:
        Calculated Nutrient = (Reference Nutrient per base_quantity * Consumed Effective Quantity) / base_quantity
    Uses exact unrounded intermediate math and preserves `None` for unavailable nutrients.
    """
    factor = compute_scale_factor(
        consumed_quantity=consumed_quantity,
        consumed_unit=consumed_unit,
        base_quantity=reference.get("base_quantity", 100),
        base_unit=reference.get("base_unit", "g"),
        serving_size=reference.get("serving_size"),
        serving_unit=reference.get("serving_unit"),
        piece_weight=reference.get("piece_weight"),
        piece_unit=reference.get("piece_unit"),
        density_g_per_ml=reference.get("density_g_per_ml"),
    )

    def scale_macro(val: Any) -> Optional[float]:
        num = _to_optional_float(val)
        if num is None:
            return None
        # Keep 2 decimals so e.g. 2.7 * 1.5 = 4.05 and 0.3 * 1.5 = 0.45 stay exact
        return _round_display(num * factor, 2)

    calories = scale_macro(reference.get("calories"))
    protein = scale_macro(reference.get("protein"))
    carbohydrates = scale_macro(reference.get("carbohydrates"))
    fat = scale_macro(reference.get("fat") if reference.get("fat") is not None else reference.get("fats"))

    ref_micros = reference.get("micronutrients") or {}
    # Fiber can sit top-level on `reference` or inside `reference["micronutrients"]["fiber"]`
    fiber_raw = reference.get("fiber")
    if fiber_raw is None and isinstance(ref_micros.get("fiber"), (int, float, dict)):
        f_obj = ref_micros.get("fiber")
        fiber_raw = f_obj.get("amount") if isinstance(f_obj, dict) else f_obj

    fiber = scale_macro(fiber_raw)
    sugar = scale_macro(reference.get("sugar"))
    saturated_fat = scale_macro(reference.get("saturated_fat"))

    scaled_micros: Dict[str, Any] = {}
    for key, default_label, default_unit in TRACKED_MICRONUTRIENTS:
        raw_entry = ref_micros.get(key)
        if isinstance(raw_entry, dict):
            amt = _to_optional_float(raw_entry.get("amount"))
            unit = raw_entry.get("unit") or default_unit
            label = raw_entry.get("label") or default_label
        else:
            amt = _to_optional_float(raw_entry)
            unit = default_unit
            label = default_label

        if amt is not None:
            scaled_micros[key] = {
                "label": label,
                "amount": _round_display(amt * factor, 3),
                "unit": unit,
                "available": True,
            }
        else:
            scaled_micros[key] = {
                "label": label,
                "amount": None,
                "unit": unit,
                "available": False,
            }

    return {
        "scale_factor": _round_display(factor, 6),
        "calories": calories,
        "protein": protein,
        "carbohydrates": carbohydrates,
        "fat": fat,
        "fiber": fiber,
        "sugar": sugar,
        "saturated_fat": saturated_fat,
        "micronutrients": scaled_micros,
    }


def _extract_entry_macro(entry: Dict[str, Any], key: str) -> Optional[float]:
    if key == "fat":
        raw = entry.get("fat") if entry.get("fat") is not None else entry.get("fats")
        return _to_optional_float(raw)
    if key in ("calories", "protein", "carbohydrates"):
        return _to_optional_float(entry.get(key))
    # Extended macros (fiber, sugar, saturated_fat) may be top-level OR inside micronutrients JSONB
    if entry.get(key) is not None:
        return _to_optional_float(entry.get(key))
    micros = entry.get("micronutrients") or {}
    if isinstance(micros, dict) and key in micros:
        item = micros[key]
        if isinstance(item, dict):
            return _to_optional_float(item.get("amount"))
        return _to_optional_float(item)
    return None


def compute_daily_nutrition_summary(entries: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Aggregate daily macronutrient and micronutrient totals from food diary entries.
    Sums exact values without premature rounding and preserves `empty`/`complete`/`partial`/`unavailable`.
    """
    total_entries = len(entries)

    if total_entries == 0:
        return {
            "total_entries": 0,
            "calories": 0.0,
            "protein": 0.0,
            "carbohydrates": 0.0,
            "fat": 0.0,
            "fiber": 0.0,
            "sugar": 0.0,
            "saturated_fat": 0.0,
            "macros": {
                k: {
                    "label": label,
                    "total": 0.0 if k in ("calories", "protein", "carbohydrates", "fat") else None,
                    "unit": unit,
                    "available_entries": 0,
                    "missing_entries": 0,
                    "status": "empty",
                }
                for k, label, unit in MACRO_SPECS
            },
            "micronutrients": {
                key: {
                    "key": key,
                    "label": label,
                    "unit": unit,
                    "total": None,
                    "available_entries": 0,
                    "missing_entries": 0,
                    "status": "empty",
                }
                for key, label, unit in TRACKED_MICRONUTRIENTS
            },
        }

    macros_detail: Dict[str, Any] = {}
    simple_macros: Dict[str, Optional[float]] = {}

    for key, label, unit in MACRO_SPECS:
        running = 0.0
        avail = 0
        missing = 0
        for entry in entries:
            val = _extract_entry_macro(entry, key)
            if val is None:
                missing += 1
            else:
                running += val
                avail += 1

        if avail == 0:
            total_val = None
            st = "unavailable"
        elif missing == 0:
            total_val = _round_display(running, 2)
            st = "complete"
        else:
            total_val = _round_display(running, 2)
            st = "partial"

        simple_macros[key] = total_val if total_val is not None else 0.0
        macros_detail[key] = {
            "label": label,
            "total": total_val,
            "unit": unit,
            "available_entries": avail,
            "missing_entries": missing,
            "status": st,
        }

    micros_detail: Dict[str, Any] = {}
    for key, label, expected_unit in TRACKED_MICRONUTRIENTS:
        running = 0.0
        avail = 0
        missing = 0
        incompatible = 0

        for entry in entries:
            entry_micros = entry.get("micronutrients") or {}
            item = entry_micros.get(key) if isinstance(entry_micros, dict) else None
            if isinstance(item, dict):
                val = _to_optional_float(item.get("amount"))
                item_unit = (item.get("unit") or expected_unit).strip()
            else:
                val = _to_optional_float(item)
                item_unit = expected_unit

            if val is None:
                missing += 1
            elif _norm_unit_token(item_unit) != _norm_unit_token(expected_unit):
                incompatible += 1
                missing += 1
            else:
                running += val
                avail += 1

        if avail == 0:
            total_val = None
            st = "unavailable"
        elif missing == 0:
            total_val = _round_display(running, 2)
            st = "complete"
        else:
            total_val = _round_display(running, 2)
            st = "partial"

        micros_detail[key] = {
            "key": key,
            "label": label,
            "unit": expected_unit,
            "total": total_val,
            "available_entries": avail,
            "missing_entries": missing,
            "incompatible_units_skipped": incompatible,
            "status": st,
        }

    return {
        "total_entries": total_entries,
        "calories": simple_macros["calories"],
        "protein": simple_macros["protein"],
        "carbohydrates": simple_macros["carbohydrates"],
        "fat": simple_macros["fat"],
        "fiber": macros_detail["fiber"]["total"],
        "sugar": macros_detail["sugar"]["total"],
        "saturated_fat": macros_detail["saturated_fat"]["total"],
        "macros": macros_detail,
        "micronutrients": micros_detail,
    }
