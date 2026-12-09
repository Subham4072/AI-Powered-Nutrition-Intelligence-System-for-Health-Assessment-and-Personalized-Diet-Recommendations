"""
Pydantic Schemas for Part 4 Blood Test Reports & Structured Biomarker Input.

Validates numeric biomarker values (positive decimals, allows missing biomarkers),
preserves exact laboratory units without silent conversions, and cleanly separates
raw OCR extracted values from user-confirmed medical records.
"""

import math
import re
from datetime import date as date_cls
from typing import Any, Dict, Optional, Union
from pydantic import BaseModel, Field, field_validator, model_validator

BIOMARKER_KEYS = ("hemoglobin", "vitamin_d", "vitamin_b12", "serum_iron", "calcium")

ALLOWED_UNITS_BY_MARKER = {
    "hemoglobin": {"g/dL", "gm/dL", "g/L", "g%"},
    "vitamin_d": {"ng/mL", "nmol/L"},
    "vitamin_b12": {"pg/mL", "pmol/L", "ng/L"},
    "serum_iron": {"micro g/dL", "µg/dL", "ug/dL", "mcg/dL", "µmol/L", "umol/L"},
    "calcium": {"mg/dL", "mmol/L", "mEq/L"},
}

ALLOWED_PROCESSING_STATUSES = {"processing", "review_required", "confirmed", "failed"}


def _validate_positive_finite(val: Union[float, int, str, None], label: str) -> Optional[float]:
    if val is None or val == "":
        return None
    if isinstance(val, str):
        clean = val.strip()
        if not clean:
            return None
        m = re.match(r"^(?:[<>]=?\s*)?(\d+(?:\.\d+)?)$", clean)
        if not m:
            raise ValueError(f"{label} must be a positive numeric value or threshold (e.g. 14.5 or <148).")
        num = float(m.group(1))
    else:
        num = float(val)
    if not math.isfinite(num) or num <= 0:
        raise ValueError(f"{label} must be a positive numeric value greater than 0.")
    return round(num, 3)


def _validate_units_dict(units: Optional[Dict[str, str]]) -> Dict[str, str]:
    if not units:
        return {}
    cleaned: Dict[str, str] = {}
    for key, raw_unit in units.items():
        if key not in BIOMARKER_KEYS:
            continue
        unit_str = (raw_unit or "").strip().replace("μ", "µ")
        if not unit_str:
            continue
        allowed = {u.lower(): u for u in ALLOWED_UNITS_BY_MARKER[key]}
        if unit_str.lower() not in allowed:
            raise ValueError(
                f"Invalid unit '{unit_str}' for {key}. Allowed: {', '.join(sorted(ALLOWED_UNITS_BY_MARKER[key]))}."
            )
        cleaned[key] = allowed[unit_str.lower()]
    return cleaned


def _validate_reference_ranges_dict(ranges: Optional[Dict[str, Optional[str]]]) -> Dict[str, str]:
    if not ranges:
        return {}
    cleaned: Dict[str, str] = {}
    for key, raw_rng in ranges.items():
        if key not in BIOMARKER_KEYS:
            continue
        text = str(raw_rng).strip() if raw_rng is not None else ""
        if text:
            cleaned[key] = text[:80]
    return cleaned


class BloodReportCreate(BaseModel):
    user_name: Optional[str] = None
    patient_name: Optional[str] = Field(None, max_length=120)
    report_date: Optional[str] = None
    laboratory_name: Optional[str] = Field(None, max_length=120)

    hemoglobin: Union[float, str, None] = None
    vitamin_d: Union[float, str, None] = None
    vitamin_b12: Union[float, str, None] = None
    serum_iron: Union[float, str, None] = None
    calcium: Union[float, str, None] = None

    display_values: Dict[str, str] = Field(default_factory=dict)
    units: Dict[str, str] = Field(default_factory=dict)
    reference_ranges: Dict[str, Optional[str]] = Field(default_factory=dict)

    original_filename: Optional[str] = Field(None, max_length=255)
    original_file_path: Optional[str] = Field(None, max_length=500)
    storage_path: Optional[str] = Field(None, max_length=500)
    file_size_bytes: Optional[int] = Field(None, ge=0)
    file_type: Optional[str] = Field(None, max_length=100)

    extracted_report_data: Optional[Dict[str, Any]] = None
    confirmed_report_data: Optional[Dict[str, Any]] = None
    processing_status: Optional[str] = "confirmed"
    extraction_status: Optional[str] = None
    user_confirmed: bool = False

    @field_validator("report_date")
    @classmethod
    def check_report_date(cls, v: Optional[str]) -> Optional[str]:
        if v is None or str(v).strip() == "":
            return None
        clean = str(v).strip()[:10]
        try:
            date_cls.fromisoformat(clean)
        except ValueError:
            raise ValueError("report_date must be in YYYY-MM-DD format.")
        return clean

    @field_validator("hemoglobin")
    @classmethod
    def check_hemoglobin(cls, v: Union[float, str, None]) -> Optional[float]:
        return _validate_positive_finite(v, "Hemoglobin")

    @field_validator("vitamin_d")
    @classmethod
    def check_vitamin_d(cls, v: Union[float, str, None]) -> Optional[float]:
        return _validate_positive_finite(v, "Vitamin D")

    @field_validator("vitamin_b12")
    @classmethod
    def check_vitamin_b12(cls, v: Union[float, str, None]) -> Optional[float]:
        return _validate_positive_finite(v, "Vitamin B12")

    @field_validator("serum_iron")
    @classmethod
    def check_serum_iron(cls, v: Union[float, str, None]) -> Optional[float]:
        return _validate_positive_finite(v, "Serum Iron")

    @field_validator("calcium")
    @classmethod
    def check_calcium(cls, v: Union[float, str, None]) -> Optional[float]:
        return _validate_positive_finite(v, "Calcium")

    @field_validator("units", mode="before")
    @classmethod
    def check_units(cls, v):
        return _validate_units_dict(v)

    @field_validator("reference_ranges", mode="before")
    @classmethod
    def check_ref_ranges(cls, v):
        return _validate_reference_ranges_dict(v)

    @field_validator("processing_status")
    @classmethod
    def check_status(cls, v: Optional[str]) -> str:
        clean = (v or "confirmed").strip().lower()
        if clean not in ALLOWED_PROCESSING_STATUSES:
            raise ValueError(
                f"processing_status must be one of: {', '.join(sorted(ALLOWED_PROCESSING_STATUSES))}."
            )
        return clean

    @model_validator(mode="after")
    def check_units_and_content(self):
        # Every entered numeric biomarker must preserve an explicit valid unit
        for key in BIOMARKER_KEYS:
            if getattr(self, key) is not None and not self.units.get(key):
                raise ValueError(f"Please select/confirm the laboratory unit for {key}.")

        has_marker = any(getattr(self, key) is not None for key in BIOMARKER_KEYS)
        has_file = bool(self.storage_path or self.original_file_path)
        if not has_marker and not has_file:
            raise ValueError(
                "Please upload a blood report file or enter at least one biomarker value."
            )
        return self


class BloodReportUpdate(BaseModel):
    patient_name: Optional[str] = Field(None, max_length=120)
    report_date: Optional[str] = None
    laboratory_name: Optional[str] = Field(None, max_length=120)

    hemoglobin: Union[float, str, None] = None
    vitamin_d: Union[float, str, None] = None
    vitamin_b12: Union[float, str, None] = None
    serum_iron: Union[float, str, None] = None
    calcium: Union[float, str, None] = None

    display_values: Optional[Dict[str, str]] = None
    units: Optional[Dict[str, str]] = None
    reference_ranges: Optional[Dict[str, Optional[str]]] = None
    confirmed_report_data: Optional[Dict[str, Any]] = None
    processing_status: Optional[str] = "confirmed"
    extraction_status: Optional[str] = None
    user_confirmed: bool = False

    @field_validator("report_date")
    @classmethod
    def check_report_date(cls, v: Optional[str]) -> Optional[str]:
        if v is None or str(v).strip() == "":
            return None
        clean = str(v).strip()[:10]
        try:
            date_cls.fromisoformat(clean)
        except ValueError:
            raise ValueError("report_date must be in YYYY-MM-DD format.")
        return clean

    @field_validator("hemoglobin")
    @classmethod
    def check_hemoglobin(cls, v: Union[float, str, None]) -> Optional[float]:
        return _validate_positive_finite(v, "Hemoglobin")

    @field_validator("vitamin_d")
    @classmethod
    def check_vitamin_d(cls, v: Union[float, str, None]) -> Optional[float]:
        return _validate_positive_finite(v, "Vitamin D")

    @field_validator("vitamin_b12")
    @classmethod
    def check_vitamin_b12(cls, v: Union[float, str, None]) -> Optional[float]:
        return _validate_positive_finite(v, "Vitamin B12")

    @field_validator("serum_iron")
    @classmethod
    def check_serum_iron(cls, v: Union[float, str, None]) -> Optional[float]:
        return _validate_positive_finite(v, "Serum Iron")

    @field_validator("calcium")
    @classmethod
    def check_calcium(cls, v: Union[float, str, None]) -> Optional[float]:
        return _validate_positive_finite(v, "Calcium")

    @field_validator("units", mode="before")
    @classmethod
    def check_units(cls, v):
        if v is None:
            return None
        return _validate_units_dict(v)

    @field_validator("reference_ranges", mode="before")
    @classmethod
    def check_ref_ranges(cls, v):
        if v is None:
            return None
        return _validate_reference_ranges_dict(v)

    @field_validator("processing_status")
    @classmethod
    def check_status(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        clean = v.strip().lower()
        if clean not in ALLOWED_PROCESSING_STATUSES:
            raise ValueError(
                f"processing_status must be one of: {', '.join(sorted(ALLOWED_PROCESSING_STATUSES))}."
            )
        return clean

    @model_validator(mode="after")
    def check_units_present(self):
        units = self.units or {}
        for key in BIOMARKER_KEYS:
            if getattr(self, key) is not None and not units.get(key):
                raise ValueError(f"Please select/confirm the laboratory unit for {key}.")
        return self
