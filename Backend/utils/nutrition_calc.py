"""
Shared Portion, Unit Conversion, and Nutritional Summary Calculation Utility.

Used consistently across:
- External food lookup & preview scaling
- Food diary entry creation and quantity editing
- Daily Food Diary totals
- Dashboard nutritional summaries

Never fabricates zero for missing/unavailable micronutrients (`None`).
Tracks complete vs. partial availability and validates unit compatibility.
"""

from typing import Any, Dict, List, Optional, Tuple

SUPPORTED_UNITS = ("g", "ml", "serving", "piece")

TRACKED_MICRONUTRIENTS: List[Tuple[str, str, str]] = [
    ("vitamin_a", "Vitamin A", "mcg"),
    ("vitamin_c", "Vitamin C", "mg"),
    ("vitamin_d", "Vitamin D", "mcg"),
    ("vitamin_b12", "Vitamin B12", "mcg"),
    ("iron", "Iron", "mg"),
    ("calcium", "Calcium", "mg"),
    ("potassium", "Potassium", "mg"),
    ("fiber", "Dietary Fiber", "g"),
    ("sodium", "Sodium", "mg"),
]


def _round_nutrient(value: float, decimals: int = 1) -> float:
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


def compute_scale_factor(
    consumed_quantity: float,
    consumed_unit: str,
    base_quantity: float,
    base_unit: str,
    serving_size: Optional[float] = None,
    serving_unit: Optional[str] = None,
    piece_weight: Optional[float] = None,
    piece_unit: Optional[str] = None,
) -> float:
    """
    Convert consumed quantity/unit into a multiplier against the food's reference basis.
    Raises ValueError on incompatible unit conversions (e.g., ml on gram-only solid foods).
    """
    if consumed_quantity is None or float(consumed_quantity) <= 0:
        raise ValueError("Consumed quantity must be greater than zero.")
    if base_quantity is None or float(base_quantity) <= 0:
        raise ValueError("Food reference base quantity must be positive.")

    qty = float(consumed_quantity)
    unit = (consumed_unit or "").strip().lower()
    b_qty = float(base_quantity)
    b_unit = (base_unit or "g").strip().lower()

    if unit not in SUPPORTED_UNITS:
        raise ValueError(f"Unsupported quantity unit '{consumed_unit}'. Allowed: g, ml, serving, piece.")

    if unit == b_unit:
        return qty / b_qty

    if unit == "serving":
        if serving_size and float(serving_size) > 0:
            s_unit = (serving_unit or b_unit).strip().lower()
            if s_unit == b_unit:
                return (qty * float(serving_size)) / b_qty
        if b_unit == "serving":
            return qty / b_qty
        raise ValueError("Standard serving size in reference units is unavailable for this food.")

    if unit == "piece":
        if piece_weight and float(piece_weight) > 0:
            p_unit = (piece_unit or b_unit).strip().lower()
            if p_unit == b_unit:
                return (qty * float(piece_weight)) / b_qty
        raise ValueError("Per-piece weight information is not available for this food item.")

    if unit == "g":
        if b_unit == "serving" and serving_size and float(serving_size) > 0 and (serving_unit or "").lower() == "g":
            return qty / float(serving_size)
        raise ValueError("Gram-based calculation is not supported when the food basis is in millilitres without weight data.")

    if unit == "ml":
        if b_unit == "serving" and serving_size and float(serving_size) > 0 and (serving_unit or "").lower() == "ml":
            return qty / float(serving_size)
        raise ValueError("Millilitre calculation is only available for liquid foods with a millilitre nutrition basis.")

    raise ValueError(f"Cannot convert '{unit}' to reference basis '{b_unit}'.")


def calculate_nutrients_for_portion(
    reference: Dict[str, Any],
    consumed_quantity: float,
    consumed_unit: str,
) -> Dict[str, Any]:
    """
    Scale macronutrients and micronutrients proportionally from a food's reference basis.
    Preserves `None` (unavailable) instead of fabricating 0.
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
    )

    def scale_macro(val: Any) -> Optional[float]:
        num = _to_optional_float(val)
        return _round_nutrient(num * factor, 1) if num is not None else None

    calories = scale_macro(reference.get("calories"))
    protein = scale_macro(reference.get("protein"))
    carbohydrates = scale_macro(reference.get("carbohydrates"))
    fat = scale_macro(reference.get("fat"))

    ref_micros = reference.get("micronutrients") or {}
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
            decimals = 2 if unit == "mcg" else 1
            scaled_micros[key] = {
                "label": label,
                "amount": _round_nutrient(amt * factor, decimals),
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
        "scale_factor": round(factor, 4),
        "calories": calories,
        "protein": protein,
        "carbohydrates": carbohydrates,
        "fat": fat,
        "micronutrients": scaled_micros,
    }


def compute_daily_nutrition_summary(entries: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Aggregate daily macronutrient and micronutrient totals from food diary entries.
    Distinguishes complete totals, partial totals (some entries missing nutrient),
    and unavailable nutrients without treating missing values as confirmed zero.
    """
    total_entries = len(entries)
    macro_keys = ("calories", "protein", "carbohydrates", "fat")

    if total_entries == 0:
        return {
            "total_entries": 0,
            "calories": 0.0,
            "protein": 0.0,
            "carbohydrates": 0.0,
            "fat": 0.0,
            "macros": {
                k: {
                    "total": 0.0,
                    "unit": "kcal" if k == "calories" else "g",
                    "available_entries": 0,
                    "missing_entries": 0,
                    "status": "empty",
                }
                for k in macro_keys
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

    for key in macro_keys:
        unit = "kcal" if key == "calories" else "g"
        running = 0.0
        avail = 0
        missing = 0
        for entry in entries:
            raw = entry.get(key)
            if raw is None and key == "fat":
                raw = entry.get("fats")
            val = _to_optional_float(raw)
            if val is None:
                missing += 1
            else:
                running += val
                avail += 1

        if avail == 0:
            total_val = None
            st = "unavailable"
        elif missing == 0:
            total_val = _round_nutrient(running, 1)
            st = "complete"
        else:
            total_val = _round_nutrient(running, 1)
            st = "partial"

        simple_macros[key] = total_val if total_val is not None else 0.0
        macros_detail[key] = {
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
            # Skip internal _reference block if stored inside JSONB
            item = entry_micros.get(key) if isinstance(entry_micros, dict) else None
            if isinstance(item, dict):
                val = _to_optional_float(item.get("amount"))
                item_unit = (item.get("unit") or expected_unit).strip()
            else:
                val = _to_optional_float(item)
                item_unit = expected_unit

            if val is None:
                missing += 1
            elif item_unit.lower() != expected_unit.lower():
                incompatible += 1
                missing += 1
            else:
                running += val
                avail += 1

        if avail == 0:
            total_val = None
            st = "unavailable"
        elif missing == 0:
            total_val = _round_nutrient(running, 2 if expected_unit == "mcg" else 1)
            st = "complete"
        else:
            total_val = _round_nutrient(running, 2 if expected_unit == "mcg" else 1)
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
        "macros": macros_detail,
        "micronutrients": micros_detail,
    }

