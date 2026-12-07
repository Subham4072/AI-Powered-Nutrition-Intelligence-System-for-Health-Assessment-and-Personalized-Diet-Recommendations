"""
User-Scoped Blood Report Service.

Handles secure file validation, per-user folder uploads to Supabase Storage (`blood-reports/{user_id}/...`),
and ownership-enforced queries against `public.blood_reports`.
"""

import logging
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone
from fastapi import UploadFile, HTTPException, status
from services.supabase_service import get_authed_supabase_client
from utils.auth_deps import AuthenticatedUser

logger = logging.getLogger("vitanex.reports")

MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB
ALLOWED_MIME_TYPES = {
    "application/pdf": ".pdf",
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
}
STORAGE_BUCKET = "blood-reports"


class ReportService:
    @staticmethod
    async def validate_and_stage_upload(
        file: UploadFile, user: AuthenticatedUser
    ) -> Dict[str, Any]:
        """
        Validates uploaded file MIME type, magic bytes, and size limit.
        Uploads original file into `{user.id}/...` inside Supabase Storage bucket `blood-reports`.
        """
        content_type = file.content_type or ""
        if content_type not in ALLOWED_MIME_TYPES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Unsupported file type: '{content_type}'. "
                    f"Allowed formats: PDF, JPEG, PNG."
                ),
            )

        content = await file.read()
        size_bytes = len(content)

        if size_bytes == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="The uploaded file is empty (0 bytes).",
            )

        if size_bytes > MAX_FILE_SIZE_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"File exceeds maximum allowed size of {MAX_FILE_SIZE_BYTES // (1024 * 1024)}MB.",
            )

        if content_type == "application/pdf" and not content.startswith(b"%PDF-"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid PDF file structure. Header does not match PDF specifications.",
            )

        now_ts = int(datetime.now().timestamp())
        sanitized_name = "".join(c for c in (file.filename or "report.pdf") if c.isalnum() or c in "._-")
        storage_path = f"{user.id}/{now_ts}_{sanitized_name}"

        supabase = get_authed_supabase_client(user.access_token)

        try:
            supabase.storage.from_(STORAGE_BUCKET).upload(
                path=storage_path,
                file=content,
                file_options={"content-type": content_type, "cache-control": "3600", "upsert": "false"},
            )
            logger.info(f"[BloodReports] File uploaded to storage: {storage_path}")
        except Exception as exc:
            logger.error(f"[BloodReports] Storage upload failed: {exc}")
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Failed to upload file to Supabase Storage: {exc}",
            )

        return {
            "file_name": file.filename,
            "file_path": storage_path,
            "file_size_bytes": size_bytes,
            "file_type": content_type,
        }

    @staticmethod
    def create_report(report_data: Dict[str, Any], user: AuthenticatedUser) -> Dict[str, Any]:
        """
        Insert reviewed blood report record into `public.blood_reports` owned by `user.id`.
        """
        supabase = get_authed_supabase_client(user.access_token)

        storage_path = report_data.get("original_file_path")
        if storage_path and not str(storage_path).startswith(f"{user.id}/"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invalid file ownership path.",
            )

        extracted_payload = report_data.get("extracted_report_data") or {
            "hemoglobin": report_data.get("hemoglobin"),
            "vitamin_d": report_data.get("vitamin_d"),
            "vitamin_b12": report_data.get("vitamin_b12"),
            "serum_iron": report_data.get("serum_iron"),
            "calcium": report_data.get("calcium"),
        }

        payload = {
            "user_id": user.id,
            "user_name": report_data.get("user_name") or user.full_name or user.email,
            "patient_name": report_data.get("patient_name") or user.full_name or user.email,
            "report_date": report_data.get("report_date") or datetime.now(timezone.utc).date().isoformat(),
            "laboratory_name": report_data.get("laboratory_name") or "Medical Laboratory",
            "hemoglobin": report_data.get("hemoglobin"),
            "vitamin_d": report_data.get("vitamin_d"),
            "vitamin_b12": report_data.get("vitamin_b12"),
            "serum_iron": report_data.get("serum_iron"),
            "calcium": report_data.get("calcium"),
            "reference_ranges": report_data.get("reference_ranges") or {},
            "extracted_report_data": extracted_payload,
            "original_file_path": storage_path,
            "extraction_status": report_data.get("extraction_status") or "Reviewed & Saved",
            "created_at": datetime.now(timezone.utc).isoformat(),
        }

        try:
            res = supabase.from_("blood_reports").insert([payload]).execute()
            if res.data and len(res.data) > 0:
                logger.info(f"[BloodReports] Saved report record for user {user.id}.")
                return res.data[0]
            return payload
        except Exception as exc:
            err_msg = str(exc)
            if storage_path:
                try:
                    supabase.storage.from_(STORAGE_BUCKET).remove([storage_path])
                except Exception:
                    pass
            logger.error(f"[BloodReports] Database insert failed for {user.id}: {err_msg}")
            if "user_id" in err_msg and ("does not exist" in err_msg.lower() or "schema cache" in err_msg.lower()):
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Column 'user_id' missing on 'blood_reports' in Supabase Cloud.",
                )
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to save blood report record.",
            )

    @staticmethod
    def get_reports(user: AuthenticatedUser) -> List[Dict[str, Any]]:
        """
        Fetch blood reports owned strictly by the authenticated user.
        """
        supabase = get_authed_supabase_client(user.access_token)

        try:
            res = (
                supabase.from_("blood_reports")
                .select("*")
                .eq("user_id", user.id)
                .order("created_at", desc=True)
                .execute()
            )
            return res.data or []
        except Exception as exc:
            err_msg = str(exc)
            logger.error(f"[BloodReports] Failed to query reports for {user.id}: {err_msg}")
            if "getaddrinfo failed" in err_msg or "11001" in err_msg:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Supabase network/DNS error ([Errno 11001]). Verify internet access.",
                )
            if "user_id" in err_msg and ("does not exist" in err_msg.lower() or "schema cache" in err_msg.lower()):
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Column 'user_id' missing on 'blood_reports' in Supabase Cloud.",
                )
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to retrieve blood reports.",
            )

    @staticmethod
    def get_report_by_id(report_id: str, user: AuthenticatedUser) -> Optional[Dict[str, Any]]:
        """
        Retrieve a specific blood report owned by the authenticated user.
        """
        supabase = get_authed_supabase_client(user.access_token)

        try:
            res = (
                supabase.from_("blood_reports")
                .select("*")
                .eq("id", report_id)
                .eq("user_id", user.id)
                .limit(1)
                .execute()
            )
            if res.data and len(res.data) > 0:
                return res.data[0]
            return None
        except Exception as exc:
            logger.error(f"[BloodReports] Error getting report {report_id}: {exc}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to retrieve blood report.",
            )

    @staticmethod
    def delete_report(report_id: str, user: AuthenticatedUser) -> bool:
        """
        Delete a report owned by the authenticated user from database and storage.
        """
        supabase = get_authed_supabase_client(user.access_token)

        report = ReportService.get_report_by_id(report_id, user)
        if not report:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Blood report not found or access denied.",
            )

        file_path = report.get("original_file_path")

        try:
            res = (
                supabase.from_("blood_reports")
                .delete()
                .eq("id", report_id)
                .eq("user_id", user.id)
                .execute()
            )
            if not res.data:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Blood report not found or access denied.",
                )
        except HTTPException:
            raise
        except Exception as exc:
            logger.error(f"[BloodReports] Failed to delete report {report_id}: {exc}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to delete blood report.",
            )

        if file_path and str(file_path).startswith(f"{user.id}/"):
            try:
                supabase.storage.from_(STORAGE_BUCKET).remove([file_path])
            except Exception as exc:
                logger.warning(f"[BloodReports] Could not remove storage file {file_path}: {exc}")

        return True

    @staticmethod
    def get_file_url(file_path: str, user: AuthenticatedUser) -> str:
        """
        Verify ownership of file_path and return a short-lived signed URL (or public fallback).
        """
        if not file_path.startswith(f"{user.id}/"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: You do not own this file.",
            )

        supabase = get_authed_supabase_client(user.access_token)
        try:
            signed = supabase.storage.from_(STORAGE_BUCKET).create_signed_url(file_path, 3600)
            if isinstance(signed, dict) and (signed.get("signedURL") or signed.get("signedUrl")):
                return signed.get("signedURL") or signed.get("signedUrl")
        except Exception as exc:
            logger.debug(f"[BloodReports] Signed URL notice: {exc}")

        try:
            res = supabase.storage.from_(STORAGE_BUCKET).get_public_url(file_path)
            return res if isinstance(res, str) else res.get("publicUrl", "")
        except Exception as exc:
            logger.warning(f"[BloodReports] Failed to get URL for {file_path}: {exc}")
            return ""
