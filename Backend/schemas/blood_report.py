"""
Pydantic Schemas for Blood Reports.
"""

from typing import Optional, Dict, Any
from pydantic import BaseModel, Field


class BiomarkerDetail(BaseModel):
    value: Optional[float] = None
    unit: Optional[str] = None
    status: Optional[str] = None
    referenceRange: Optional[str] = None


class BloodReportUploadResponse(BaseModel):
    id: Optional[str] = None
    file_name: str
    file_size_bytes: int
    file_type: str
    extraction_status: str
    message: str
    file_path: Optional[str] = None
    created_at: Optional[str] = None


class BloodReportItemResponse(BaseModel):
    id: str
    user_id: Optional[str] = None
    file_name: str
    file_size_bytes: Optional[int] = None
    file_type: Optional[str] = None
    report_date: Optional[str] = None
    laboratory_name: Optional[str] = None
    patient_name: Optional[str] = None
    biomarkers: Optional[Dict[str, Any]] = None
    extraction_status: Optional[str] = None
    original_file_path: Optional[str] = None
    created_at: Optional[str] = None

