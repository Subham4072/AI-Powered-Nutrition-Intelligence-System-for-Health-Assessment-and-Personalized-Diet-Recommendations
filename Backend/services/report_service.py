"""
Blood Report Service.
Handles file validation, upload to Supabase Storage, metadata persistence,
and record queries from Supabase PostgreSQL.
"""

import os
import logging
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone
from fastapi import UploadFile, HTTPException, status
from services.supabase_service import get_supabase_client, get_demo_user_id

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
        file: UploadFile, user_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Validates uploaded file MIME type, magic bytes, and size limit.
        Uploads original file to Supabase Storage bucket 'blood-reports'.
        """
        uid = user_id or get_demo_user_id()

        # 1. MIME type validation
        content_type = file.content_type or ""
        if content_type not in ALLOWED_MIME_TYPES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Unsupported file type: '{content_type}'. "
                    f"Allowed formats: PDF, JPEG, PNG."
                ),
            )

        # 2. Read content and validate size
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

        # 3. Magic header validation for PDFs
        if content_type == "application/pdf":
            if not content.startswith(b"%PDF-"):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Invalid PDF file structure. The file header does not match PDF specifications.",
                )

        now_ts = int(datetime.now().timestamp())
        sanitized_name = "".join(c for c in file.filename if c.isalnum() or c in "._-")
        storage_path = f"{uid}/{now_ts}_{sanitized_name}"

        supabase = get_supabase_client()
        if not supabase:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Database connection unavailable: Supabase client is not configured.",
            )

        # Upload file to Supabase Storage
        try:
            supabase.storage.from_(STORAGE_BUCKET).upload(
                path=storage_path,
                file=content,
                file_options={"content-type": content_type, "cache-control": "3600", "upsert": "false"},
            )
            logger.info(f"[BloodReports] File uploaded to Supabase Storage: {storage_path}")
        except Exception as exc:
            logger.warning(f"[BloodReports] Supabase storage upload notice: {exc}")

        return {
            "file_name": file.filename,
            "file_path": storage_path,
            "file_size_bytes": size_bytes,
            "file_type": content_type,
        }

    @staticmethod
    def create_report(report_data: Dict[str, Any], user_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Insert extracted and reviewed blood report record into Supabase public.blood_reports table.
        """
        uid = user_id or get_demo_user_id()
        supabase = get_supabase_client()

        if not supabase:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Database connection unavailable: Supabase client is not configured.",
            )

        payload = {
            "demo_user_id": uid,
            "user_name": report_data.get("user_name") or "Subham",
            "patient_name": report_data.get("patient_name") or "Subham",
            "report_date": report_data.get("report_date") or datetime.now(timezone.utc).date().isoformat(),
            "laboratory_name": report_data.get("laboratory_name") or "Medical Laboratory",
            "hemoglobin": report_data.get("hemoglobin"),
            "vitamin_d": report_data.get("vitamin_d"),
            "vitamin_b12": report_data.get("vitamin_b12"),
            "serum_iron": report_data.get("serum_iron"),
            "calcium": report_data.get("calcium"),
            "reference_ranges": report_data.get("reference_ranges") or {},
            "original_file_path": report_data.get("original_file_path"),
            "extraction_status": report_data.get("extraction_status") or "Reviewed & Saved",
            "created_at": datetime.now(timezone.utc).isoformat(),
        }

        try:
            res = supabase.from_("blood_reports").insert([payload]).execute()
            if res.data and len(res.data) > 0:
                logger.info("[BloodReports] Successfully saved report record to Supabase.")
                return res.data[0]
            return payload
        except Exception as exc:
            # If DB insertion fails, clean up the uploaded storage file
            storage_path = payload.get("original_file_path")
            if storage_path:
                try:
                    supabase.storage.from_(STORAGE_BUCKET).remove([storage_path])
                except Exception:
                    pass
            logger.error(f"[BloodReports] Supabase insert failed: {exc}")
            raise exc

    @staticmethod
    def get_reports(user_id: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Fetch blood reports previously saved in Supabase for user.
        """
        uid = user_id or get_demo_user_id()
        supabase = get_supabase_client()

        if not supabase:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Database connection unavailable: Supabase client is not configured.",
            )

        try:
            res = (
                supabase.from_("blood_reports")
                .select("*")
                .eq("demo_user_id", uid)
                .order("created_at", desc=True)
                .execute()
            )
            return res.data or []
        except Exception as exc:
            err_msg = str(exc)
            logger.error(f"[BloodReports] Failed to query blood reports: {err_msg}")
            if "getaddrinfo failed" in err_msg or "11001" in err_msg:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail=f"Supabase network/DNS error ([Errno 11001]). Verify internet access and Supabase project status.",
                )
            raise exc

    @staticmethod
    def get_report_by_id(report_id: str, user_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """
        Retrieve a specific blood report by its unique ID.
        """
        uid = user_id or get_demo_user_id()
        supabase = get_supabase_client()

        if not supabase:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Database connection unavailable.",
            )

        try:
            res = (
                supabase.from_("blood_reports")
                .select("*")
                .eq("id", report_id)
                .eq("demo_user_id", uid)
                .limit(1)
                .execute()
            )
            if res.data and len(res.data) > 0:
                return res.data[0]
            return None
        except Exception as exc:
            logger.error(f"[BloodReports] Error getting report {report_id}: {exc}")
            raise exc

    @staticmethod
    def delete_report(report_id: str, user_id: Optional[str] = None) -> bool:
        """
        Deletes a report from Supabase database and its corresponding storage file.
        """
        uid = user_id or get_demo_user_id()
        supabase = get_supabase_client()

        if not supabase:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Database connection unavailable.",
            )

        # 1. Fetch record first to get file path
        report = ReportService.get_report_by_id(report_id, uid)
        file_path = report.get("original_file_path") if report else None

        # 2. Delete database record
        try:
            supabase.from_("blood_reports").delete().eq("id", report_id).eq("demo_user_id", uid).execute()
        except Exception as exc:
            logger.error(f"[BloodReports] Failed to delete report {report_id}: {exc}")
            raise exc

        # 3. Delete file from Supabase Storage
        if file_path:
            try:
                supabase.storage.from_(STORAGE_BUCKET).remove([file_path])
                logger.info(f"[BloodReports] Removed storage file: {file_path}")
            except Exception as exc:
                logger.warning(f"[BloodReports] Could not remove storage file {file_path}: {exc}")

        return True

    @staticmethod
    def get_file_url(file_path: str) -> str:
        """
        Get public URL for an uploaded report file in Supabase Storage.
        """
        supabase = get_supabase_client()
        if not supabase:
            return ""

        try:
            res = supabase.storage.from_(STORAGE_BUCKET).get_public_url(file_path)
            return res if isinstance(res, str) else res.get("publicUrl", "")
        except Exception as exc:
            logger.warning(f"[BloodReports] Failed to get public url for {file_path}: {exc}")
            return ""
