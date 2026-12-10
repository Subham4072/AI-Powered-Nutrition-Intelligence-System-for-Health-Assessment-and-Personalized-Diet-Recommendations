"""
Bayesian Evidence Updating Using Confirmed Laboratory Blood Report Biomarkers.

Implements mathematically sound Bayes' theorem updating in log-odds space:
    log_odds_posterior = log_odds_prior + sum_i ln(LR_i)
    posterior_prob = sigmoid(log_odds_posterior)

Strict scientific & safety boundaries:
1. Prior probability comes solely from dietary + demographic + symptom ML model
   (blood biomarkers are NEVER part of `X`, avoiding feature double counting).
2. Supported biomarker conversions normalize standard laboratory units (`ng/mL` vs `nmol/L`,
   `pg/mL` vs `pmol/L`, `ug/dL` vs `umol/L`, `mg/dL` vs `mmol/L`, `g/dL` vs `g/L`).
   Unknown units are rejected cleanly without guessing.
3. Targets without configured biomarker rules (`def_protein`, `def_vitamin_c`, `def_zinc`,
   `def_magnesium`, `def_folate_b9`, `def_vitamin_a`) preserve prior probabilities and
   explicitly return `bayesian_status = "not_configured"`.
4. Outputs remain experimental updated risk scores, not medical diagnoses.
"""

from __future__ import annotations

import math
import re
from typing import Any, Dict, List, Optional, Tuple

from ml_engine.config import EXPERIMENTAL_DISCLAIMER, TARGET_COLUMNS, TARGET_METADATA

EXPERIMENTAL_LIKELIHOOD_BASIS = "experimental_heuristic_clinical_bands"

# Documented reference threshold cutoffs paired with heuristic experimental LRs:
# NOTE: Cutoffs follow published WHO/IOM/clinical reference bands, while all LR scalars
# below are unvalidated heuristic weights for educational risk refinement ONLY.
CLINICAL_REFERENCE_NOTES = {
    "vitamin_d": "25(OH)D thresholds: <20 ng/mL deficient, 20-29.9 ng/mL insufficient, >=30 ng/mL sufficient (Endocrine Society / IOM). LRs are experimental heuristic scalars.",
    "vitamin_b12": "Serum B12 thresholds: <200 pg/mL low/deficient, 200-299 pg/mL borderline, >=300 pg/mL adequate. LRs are experimental heuristic scalars.",
    "serum_iron": "Serum Iron thresholds: <60 ug/dL (M) / <50 ug/dL (F) low, >=60 ug/dL normal-range; indeterminate zone when gender unknown. LRs are experimental heuristic scalars.",
    "hemoglobin": "Hemoglobin WHO thresholds: <13.0 g/dL (adult M) / <12.0 g/dL (adult F) low; neutral between 12-13 g/dL if gender unknown. LRs are experimental heuristic scalars.",
    "calcium": "Total Serum Calcium is homeostatically maintained by PTH/Vitamin D; normal serum calcium (>=8.5 mg/dL) uses neutral LR=1.0 so it never masks dietary calcium insufficiency.",
}


def _logit(p: float) -> float:
    clamped = min(max(float(p), 0.005), 0.995)
    return math.log(clamped / (1.0 - clamped))


def _sigmoid(x: float) -> float:
    if x >= 0:
        z = math.exp(-x)
        return 1.0 / (1.0 + z)
    z = math.exp(x)
    return z / (1.0 + z)


def _parse_numeric_and_comparator(raw_val: Any) -> Tuple[Optional[float], str]:
    """
    Parse laboratory value preserving left-censored `<` or `>` flags (e.g. `<148`).
    Returns `(numeric_value, comparator)` where comparator is one of `("", "<", "<=", ">", ">=")`.
    """
    if raw_val is None or raw_val == "":
        return None, ""
    if isinstance(raw_val, (int, float)):
        num = float(raw_val)
        if not math.isfinite(num) or num <= 0:
            raise ValueError(f"Biomarker value must be positive and finite, got {raw_val!r}.")
        return num, ""

    text = str(raw_val).strip()
    m = re.match(r"^(<=|>=|<|>)?\s*(\d+(?:\.\d+)?)$", text)
    if not m:
        raise ValueError(f"Invalid biomarker numeric format: {raw_val!r}.")
    comp = m.group(1) or ""
    num = float(m.group(2))
    if not math.isfinite(num) or num <= 0:
        raise ValueError(f"Biomarker value must be > 0, got {raw_val!r}.")
    return num, comp


def _normalize_biomarker_to_canonical(
    biomarker: str,
    raw_value: Any,
    unit: Optional[str],
) -> Optional[Dict[str, Any]]:
    """
    Normalize lab measurement into canonical evaluation units without silent guesses.
    Returns dict with canonical_value, canonical_unit, comparator, and original value/unit.
    """
    num, comp = _parse_numeric_and_comparator(raw_value)
    if num is None:
        return None

    clean_unit = (unit or "").strip().replace("μ", "µ")
    u_low = clean_unit.lower()
    if not u_low:
        raise ValueError(
            f"Explicit laboratory unit is required for biomarker '{biomarker}'; missing units are never silently assumed."
        )

    if biomarker == "vitamin_d":
        if u_low == "ng/ml":
            canon = num
            used_unit = clean_unit
        elif u_low == "nmol/l":
            canon = round(num * 0.40064, 3)  # 1 nmol/L 25(OH)D = 0.40064 ng/mL
            used_unit = clean_unit
        else:
            raise ValueError(f"Unsupported unit '{unit}' for vitamin_d. Expected ng/mL or nmol/L.")
        return {"canonical_value": canon, "canonical_unit": "ng/mL", "comparator": comp, "raw_unit": used_unit}

    if biomarker == "vitamin_b12":
        if u_low in ("pg/ml", "ng/l"):
            canon = num
            used_unit = clean_unit
        elif u_low == "pmol/l":
            canon = round(num * 1.355, 3)  # 1 pmol/L B12 = 1.355 pg/mL
            used_unit = clean_unit
        else:
            raise ValueError(f"Unsupported unit '{unit}' for vitamin_b12. Expected pg/mL, ng/L, or pmol/L.")
        return {"canonical_value": canon, "canonical_unit": "pg/mL", "comparator": comp, "raw_unit": used_unit}

    if biomarker == "serum_iron":
        if u_low in ("micro g/dl", "µg/dl", "ug/dl", "mcg/dl"):
            canon = num
            used_unit = clean_unit
        elif u_low in ("µmol/l", "umol/l"):
            canon = round(num * 5.5866, 3)  # 1 umol/L Fe = 5.5866 ug/dL
            used_unit = clean_unit
        else:
            raise ValueError(f"Unsupported unit '{unit}' for serum_iron. Expected ug/dL or umol/L.")
        return {"canonical_value": canon, "canonical_unit": "µg/dL", "comparator": comp, "raw_unit": used_unit}

    if biomarker == "hemoglobin":
        if u_low in ("g/dl", "gm/dl", "g%"):
            canon = num
            used_unit = clean_unit
        elif u_low == "g/l":
            canon = round(num / 10.0, 3)
            used_unit = clean_unit
        else:
            raise ValueError(f"Unsupported unit '{unit}' for hemoglobin. Expected g/dL or g/L.")
        return {"canonical_value": canon, "canonical_unit": "g/dL", "comparator": comp, "raw_unit": used_unit}

    if biomarker == "calcium":
        if u_low in ("mg/dl", "meq/l"):
            canon = num if u_low != "meq/l" else round(num * 2.004, 3)
            used_unit = clean_unit
        elif u_low == "mmol/l":
            canon = round(num * 4.008, 3)  # 1 mmol/L Ca = 4.008 mg/dL
            used_unit = clean_unit
        else:
            raise ValueError(f"Unsupported unit '{unit}' for calcium. Expected mg/dL, mmol/L, or mEq/L.")
        return {"canonical_value": canon, "canonical_unit": "mg/dL", "comparator": comp, "raw_unit": used_unit}

    raise ValueError(f"Unsupported biomarker key: {biomarker}")


def _evaluate_biomarker_likelihood_ratio(
    biomarker: str,
    norm: Dict[str, Any],
    gender_female: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Assign experimental heuristic likelihood ratios anchored to published clinical reference cutoffs.
    NOT empirically calibrated from cohort diagnostic sensitivity/specificity studies.
    """
    val = norm["canonical_value"]
    comp = norm["comparator"]
    is_below_thresh = comp in ("<", "<=")
    gender_note: Optional[str] = None
    clinical_note: Optional[str] = None

    if biomarker == "vitamin_d":
        if val < 12.0 or (is_below_thresh and val <= 20.0):
            lr, status_txt = 12.0, "severely_low_below_12_ng_mL"
        elif val < 20.0:
            lr, status_txt = 8.0, "low_deficient_below_20_ng_mL"
        elif val < 30.0:
            lr, status_txt = 1.6, "insufficient_20_to_29_ng_mL"
        elif val >= 40.0:
            lr, status_txt = 0.08, "optimal_sufficient_above_40_ng_mL"
        else:
            lr, status_txt = 0.15, "sufficient_30_to_39_ng_mL"

    elif biomarker == "vitamin_b12":
        if val < 150.0 or (is_below_thresh and val <= 200.0):
            lr, status_txt = 12.0, "severely_low_below_150_pg_mL"
        elif val < 200.0:
            lr, status_txt = 8.0, "low_deficient_below_200_pg_mL"
        elif val < 300.0:
            lr, status_txt = 2.0, "borderline_200_to_299_pg_mL"
        elif val >= 400.0:
            lr, status_txt = 0.08, "adequate_above_400_pg_mL"
        else:
            lr, status_txt = 0.18, "adequate_300_to_399_pg_mL"

    elif biomarker == "serum_iron":
        if gender_female is None:
            if val < 35.0 or (is_below_thresh and val <= 50.0):
                lr, status_txt = 10.0, "markedly_low_below_35_ug_dL"
            elif val < 50.0:
                lr, status_txt = 5.5, "low_below_universal_50_ug_dL_cutoff"
            elif val < 60.0:
                lr, status_txt = 1.0, "sex_specific_borderline_50_to_60_ug_dL_neutral"
                gender_note = (
                    "Gender unknown; serum iron falls between female (50 ug/dL) and male (60 ug/dL) "
                    "lower reference thresholds, so neutral LR=1.0 applied without assuming male cutoff."
                )
            elif val <= 170.0:
                lr, status_txt = 0.25, "normal_serum_iron"
            else:
                lr, status_txt = 0.15, "elevated_serum_iron"
        else:
            low_cutoff = 50.0 if gender_female == 1.0 else 60.0
            if val < 35.0 or (is_below_thresh and val <= low_cutoff):
                lr, status_txt = 10.0, "markedly_low_below_35_ug_dL"
            elif val < low_cutoff:
                lr, status_txt = 5.5, f"low_below_{low_cutoff:g}_ug_dL"
            elif val <= 170.0:
                lr, status_txt = 0.25, "normal_serum_iron"
            else:
                lr, status_txt = 0.15, "elevated_serum_iron"

    elif biomarker == "hemoglobin":
        if gender_female is None:
            if val < 10.5 or (is_below_thresh and val <= 12.0):
                lr, status_txt = 4.0, "moderate_or_marked_anemia_below_12_g_dL"
            elif val < 12.0:
                lr, status_txt = 2.6, "low_below_universal_12_g_dL_cutoff"
            elif val < 13.0:
                lr, status_txt = 1.0, "sex_specific_borderline_12_to_13_g_dL_neutral"
                gender_note = (
                    "Gender unknown; hemoglobin falls between WHO female (12.0 g/dL) and male (13.0 g/dL) "
                    "anemia cutoffs, so neutral LR=1.0 applied without assuming male cutoff."
                )
            else:
                lr, status_txt = 0.55, "normal_hemoglobin"
        else:
            anemia_cutoff = 12.0 if gender_female == 1.0 else 13.0
            if val < anemia_cutoff - 1.5 or (is_below_thresh and val <= anemia_cutoff):
                lr, status_txt = 4.0, f"moderate_or_marked_anemia_below_{anemia_cutoff:g}_g_dL"
            elif val < anemia_cutoff:
                lr, status_txt = 2.6, f"mild_low_hemoglobin_below_{anemia_cutoff:g}_g_dL"
            else:
                lr, status_txt = 0.55, "normal_hemoglobin"

    elif biomarker == "calcium":
        if val < 8.0 or (is_below_thresh and val <= 8.5):
            lr, status_txt = 3.0, "hypocalcemia_below_8_0_mg_dL"
            clinical_note = (
                "Low serum calcium often reflects Vitamin D or parathyroid regulation rather than "
                "dietary calcium intake alone; conservative experimental LR applied."
            )
        elif val < 8.5:
            lr, status_txt = 2.0, "mild_low_calcium_below_8_5_mg_dL"
            clinical_note = (
                "Mildly low serum calcium does not uniquely indicate low dietary calcium intake."
            )
        else:
            lr, status_txt = 1.0, "normal_or_high_serum_calcium_neutral"
            clinical_note = (
                "Total serum calcium is homeostatically maintained by PTH/Vitamin D and does not exclude "
                "dietary calcium insufficiency; neutral LR=1.0 preserves ML prior risk."
            )
    else:
        raise ValueError(f"No likelihood function configured for biomarker '{biomarker}'.")

    return {
        "biomarker": biomarker,
        "canonical_value": val,
        "canonical_unit": norm["canonical_unit"],
        "comparator": comp,
        "clinical_band": status_txt,
        "likelihood_ratio": lr,
        "log_likelihood_ratio": round(math.log(lr), 5),
        "likelihood_basis": EXPERIMENTAL_LIKELIHOOD_BASIS,
        "gender_assumption_note": gender_note,
        "clinical_note": clinical_note,
        "reference_note": CLINICAL_REFERENCE_NOTES.get(biomarker, ""),
    }


def update_predictions_with_blood_evidence(
    prior_predictions: Dict[str, Any],
    blood_biomarkers: Dict[str, Any],
    units: Optional[Dict[str, str]] = None,
    gender_female: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Apply sequential Bayesian log-odds updates to ML prior predictions using blood test evidence.

    Accepts `prior_predictions` mapping (`target -> {risk_probability, ...}` or full prediction response).
    Supports `display_values` / `<148` strings safely and guards against duplicate biomarker inputs.
    """
    units = units or {}
    pred_map = (
        prior_predictions["predictions"]
        if isinstance(prior_predictions, dict) and "predictions" in prior_predictions
        else prior_predictions
    )

    normalized_evidence: Dict[str, Dict[str, Any]] = {}
    for bm_key in ("hemoglobin", "vitamin_d", "vitamin_b12", "serum_iron", "calcium"):
        raw_val = blood_biomarkers.get(bm_key)
        if raw_val is None or raw_val == "":
            continue
        norm = _normalize_biomarker_to_canonical(bm_key, raw_val, units.get(bm_key))
        if norm is not None:
            normalized_evidence[bm_key] = _evaluate_biomarker_likelihood_ratio(
                bm_key, norm, gender_female=gender_female
            )

    updated_targets: Dict[str, Any] = {}
    updated_count = 0

    for target in TARGET_COLUMNS:
        meta = TARGET_METADATA.get(target, {})
        prior_entry = pred_map.get(target, {})
        prior_prob = prior_entry.get("risk_probability")
        configured_markers: List[str] = list(meta.get("bayesian_biomarkers") or [])

        if prior_prob is None or prior_entry.get("status") == "unavailable":
            updated_targets[target] = {
                "target": target,
                "display_name": meta.get("display_name", target),
                "prior_probability": None,
                "posterior_probability": None,
                "bayesian_status": "prior_unavailable",
                "evidence_applied": [],
            }
            continue

        if not configured_markers:
            updated_targets[target] = {
                "target": target,
                "display_name": meta.get("display_name", target),
                "prior_probability": prior_prob,
                "posterior_probability": prior_prob,
                "risk_delta": 0.0,
                "bayesian_status": "not_configured",
                "reason": "No validated blood biomarker likelihood rule configured for this nutrient; ML prior retained unchanged.",
                "evidence_applied": [],
            }
            continue

        # Prevent naive conditional-independence multiplication for correlated biomarkers (e.g., serum_iron & hemoglobin)
        matched_evidence = [
            normalized_evidence[bm]
            for bm in configured_markers
            if bm in normalized_evidence
        ]
        if not matched_evidence:
            updated_targets[target] = {
                "target": target,
                "display_name": meta.get("display_name", target),
                "prior_probability": prior_prob,
                "posterior_probability": prior_prob,
                "risk_delta": 0.0,
                "likelihood_basis": EXPERIMENTAL_LIKELIHOOD_BASIS,
                "bayesian_status": "no_blood_evidence_provided",
                "reason": f"Waiting for {', '.join(configured_markers)} laboratory measurement; ML prior retained.",
                "evidence_applied": [],
            }
            continue

        corroborating_not_multiplied: List[Dict[str, Any]] = []
        active_evidence = matched_evidence
        if target == "def_iron" and "serum_iron" in normalized_evidence and "hemoglobin" in normalized_evidence:
            # Serum iron is more direct than hemoglobin; do not multiply correlated erythropoietic LRs together
            active_evidence = [normalized_evidence["serum_iron"]]
            hb_copy = dict(normalized_evidence["hemoglobin"])
            hb_copy["excluded_from_multiplication_reason"] = (
                "Prevented naive conditional-independence LR multiplication alongside correlated serum_iron."
            )
            corroborating_not_multiplied.append(hb_copy)

        log_odds = _logit(prior_prob)
        combined_lr = 1.0
        for ev in active_evidence:
            log_odds += math.log(ev["likelihood_ratio"])
            combined_lr *= ev["likelihood_ratio"]

        posterior_prob = round(_sigmoid(log_odds), 4)
        updated_count += 1
        updated_targets[target] = {
            "target": target,
            "display_name": meta.get("display_name", target),
            "prior_probability": prior_prob,
            "posterior_probability": posterior_prob,
            "posterior_percentage": round(posterior_prob * 100.0, 2),
            "risk_delta": round(posterior_prob - float(prior_prob), 4),
            "combined_likelihood_ratio": round(combined_lr, 4),
            "likelihood_basis": EXPERIMENTAL_LIKELIHOOD_BASIS,
            "bayesian_status": "updated_with_blood_evidence",
            "evidence_applied": active_evidence,
            "corroborating_evidence_not_multiplied": corroborating_not_multiplied,
        }

    return {
        "result_type": "experimental_bayesian_updated_risk_score",
        "clinical_validity": "unvalidated_experimental_heuristic",
        "likelihood_basis": EXPERIMENTAL_LIKELIHOOD_BASIS,
        "disclaimer": EXPERIMENTAL_DISCLAIMER,
        "biomarkers_parsed": list(normalized_evidence.keys()),
        "targets_updated_count": updated_count,
        "updated_predictions": updated_targets,
    }

