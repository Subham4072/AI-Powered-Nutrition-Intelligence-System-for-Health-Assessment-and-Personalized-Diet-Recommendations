"""
User Health Profile Service.

Manages user-specific profiles stored in `public.profiles` in Supabase PostgreSQL.
Every operation strictly executes under the authenticated user's verified UUID and JWT,
with Row Level Security enforced by PostgreSQL (`auth.uid() = id`).

Zero hardcoded demonstration defaults are returned as real user data.
"""

import logging
from datetime import datetime, timezone
from typing import Dict, Any, Optional
from fastapi import HTTPException, status
from services.supabase_service import get_authed_supabase_client
from utils.auth_deps import AuthenticatedUser

logger = logging.getLogger("vitanex.health")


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
    if not height_cm or not weight_kg or float(height_cm) <= 0 or float(weight_kg) <= 0:
        return {"bmi": None, "bmi_category": None}

    h_m = float(height_cm) / 100.0
    bmi = round(float(weight_kg) / (h_m * h_m), 1)

    if bmi < 18.5:
        category = "Underweight"
    elif bmi < 24.9:
        category = "Normal Weight"
    elif bmi < 29.9:
        category = "Overweight"
    else:
        category = "Obese"

    return {"bmi": bmi, "bmi_category": category}


def format_profile_response(row: Dict[str, Any], user: AuthenticatedUser) -> Dict[str, Any]:
    """Normalize `public.profiles` row for API consumers."""
    bmi_info = compute_bmi(row.get("height"), row.get("weight"))
    return {
        "id": row.get("id") or user.id,
        "user_id": row.get("id") or user.id,
        "email": user.email,
        "name": row.get("full_name") or user.full_name or "",
        "full_name": row.get("full_name") or user.full_name or "",
        "age": row.get("age"),
        "gender": row.get("gender"),
        "dob": row.get("dob"),
        "height": float(row["height"]) if row.get("height") is not None else None,
        "height_unit": row.get("height_unit") or "cm",
        "weight": float(row["weight"]) if row.get("weight") is not None else None,
        "weight_unit": row.get("weight_unit") or "kg",
        "dietary_preference": row.get("dietary_preference"),
        "health_goal": row.get("health_goal"),
        "activity_level": row.get("activity_level"),
        "food_allergies": row.get("allergies") or [],
        "allergies": row.get("allergies") or [],
        "other_allergy": row.get("other_allergy"),
        "food_restrictions": row.get("restrictions") or row.get("food_restrictions") or [],
        "restrictions": row.get("restrictions") or row.get("food_restrictions") or [],
        "other_restriction": row.get("other_restriction"),
        "additional_notes": row.get("additional_information"),
        "additional_information": row.get("additional_information"),
        "onboarding_completed": bool(row.get("onboarding_completed", False)),
        "profile_completed": bool(row.get("onboarding_completed", False)),
        "created_at": row.get("created_at"),
        "updated_at": row.get("updated_at"),
        **bmi_info,
    }


class HealthService:
    @staticmethod
    def get_profile(user: AuthenticatedUser) -> Dict[str, Any]:
        """Fetch authenticated user's profile from `public.profiles`."""
        supabase = get_authed_supabase_client(user.access_token)

        try:
            res = (
                supabase.from_("profiles")
                .select("*")
                .eq("id", user.id)
                .limit(1)
                .execute()
            )
            if res.data and len(res.data) > 0:
                return format_profile_response(res.data[0], user)

            # User exists in auth.users but has not completed profile row yet
            return format_profile_response(
                {
                    "id": user.id,
                    "full_name": user.full_name,
                    "onboarding_completed": False,
                },
                user,
            )
        except Exception as exc:
            err_msg = str(exc)
            logger.error(f"[Profile] Failed to query 'profiles' for user {user.id}: {err_msg}")
            if "PGRST205" in err_msg or "profiles" in err_msg and "not find" in err_msg.lower():
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Database table 'public.profiles' is missing in Supabase Cloud.",
                )
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to retrieve user health profile.",
            )

    @staticmethod
    def save_profile(
        profile_data: Dict[str, Any],
        user: AuthenticatedUser,
        mark_completed: bool = True,
    ) -> Dict[str, Any]:
        """
        Create or update authenticated user's profile in `public.profiles`.
        Always derives `id` strictly from `user.id` (verified JWT UUID).
        """
        supabase = get_authed_supabase_client(user.access_token)

        # Fetch existing row first so partial updates preserve existing columns
        existing_row: Dict[str, Any] = {}
        try:
            res_existing = (
                supabase.from_("profiles")
                .select("*")
                .eq("id", user.id)
                .limit(1)
                .execute()
            )
            if res_existing.data and len(res_existing.data) > 0:
                existing_row = res_existing.data[0]
        except Exception as exc:
            err_msg = str(exc)
            if "PGRST205" in err_msg or "not find" in err_msg.lower():
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Database table 'public.profiles' is missing in Supabase Cloud.",
                )

        normalized = normalize_measurements(profile_data)
        now_iso = datetime.now(timezone.utc).isoformat()

        # Resolve values preferring incoming fields, then existing DB fields
        full_name = (
            normalized.get("name")
            or normalized.get("full_name")
            or existing_row.get("full_name")
            or user.full_name
            or "User"
        )

        db_payload: Dict[str, Any] = {
            "id": user.id,
            "full_name": full_name.strip(),
            "age": normalized.get("age", existing_row.get("age")),
            "gender": normalized.get("gender", existing_row.get("gender")),
            "dob": normalized.get("dob", existing_row.get("dob")),
            "height": normalized.get("height", existing_row.get("height")),
            "height_unit": normalized.get("height_unit", existing_row.get("height_unit") or "cm"),
            "weight": normalized.get("weight", existing_row.get("weight")),
            "weight_unit": normalized.get("weight_unit", existing_row.get("weight_unit") or "kg"),
            "dietary_preference": normalized.get(
                "dietary_preference", existing_row.get("dietary_preference")
            ),
            "health_goal": normalized.get("health_goal", existing_row.get("health_goal")),
            "activity_level": normalized.get("activity_level", existing_row.get("activity_level")),
            "allergies": normalized.get(
                "food_allergies",
                normalized.get("allergies", existing_row.get("allergies") or []),
            ),
            "other_allergy": normalized.get("other_allergy", existing_row.get("other_allergy")),
            "restrictions": normalized.get(
                "food_restrictions",
                normalized.get("restrictions", existing_row.get("restrictions") or []),
            ),
            "other_restriction": normalized.get(
                "other_restriction", existing_row.get("other_restriction")
            ),
            "additional_information": normalized.get(
                "additional_notes",
                normalized.get("additional_information", existing_row.get("additional_information")),
            ),
            "onboarding_completed": bool(
                normalized.get(
                    "profile_completed",
                    normalized.get("onboarding_completed", mark_completed),
                )
            ),
            "updated_at": now_iso,
        }

        try:
            res = (
                supabase.from_("profiles")
                .upsert(db_payload, on_conflict="id")
                .execute()
            )
            if res.data and len(res.data) > 0:
                return format_profile_response(res.data[0], user)
            return format_profile_response(db_payload, user)
        except Exception as exc:
            logger.error(f"[Profile] Failed to save profile for user {user.id}: {exc}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to save user health profile to database.",
            )
