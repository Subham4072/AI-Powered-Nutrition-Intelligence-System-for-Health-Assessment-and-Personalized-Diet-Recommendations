"""
Health Profile Service.
Handles business logic, unit normalization, BMI calculation, and Supabase persistence
for health profile and onboarding data.

NOTE:
- Until user authentication is implemented, profiles are scoped using the
  configurable demonstration profile identifier (DEMO_USER_ID).
- If the optional `public.health_profiles` table has not yet been created in Supabase,
  operations fall back cleanly to an in-memory session profile while reporting
  `persisted_to_db: False` so the UI never fakes database persistence.
"""

import logging
from datetime import datetime, timezone
from typing import Dict, Any, Optional
from services.supabase_service import get_supabase_client, get_demo_user_id

logger = logging.getLogger("vitanex.health")

DEFAULT_PROFILE = {
    "name": "Subham",
    "age": 20,
    "gender": "Male",
    "height": 170.0,
    "height_unit": "cm",
    "weight": 68.0,
    "weight_unit": "kg",
    "dietary_preference": "Non-Vegetarian",
    "health_goal": "Maintain Muscle",
    "activity_level": "Moderately Active",
    "food_allergies": [],
    "food_restrictions": [],
    "profile_completed": False,
}

# In-memory prototype session store used only when public.health_profiles is not yet provisioned
_SESSION_PROFILE_CACHE: Dict[str, Dict[str, Any]] = {}


def normalize_measurements(data: Dict[str, Any]) -> Dict[str, Any]:
    """Convert height (ft -> cm) and weight (lbs -> kg) into standard metric units."""
    normalized = dict(data)

    height_val = normalized.get("height")
    height_unit = (normalized.get("height_unit") or "cm").lower()
    if height_val is not None:
        if height_unit == "ft":
            normalized["height"] = round(float(height_val) * 30.48, 1)
        else:
            normalized["height"] = round(float(height_val), 1)

    weight_val = normalized.get("weight")
    weight_unit = (normalized.get("weight_unit") or "kg").lower()
    if weight_val is not None:
        if weight_unit == "lbs":
            normalized["weight"] = round(float(weight_val) * 0.453592, 1)
        else:
            normalized["weight"] = round(float(weight_val), 1)

    return normalized


def compute_bmi(height_cm: Optional[float], weight_kg: Optional[float]) -> Dict[str, Any]:
    """Calculate BMI and category from height in cm and weight in kg."""
    if not height_cm or not weight_kg or height_cm <= 0 or weight_kg <= 0:
        return {"bmi": None, "bmi_category": "Unknown"}

    h_m = height_cm / 100.0
    bmi = round(weight_kg / (h_m * h_m), 1)

    if bmi < 18.5:
        category = "Underweight"
    elif bmi < 24.9:
        category = "Normal Weight"
    elif bmi < 29.9:
        category = "Overweight"
    else:
        category = "Obese"

    return {"bmi": bmi, "bmi_category": category}


class HealthService:
    @staticmethod
    def get_profile(user_id: Optional[str] = None) -> Dict[str, Any]:
        """Fetch profile from Supabase, session cache, or demonstration defaults."""
        uid = user_id or get_demo_user_id()
        supabase = get_supabase_client()

        if supabase:
            try:
                res = (
                    supabase.from_("health_profiles")
                    .select("*")
                    .eq("demo_user_id", uid)
                    .order("updated_at", desc=True)
                    .limit(1)
                    .execute()
                )
                if res.data and len(res.data) > 0:
                    record = res.data[0]
                    record.update(compute_bmi(record.get("height"), record.get("weight")))
                    record["persisted_to_db"] = True
                    return record
            except Exception as exc:
                logger.warning(
                    f"[HealthProfile] Could not query 'health_profiles' table ({exc}). "
                    f"Checking prototype session cache / defaults."
                )

        if uid in _SESSION_PROFILE_CACHE:
            cached = dict(_SESSION_PROFILE_CACHE[uid])
            cached.update(compute_bmi(cached.get("height"), cached.get("weight")))
            return cached

        # Fallback to demonstration defaults
        profile = dict(DEFAULT_PROFILE)
        profile["demo_user_id"] = uid
        profile["persisted_to_db"] = False
        profile.update(compute_bmi(profile.get("height"), profile.get("weight")))
        return profile

    @staticmethod
    def save_profile(profile_data: Dict[str, Any], user_id: Optional[str] = None) -> Dict[str, Any]:
        """Validate, normalize units, compute BMI, and store health profile via Supabase."""
        uid = user_id or get_demo_user_id()
        supabase = get_supabase_client()

        # Merge with existing cached/default values for partial updates (PUT)
        existing = _SESSION_PROFILE_CACHE.get(uid, dict(DEFAULT_PROFILE))
        merged = {**existing, **profile_data}
        normalized = normalize_measurements(merged)

        now_iso = datetime.now(timezone.utc).isoformat()
        normalized["demo_user_id"] = uid
        normalized["updated_at"] = now_iso
        if not normalized.get("created_at"):
            normalized["created_at"] = now_iso

        bmi_info = compute_bmi(normalized.get("height"), normalized.get("weight"))

        # Core columns compatible with public.health_profiles SQL migration
        db_payload = {
            "demo_user_id": uid,
            "name": normalized.get("name"),
            "age": normalized.get("age"),
            "gender": normalized.get("gender"),
            "height": normalized.get("height"),
            "weight": normalized.get("weight"),
            "dietary_preference": normalized.get("dietary_preference"),
            "health_goal": normalized.get("health_goal"),
            "activity_level": normalized.get("activity_level"),
            "updated_at": now_iso,
        }

        # Extended onboarding attributes if table supports them
        extended_fields = {
            "dob": normalized.get("dob"),
            "height_unit": normalized.get("height_unit", "cm"),
            "weight_unit": normalized.get("weight_unit", "kg"),
            "food_allergies": normalized.get("food_allergies", []),
            "other_allergy": normalized.get("other_allergy"),
            "food_restrictions": normalized.get("food_restrictions", []),
            "other_restriction": normalized.get("other_restriction"),
            "additional_notes": normalized.get("additional_notes"),
            "profile_completed": normalized.get("profile_completed", True),
        }

        persisted_to_db = False
        if supabase:
            try:
                existing_rows = (
                    supabase.from_("health_profiles")
                    .select("id")
                    .eq("demo_user_id", uid)
                    .limit(1)
                    .execute()
                )
                full_payload = {**db_payload, **extended_fields}
                if existing_rows.data and len(existing_rows.data) > 0:
                    row_id = existing_rows.data[0]["id"]
                    res = (
                        supabase.from_("health_profiles")
                        .update(full_payload)
                        .eq("id", row_id)
                        .execute()
                    )
                else:
                    res = supabase.from_("health_profiles").insert([full_payload]).execute()

                if res.data and len(res.data) > 0:
                    saved = res.data[0]
                    saved.update(bmi_info)
                    saved["persisted_to_db"] = True
                    _SESSION_PROFILE_CACHE[uid] = saved
                    return saved
            except Exception as exc:
                logger.warning(
                    f"[HealthProfile] Supabase write unavailable or schema mismatch ({exc}). "
                    f"Retaining validated profile in session cache."
                )

        # Fallback session state (explicitly marked persisted_to_db=False)
        result = {**normalized, **bmi_info, "id": f"hp_{uid}", "persisted_to_db": persisted_to_db}
        _SESSION_PROFILE_CACHE[uid] = result
        return result
