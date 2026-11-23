"""
Symptom Assessment Service.
Handles saving, querying, and deleting symptom assessment questionnaires from Supabase.
Compatible with existing 'symptom_assessments' table schema.
"""

import logging
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone
from services.supabase_service import get_supabase_client, get_demo_user_id

logger = logging.getLogger("vitanex.symptoms")


class SymptomService:
    @staticmethod
    def create_assessment(
        assessment_data: Dict[str, Any], user_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Record a submitted symptom questionnaire into Supabase.
        """
        uid = user_id or get_demo_user_id()
        supabase = get_supabase_client()

        if not supabase:
            raise RuntimeError("Database connection unavailable: Supabase client is not configured.")

        # Build database payload compatible with existing frontend Supabase schema
        now_iso = datetime.now(timezone.utc).isoformat()
        payload = {
            "demo_user_id": uid,
            "user_name": assessment_data.get("user_name") or "Subham",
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
                logger.info("[SymptomAssessment] Successfully saved record to Supabase.")
                return res.data[0]
            return payload
        except Exception as exc:
            logger.error(f"[SymptomAssessment] Supabase insert failed: {exc}")
            raise exc

    @staticmethod
    def get_assessments(user_id: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        List previous symptom assessments ordered by creation date descending.
        """
        uid = user_id or get_demo_user_id()
        supabase = get_supabase_client()

        if not supabase:
            raise RuntimeError("Database connection unavailable: Supabase client is not configured.")

        try:
            res = (
                supabase.from_("symptom_assessments")
                .select("*")
                .eq("demo_user_id", uid)
                .order("created_at", desc=True)
                .execute()
            )
            return res.data or []
        except Exception as exc:
            logger.error(f"[SymptomAssessment] Failed to fetch assessments: {exc}")
            raise exc

    @staticmethod
    def get_assessment_by_id(
        assessment_id: str, user_id: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """
        Fetch a specific symptom assessment by ID.
        """
        uid = user_id or get_demo_user_id()
        supabase = get_supabase_client()

        if not supabase:
            raise RuntimeError("Database connection unavailable: Supabase client is not configured.")

        try:
            res = (
                supabase.from_("symptom_assessments")
                .select("*")
                .eq("id", assessment_id)
                .eq("demo_user_id", uid)
                .limit(1)
                .execute()
            )
            if res.data and len(res.data) > 0:
                return res.data[0]
            return None
        except Exception as exc:
            logger.error(f"[SymptomAssessment] Error retrieving assessment {assessment_id}: {exc}")
            raise exc

    @staticmethod
    def delete_assessment(assessment_id: str, user_id: Optional[str] = None) -> bool:
        """
        Delete a symptom assessment record by ID.
        """
        uid = user_id or get_demo_user_id()
        supabase = get_supabase_client()

        if not supabase:
            raise RuntimeError("Database connection unavailable: Supabase client is not configured.")

        try:
            res = (
                supabase.from_("symptom_assessments")
                .delete()
                .eq("id", assessment_id)
                .eq("demo_user_id", uid)
                .execute()
            )
            return True
        except Exception as exc:
            logger.error(f"[SymptomAssessment] Failed to delete assessment {assessment_id}: {exc}")
            raise exc
