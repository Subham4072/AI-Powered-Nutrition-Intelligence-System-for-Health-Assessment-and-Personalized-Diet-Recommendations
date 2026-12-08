"""
User Health Profile Service.

Manages user-specific profiles stored in `public.profiles` in Supabase PostgreSQL.
Every operation strictly executes under the authenticated user's verified UUID and JWT,
with Row Level Security enforced by PostgreSQL (`auth.uid() = id`).

Zero hardcoded demonstration defaults are returned as real user data.
"""

import logging
from datetime import datetime, timezone
from typing import Dict, Any, Optional, List
from fastapi import HTTPException, status
from services.supabase_service import get_authed_supabase_client
from utils.auth_deps import AuthenticatedUser

logger = logging.getLogger("vitanex.health")

REQUIRED_ONBOARDING_FIELDS = (
    "full_name",
    "age",
    "gender",
    "height",
    "weight",
    "dietary_preference",
    "health_goal",
    "activity_level",
)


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
    allergies = row.get("allergies") or row.get("food_allergies") or []
    restrictions = (
        row.get("restrictions")
        or row.get("dietary_restrictions")
        or row.get("food_restrictions")
        or []
    )
    medical_conditions = row.get("medical_conditions") or []
    health_concerns = row.get("health_concerns") or []
    additional_info = row.get("additional_information") or row.get("additional_notes")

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
        "medical_conditions": medical_conditions,
        "health_concerns": health_concerns,
        "dietary_preference": row.get("dietary_preference"),
        "health_goal": row.get("health_goal"),
        "activity_level": row.get("activity_level"),
        "food_allergies": allergies,
        "allergies": allergies,
        "other_allergy": row.get("other_allergy"),
        "food_restrictions": restrictions,
        "dietary_restrictions": restrictions,
        "restrictions": restrictions,
        "other_restriction": row.get("other_restriction"),
        "additional_notes": additional_info,
        "additional_information": additional_info,
        "onboarding_completed": bool(row.get("onboarding_completed", False)),
        "profile_completed": bool(row.get("onboarding_completed", False)),
        "created_at": row.get("created_at"),
        "updated_at": row.get("updated_at"),
        **bmi_info,
    }


def _missing_fields_from_row(row: Optional[Dict[str, Any]]) -> List[str]:
    if not row:
        return list(REQUIRED_ONBOARDING_FIELDS)
    missing: List[str] = []
    for field in REQUIRED_ONBOARDING_FIELDS:
        val = row.get(field)
        if val is None or (isinstance(val, str) and not val.strip()):
            missing.append(field)
    return missing


def _is_missing_optional_health_column_error(err_msg: str) -> bool:
    lower = err_msg.lower()
    mentions_col = "medical_conditions" in lower or "health_concerns" in lower
    is_schema_err = (
        "pgrst204" in lower
        or "42703" in lower
        or "schema cache" in lower
        or "does not exist" in lower
    )
    return mentions_col and is_schema_err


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

            # User exists in auth.users but has not saved profile row yet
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
            if "PGRST205" in err_msg or ("profiles" in err_msg and "not find" in err_msg.lower()):
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Database table 'public.profiles' is missing in Supabase Cloud.",
                )
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to retrieve user health profile.",
            )

    @staticmethod
    def get_profile_status(user: AuthenticatedUser) -> Dict[str, Any]:
        """Return onboarding completion status and missing required fields for `user.id`."""
        supabase = get_authed_supabase_client(user.access_token)
        try:
            res = (
                supabase.from_("profiles")
                .select("*")
                .eq("id", user.id)
                .limit(1)
                .execute()
            )
            row = res.data[0] if res.data else None
            profile_exists = row is not None
            completed = bool(row.get("onboarding_completed", False)) if row else False
            missing_fields = _missing_fields_from_row(row)
            return {
                "user_id": user.id,
                "profile_exists": profile_exists,
                "onboarding_completed": completed,
                "profile_completed": completed,
                "missing_required_fields": missing_fields,
            }
        except Exception as exc:
            err_msg = str(exc)
            logger.error(f"[Profile] Status check failed for user {user.id}: {err_msg}")
            if "PGRST205" in err_msg or ("profiles" in err_msg and "not find" in err_msg.lower()):
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Database table 'public.profiles' is missing in Supabase Cloud.",
                )
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to check profile onboarding status.",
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

        # Normalize aliases cleanly
        incoming_allergies = normalized.get("food_allergies")
        if incoming_allergies is None:
            incoming_allergies = normalized.get("allergies")

        incoming_restrictions = normalized.get("food_restrictions")
        if incoming_restrictions is None:
            incoming_restrictions = normalized.get("dietary_restrictions")
        if incoming_restrictions is None:
            incoming_restrictions = normalized.get("restrictions")

        incoming_notes = normalized.get("additional_notes")
        if incoming_notes is None:
            incoming_notes = normalized.get("additional_information")

        medical_conditions = normalized.get("medical_conditions")
        if medical_conditions is None:
            medical_conditions = existing_row.get("medical_conditions") or []

        health_concerns = normalized.get("health_concerns")
        if health_concerns is None:
            health_concerns = existing_row.get("health_concerns") or []

        allergies = (
            incoming_allergies
            if incoming_allergies is not None
            else (existing_row.get("allergies") or [])
        )
        restrictions = (
            incoming_restrictions
            if incoming_restrictions is not None
            else (existing_row.get("restrictions") or [])
        )

        raw_dob = normalized.get("dob") if "dob" in normalized else existing_row.get("dob")
        clean_dob = raw_dob.strip() if isinstance(raw_dob, str) and raw_dob.strip() else None

        db_payload: Dict[str, Any] = {
            "id": user.id,
            "full_name": full_name.strip(),
            "age": normalized.get("age", existing_row.get("age")),
            "gender": normalized.get("gender", existing_row.get("gender")),
            "dob": clean_dob,
            "height": normalized.get("height", existing_row.get("height")),
            "height_unit": normalized.get("height_unit", existing_row.get("height_unit") or "cm"),
            "weight": normalized.get("weight", existing_row.get("weight")),
            "weight_unit": normalized.get("weight_unit", existing_row.get("weight_unit") or "kg"),
            "medical_conditions": medical_conditions,
            "health_concerns": health_concerns,
            "dietary_preference": normalized.get(
                "dietary_preference", existing_row.get("dietary_preference")
            ),
            "health_goal": normalized.get("health_goal", existing_row.get("health_goal")),
            "activity_level": normalized.get("activity_level", existing_row.get("activity_level")),
            "allergies": allergies,
            "other_allergy": normalized.get("other_allergy", existing_row.get("other_allergy")),
            "restrictions": restrictions,
            "other_restriction": normalized.get(
                "other_restriction", existing_row.get("other_restriction")
            ),
            "additional_information": (
                incoming_notes.strip() if isinstance(incoming_notes, str) else (
                    incoming_notes if "additional_notes" in normalized or "additional_information" in normalized
                    else existing_row.get("additional_information")
                )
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
            err_msg = str(exc)
            if _is_missing_optional_health_column_error(err_msg):
                # Allow saving if medical_conditions & health_concerns are empty; refuse if non-empty
                if not medical_conditions and not health_concerns:
                    fallback_payload = dict(db_payload)
                    fallback_payload.pop("medical_conditions", None)
                    fallback_payload.pop("health_concerns", None)
                    try:
                        res = (
                            supabase.from_("profiles")
                            .upsert(fallback_payload, on_conflict="id")
                            .execute()
                        )
                        if res.data and len(res.data) > 0:
                            return format_profile_response(res.data[0], user)
                        return format_profile_response(fallback_payload, user)
                    except Exception as inner_exc:
                        logger.error(f"[Profile] Fallback save failed for user {user.id}: {inner_exc}")
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail=(
                        "Columns 'medical_conditions' / 'health_concerns' are not yet added to 'public.profiles' "
                        "in Supabase. Please run the ALTER TABLE SQL in Supabase SQL Editor."
                    ),
                )

            logger.error(f"[Profile] Failed to save profile for user {user.id}: {err_msg}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to save user health profile to database.",
            )
