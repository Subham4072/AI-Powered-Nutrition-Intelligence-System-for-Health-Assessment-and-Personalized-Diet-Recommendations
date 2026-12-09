"""
Backend PDF Validation, Multi-Page Text Extraction, Hybrid Per-Page OCR,
and Biomarker Parsing Service.

Features:
- Processes ALL pages of a PDF (no 10-page truncation).
- Reconstructs visual table rows using PyMuPDF word coordinates (`get_text("words")`)
  so columnar laboratory reports stay aligned on horizontal lines.
- Runs RapidOCR only on scanned pages lacking sufficient extractable text.
- Preserves inequality qualifiers (e.g. `<148`), decimal precision strings, exact
  units (`micro g/dL`, `g/dL`, `ng/mL`, `pg/mL`, `mg/dL`, etc.), lab reference ranges,
  and source page numbers.
- Strictly avoids confusing HbA1c/MCH with Hemoglobin or Ferritin/TIBC/Transferrin
  with Serum Iron, and never fabricates missing values or reference ranges.
"""

import io
import os
import re
import tempfile
import threading
import logging
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import pymupdf as fitz  # PyMuPDF
from PIL import Image, UnidentifiedImageError

logger = logging.getLogger("vitanex.ocr")

MAX_OCR_FALLBACK_PAGES = 25
MIN_MEANINGFUL_PAGE_CHARS = 30
MIN_MEANINGFUL_PAGE_ALPHA = 8

_ocr_lock = threading.Lock()
_ocr_engine = None


def _get_ocr_engine():
    """Lazy-initialize RapidOCR engine once per process."""
    global _ocr_engine
    if _ocr_engine is not None:
        return _ocr_engine
    with _ocr_lock:
        if _ocr_engine is None:
            from rapidocr_onnxruntime import RapidOCR

            _ocr_engine = RapidOCR()
    return _ocr_engine


def validate_uploaded_document(
    content: bytes, filename: str, content_type: str, max_bytes: int
) -> str:
    """
    Validate extension, MIME consistency, size, emptiness, and actual binary structure.
    Returns canonical normalized MIME type (`application/pdf`, `image/png`, or `image/jpeg`).
    """
    if not content or len(content) == 0:
        raise ValueError("The uploaded file is empty (0 bytes).")

    if len(content) > max_bytes:
        max_mb = max_bytes // (1024 * 1024)
        raise ValueError(f"File exceeds maximum allowed size of {max_mb} MB.")

    ext = os.path.splitext((filename or "").lower())[1]
    allowed_exts = {".pdf", ".png", ".jpg", ".jpeg"}
    if ext not in allowed_exts:
        raise ValueError("Unsupported file extension. Allowed extensions: .pdf, .png, .jpg, .jpeg.")

    ct = (content_type or "").lower().strip()

    if ext == ".pdf":
        if ct and ct not in ("application/pdf", "application/x-pdf", "application/octet-stream"):
            raise ValueError(f"MIME type '{ct}' does not match .pdf file extension.")
        if not content.lstrip().startswith(b"%PDF-"):
            raise ValueError("Invalid PDF file format: missing '%PDF-' header.")
        return "application/pdf"

    if ct and not (ct.startswith("image/") or ct == "application/octet-stream"):
        raise ValueError(f"MIME type '{ct}' does not match image file extension.")

    try:
        with Image.open(io.BytesIO(content)) as img:
            img.verify()
            fmt = (img.format or "").upper()
    except (UnidentifiedImageError, Exception):
        raise ValueError("Corrupted or invalid image file. Could not decode image contents.")

    if fmt == "PNG" and ext == ".png":
        return "image/png"
    if fmt in ("JPEG", "JPG") and ext in (".jpg", ".jpeg"):
        return "image/jpeg"
    raise ValueError("Image contents do not match the file extension.")


def _run_rapidocr_on_png_bytes(image_bytes: bytes) -> str:
    engine = _get_ocr_engine()
    with Image.open(io.BytesIO(image_bytes)) as pil_img:
        rgb_img = pil_img.convert("RGB")
        import numpy as np

        img_array = np.array(rgb_img)

    result, _ = engine(img_array)
    if not result:
        return ""

    sorted_boxes = sorted(
        result,
        key=lambda box: (round((box[0][0][1] + box[0][2][1]) / 2.0 / 14.0), box[0][0][0]),
    )
    lines: List[str] = []
    current_row_y: Optional[int] = None
    current_tokens: List[str] = []
    for item in sorted_boxes:
        coords, text, _score = item[0], str(item[1]).strip(), item[2]
        if not text:
            continue
        row_bucket = round((coords[0][1] + coords[2][1]) / 2.0 / 14.0)
        if current_row_y is None or abs(row_bucket - current_row_y) <= 1:
            current_tokens.append(text)
            if current_row_y is None:
                current_row_y = row_bucket
        else:
            lines.append(" ".join(current_tokens))
            current_row_y = row_bucket
            current_tokens = [text]
    if current_tokens:
        lines.append(" ".join(current_tokens))
    return "\n".join(lines)


def _extract_visual_lines_from_pdf_page(page) -> str:
    """
    Reconstruct horizontal table rows from PyMuPDF word coordinates (`get_text("words")`)
    so columnar laboratory PDFs stay aligned on the same line, with plain `get_text("text")` fallback.
    """
    words = page.get_text("words") or []
    if not words:
        return page.get_text("text") or ""

    # words tuple: (x0, y0, x1, y1, word, block_no, line_no, word_no)
    sorted_words = sorted(words, key=lambda w: (round(((w[1] + w[3]) / 2.0) / 5.0), w[0]))
    rows: List[List[Tuple[float, str]]] = []
    current_row: List[Tuple[float, str]] = []
    current_y: Optional[float] = None

    for w in sorted_words:
        x0, y0, _x1, y1, text = w[0], w[1], w[2], w[3], str(w[4]).strip()
        if not text:
            continue
        yc = (y0 + y1) / 2.0
        if current_y is None or abs(yc - current_y) <= 4.5:
            current_row.append((x0, text))
            if current_y is None:
                current_y = yc
        else:
            current_row.sort(key=lambda t: t[0])
            rows.append(current_row)
            current_row = [(x0, text)]
            current_y = yc

    if current_row:
        current_row.sort(key=lambda t: t[0])
        rows.append(current_row)

    return "\n".join(" ".join(tok for _, tok in r) for r in rows)


def extract_pages_and_method(
    content: bytes, normalized_mime: str
) -> Tuple[List[Dict[str, Any]], str, int]:
    """
    Extract text page-by-page across EVERY page of the PDF (or image).
    Uses direct PDF text extraction first per page, invoking RapidOCR ONLY on pages
    lacking sufficient extractable text.
    Returns `(pages_list, overall_method, page_count)`.
    """
    if normalized_mime != "application/pdf":
        text = _run_rapidocr_on_png_bytes(content)
        logger.info("[BloodReportsOCR] Processed 1 image page via RapidOCR.")
        return [{"page": 1, "text": text, "method": "image_ocr"}], "image_ocr", 1

    tmp_path: Optional[str] = None
    doc = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            tmp.write(content)
            tmp_path = tmp.name

        try:
            doc = fitz.open(tmp_path)
        except Exception:
            raise ValueError("Corrupted or malformed PDF document. Unable to parse PDF structure.")

        if doc.is_encrypted:
            raise ValueError("Encrypted or password-protected PDF files are not supported.")

        page_count = len(doc)
        if page_count == 0:
            raise ValueError("The uploaded PDF contains zero pages.")

        logger.info(f"[BloodReportsOCR] Processing PDF with {page_count} page(s)...")

        pages_output: List[Dict[str, Any]] = []
        text_pages = 0
        ocr_pages = 0
        zoom_matrix = fitz.Matrix(2.0, 2.0)

        for page_idx in range(page_count):
            page_num = page_idx + 1
            page = doc[page_idx]

            visual_text = _extract_visual_lines_from_pdf_page(page)
            raw_text = page.get_text("text") or ""
            best_text = visual_text if len(visual_text.strip()) >= len(raw_text.strip()) else raw_text

            # Also merge both views if raw_text preserved different ordering cleanly
            alpha_count = len(re.sub(r"[^A-Za-z]", "", best_text))

            if len(best_text.strip()) >= MIN_MEANINGFUL_PAGE_CHARS and alpha_count >= MIN_MEANINGFUL_PAGE_ALPHA:
                text_pages += 1
                pages_output.append(
                    {
                        "page": page_num,
                        "text": visual_text,
                        "raw_text": raw_text,
                        "method": "pdf_text",
                    }
                )
                logger.debug(
                    f"[BloodReportsOCR] Page {page_num}/{page_count}: direct text extracted ({len(visual_text)} chars)."
                )
            elif ocr_pages < MAX_OCR_FALLBACK_PAGES:
                pix = page.get_pixmap(matrix=zoom_matrix, alpha=False)
                png_bytes = pix.tobytes("png")
                ocr_text = _run_rapidocr_on_png_bytes(png_bytes)
                ocr_pages += 1
                pages_output.append(
                    {
                        "page": page_num,
                        "text": ocr_text,
                        "raw_text": ocr_text,
                        "method": "pdf_ocr",
                    }
                )
                logger.info(
                    f"[BloodReportsOCR] Page {page_num}/{page_count}: insufficient direct text -> OCR fallback ({len(ocr_text)} chars)."
                )
            else:
                pages_output.append(
                    {
                        "page": page_num,
                        "text": best_text,
                        "raw_text": raw_text,
                        "method": "pdf_text",
                    }
                )

        if ocr_pages > 0 and text_pages == 0:
            overall_method = "pdf_ocr"
        elif ocr_pages > 0:
            overall_method = "hybrid_pdf_ocr"
        else:
            overall_method = "pdf_text"

        logger.info(
            f"[BloodReportsOCR] Completed {page_count} pages (text_pages={text_pages}, ocr_pages={ocr_pages}, method={overall_method})."
        )
        return pages_output, overall_method, page_count
    finally:
        if doc is not None:
            try:
                doc.close()
            except Exception:
                pass
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except Exception:
                pass


def extract_text_and_method(
    content: bytes, normalized_mime: str
) -> Tuple[str, str, int]:
    """Compatibility helper returning combined text across all extracted pages."""
    pages_data, method, page_count = extract_pages_and_method(content, normalized_mime)
    combined = "\n".join(
        f"--- Page {p['page']} ---\n{p['text']}" for p in pages_data if p.get("text")
    )
    return combined, method, page_count


_UNIT_CANONICAL = {
    "g/dl": "g/dL",
    "gm/dl": "gm/dL",
    "gms/dl": "g/dL",
    "gm%": "g%",
    "g%": "g%",
    "g/l": "g/L",
    "ng/ml": "ng/mL",
    "nmol/l": "nmol/L",
    "pg/ml": "pg/mL",
    "pmol/l": "pmol/L",
    "ng/l": "ng/L",
    "micro g/dl": "micro g/dL",
    "microg/dl": "micro g/dL",
    "micro-g/dl": "micro g/dL",
    "micro gm/dl": "micro g/dL",
    "ug/dl": "µg/dL",
    "mcg/dl": "mcg/dL",
    "µg/dl": "µg/dL",
    "umol/l": "µmol/L",
    "µmol/l": "µmol/L",
    "mg/dl": "mg/dL",
    "mmol/l": "mmol/L",
    "meq/l": "mEq/L",
}


def _normalize_unit(raw_unit: Optional[str]) -> str:
    if not raw_unit:
        return ""
    clean = re.sub(r"\s+", " ", raw_unit.strip().replace("μ", "µ"))
    return _UNIT_CANONICAL.get(clean.lower(), clean)


def _normalize_date_str(raw_date: str) -> str:
    clean = re.sub(r"\s+", " ", raw_date.strip().replace(".", "-").replace("/", "-"))
    for fmt in (
        "%Y-%m-%d",
        "%d-%m-%Y",
        "%m-%d-%Y",
        "%d-%m-%y",
        "%b %d, %Y",
        "%B %d, %Y",
        "%b %d %Y",
        "%B %d %Y",
        "%d %b %Y",
        "%d %B %Y",
        "%d-%b-%Y",
        "%d-%B-%Y",
    ):
        try:
            return datetime.strptime(clean, fmt).date().isoformat()
        except ValueError:
            continue
    return ""


def _extract_reference_range(text_window: str, val_end_idx: int, unit_hint: str) -> str:
    """
    Extract laboratory-supplied reference range ONLY when explicitly present.
    Never invents or fabricates a default reference range.
    """
    after_val = text_window[val_end_idx:]
    range_match = re.search(
        r"(?:bio\.?\s*ref\.?\s*(?:interval|range)?|ref(?:erence)?\.?\s*(?:range|interval)?\s*[:\-]?\s*)?(\d+(?:\.\d+)?\s*(?:-|–|to)\s*\d+(?:\.\d+)?)",
        after_val,
        flags=re.IGNORECASE,
    )
    if range_match:
        rng = re.sub(r"\s*(?:to|–|-)\s*", " - ", range_match.group(1)).strip()
        tail_after = after_val[range_match.end():range_match.end() + 18].lower()
        if unit_hint and unit_hint.lower() not in tail_after:
            return f"{rng} {unit_hint}".strip()
        return rng

    bound_match = re.search(
        r"(?:ref(?:erence)?\.?\s*(?:range)?|normal|desirable|sufficiency)?\s*[:\-]?\s*([<>]=?\s*\d+(?:\.\d+)?)",
        after_val,
        flags=re.IGNORECASE,
    )
    if bound_match:
        return bound_match.group(1).strip()

    return ""


BIOMARKER_SPECS = [
    {
        "key": "hemoglobin",
        "label": "Hemoglobin",
        "include": re.compile(r"\b(?:ha?emoglobin|hgb|hb)\b", re.IGNORECASE),
        "exclude_line": re.compile(
            r"\b(?:hba1c|a1c|glycat|glycosyl|mean\s+corpuscular|mchc|mch\b|fetal|retic|urine\s+hb)\b",
            re.IGNORECASE,
        ),
        "unit_pattern": r"(g/dl|gm/dl|gms/dl|gm%|g%|g/l)",
        "min_plausible": 1.0,
        "max_plausible": 300.0,
    },
    {
        "key": "vitamin_d",
        "label": "Vitamin D (25-OH)",
        "include": re.compile(
            r"(?:25\s*(?:\(\s*oh\s*\)|[- ]?\s*(?:oh|hydroxy))\s*(?:total\s*)?(?:vitamin|vit)?\s*\.?\s*d[23]?\b|vitamin\s*d[23]?\b(?:\s*(?:\(\s*25[-\s]*oh\s*\)|,\s*25[-\s]*(?:oh|hydroxy)|total))?|\bvit\.?\s*d\b(?:\s*total)?|\bcalcidiol\b)",
            re.IGNORECASE,
        ),
        "exclude_line": re.compile(
            r"(?:1\s*,\s*25\s*[-]?\s*dihydroxy|binding\s*protein|receptor)",
            re.IGNORECASE,
        ),
        "unit_pattern": r"(ng/ml|nmol/l)",
        "min_plausible": 0.5,
        "max_plausible": 500.0,
    },
    {
        "key": "vitamin_b12",
        "label": "Vitamin B12",
        "include": re.compile(
            r"(?:vitamin\s*b\s*[-]?\s*12|vit\.?\s*b\s*[-]?\s*12|cyanocobalamin|cobalamin|\bb\s*[-]?\s*12\b)",
            re.IGNORECASE,
        ),
        "exclude_line": re.compile(
            r"(?:folate|folic|vitamin\s*b[12369]\b|b12\s+binding|intrinsic\s+factor)",
            re.IGNORECASE,
        ),
        "unit_pattern": r"(pg/ml|pmol/l|ng/l)",
        "min_plausible": 5.0,
        "max_plausible": 5000.0,
    },
    {
        "key": "serum_iron",
        "label": "Serum Iron",
        "include": re.compile(
            r"(?:serum\s*iron|iron\s*,?\s*serum|iron\s*\(\s*serum\s*\)|\biron\b)",
            re.IGNORECASE,
        ),
        # Strictly exclude related but distinct iron-panel analytes & headings
        "exclude_line": re.compile(
            r"(?:ferritin|tibc|uibc|binding\s*capacity|iron\s*binding|saturation|transferrin|tsat|iron\s*profile|iron\s*studies)",
            re.IGNORECASE,
        ),
        "unit_pattern": r"(micro\s*-?\s*g(?:m)?/dl|µg/dl|ug/dl|mcg/dl|μg/dl|µmol/l|umol/l|μmol/l)",
        "min_plausible": 1.0,
        "max_plausible": 1000.0,
    },
    {
        "key": "calcium",
        "label": "Calcium",
        "include": re.compile(
            r"(?:serum\s*calcium|total\s*calcium|calcium\s*,?\s*(?:serum|total)|\bcalcium\b)",
            re.IGNORECASE,
        ),
        "exclude_line": re.compile(
            r"(?:ionized|ionised|urine|urinary|coronary|calcium\s*score|corrected\s+calcium)",
            re.IGNORECASE,
        ),
        "unit_pattern": r"(mg/dl|mmol/l|meq/l)",
        "min_plausible": 0.5,
        "max_plausible": 30.0,
    },
]

_ANY_OTHER_TEST_HEADER = re.compile(
    r"\b(?:ferritin|tibc|uibc|transferrin|hba1c|cholesterol|triglycerides|hdl|ldl|tsh|t3|t4|glucose|creatinine|urea|uric\s+acid|bilirubin|sgot|sgpt|alkaline|sodium|potassium|chloride|phosphorus|magnesium)\b",
    re.IGNORECASE,
)


def _match_spec_on_window(
    spec: Dict[str, Any], window_text: str, page_num: int
) -> Optional[Dict[str, Any]]:
    """
    Search a candidate line/window after a matched biomarker label for a non-range test result.
    Preserves `<` / `>` inequality qualifiers and exact decimal formatting strings.
    """
    inc = spec["include"].search(window_text)
    if not inc:
        return None

    tail = window_text[inc.end():]
    unit_pat = spec["unit_pattern"]

    # Prefer matches paired with an expected laboratory unit, supporting optional qualifier (<, <=, >, >=)
    # and ensuring the matched value is NOT the lower bound of a range like "13.0 - 17.0".
    val_with_unit_re = re.compile(
        rf"([<>]=?)?\s*(\d{{1,4}}(?:\.\d{{1,3}})?)(?!\s*(?:-|–|to)\s*\d)\s*(?:{unit_pat})",
        flags=re.IGNORECASE,
    )
    vm = val_with_unit_re.search(tail)

    raw_unit = ""
    if vm:
        qualifier = (vm.group(1) or "").strip()
        num_str = vm.group(2).strip()
        raw_unit = vm.group(3)
        match_end = vm.end()
    else:
        # Fallback when unit appears slightly further or on another token (e.g. "Hemoglobin 14.5")
        val_only_re = re.compile(
            r"^[^0-9<>]{0,45}?([<>]=?)?\s*(\d{1,4}(?:\.\d{1,3})?)(?!\s*(?:-|–|to)\s*\d)",
            flags=re.IGNORECASE,
        )
        vm2 = val_only_re.search(tail)
        if not vm2:
            return None
        qualifier = (vm2.group(1) or "").strip()
        num_str = vm2.group(2).strip()
        match_end = vm2.end()
        um = re.search(unit_pat, tail[match_end:match_end + 40], flags=re.IGNORECASE)
        if um:
            raw_unit = um.group(1)

    try:
        num_val = float(num_str)
    except ValueError:
        return None

    if not (spec["min_plausible"] <= num_val <= spec["max_plausible"]):
        return None

    norm_unit = _normalize_unit(raw_unit)
    ref_range = _extract_reference_range(tail, match_end, norm_unit)
    display_val = f"{qualifier}{num_str}" if qualifier else num_str

    return {
        "value": display_val,
        "numeric_value": num_val,
        "qualifier": qualifier,
        "unit": norm_unit,
        "reference_range": ref_range,
        "source_page": page_num,
        "extraction_status": "extracted",
    }


def _scan_lines_for_biomarker(
    spec: Dict[str, Any], lines: List[str], page_num: int
) -> Optional[Dict[str, Any]]:
    for i, line in enumerate(lines):
        if not spec["include"].search(line):
            continue
        if spec["exclude_line"].search(line):
            continue

        # 1. Try single reconstructed visual row first
        hit = _match_spec_on_window(spec, line, page_num)
        if hit:
            return hit

        # 2. Try 2..4 line wrapped table lookahead if column layout placed value below label
        combined_lines = [line]
        for offset in range(1, 5):
            if i + offset >= len(lines):
                break
            nxt = lines[i + offset]
            if spec["exclude_line"].search(nxt) or _ANY_OTHER_TEST_HEADER.search(nxt):
                break
            combined_lines.append(nxt)
            hit = _match_spec_on_window(spec, " ".join(combined_lines), page_num)
            if hit:
                return hit

    return None


def parse_blood_report_pages(pages_data: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Parse laboratory metadata and all 5 nutritional biomarkers across all PDF pages.
    Preserves exact values (including `<148`), units (`micro g/dL`, `g/dL`, etc.),
    laboratory reference ranges, and source page numbers without fabrication.
    """
    patient_name = ""
    report_date = ""
    lab_name = ""

    for page_obj in pages_data:
        page_text = "\n".join(
            filter(None, [page_obj.get("text", ""), page_obj.get("raw_text", "")])
        )
        if not patient_name:
            pm = re.search(
                r"(?:Patient(?:\s*Name)?|Client\s*Name|Name)\s*[:\-]\s*([A-Za-z][A-Za-z\s\.]{1,40})(?:\s+(?:Age|Sex|Gender|DOB|ID|Date)|\n|$)",
                page_text,
                flags=re.IGNORECASE,
            )
            if pm:
                patient_name = re.sub(r"\s+", " ", pm.group(1)).strip()

        if not report_date:
            dm = re.search(
                r"(?:Report\s*Date|Date\s*of\s*Report|Reported\s*(?:On|Date)|Collected\s*(?:On|Date)|Sample\s*Date|Test\s*Date)\s*[:\-]?\s*(\d{4}[-/\.]\d{1,2}[-/\.]\d{1,2}|\d{1,2}[-/\.]\d{1,2}[-/\.]\d{2,4}|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{1,2},?\s+\d{4}|\d{1,2}[-\s]+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*[-\s]+\d{4})",
                page_text,
                flags=re.IGNORECASE,
            )
            if dm:
                report_date = _normalize_date_str(dm.group(1))

        if not lab_name:
            lm = re.search(
                r"(?:Laboratory(?:\s*Name)?|Diagnostic\s*Cent(?:er|re)|Pathology\s*Lab)\s*[:\-]\s*([A-Za-z0-9\s,\.&\-]{3,60})(?:\n|$)",
                page_text,
                flags=re.IGNORECASE,
            )
            if lm:
                lab_name = lm.group(1).strip()

    biomarkers: Dict[str, Dict[str, Any]] = {}
    detected_keys: List[str] = []
    missing_keys: List[str] = []

    for spec in BIOMARKER_SPECS:
        found: Optional[Dict[str, Any]] = None

        for page_obj in pages_data:
            page_num = int(page_obj.get("page") or 1)
            # Check reconstructed visual lines first, then raw lines as backup
            for variant_key in ("text", "raw_text"):
                txt = page_obj.get(variant_key) or ""
                if not txt:
                    continue
                lines = [re.sub(r"\s+", " ", ln).strip() for ln in txt.splitlines() if ln.strip()]
                found = _scan_lines_for_biomarker(spec, lines, page_num)
                if found:
                    break
            if found:
                break

        if found:
            detected_keys.append(spec["key"])
            biomarkers[spec["key"]] = found
        else:
            missing_keys.append(spec["key"])
            biomarkers[spec["key"]] = {
                "value": None,
                "numeric_value": None,
                "qualifier": "",
                "unit": "",
                "reference_range": "",
                "source_page": None,
                "extraction_status": "unavailable",
            }

    logger.info(
        f"[BloodReportsOCR] Biomarker parse complete: detected={detected_keys}, unavailable={missing_keys}."
    )

    return {
        "patient_name": patient_name,
        "report_date": report_date,
        "laboratory_name": lab_name,
        "biomarkers": biomarkers,
    }


def parse_blood_report_text(raw_text: str) -> Dict[str, Any]:
    """Compatibility wrapper splitting text blocks cleanly into page records."""
    return parse_blood_report_pages([{"page": 1, "text": raw_text or "", "raw_text": raw_text or ""}])
