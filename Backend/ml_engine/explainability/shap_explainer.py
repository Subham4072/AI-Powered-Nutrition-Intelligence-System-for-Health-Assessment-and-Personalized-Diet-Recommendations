"""
SHAP-Based Model Explainability Module.

Computes exact TreeSHAP explanations for each trained Random Forest classifier:
- Local per-prediction top contributing factors (directional: increases vs lowers risk)
- Global feature importance summaries & saved visual charts under `ml_engine/reports/`
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd
import shap

from ml_engine.config import (
    FEATURE_COLUMNS,
    FEATURE_DISPLAY_NAMES,
    RANDOM_STATE,
    REPORTS_DIR,
    TARGET_COLUMNS,
    TARGET_METADATA,
    TEST_SIZE,
)
from ml_engine.prediction.prediction_service import (
    get_loaded_bundle,
    prepare_feature_frame,
)
from ml_engine.preprocessing.data_preprocessing import (
    iterative_multilabel_stratified_split,
    load_and_validate_training_data,
)

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


@lru_cache(maxsize=16)
def _get_tree_explainer(target: str) -> shap.TreeExplainer:
    bundle = get_loaded_bundle()
    model = bundle["tuned_rf_models"][target]
    return shap.TreeExplainer(model)


def _extract_positive_class_shap(
    raw_shap_values: Any,
    expected_value: Any,
) -> tuple[np.ndarray, float]:
    """
    Normalize SHAP outputs across SHAP versions for binary classifiers:
    - list/tuple `[class0_2d, class1_2d]` -> `class1_2d`
    - ndarray shape `(n_samples, n_features, 2)` -> `[:, :, 1]`
    - ndarray shape `(n_samples, n_features)` -> direct array
    """
    if isinstance(raw_shap_values, list):
        arr = np.asarray(raw_shap_values[1] if len(raw_shap_values) > 1 else raw_shap_values[0])
    else:
        arr = np.asarray(raw_shap_values)
        if arr.ndim == 3 and arr.shape[-1] >= 2:
            arr = arr[:, :, 1]

    if isinstance(expected_value, (list, tuple, np.ndarray)):
        ev_arr = np.asarray(expected_value).reshape(-1)
        base_val = float(ev_arr[1] if len(ev_arr) > 1 else ev_arr[0])
    else:
        base_val = float(expected_value)

    return arr, base_val


def explain_prediction(
    features: Dict[str, Any],
    targets: Optional[List[str]] = None,
    top_k: int = 5,
) -> Dict[str, Any]:
    """
    Return local TreeSHAP feature contributions for a single feature payload.
    """
    bundle = get_loaded_bundle()
    transformed_df, imputed_features, _ = prepare_feature_frame(features, bundle=bundle)

    tuned_models = bundle["tuned_rf_models"]
    requested_targets = targets if targets else list(TARGET_COLUMNS)
    explanations: Dict[str, Any] = {}

    for target in requested_targets:
        meta = TARGET_METADATA.get(target, {})
        if target not in tuned_models:
            explanations[target] = {
                "target": target,
                "status": "unavailable",
                "reason": "Target model is not trained/available.",
                "top_contributing_factors": [],
            }
            continue

        explainer = _get_tree_explainer(target)
        raw_vals = explainer.shap_values(transformed_df)
        shap_matrix, base_val = _extract_positive_class_shap(
            raw_vals, explainer.expected_value
        )
        sample_shap = shap_matrix[0]

        factors: List[Dict[str, Any]] = []
        for idx, feat in enumerate(FEATURE_COLUMNS):
            sv = float(sample_shap[idx])
            fval = float(transformed_df[feat].iloc[0])
            direction = "increases_risk" if sv > 1e-6 else ("decreases_risk" if sv < -1e-6 else "neutral")
            factors.append(
                {
                    "feature": feat,
                    "display_name": FEATURE_DISPLAY_NAMES.get(feat, feat),
                    "feature_value": round(fval, 4),
                    "imputed": feat in imputed_features,
                    "shap_contribution": round(sv, 5),
                    "abs_contribution": round(abs(sv), 5),
                    "direction": direction,
                    "human_summary": (
                        f"{FEATURE_DISPLAY_NAMES.get(feat, feat)} ({fval:g}) "
                        f"{'raises' if sv > 0 else 'lowers'} predicted deficiency score by {abs(sv):.3f}"
                    ),
                }
            )

        factors.sort(key=lambda item: item["abs_contribution"], reverse=True)
        feature_basis = meta.get("feature_basis", "direct_intake_plus_symptoms")
        proxy_warning = (
            "No direct dietary intake feature exists for this target in training data; "
            "SHAP attributes risk score to proxy correlations only (not biological causality)."
            if feature_basis == "proxy_correlated_no_direct_intake"
            else None
        )

        explanations[target] = {
            "target": target,
            "display_name": meta.get("display_name", target),
            "status": "explained",
            "baseline_type": "class_weighted_training_expectation",
            "explanation_basis": feature_basis,
            "is_causal_evidence": False,
            "proxy_feature_warning": proxy_warning,
            "expected_baseline_probability": round(base_val, 4),
            "top_contributing_factors": factors[: max(1, top_k)],
            "all_feature_contributions": factors,
        }

    return {
        "model_version": bundle["model_version"],
        "baseline_type": "class_weighted_training_expectation",
        "is_causal_evidence": False,
        "disclaimer": (
            "SHAP attributions reflect trained Random Forest split contributions under "
            "class-weighted training — NOT clinical causality or diagnosis."
        ),
        "explanations": explanations,
    }


def generate_global_shap_artifacts(sample_limit: int = 300, verbose: bool = True) -> Dict[str, Any]:
    """
    Compute global TreeSHAP importances on held-out test samples and save summary charts.
    """
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    bundle = get_loaded_bundle()

    X, Y, _ = load_and_validate_training_data()
    _, X_test_raw, _, _ = iterative_multilabel_stratified_split(
        X, Y, test_size=TEST_SIZE, random_state=RANDOM_STATE
    )
    X_test = bundle["preprocessor"].transform(X_test_raw)
    if len(X_test) > sample_limit:
        X_sample = X_test.iloc[:sample_limit].copy()
    else:
        X_sample = X_test.copy()

    active_targets: List[str] = bundle["active_targets"]
    global_matrix = pd.DataFrame(index=FEATURE_COLUMNS)
    global_summary: Dict[str, Any] = {}

    for target in active_targets:
        explainer = _get_tree_explainer(target)
        raw_vals = explainer.shap_values(X_sample)
        shap_mat, _ = _extract_positive_class_shap(raw_vals, explainer.expected_value)
        mean_abs = np.mean(np.abs(shap_mat), axis=0)
        global_matrix[target.replace("def_", "")] = mean_abs

        ranked = sorted(
            zip(FEATURE_COLUMNS, mean_abs),
            key=lambda x: x[1],
            reverse=True,
        )
        global_summary[target] = [
            {"feature": f, "mean_abs_shap": round(float(val), 5)}
            for f, val in ranked[:5]
        ]

    # Heatmap of mean |SHAP| across all active targets
    heatmap_path = REPORTS_DIR / "shap_global_importance_heatmap.png"
    fig, ax = plt.subplots(figsize=(12, 6.5))
    import seaborn as sns
    sns.heatmap(
        global_matrix,
        annot=True,
        fmt=".3f",
        cmap="YlGn",
        ax=ax,
    )
    ax.set_title("Global Mean |SHAP| Feature Importance Across All Deficiency Targets")
    ax.set_xlabel("Deficiency Target")
    ax.set_ylabel("Input Feature")
    fig.tight_layout()
    fig.savefig(heatmap_path, dpi=150)
    plt.close(fig)

    # Bar chart of overall mean |SHAP| aggregated across all 10 targets
    overall_bar_path = REPORTS_DIR / "shap_overall_feature_bar.png"
    overall_series = global_matrix.mean(axis=1).sort_values(ascending=True)
    fig, ax = plt.subplots(figsize=(9.5, 5.5))
    ax.barh(
        [FEATURE_DISPLAY_NAMES.get(f, f) for f in overall_series.index],
        overall_series.values,
        color="#166534",
    )
    ax.set_xlabel("Average Mean |SHAP| Across All 10 Targets")
    ax.set_title("Vitanex AI Overall Feature Drivers (TreeSHAP Global Summary)")
    ax.grid(axis="x", alpha=0.25)
    fig.tight_layout()
    fig.savefig(overall_bar_path, dpi=150)
    plt.close(fig)

    out_json = REPORTS_DIR / "shap_global_summary.json"
    payload = {
        "model_version": bundle["model_version"],
        "samples_analyzed": int(len(X_sample)),
        "global_top_features_per_target": global_summary,
        "charts": {
            "heatmap": str(heatmap_path),
            "overall_bar": str(overall_bar_path),
        },
    }
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)

    if verbose:
        print(f"[SHAP] Saved global summary JSON -> {out_json}")
        print(f"[SHAP] Saved SHAP charts -> {heatmap_path}, {overall_bar_path}")

    return payload


if __name__ == "__main__":
    generate_global_shap_artifacts(verbose=True)
