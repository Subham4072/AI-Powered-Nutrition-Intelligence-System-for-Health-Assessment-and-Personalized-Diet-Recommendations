"""
Held-Out Test Evaluation, Dummy & XGBoost Benchmarking, and Diagnostic Plots.

Strictly evaluates serialized models against the held-out 20% multi-label test split
(480 samples) with zero leakage from test data into training or thresholding.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    balanced_accuracy_score,
    confusion_matrix,
    f1_score,
    hamming_loss,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)

from ml_engine.config import (
    FEATURE_COLUMNS,
    MODEL_BUNDLE_FILENAME,
    MODELS_DIR,
    RANDOM_STATE,
    REPORTS_DIR,
    TARGET_COLUMNS,
    TEST_SIZE,
)
from ml_engine.preprocessing.data_preprocessing import (
    iterative_multilabel_stratified_split,
    load_and_validate_training_data,
)

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import seaborn as sns


def _compute_binary_metrics(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    y_proba: Optional[np.ndarray],
) -> Dict[str, Any]:
    unique_classes = np.unique(y_true)
    both_classes = len(unique_classes) == 2

    acc = float(accuracy_score(y_true, y_pred))
    prec = float(precision_score(y_true, y_pred, zero_division=0))
    rec = float(recall_score(y_true, y_pred, zero_division=0))
    f1 = float(f1_score(y_true, y_pred, zero_division=0))

    if both_classes:
        tn, fp, fn, tp = [int(v) for v in confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()]
        spec = float(tn / (tn + fp)) if (tn + fp) > 0 else 0.0
        bal_acc = float(balanced_accuracy_score(y_true, y_pred))
        roc_auc = float(roc_auc_score(y_true, y_proba)) if y_proba is not None else None
        pr_auc = float(average_precision_score(y_true, y_proba)) if y_proba is not None else None
        cm = {"tn": tn, "fp": fp, "fn": fn, "tp": tp}
    else:
        spec = None
        bal_acc = None
        roc_auc = None
        pr_auc = None
        cm = None

    return {
        "test_positive_count": int((y_true == 1).sum()),
        "test_negative_count": int((y_true == 0).sum()),
        "both_classes_in_test": both_classes,
        "accuracy": round(acc, 4),
        "balanced_accuracy": round(bal_acc, 4) if bal_acc is not None else "unavailable",
        "precision": round(prec, 4),
        "recall_sensitivity": round(rec, 4),
        "specificity": round(spec, 4) if spec is not None else "unavailable",
        "f1_score": round(f1, 4),
        "roc_auc": round(roc_auc, 4) if roc_auc is not None else "unavailable",
        "pr_auc": round(pr_auc, 4) if pr_auc is not None else "unavailable",
        "confusion_matrix": cm,
    }


def _plot_model_comparison(per_target_eval: Dict[str, Any], out_path: Path) -> None:
    targets = list(per_target_eval.keys())
    tuned_bal = [
        per_target_eval[t]["tuned_rf"]["balanced_accuracy"]
        if isinstance(per_target_eval[t]["tuned_rf"]["balanced_accuracy"], (int, float))
        else 0.0
        for t in targets
    ]
    dummy_bal = [
        per_target_eval[t]["dummy"]["balanced_accuracy"]
        if isinstance(per_target_eval[t]["dummy"]["balanced_accuracy"], (int, float))
        else 0.0
        for t in targets
    ]
    xgb_bal = [
        per_target_eval[t].get("xgboost", {}).get("balanced_accuracy", 0.0)
        if isinstance(per_target_eval[t].get("xgboost", {}).get("balanced_accuracy"), (int, float))
        else 0.0
        for t in targets
    ]

    x = np.arange(len(targets))
    w = 0.26
    fig, ax = plt.subplots(figsize=(13, 5.5))
    ax.bar(x - w, tuned_bal, width=w, label="Tuned Random Forest", color="#166534")
    ax.bar(x, xgb_bal, width=w, label="XGBoost Comparison", color="#10B981")
    ax.bar(x + w, dummy_bal, width=w, label="Dummy Baseline (Majority)", color="#94A3B8")

    ax.set_ylabel("Balanced Accuracy (Test Set)")
    ax.set_title("Vitanex AI Multi-Label Deficiency Models: Tuned RF vs XGBoost vs Dummy")
    ax.set_xticks(x)
    ax.set_xticklabels([t.replace("def_", "") for t in targets], rotation=30, ha="right")
    ax.set_ylim(0.0, 1.08)
    ax.legend(loc="lower right")
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def _plot_confusion_matrices(per_target_eval: Dict[str, Any], out_path: Path) -> None:
    targets = [t for t in per_target_eval if per_target_eval[t]["tuned_rf"].get("confusion_matrix")]
    cols = 5
    rows = max(1, int(np.ceil(len(targets) / cols)))
    fig, axes = plt.subplots(rows, cols, figsize=(16, 3.4 * rows))
    axes_flat = np.array(axes).reshape(-1)

    for idx, t in enumerate(targets):
        cm = per_target_eval[t]["tuned_rf"]["confusion_matrix"]
        mat = np.array([[cm["tn"], cm["fp"]], [cm["fn"], cm["tp"]]])
        sns.heatmap(
            mat,
            annot=True,
            fmt="d",
            cmap="Greens",
            cbar=False,
            ax=axes_flat[idx],
            xticklabels=["Pred 0", "Pred 1"],
            yticklabels=["True 0", "True 1"],
        )
        axes_flat[idx].set_title(t.replace("def_", "").upper(), fontsize=10)

    for idx in range(len(targets), len(axes_flat)):
        axes_flat[idx].axis("off")

    fig.suptitle("Held-Out Test Confusion Matrices (Tuned Random Forest, n=480)", fontsize=13)
    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def _plot_roc_curves(
    active_targets: List[str],
    y_test_df: pd.DataFrame,
    proba_map: Dict[str, np.ndarray],
    out_path: Path,
) -> None:
    fig, ax = plt.subplots(figsize=(8.5, 6.5))
    for t in active_targets:
        y_true = y_test_df[t].to_numpy(dtype=int)
        if len(np.unique(y_true)) < 2:
            continue
        fpr, tpr, _ = roc_curve(y_true, proba_map[t])
        auc = roc_auc_score(y_true, proba_map[t])
        ax.plot(fpr, tpr, lw=1.8, label=f"{t.replace('def_', '')} (AUC={auc:.3f})")

    ax.plot([0, 1], [0, 1], linestyle="--", color="#64748B", lw=1.2, label="Random Chance")
    ax.set_xlabel("False Positive Rate")
    ax.set_ylabel("True Positive Rate")
    ax.set_title("Multi-Label ROC Curves (Tuned Random Forest on Held-Out Test Split)")
    ax.legend(loc="lower right", fontsize=8.5)
    ax.grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def evaluate_saved_models(verbose: bool = True) -> Dict[str, Any]:
    """Load trained bundle, evaluate against strict held-out test set, and emit reports/plots."""
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    bundle = joblib.load(MODELS_DIR / MODEL_BUNDLE_FILENAME)

    X, Y, _ = load_and_validate_training_data()
    _, X_test_raw, _, Y_test = iterative_multilabel_stratified_split(
        X, Y, test_size=TEST_SIZE, random_state=RANDOM_STATE
    )
    X_test = bundle["preprocessor"].transform(X_test_raw)

    active_targets: List[str] = bundle["active_targets"]
    tuned_models = bundle["tuned_rf_models"]
    baseline_models = bundle["baseline_rf_models"]
    xgb_models = bundle.get("xgboost_models", {})
    dummy_models = bundle["dummy_models"]
    thresholds = bundle["decision_thresholds"]

    per_target_results: Dict[str, Any] = {}
    tuned_proba_map: Dict[str, np.ndarray] = {}
    Y_pred_tuned_cols: List[np.ndarray] = []
    Y_true_cols: List[np.ndarray] = []

    for target in active_targets:
        y_te = Y_test[target].to_numpy(dtype=int)
        Y_true_cols.append(y_te)

        thresh = float(thresholds.get(target, 0.5))
        tuned_proba = tuned_models[target].predict_proba(X_test)[:, 1]
        tuned_pred = (tuned_proba >= thresh).astype(int)
        tuned_proba_map[target] = tuned_proba
        Y_pred_tuned_cols.append(tuned_pred)

        base_proba = baseline_models[target].predict_proba(X_test)[:, 1]
        base_pred = (base_proba >= 0.5).astype(int)

        dum_proba = dummy_models[target].predict_proba(X_test)[:, 1]
        dum_pred = dummy_models[target].predict(X_test)

        entry: Dict[str, Any] = {
            "decision_threshold": thresh,
            "tuned_rf": _compute_binary_metrics(y_te, tuned_pred, tuned_proba),
            "baseline_rf": _compute_binary_metrics(y_te, base_pred, base_proba),
            "dummy": _compute_binary_metrics(y_te, dum_pred, dum_proba),
            "top_5_rf_importances": [
                {"feature": feat, "importance": round(float(imp), 4)}
                for feat, imp in sorted(
                    zip(FEATURE_COLUMNS, tuned_models[target].feature_importances_),
                    key=lambda x: x[1],
                    reverse=True,
                )[:5]
            ],
        }
        if target in xgb_models:
            xgb_proba = xgb_models[target].predict_proba(X_test)[:, 1]
            xgb_pred = (xgb_proba >= 0.5).astype(int)
            entry["xgboost"] = _compute_binary_metrics(y_te, xgb_pred, xgb_proba)

        per_target_results[target] = entry
        if verbose:
            tr = entry["tuned_rf"]
            dm = entry["dummy"]
            print(
                f"[EVAL] {target:18s} | RF acc={tr['accuracy']:.4f} bal_acc={tr['balanced_accuracy']} "
                f"f1={tr['f1_score']} auc={tr['roc_auc']} | Dummy acc={dm['accuracy']:.4f} bal_acc={dm['balanced_accuracy']}"
            )

    Y_true_mat = np.column_stack(Y_true_cols)
    Y_pred_mat = np.column_stack(Y_pred_tuned_cols)
    macro_bal_acc = float(
        np.mean(
            [
                v["tuned_rf"]["balanced_accuracy"]
                for v in per_target_results.values()
                if isinstance(v["tuned_rf"]["balanced_accuracy"], (int, float))
            ]
        )
    )
    macro_f1 = float(np.mean([v["tuned_rf"]["f1_score"] for v in per_target_results.values()]))
    aggregate = {
        "test_samples": int(len(X_test)),
        "active_targets_count": len(active_targets),
        "unavailable_targets_count": len(bundle.get("unavailable_targets", {})),
        "macro_balanced_accuracy": round(macro_bal_acc, 4),
        "macro_f1_score": round(macro_f1, 4),
        "hamming_loss": round(float(hamming_loss(Y_true_mat, Y_pred_mat)), 4),
        "exact_subset_match_accuracy": round(float(accuracy_score(Y_true_mat, Y_pred_mat)), 4),
    }

    cmp_plot = REPORTS_DIR / "model_comparison_f1.png"
    cm_plot = REPORTS_DIR / "confusion_matrices_grid.png"
    roc_plot = REPORTS_DIR / "roc_curves_multilabel.png"
    _plot_model_comparison(per_target_results, cmp_plot)
    _plot_confusion_matrices(per_target_results, cm_plot)
    _plot_roc_curves(active_targets, Y_test, tuned_proba_map, roc_plot)

    report = {
        "model_version": bundle["model_version"],
        "aggregate_metrics": aggregate,
        "per_target_evaluation": per_target_results,
        "unavailable_targets": bundle.get("unavailable_targets", {}),
        "charts": {
            "model_comparison_chart": str(cmp_plot),
            "confusion_matrices_grid": str(cm_plot),
            "roc_curves_multilabel": str(roc_plot),
        },
        "caveats_and_limitations": [
            "def_vitamin_d has extreme class imbalance in nutrition_training_data.csv (2380 positive vs 20 negative; only 4 negatives in held-out test set), limiting specificity reliability.",
            "Observed near-perfect accuracy (0.99-1.00) reflects strong deterministic/rule structure between dietary intake / symptom scores and deficiency labels in nutrition_training_data.csv.",
            "Outputs represent experimental pattern risk scores, not clinical diagnostic confirmations.",
        ],
    }

    json_path = REPORTS_DIR / "model_evaluation_report.json"
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    # Human-readable Markdown report
    lines = [
        "# Vitanex AI Multi-Label Deficiency Model Evaluation Report",
        "",
        f"- **Model Version**: `{bundle['model_version']}`",
        f"- **Held-Out Test Samples**: `{aggregate['test_samples']}` (20% iterative multi-label stratified split)",
        f"- **Active Targets**: `{aggregate['active_targets_count']}` / 10",
        f"- **Macro Balanced Accuracy**: `{aggregate['macro_balanced_accuracy']}`",
        f"- **Macro F1 Score**: `{aggregate['macro_f1_score']}`",
        f"- **Hamming Loss**: `{aggregate['hamming_loss']}`",
        f"- **Exact Subset Match Accuracy**: `{aggregate['exact_subset_match_accuracy']}`",
        "",
        "## Per-Target Comparison (Tuned RF vs XGBoost vs Dummy)",
        "",
        "| Target | Test Pos/Neg | RF Acc | RF Bal Acc | RF F1 | RF ROC-AUC | XGB Bal Acc | Dummy Bal Acc |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for t, res in per_target_results.items():
        rf = res["tuned_rf"]
        dm = res["dummy"]
        xgb_bal = res.get("xgboost", {}).get("balanced_accuracy", "N/A")
        lines.append(
            f"| `{t}` | {rf['test_positive_count']}/{rf['test_negative_count']} | "
            f"{rf['accuracy']} | {rf['balanced_accuracy']} | {rf['f1_score']} | {rf['roc_auc']} | "
            f"{xgb_bal} | {dm['balanced_accuracy']} |"
        )
    lines += [
        "",
        "## Important Limitations",
        "",
    ]
    for c in report["caveats_and_limitations"]:
        lines.append(f"- {c}")

    md_path = REPORTS_DIR / "model_evaluation_report.md"
    with open(md_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    if verbose:
        print(f"[EVAL] Saved report JSON -> {json_path}")
        print(f"[EVAL] Saved report MD   -> {md_path}")
        print(f"[EVAL] Macro Bal Acc={aggregate['macro_balanced_accuracy']}, Hamming Loss={aggregate['hamming_loss']}")

    return report


if __name__ == "__main__":
    evaluate_saved_models(verbose=True)
