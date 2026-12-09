"""
Symptom Assessment Service.

Handles saving, querying, and deleting user-specific symptom assessments
in `public.symptom_assessments` scoped strictly by `user_id = current_user.id`.
Avoids logging sensitive personal symptom details.
"""

import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from fastapi import HTTPException, status
from services.supabase_service import get_authed_supabase_client
from utils.auth_deps import AuthenticatedUser

logger = logging.getLogger("vitanex.symptoms")

EXTENDED_COLUMNS = (
    "assessment_date",
    "fatigue_responses",
    "hair_loss_responses",
    "skin_condition_responses",
    "muscle_weakness_responses",
    "mood_responses",
    "other_symptoms",
    "updated_at",
)


def _is_missing_extended_column_error(err_msg: str) -> bool:
    lower = err_msg.lower()
    return (
        "pgrst204" in lower
        or "42703" in lower
        or "schema cache" in lower
        or "does not exist" in lower
    ) and any(col in lower for col in EXTENDED_COLUMNS)


def _raise_common_db_error(err_msg: str, user_id: str, action: str) -> None:
    lower = err_msg.lower()
    if "pgrst301" in lower or "expected 3 parts in jwt" in lower or "jwt expired" in lower:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication session. Please sign in again.",
        )
    if "user_id" in lower and ("column" in lower or "schema cache" in lower or "does not exist" in lower):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Column 'user_id' missing on 'symptom_assessments' in Supabase Cloud.",
        )
    logger.error(f"[SymptomAssessment] {action} failed for user {user_id}.")


CATEGORY_BUCKET_MAP = (
    ("fatigue", "fatigue_responses"),
    ("hair_loss", "hair_loss_responses"),
    ("skin_condition", "skin_condition_responses"),
    ("muscle_weakness", "muscle_weakness_responses"),
    ("mood", "mood_responses"),
    ("other_symptoms", "other_symptoms"),
)


def _clean_bucket(bucket: Any) -> Dict[str, Any]:
    """Keep only genuinely answered entries; never store blank/null placeholders."""
    if not isinstance(bucket, dict):
        return {}
    cleaned: Dict[str, Any] = {}
    for k, v in bucket.items():
        if isinstance(v, list):
            items = [str(item).strip() for item in v if str(item).strip()]
            if items:
                cleaned[k] = items
        elif isinstance(v, str):
            text = v.strip()
            if text:
                cleaned[k] = text
        elif v is not None and v != "":
            cleaned[k] = v
    return cleaned


def _infer_legacy_categories(
    buckets: Dict[str, Dict[str, Any]], symptoms: List[Any]
) -> List[str]:
    inferred: List[str] = []
    seen = set()
    for cat_id, bucket_key in CATEGORY_BUCKET_MAP:
        if buckets.get(bucket_key):
            inferred.append(cat_id)
            seen.add(cat_id)
    for item in symptoms or []:
        if isinstance(item, dict):
            cat = item.get("category")
            if cat and cat not in seen:
                inferred.append(cat)
                seen.add(cat)
    return inferred


def _format_assessment(row: Dict[str, Any]) -> Dict[str, Any]:
    """
    Normalize a row from `public.symptom_assessments`, restoring structured category
    dictionaries, selected categories, and no-symptoms state cleanly without fabricating answers.
    """
    user_profile = dict(row.get("user_profile") or {})
    embedded = user_profile.get("structured_responses") if isinstance(user_profile.get("structured_responses"), dict) else {}

    fatigue = _clean_bucket(row.get("fatigue_responses") or embedded.get("fatigue_responses"))
    hair_loss = _clean_bucket(row.get("hair_loss_responses") or embedded.get("hair_loss_responses"))
    skin = _clean_bucket(row.get("skin_condition_responses") or embedded.get("skin_condition_responses"))
    muscle = _clean_bucket(row.get("muscle_weakness_responses") or embedded.get("muscle_weakness_responses"))
    mood = _clean_bucket(row.get("mood_responses") or embedded.get("mood_responses"))
    other = _clean_bucket(row.get("other_symptoms") or embedded.get("other_symptoms"))

    buckets = {
        "fatigue_responses": fatigue,
        "hair_loss_responses": hair_loss,
        "skin_condition_responses": skin,
        "muscle_weakness_responses": muscle,
        "mood_responses": mood,
        "other_symptoms": other,
    }
    symptoms = row.get("symptoms") or []

    if "selected_categories" in embedded and isinstance(embedded.get("selected_categories"), list):
        selected_categories = embedded["selected_categories"]
    else:
        selected_categories = _infer_legacy_categories(buckets, symptoms)

    if "no_symptoms_reported" in embedded:
        no_symptoms_reported = bool(embedded["no_symptoms_reported"])
    else:
        no_symptoms_reported = len(selected_categories) == 0 and len(symptoms) == 0

    created_at = row.get("created_at")
    assessment_date = (
        row.get("assessment_date")
        or embedded.get("assessment_date")
        or (str(created_at)[:10] if created_at else None)
    )

    # Clean internal embedding copy out of user_profile snapshot for UI
    clean_profile = {k: v for k, v in user_profile.items() if k != "structured_responses"}

    return {
        "id": row.get("id"),
        "user_id": row.get("user_id"),
        "assessment_date": assessment_date,
        "selected_categories": selected_categories,
        "no_symptoms_reported": no_symptoms_reported,
        "user_name": row.get("user_name"),
        "user_age": row.get("user_age"),
        "user_gender": row.get("user_gender"),
        "user_height": row.get("user_height"),
        "user_weight": row.get("user_weight"),
        "user_profile": clean_profile,
        "fatigue_responses": fatigue,
        "hair_loss_responses": hair_loss,
        "skin_condition_responses": skin,
        "muscle_weakness_responses": muscle,
        "mood_responses": mood,
        "other_symptoms": other,
        "symptoms": symptoms,
        "additional_notes": row.get("additional_notes") or "",
        "created_at": created_at,
        "updated_at": row.get("updated_at") or created_at,
    }


class SymptomService:
    @staticmethod
    def create_assessment(
        assessment_data: Dict[str, Any], user: AuthenticatedUser
    ) -> Dict[str, Any]:
        """
        Save a new symptom assessment into `public.symptom_assessments` owned strictly by `user.id`.
        Preserves all previous assessments (always inserts a new row).
        """
        supabase = get_authed_supabase_client(user.access_token)
        now_dt = datetime.now(timezone.utc)
        now_iso = now_dt.isoformat()
        assessment_date = assessment_data.get("assessment_date") or now_dt.date().isoformat()

        no_symptoms = bool(assessment_data.get("no_symptoms_reported"))
        raw_buckets = {
            "fatigue_responses": _clean_bucket(assessment_data.get("fatigue_responses")),
            "hair_loss_responses": _clean_bucket(assessment_data.get("hair_loss_responses")),
            "skin_condition_responses": _clean_bucket(assessment_data.get("skin_condition_responses")),
            "muscle_weakness_responses": _clean_bucket(assessment_data.get("muscle_weakness_responses")),
            "mood_responses": _clean_bucket(assessment_data.get("mood_responses")),
            "other_symptoms": _clean_bucket(assessment_data.get("other_symptoms")),
        }

        explicit_selected = assessment_data.get("selected_categories")
        raw_symptoms = assessment_data.get("symptoms") or []

        if no_symptoms:
            selected_categories: List[str] = []
        elif isinstance(explicit_selected, list) and len(explicit_selected) > 0:
            selected_categories = list(explicit_selected)
        else:
            selected_categories = _infer_legacy_categories(raw_buckets, raw_symptoms)

        selected_set = set(selected_categories)

        # Preserve answers ONLY for selected categories; never fabricate answers for unselected categories
        fatigue_resp = raw_buckets["fatigue_responses"] if "fatigue" in selected_set else {}
        hair_resp = raw_buckets["hair_loss_responses"] if "hair_loss" in selected_set else {}
        skin_resp = raw_buckets["skin_condition_responses"] if "skin_condition" in selected_set else {}
        muscle_resp = raw_buckets["muscle_weakness_responses"] if "muscle_weakness" in selected_set else {}
        mood_resp = raw_buckets["mood_responses"] if "mood" in selected_set else {}
        other_resp = raw_buckets["other_symptoms"] if "other_symptoms" in selected_set else {}

        filtered_symptoms = (
            []
            if no_symptoms
            else [
                s
                for s in raw_symptoms
                if not isinstance(s, dict)
                or not s.get("category")
                or s.get("category") in selected_set
            ]
        )

        base_profile = dict(assessment_data.get("user_profile") or {})
        structured_bundle = {
            "assessment_date": assessment_date,
            "selected_categories": selected_categories,
            "no_symptoms_reported": no_symptoms,
            "fatigue_responses": fatigue_resp,
            "hair_loss_responses": hair_resp,
            "skin_condition_responses": skin_resp,
            "muscle_weakness_responses": muscle_resp,
            "mood_responses": mood_resp,
            "other_symptoms": other_resp,
        }

        core_payload = {
            "user_id": user.id,
            "user_name": assessment_data.get("user_name") or user.full_name or user.email,
            "user_age": assessment_data.get("user_age"),
            "user_gender": assessment_data.get("user_gender"),
            "user_height": assessment_data.get("user_height"),
            "user_weight": assessment_data.get("user_weight"),
            "user_profile": {**base_profile, "structured_responses": structured_bundle},
            "symptoms": filtered_symptoms,
            "additional_notes": (assessment_data.get("additional_notes") or "").strip(),
            "created_at": now_iso,
        }

        full_payload = {
            **core_payload,
            "assessment_date": assessment_date,
            "fatigue_responses": fatigue_resp,
            "hair_loss_responses": hair_resp,
            "skin_condition_responses": skin_resp,
            "muscle_weakness_responses": muscle_resp,
            "mood_responses": mood_resp,
            "other_symptoms": other_resp,
            "updated_at": now_iso,
        }

        try:
            res = supabase.from_("symptom_assessments").insert([full_payload]).execute()
            if res.data and len(res.data) > 0:
                logger.info(f"[SymptomAssessment] Saved assessment record for user {user.id}.")
                return _format_assessment(res.data[0])
            return _format_assessment(full_payload)
        except Exception as exc:
            err_msg = str(exc)
            if _is_missing_extended_column_error(err_msg):
                logger.info(
                    f"[SymptomAssessment] Extended JSONB columns absent; storing structured responses inside existing columns for user {user.id}."
                )
                try:
                    res = supabase.from_("symptom_assessments").insert([core_payload]).execute()
                    if res.data and len(res.data) > 0:
                        formatted = _format_assessment(res.data[0])
                        formatted["schema_partial"] = True
                        return formatted
                except Exception as inner_exc:
                    _raise_common_db_error(str(inner_exc), user.id, "Fallback insert")
                    raise HTTPException(
                        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                        detail="Failed to save symptom assessment.",
                    )

            _raise_common_db_error(err_msg, user.id, "Insert")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to save symptom assessment.",
            )

    @staticmethod
    def get_assessments(user: AuthenticatedUser) -> List[Dict[str, Any]]:
        """List all symptom assessments owned strictly by `user.id`, newest first."""
        supabase = get_authed_supabase_client(user.access_token)

        try:
            res = (
                supabase.from_("symptom_assessments")
                .select("*")
                .eq("user_id", user.id)
                .order("created_at", desc=True)
                .execute()
            )
            return [_format_assessment(row) for row in (res.data or [])]
        except Exception as exc:
            err_msg = str(exc)
            _raise_common_db_error(err_msg, user.id, "Fetch list")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to retrieve symptom assessments.",
            )

    @staticmethod
    def get_assessment_by_id(
        assessment_id: str, user: AuthenticatedUser
    ) -> Optional[Dict[str, Any]]:
        """Fetch a specific symptom assessment owned by `user.id`."""
        supabase = get_authed_supabase_client(user.access_token)

        try:
            res = (
                supabase.from_("symptom_assessments")
                .select("*")
                .eq("id", assessment_id)
                .eq("user_id", user.id)
                .limit(1)
                .execute()
            )
            if res.data and len(res.data) > 0:
                return _format_assessment(res.data[0])
            return None
        except Exception as exc:
            _raise_common_db_error(str(exc), user.id, "Fetch single")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to retrieve symptom assessment.",
            )

    @staticmethod
    def delete_assessment(assessment_id: str, user: AuthenticatedUser) -> bool:
        """Delete a symptom assessment record owned by `user.id`."""
        supabase = get_authed_supabase_client(user.access_token)

        try:
            res = (
                supabase.from_("symptom_assessments")
                .delete()
                .eq("id", assessment_id)
                .eq("user_id", user.id)
                .execute()
            )
            if not res.data:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Symptom assessment not found or access denied.",
                )
            return True
        except HTTPException:
            raise
        except Exception as exc:
            _raise_common_db_error(str(exc), user.id, "Delete")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to delete symptom assessment.",
            )
