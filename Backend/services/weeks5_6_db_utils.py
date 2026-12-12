"""
Shared Database Error & Payload Utilities for Weeks 5-6 Services.

Maps PostgREST / Supabase errors cleanly without hiding missing-table conditions
or introducing local database fallbacks.
"""

from __future__ import annotations

import logging
from fastapi import HTTPException, status

logger = logging.getLogger("vitanex.weeks5_6")


def raise_weeks5_6_db_error(
    exc: Exception,
    table_name: str,
    user_id: str,
    action: str,
) -> None:
    msg = str(exc)
    lower = msg.lower()

    if "pgrst301" in lower or "expected 3 parts in jwt" in lower or "jwt expired" in lower:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication session. Please sign in again.",
        )

    if (
        "pgrst204" in lower
        or "42703" in lower
        or (
            "column" in lower
            and any(
                col in lower
                for col in (
                    "is_active",
                    "activation_start_date",
                    "activated_at",
                    "deactivated_at",
                    "user_timezone",
                    "planned_occurrence_id",
                    "source_meal_plan_id",
                )
            )
        )
    ):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Database columns required for 7-Day Meal Plan Synchronization are not yet created in Supabase Cloud. "
                "Please execute `Backend/ml_engine/meal_plan_sync_additive.sql` in Supabase Dashboard -> SQL Editor."
            ),
        )

    if (
        "pgrst205" in lower
        or "42p01" in lower
        or (table_name in lower and "column" not in lower and ("not find" in lower or "does not exist" in lower))
    ):
        migration_file = (
            "Backend/ml_engine/meal_plan_sync_additive.sql"
            if table_name == "meal_plan_occurrences"
            else "Backend/ml_engine/weeks5_6_schema_additive.sql"
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                f"Database table 'public.{table_name}' has not been created yet in Supabase Cloud. "
                f"Please execute `{migration_file}` in Supabase Dashboard -> SQL Editor."
            ),
        )

    if "22p02" in lower or "invalid input syntax for type uuid" in lower:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid UUID identifier supplied.",
        )

    if "42501" in lower or "row-level security" in lower:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied by Supabase Row Level Security policy.",
        )

    if "23503" in lower or "foreign key" in lower:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Referenced record does not exist or belongs to another user.",
        )

    if "23505" in lower or "duplicate key" in lower or "unique constraint" in lower:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A conflicting record already exists (e.g., baseline snapshot already recorded).",
        )

    logger.error(f"[Weeks5-6:{table_name}] {action} failed for user {user_id}: {msg}")
    raise HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail=f"Failed to {action} record in '{table_name}'.",
    )

