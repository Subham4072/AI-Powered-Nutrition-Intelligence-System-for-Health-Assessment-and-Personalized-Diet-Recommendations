"""
Multi-Label Nutritional Deficiency Prediction Service.

Loads the serialized `joblib` artifact bundle cleanly once, validates and transforms
user nutrition/symptom/demographic inputs via the training-fitted preprocessor, and
returns calibrated risk probabilities, labels, missing-feature transparency, and
disclaimers for all 10 targets.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any, Dict, List, Optional

import joblib
import numpy as np
import pandas as pd

from ml_engine.config import (
    EXPERIMENTAL_DISCLAIMER,
    FEATURE_BOUNDS,
    FEATURE_COLUMNS,
    MODEL_BUNDLE_FILENAME,
    MODELS_DIR,
    TARGET_COLUMNS,
    TARGET_METADATA,
)


@lru_cache(maxsize=1)
def get_loaded_bundle() -> Dict[str, Any]:
    """Load serialized model bundle from disk (cached cleanly across requests)."""
    bundle_path = MODELS_DIR / MODEL_BUNDLE_FILENAME
    if not bundle_path.exists():
        raise FileNotFoundError(
            f"Serialized ML bundle not found at {bundle_path}. Run training first."
        )
    return joblib.load(bundle_path)


def clear_model_cache() -> None:
    """Reset in-memory model bundle cache (useful after retraining or in tests)."""
    get_loaded_bundle.cache_clear()


def _classify_risk_tier(probability: float, threshold: float) -> str:
    if probability >= max(0.70, threshold):
        return "high"
    if probability >= max(0.35, min(threshold, 0.50)):
        return "moderate"
    return "low"


def prepare_feature_frame(
    features: Dict[str, Any],
    bundle: Optional[Dict[str, Any]] = None,
) -> tuple[pd.DataFrame, List[str], List[str]]:
    """
    Validate raw input dict against `FEATURE_COLUMNS` & `FEATURE_BOUNDS`,
    returning `(transformed_df, missing_or_imputed_features, provided_features)`.
    """
    bundle = bundle or get_loaded_bundle()
    raw_row: Dict[str, Any] = {}
    missing_imputed: List[str] = []
    provided: List[str] = []

    for col in FEATURE_COLUMNS:
        val = features.get(col)
        if val is None or val == "":
            raw_row[col] = np.nan
            missing_imputed.append(col)
            continue
        try:
            num = float(val)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Feature '{col}' must be numeric, received {val!r}.") from exc
        if not np.isfinite(num):
            raise ValueError(f"Feature '{col}' must be finite, received {val!r}.")

        lo, hi = FEATURE_BOUNDS[col]
        if num < lo or num > hi:
            raise ValueError(
                f"Feature '{col}' value {num} outside expected bounds [{lo}, {hi}]."
            )
        raw_row[col] = num
        provided.append(col)

    raw_df = pd.DataFrame([raw_row], columns=FEATURE_COLUMNS)
    transformed_df = bundle["preprocessor"].transform(raw_df)
    return transformed_df, missing_imputed, provided


def predict_deficiency_risks(features: Dict[str, Any]) -> Dict[str, Any]:
    """
    Predict deficiency risks across all configured targets from user feature dict.

    Returns structured dictionary containing `predictions` per target, `model_version`,
    `features_used`, `imputed_features`, and mandatory educational disclaimer.
    """
    bundle = get_loaded_bundle()
    transformed_df, imputed_features, provided_features = prepare_feature_frame(
        features, bundle=bundle
    )

    tuned_models = bundle["tuned_rf_models"]
    thresholds = bundle["decision_thresholds"]
    unavailable_targets = bundle.get("unavailable_targets", {})
    eligibility = bundle.get("target_eligibility", {})

    predictions: Dict[str, Dict[str, Any]] = {}
    high_risk_targets: List[str] = []
    moderate_risk_targets: List[str] = []

    for target in TARGET_COLUMNS:
        meta = TARGET_METADATA.get(target, {})
        if target in unavailable_targets or target not in tuned_models:
            predictions[target] = {
                "target": target,
                "nutrient_key": meta.get("nutrient_key", target.replace("def_", "")),
                "display_name": meta.get("display_name", target),
                "status": "unavailable",
                "reason": unavailable_targets.get(target, {}).get(
                    "reason", "Target not eligible during training."
                ),
                "risk_probability": None,
                "predicted_deficient": None,
                "risk_tier": "unavailable",
            }
            continue

        model = tuned_models[target]
        proba = float(model.predict_proba(transformed_df)[0, 1])
        proba = round(min(max(proba, 0.0), 1.0), 4)
        threshold = float(thresholds.get(target, 0.5))
        predicted_label = bool(proba >= threshold)
        risk_tier = _classify_risk_tier(proba, threshold)

        if risk_tier == "high":
            high_risk_targets.append(target)
        elif risk_tier == "moderate":
            moderate_risk_targets.append(target)

        notes: List[str] = []
        feature_basis = meta.get("feature_basis", "direct_intake_plus_symptoms")
        imbalance_status = meta.get("imbalance_status", "unknown")

        if feature_basis == "proxy_correlated_no_direct_intake":
            notes.append(
                "No direct dietary intake column exists for this nutrient in training data; "
                "experimental score relies on proxy intake/symptom correlations."
            )

        if imbalance_status == "extreme_class_imbalance" or target == "def_vitamin_d":
            notes.append(
                "Extreme class imbalance in training data (2380 positive vs 20 negative; "
                "only 4 negative examples in test split). Specificity is unreliably low; interpret with caution."
            )
        elif imbalance_status == "high_class_imbalance" or eligibility.get(target, {}).get("low_minority_warning"):
            notes.append(
                "High class imbalance in training data (limited negative examples, e.g. 2280 positive vs 120 negative); "
                "interpret probability with caution."
            )

        direct_feat = meta.get("direct_intake_feature")
        if direct_feat and direct_feat in imputed_features:
            notes.append(
                f"Direct dietary intake feature '{direct_feat}' was missing and imputed using training median."
            )

        predictions[target] = {
            "target": target,
            "nutrient_key": meta.get("nutrient_key", target.replace("def_", "")),
            "display_name": meta.get("display_name", target),
            "status": "predicted_risk_score",
            "feature_basis": feature_basis,
            "imbalance_status": imbalance_status,
            "risk_probability": proba,
            "risk_percentage": round(proba * 100.0, 2),
            "decision_threshold": threshold,
            "predicted_deficient": predicted_label,
            "risk_tier": risk_tier,
            "confidence_score": round(abs(proba - 0.5) * 2.0, 4),
            "notes": notes,
        }

    prediction_warnings: List[str] = [
        "Experimental ML baseline trained on synthetic/rule-structured dataset; not clinically validated.",
        "def_vitamin_d (2380 pos / 20 neg) and def_vitamin_c (2280 pos / 120 neg) suffer severe negative-class scarcity.",
        "def_vitamin_c, def_zinc, def_magnesium, def_folate_b9, and def_vitamin_a use proxy correlations rather than direct nutrient intake columns.",
    ]
    if imputed_features:
        prediction_warnings.append(
            f"{len(imputed_features)} missing input features were imputed with training medians: {', '.join(imputed_features)}."
        )

    return {
        "model_version": bundle["model_version"],
        "result_type": "experimental_predicted_risk_score",
        "clinical_validity": "unvalidated_experimental_baseline",
        "disclaimer": EXPERIMENTAL_DISCLAIMER,
        "warnings": prediction_warnings,
        "provided_features": provided_features,
        "imputed_features": imputed_features,
        "feature_values_used": {
            col: round(float(transformed_df[col].iloc[0]), 4) for col in FEATURE_COLUMNS
        },
        "summary": {
            "high_risk_targets": high_risk_targets,
            "moderate_risk_targets": moderate_risk_targets,
            "total_evaluated": len(
                [p for p in predictions.values() if p["status"] == "predicted_risk_score"]
            ),
            "total_unavailable": len(
                [p for p in predictions.values() if p["status"] == "unavailable"]
            ),
        },
        "predictions": predictions,
    }

