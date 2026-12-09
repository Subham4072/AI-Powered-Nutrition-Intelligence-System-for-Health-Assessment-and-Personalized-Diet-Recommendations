"""
User-Scoped Blood Report Service.

Handles:
1. Strict file validation, backend PDF text/OCR processing (`ocr_service`), and private
   Supabase Storage uploads (`blood-reports/{user_id}/...`).
2. Ownership-enforced CRUD against `public.blood_reports` scoped strictly by `user_id`.
3. Clean separation between unverified OCR extractions (`extracted_report_data`,
   status `review_required`) and user-confirmed values (`confirmed_report_data`, status `confirmed`).
4. Short-lived signed URLs (`expires_in=300`) for private PDF/image access.
"""

import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import UploadFile, HTTPException, status

from schemas.blood_report import BIOMARKER_KEYS
from services.ocr_service import (
    validate_uploaded_document,
    extract_pages_and_method,
    parse_blood_report_pages,
)
from services.supabase_service import get_authed_supabase_client
from utils.auth_deps import AuthenticatedUser

logger = logging.getLogger("vitanex.reports")

MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB
STORAGE_BUCKET = "blood-reports"

EXTENDED_COLUMNS = (
    "original_filename",
    "storage_path",
    "file_size_bytes",
    "file_type",
    "processing_status",
    "upload_date",
    "units",
    "confirmed_report_data",
    "updated_at",
)


def _is_missing_extended_col_err(err_msg: str) -> bool:
    lower = err_msg.lower()
    return (
        "pgrst204" in lower
        or "42703" in lower
        or "schema cache" in lower
        or "does not exist" in lower
    ) and any(col in lower for col in EXTENDED_COLUMNS)


def _build_confirmed_snapshot(
    data: Dict[str, Any], confirmed_at_iso: str
) -> Dict[str, Any]:
    units = data.get("units") or {}
    ranges = data.get("reference_ranges") or {}
    display_values = data.get("display_values") or {}
    biomarkers: Dict[str, Any] = {}
    for key in BIOMARKER_KEYS:
        val = data.get(key)
        if val is not None:
            disp = str(display_values.get(key) or "").strip() or str(val)
            biomarkers[key] = {
                "value": val,
                "display_value": disp,
                "unit": units.get(key) or "",
                "reference_range": ranges.get(key) or "",
            }
    return {
        "confirmed_at": confirmed_at_iso,
        "patient_name": data.get("patient_name"),
        "report_date": data.get("report_date"),
        "laboratory_name": data.get("laboratory_name"),
        "biomarkers": biomarkers,
    }


def _format_report(row: Dict[str, Any]) -> Dict[str, Any]:
    """
    Normalize a `public.blood_reports` row across both pre-migration core columns
    and evolved schema columns without losing confirmed/extracted separation.
    """
    raw_extracted = dict(row.get("extracted_report_data") or {})
    meta = raw_extracted.get("_meta") if isinstance(raw_extracted.get("_meta"), dict) else {}

    clean_extracted = {k: v for k, v in raw_extracted.items() if k != "_meta"}

    processing_status = (
        meta.get("processing_status")
        or row.get("processing_status")
        or (
            "review_required"
            if str(row.get("extraction_status") or "").lower() == "review required"
            else "confirmed"
        )
    )

    units = meta.get("units") or (row.get("units") if isinstance(row.get("units"), dict) else {})
    confirmed_data = meta.get("confirmed_report_data") or (
        row.get("confirmed_report_data")
        if isinstance(row.get("confirmed_report_data"), dict)
        else {}
    )
    storage_path = meta.get("storage_path") or row.get("storage_path") or row.get("original_file_path")
    original_filename = meta.get("original_filename") or row.get("original_filename") or (
        str(storage_path).split("_", 1)[-1] if storage_path else None
    )

    confirmed_markers = confirmed_data.get("biomarkers") if isinstance(confirmed_data.get("biomarkers"), dict) else {}
    display_values: Dict[str, str] = {}
    for k in BIOMARKER_KEYS:
        cm = confirmed_markers.get(k) if isinstance(confirmed_markers.get(k), dict) else {}
        if cm.get("display_value"):
            display_values[k] = str(cm["display_value"])
        elif row.get(k) is not None:
            display_values[k] = str(row[k])

    return {
        "id": row.get("id"),
        "user_id": row.get("user_id"),
        "user_name": row.get("user_name"),
        "patient_name": row.get("patient_name"),
        "report_date": row.get("report_date"),
        "laboratory_name": row.get("laboratory_name"),
        "hemoglobin": row.get("hemoglobin"),
        "vitamin_d": row.get("vitamin_d"),
        "vitamin_b12": row.get("vitamin_b12"),
        "serum_iron": row.get("serum_iron"),
        "calcium": row.get("calcium"),
        "display_values": display_values,
        "units": units,
        "reference_ranges": row.get("reference_ranges") or {},
        "extracted_report_data": clean_extracted,
        "confirmed_report_data": confirmed_data,
        "original_filename": original_filename,
        "original_file_path": storage_path,
        "storage_path": storage_path,
        "file_size_bytes": row.get("file_size_bytes") or meta.get("file_size_bytes"),
        "file_type": row.get("file_type") or meta.get("file_type"),
        "processing_status": processing_status,
        "extraction_status": row.get("extraction_status") or processing_status,
        "upload_date": row.get("upload_date") or meta.get("upload_date") or row.get("created_at"),
        "created_at": row.get("created_at"),
        "updated_at": row.get("updated_at") or row.get("created_at"),
    }


def _raise_storage_error(exc: Exception, action: str) -> None:
    msg = str(exc)
    lower = msg.lower()
    if "bucket" in lower and ("not found" in lower or "does not exist" in lower):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                f"Private Supabase Storage bucket '{STORAGE_BUCKET}' was not found. "
                "Please create it in Supabase Dashboard -> Storage or run the storage migration SQL."
            ),
        )
    if "row-level security" in lower or "unauthorized" in lower or "403" in lower:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Supabase Storage policy denied access. Ensure storage.objects policies match auth.uid().",
        )
    raise HTTPException(
        status_code=status.HTTP_502_BAD_GATEWAY,
        detail=f"Supabase Storage {action} failed.",
    )


def _insert_with_fallback(
    supabase, full_payload: Dict[str, Any], core_payload: Dict[str, Any], user_id: str, storage_path: Optional[str]
) -> Dict[str, Any]:
    try:
        res = supabase.from_("blood_reports").insert([full_payload]).execute()
        if res.data and len(res.data) > 0:
            return _format_report(res.data[0])
        return _format_report(full_payload)
    except Exception as exc:
        err_msg = str(exc)
        if _is_missing_extended_col_err(err_msg):
            logger.info(
                f"[BloodReports] Extended columns absent on public.blood_reports; using core payload fallback for user {user_id}."
            )
            try:
                res = supabase.from_("blood_reports").insert([core_payload]).execute()
                if res.data and len(res.data) > 0:
                    formatted = _format_report(res.data[0])
                    formatted["schema_partial"] = True
                    return formatted
                return _format_report(core_payload)
            except Exception as inner_exc:
                err_msg = str(inner_exc)

        if storage_path:
            try:
                supabase.storage.from_(STORAGE_BUCKET).remove([storage_path])
            except Exception:
                pass
        logger.error(f"[BloodReports] Database insert failed for user {user_id}.")
        if "user_id" in err_msg and ("does not exist" in err_msg.lower() or "schema cache" in err_msg.lower()):
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Column 'user_id' missing on 'blood_reports' in Supabase Cloud.",
            )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to save blood report record.",
        )


def _update_with_fallback(
    supabase,
    report_id: str,
    full_update: Dict[str, Any],
    core_update: Dict[str, Any],
    user_id: str,
) -> Dict[str, Any]:
    try:
        res = (
            supabase.from_("blood_reports")
            .update(full_update)
            .eq("id", report_id)
            .eq("user_id", user_id)
            .execute()
        )
        if res.data and len(res.data) > 0:
            return _format_report(res.data[0])
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Blood report not found.")
    except HTTPException:
        raise
    except Exception as exc:
        err_msg = str(exc)
        if _is_missing_extended_col_err(err_msg):
            try:
                res = (
                    supabase.from_("blood_reports")
                    .update(core_update)
                    .eq("id", report_id)
                    .eq("user_id", user_id)
                    .execute()
                )
                if res.data and len(res.data) > 0:
                    formatted = _format_report(res.data[0])
                    formatted["schema_partial"] = True
                    return formatted
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Blood report not found.")
            except HTTPException:
                raise
            except Exception:
                pass
        logger.error(f"[BloodReports] Database update failed for report {report_id}, user {user_id}.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update blood report record.",
        )


class ReportService:
    @staticmethod
    async def upload_and_process(
        file: UploadFile, user: AuthenticatedUser
    ) -> Dict[str, Any]:
        """
        Validate PDF/image, run backend text extraction or OCR, store original file privately
        in `{user.id}/...`, and create a `review_required` draft record in `public.blood_reports`.
        Never marks unverified OCR results as confirmed medical records.
        """
        content = await file.read()
        size_bytes = len(content)
        filename = file.filename or "blood_report.pdf"

        try:
            normalized_mime = validate_uploaded_document(
                content, filename, file.content_type or "", MAX_FILE_SIZE_BYTES
            )
            pages_data, extraction_method, page_count = extract_pages_and_method(
                content, normalized_mime
            )
        except ValueError as val_err:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(val_err),
            )

        parsed = parse_blood_report_pages(pages_data)

        now_dt = datetime.now(timezone.utc)
        now_iso = now_dt.isoformat()
        safe_chars = "".join(c for c in filename if c.isalnum() or c in "._-") or "report.pdf"
        unique_prefix = f"{int(now_dt.timestamp())}_{uuid.uuid4().hex[:8]}"
        storage_path = f"{user.id}/{unique_prefix}_{safe_chars}"

        supabase = get_authed_supabase_client(user.access_token)

        try:
            supabase.storage.from_(STORAGE_BUCKET).upload(
                path=storage_path,
                file=content,
                file_options={
                    "content-type": normalized_mime,
                    "cache-control": "3600",
                    "upsert": "false",
                },
            )
            logger.info(f"[BloodReports] Stored file privately at {storage_path}")
        except Exception as exc:
            logger.error(f"[BloodReports] Storage upload failed for user {user.id}.")
            _raise_storage_error(exc, "upload")

        extracted_units = {
            k: v["unit"] for k, v in parsed["biomarkers"].items() if v.get("unit")
        }
        extracted_ranges = {
            k: v["reference_range"]
            for k, v in parsed["biomarkers"].items()
            if v.get("reference_range")
        }

        extracted_bundle = {
            "extraction_method": extraction_method,
            "page_count": page_count,
            "extracted_at": now_iso,
            "detected_metadata": {
                "patient_name": parsed.get("patient_name") or "",
                "report_date": parsed.get("report_date") or "",
                "laboratory_name": parsed.get("laboratory_name") or "",
            },
            "biomarkers": parsed["biomarkers"],
        }

        core_payload = {
            "user_id": user.id,
            "user_name": user.full_name or user.email,
            "patient_name": parsed.get("patient_name") or user.full_name or user.email,
            "report_date": parsed.get("report_date") or now_dt.date().isoformat(),
            "laboratory_name": parsed.get("laboratory_name") or None,
            # Keep confirmed biomarker columns NULL until the user explicitly confirms
            "hemoglobin": None,
            "vitamin_d": None,
            "vitamin_b12": None,
            "serum_iron": None,
            "calcium": None,
            "reference_ranges": extracted_ranges,
            "extracted_report_data": {
                **extracted_bundle,
                "_meta": {
                    "original_filename": filename,
                    "storage_path": storage_path,
                    "file_size_bytes": size_bytes,
                    "file_type": normalized_mime,
                    "processing_status": "review_required",
                    "upload_date": now_iso,
                    "units": extracted_units,
                    "confirmed_report_data": {},
                },
            },
            "original_file_path": storage_path,
            "extraction_status": "Review Required",
            "created_at": now_iso,
        }

        full_payload = {
            **core_payload,
            "extracted_report_data": extracted_bundle,
            "original_filename": filename,
            "storage_path": storage_path,
            "file_size_bytes": size_bytes,
            "file_type": normalized_mime,
            "processing_status": "review_required",
            "upload_date": now_iso,
            "updated_at": now_iso,
            "units": extracted_units,
            "confirmed_report_data": {},
        }

        staged_record = _insert_with_fallback(
            supabase, full_payload, core_payload, user.id, storage_path
        )

        return {
            "report_id": staged_record.get("id"),
            "file_name": filename,
            "file_path": storage_path,
            "storage_path": storage_path,
            "file_size_bytes": size_bytes,
            "file_type": normalized_mime,
            "extraction_method": extraction_method,
            "page_count": page_count,
            "processing_status": "review_required",
            "extracted": parsed,
            "record": staged_record,
        }

    @staticmethod
    def create_report(report_data: Dict[str, Any], user: AuthenticatedUser) -> Dict[str, Any]:
        """
        Create a new structured blood report (manual entry or confirmed submission) owned by `user.id`.
        """
        supabase = get_authed_supabase_client(user.access_token)

        storage_path = report_data.get("storage_path") or report_data.get("original_file_path")
        if storage_path and not str(storage_path).startswith(f"{user.id}/"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invalid file ownership path.",
            )

        status_val = report_data.get("processing_status") or "confirmed"
        if status_val == "confirmed" and not report_data.get("user_confirmed"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Explicit user confirmation is required before saving confirmed laboratory values.",
            )

        now_dt = datetime.now(timezone.utc)
        now_iso = now_dt.isoformat()
        units = report_data.get("units") or {}
        ref_ranges = report_data.get("reference_ranges") or {}

        confirmed_snapshot = (
            _build_confirmed_snapshot(report_data, now_iso)
            if status_val == "confirmed"
            else {}
        )
        extracted_bundle = report_data.get("extracted_report_data") or {}

        core_payload = {
            "user_id": user.id,
            "user_name": user.full_name or user.email,
            "patient_name": report_data.get("patient_name") or user.full_name or user.email,
            "report_date": report_data.get("report_date") or now_dt.date().isoformat(),
            "laboratory_name": report_data.get("laboratory_name") or "Manual Entry",
            "hemoglobin": report_data.get("hemoglobin") if status_val == "confirmed" else None,
            "vitamin_d": report_data.get("vitamin_d") if status_val == "confirmed" else None,
            "vitamin_b12": report_data.get("vitamin_b12") if status_val == "confirmed" else None,
            "serum_iron": report_data.get("serum_iron") if status_val == "confirmed" else None,
            "calcium": report_data.get("calcium") if status_val == "confirmed" else None,
            "reference_ranges": ref_ranges,
            "extracted_report_data": {
                **extracted_bundle,
                "_meta": {
                    "original_filename": report_data.get("original_filename"),
                    "storage_path": storage_path,
                    "file_size_bytes": report_data.get("file_size_bytes"),
                    "file_type": report_data.get("file_type"),
                    "processing_status": status_val,
                    "upload_date": now_iso,
                    "units": units,
                    "confirmed_report_data": confirmed_snapshot,
                },
            },
            "original_file_path": storage_path,
            "extraction_status": "Confirmed" if status_val == "confirmed" else "Review Required",
            "created_at": now_iso,
        }

        full_payload = {
            **core_payload,
            "extracted_report_data": extracted_bundle,
            "original_filename": report_data.get("original_filename"),
            "storage_path": storage_path,
            "file_size_bytes": report_data.get("file_size_bytes"),
            "file_type": report_data.get("file_type"),
            "processing_status": status_val,
            "upload_date": now_iso,
            "updated_at": now_iso,
            "units": units,
            "confirmed_report_data": confirmed_snapshot,
        }

        return _insert_with_fallback(supabase, full_payload, core_payload, user.id, storage_path)

    @staticmethod
    def update_report(
        report_id: str, report_data: Dict[str, Any], user: AuthenticatedUser
    ) -> Dict[str, Any]:
        """
        Confirm or edit biomarker values on an existing blood report owned strictly by `user.id`.
        Preserves original `extracted_report_data` separately from `confirmed_report_data`.
        """
        existing = ReportService.get_report_by_id(report_id, user)
        if not existing:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Blood report '{report_id}' not found.",
            )

        status_val = report_data.get("processing_status") or "confirmed"
        if status_val == "confirmed" and not report_data.get("user_confirmed"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Please confirm that the reviewed biomarker values match your report.",
            )

        now_iso = datetime.now(timezone.utc).isoformat()
        merged_for_snapshot = {
            "patient_name": report_data.get("patient_name") or existing.get("patient_name"),
            "report_date": report_data.get("report_date") or existing.get("report_date"),
            "laboratory_name": (
                report_data.get("laboratory_name")
                if "laboratory_name" in report_data
                else existing.get("laboratory_name")
            ),
            "hemoglobin": (
                report_data.get("hemoglobin")
                if "hemoglobin" in report_data
                else existing.get("hemoglobin")
            ),
            "vitamin_d": (
                report_data.get("vitamin_d")
                if "vitamin_d" in report_data
                else existing.get("vitamin_d")
            ),
            "vitamin_b12": (
                report_data.get("vitamin_b12")
                if "vitamin_b12" in report_data
                else existing.get("vitamin_b12")
            ),
            "serum_iron": (
                report_data.get("serum_iron")
                if "serum_iron" in report_data
                else existing.get("serum_iron")
            ),
            "calcium": (
                report_data.get("calcium")
                if "calcium" in report_data
                else existing.get("calcium")
            ),
            "units": report_data.get("units") if "units" in report_data else (existing.get("units") or {}),
            "display_values": report_data.get("display_values") if "display_values" in report_data else (existing.get("display_values") or {}),
            "reference_ranges": (
                report_data.get("reference_ranges")
                if "reference_ranges" in report_data
                else (existing.get("reference_ranges") or {})
            ),
        }
        confirmed_snapshot = _build_confirmed_snapshot(merged_for_snapshot, now_iso)
        preserved_extracted = existing.get("extracted_report_data") or {}

        core_update = {
            "patient_name": merged_for_snapshot["patient_name"],
            "report_date": merged_for_snapshot["report_date"],
            "laboratory_name": merged_for_snapshot["laboratory_name"],
            "hemoglobin": merged_for_snapshot["hemoglobin"],
            "vitamin_d": merged_for_snapshot["vitamin_d"],
            "vitamin_b12": merged_for_snapshot["vitamin_b12"],
            "serum_iron": merged_for_snapshot["serum_iron"],
            "calcium": merged_for_snapshot["calcium"],
            "reference_ranges": merged_for_snapshot["reference_ranges"],
            "extracted_report_data": {
                **preserved_extracted,
                "_meta": {
                    "original_filename": existing.get("original_filename"),
                    "storage_path": existing.get("storage_path"),
                    "file_size_bytes": existing.get("file_size_bytes"),
                    "file_type": existing.get("file_type"),
                    "processing_status": status_val,
                    "upload_date": existing.get("upload_date"),
                    "units": merged_for_snapshot["units"],
                    "confirmed_report_data": confirmed_snapshot,
                },
            },
            "extraction_status": "Confirmed" if status_val == "confirmed" else "Review Required",
        }

        full_update = {
            **core_update,
            "extracted_report_data": preserved_extracted,
            "units": merged_for_snapshot["units"],
            "confirmed_report_data": confirmed_snapshot,
            "processing_status": status_val,
            "updated_at": now_iso,
        }

        supabase = get_authed_supabase_client(user.access_token)
        return _update_with_fallback(supabase, report_id, full_update, core_update, user.id)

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
            return [_format_report(r) for r in (res.data or [])]
        except Exception as exc:
            err_msg = str(exc)
            logger.error(f"[BloodReports] Failed to query reports for {user.id}.")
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
                return _format_report(res.data[0])
            return None
        except Exception as exc:
            logger.error(f"[BloodReports] Error getting report {report_id}.")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to retrieve blood report.",
            )

    @staticmethod
    def delete_report(report_id: str, user: AuthenticatedUser) -> bool:
        """
        Delete a report owned by the authenticated user from database and private storage.
        """
        supabase = get_authed_supabase_client(user.access_token)

        report = ReportService.get_report_by_id(report_id, user)
        if not report:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Blood report not found or access denied.",
            )

        file_path = report.get("storage_path") or report.get("original_file_path")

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
        except Exception:
            logger.error(f"[BloodReports] Failed to delete report {report_id}.")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to delete blood report.",
            )

        if file_path and str(file_path).startswith(f"{user.id}/"):
            try:
                supabase.storage.from_(STORAGE_BUCKET).remove([file_path])
            except Exception:
                logger.warning(f"[BloodReports] Could not remove storage object for report {report_id}.")

        return True

    @staticmethod
    def get_file_url(file_path: str, user: AuthenticatedUser) -> str:
        """
        Verify ownership of `file_path` and return a short-lived signed URL ONLY (300s).
        Never exposes private medical reports via unauthenticated public URLs.
        """
        if not file_path or not file_path.startswith(f"{user.id}/") or ".." in file_path:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: You do not own this file.",
            )

        supabase = get_authed_supabase_client(user.access_token)
        try:
            signed = supabase.storage.from_(STORAGE_BUCKET).create_signed_url(file_path, 300)
            url = ""
            if isinstance(signed, dict):
                url = signed.get("signedURL") or signed.get("signedUrl") or ""
            if url:
                return url
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Could not generate signed URL for this file.",
            )
        except HTTPException:
            raise
        except Exception as exc:
            logger.warning(f"[BloodReports] Signed URL creation failed for user {user.id}.")
            _raise_storage_error(exc, "signed URL generation")
