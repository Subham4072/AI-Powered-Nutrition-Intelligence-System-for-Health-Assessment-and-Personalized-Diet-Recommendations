"""
Symptom Assessment Service.

Handles saving, querying, and deleting user-specific symptom assessments
in `public.symptom_assessments` scoped strictly by `user_id = current_user.id`.
"""

import logging
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone
from fastapi import HTTPException, status
from services.supabase_service import get_authed_supabase_client
from utils.auth_deps import AuthenticatedUser

logger = logging.getLogger("vitanex.symptoms")


class SymptomService:
    @staticmethod
    def create_assessment(
        assessment_data: Dict[str, Any], user: AuthenticatedUser
    ) -> Dict[str, Any]:
        """
        Record a submitted symptom questionnaire into Supabase for the authenticated user.
        Ignores any client-supplied user_id and binds ownership to `user.id`.
        """
        supabase = get_authed_supabase_client(user.access_token)
        now_iso = datetime.now(timezone.utc).isoformat()

        payload = {
            "user_id": user.id,
            "user_name": assessment_data.get("user_name") or user.full_name or user.email,
            "user_age": assessment_data.get("user_age"),
            "user_gender": assessment_data.get("user_gender"),
            "user_height": assessment_data.get("user_height"),
            "user_weight": assessment_data.get("user_weight"),
            "user_profile": assessment_data.get("user_profile") or {},
            "symptoms": assessment_data.get("symptoms") or [],
            "additional_notes": (assessment_data.get("additional_notes") or "").strip(),
            "created_at": now_iso,
        }

        try:
            res = supabase.from_("symptom_assessments").insert([payload]).execute()
            if res.data and len(res.data) > 0:
                logger.info(f"[SymptomAssessment] Saved record for user {user.id}.")
                return res.data[0]
            return payload
        except Exception as exc:
            err_msg = str(exc)
            logger.error(f"[SymptomAssessment] Insert failed for {user.id}: {err_msg}")
            if "user_id" in err_msg and ("column" in err_msg.lower() or "schema cache" in err_msg.lower()):
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Column 'user_id' missing on 'symptom_assessments' in Supabase Cloud.",
                )
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to save symptom assessment.",
            )

    @staticmethod
    def get_assessments(user: AuthenticatedUser) -> List[Dict[str, Any]]:
        """
        List symptom assessments owned strictly by the authenticated user.
        """
        supabase = get_authed_supabase_client(user.access_token)

        try:
            res = (
                supabase.from_("symptom_assessments")
                .select("*")
                .eq("user_id", user.id)
                .order("created_at", desc=True)
                .execute()
            )
            return res.data or []
        except Exception as exc:
            err_msg = str(exc)
            logger.error(f"[SymptomAssessment] Fetch failed for {user.id}: {err_msg}")
            if "user_id" in err_msg and ("does not exist" in err_msg.lower() or "schema cache" in err_msg.lower()):
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Column 'user_id' missing on 'symptom_assessments' in Supabase Cloud.",
                )
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to retrieve symptom assessments.",
            )

    @staticmethod
    def get_assessment_by_id(
        assessment_id: str, user: AuthenticatedUser
    ) -> Optional[Dict[str, Any]]:
        """
        Fetch a specific symptom assessment owned by the authenticated user.
        """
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
                return res.data[0]
            return None
        except Exception as exc:
            logger.error(f"[SymptomAssessment] Error retrieving {assessment_id}: {exc}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to retrieve symptom assessment.",
            )

    @staticmethod
    def delete_assessment(assessment_id: str, user: AuthenticatedUser) -> bool:
        """
        Delete a symptom assessment record owned by the authenticated user.
        """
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
            logger.error(f"[SymptomAssessment] Failed to delete {assessment_id}: {exc}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to delete symptom assessment.",
            )
