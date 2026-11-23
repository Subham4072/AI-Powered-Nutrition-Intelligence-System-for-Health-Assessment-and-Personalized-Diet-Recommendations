"""
Health Profile Service.
Handles business logic and Supabase persistence for health profile data.
Falls back to demonstration defaults if Supabase table is not yet configured.
"""

import logging
from typing import Dict, Any, Optional
from services.supabase_service import get_supabase_client, get_demo_user_id

logger = logging.getLogger("vitanex.health")

DEFAULT_PROFILE = {
    "name": "Subham",
    "age": 21,
    "gender": "Male",
    "height": 175.0,
    "weight": 68.0,
    "dietary_preference": "Non-Vegetarian",
    "health_goal": "Maintain Fitness",
    "activity_level": "Moderate",
}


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
        """Fetch profile from Supabase or return demonstration defaults."""
        uid = user_id or get_demo_user_id()
        supabase = get_supabase_client()

        if supabase:
            try:
                res = (
                    supabase.from_("health_profiles")
                    .select("*")
                    .eq("demo_user_id", uid)
                    .order("created_at", desc=True)
                    .limit(1)
                    .execute()
                )
                if res.data and len(res.data) > 0:
                    record = res.data[0]
                    bmi_info = compute_bmi(record.get("height"), record.get("weight"))
                    record.update(bmi_info)
                    return record
            except Exception as exc:
                logger.warning(
                    f"[HealthProfile] Could not query 'health_profiles' table ({exc}). "
                    f"Returning demonstration defaults."
                )

        # Fallback to demo profile with computed BMI
        profile = dict(DEFAULT_PROFILE)
        profile["demo_user_id"] = uid
        profile.update(compute_bmi(profile.get("height"), profile.get("weight")))
        return profile

    @staticmethod
    def save_profile(profile_data: Dict[str, Any], user_id: Optional[str] = None) -> Dict[str, Any]:
        """Save or update health profile in Supabase."""
        uid = user_id or get_demo_user_id()
        supabase = get_supabase_client()

        payload = dict(profile_data)
        payload["demo_user_id"] = uid
        bmi_info = compute_bmi(payload.get("height"), payload.get("weight"))
        payload.update(bmi_info)

        if supabase:
            try:
                # Try inserting or updating
                res = supabase.from_("health_profiles").upsert(payload).execute()
                if res.data and len(res.data) > 0:
                    return res.data[0]
            except Exception as exc:
                logger.warning(
                    f"[HealthProfile] Database write failed ({exc}). Returning locally processed record."
                )

        # In prototype mode without DB table configured yet
        payload["id"] = f"hp_{uid}"
        return payload

