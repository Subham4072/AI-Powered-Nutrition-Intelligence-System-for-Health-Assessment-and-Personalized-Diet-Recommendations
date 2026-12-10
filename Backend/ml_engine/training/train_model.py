"""
Multi-Label Random Forest Training, Cross-Validation Tuning & Artifact Serialization.

Trains:
1. Random Forest Baseline (`class_weight="balanced"`, 100 trees)
2. Cross-Validated Tuned Random Forest per target + leak-free out-of-fold decision thresholds
3. DummyClassifier baseline (`most_frequent`)
4. Optional XGBoost comparison (`XGBClassifier` with `scale_pos_weight` from `y_train`)

All preprocessing (`SimpleImputer`) and hyperparameter selection occur strictly on `X_train`.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List

import joblib
import numpy as np
import pandas as pd
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import balanced_accuracy_score, f1_score, precision_score, recall_score
from sklearn.model_selection import StratifiedKFold, cross_val_predict

from ml_engine.config import (
    FEATURE_COLUMNS,
    METADATA_FILENAME,
    MODEL_BUNDLE_FILENAME,
    MODEL_VERSION,
    MODELS_DIR,
    PREPROCESSOR_FILENAME,
    RANDOM_STATE,
    TARGET_COLUMNS,
    TEST_SIZE,
)
from ml_engine.preprocessing.data_preprocessing import (
    build_feature_preprocessor,
    iterative_multilabel_stratified_split,
    load_and_validate_training_data,
    save_dataset_audit_report,
)

try:
    from xgboost import XGBClassifier
    HAS_XGBOOST = True
except ImportError:
    HAS_XGBOOST = False

logger = logging.getLogger("vitanex.ml.train")


def _select_oof_threshold(y_true: np.ndarray, oof_proba: np.ndarray) -> float:
    """
    Choose classification probability threshold strictly on out-of-fold CV probabilities
    maximizing macro F1 (balancing minority and majority classes without touching test data).
    """
    best_thresh = 0.5
    best_score = -1.0
    for thresh in np.linspace(0.25, 0.75, 21):
        preds = (oof_proba >= thresh).astype(int)
        score = 0.5 * f1_score(y_true, preds, average="macro", zero_division=0) + 0.5 * balanced_accuracy_score(
            y_true, preds
        )
        if score > best_score + 1e-9 or (abs(score - best_score) <= 1e-9 and abs(thresh - 0.5) < abs(best_thresh - 0.5)):
            best_score = score
            best_thresh = float(round(thresh, 3))
    return best_thresh


def train_and_save_models(verbose: bool = True) -> Dict[str, Any]:
    """Execute leak-free preprocessing, training, CV tuning, comparison, and serialization."""
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    save_dataset_audit_report()

    X, Y, eligibility = load_and_validate_training_data()
    X_train_raw, X_test_raw, Y_train, Y_test = iterative_multilabel_stratified_split(
        X, Y, test_size=TEST_SIZE, random_state=RANDOM_STATE
    )

    preprocessor = build_feature_preprocessor()
    X_train = preprocessor.fit_transform(X_train_raw)
    training_medians = {
        col: float(X_train[col].median()) for col in FEATURE_COLUMNS
    }

    active_targets = [t for t in TARGET_COLUMNS if eligibility.get(t, {}).get("trainable")]
    unavailable_targets = {
        t: eligibility[t] for t in TARGET_COLUMNS if not eligibility.get(t, {}).get("trainable")
    }

    candidate_configs: List[Dict[str, Any]] = [
        {"n_estimators": 150, "max_depth": None, "min_samples_split": 2, "min_samples_leaf": 1, "class_weight": "balanced"},
        {"n_estimators": 250, "max_depth": 14, "min_samples_split": 2, "min_samples_leaf": 1, "class_weight": "balanced_subsample"},
        {"n_estimators": 250, "max_depth": None, "min_samples_split": 4, "min_samples_leaf": 2, "class_weight": "balanced"},
    ]

    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=RANDOM_STATE)

    baseline_rf_models: Dict[str, RandomForestClassifier] = {}
    tuned_rf_models: Dict[str, RandomForestClassifier] = {}
    xgboost_models: Dict[str, Any] = {}
    dummy_models: Dict[str, DummyClassifier] = {}
    decision_thresholds: Dict[str, float] = {}
    cv_summary: Dict[str, Any] = {}

    for target in active_targets:
        y_tr = Y_train[target].to_numpy(dtype=int)

        # 1. Dummy Baseline
        dummy = DummyClassifier(strategy="most_frequent")
        dummy.fit(X_train, y_tr)
        dummy_models[target] = dummy

        # 2. Baseline Random Forest
        base_rf = RandomForestClassifier(
            n_estimators=100,
            random_state=RANDOM_STATE,
            class_weight="balanced",
            n_jobs=1,
        )
        base_rf.fit(X_train, y_tr)
        baseline_rf_models[target] = base_rf

        # 3. Hyperparameter selection strictly via 5-fold CV on training fold
        best_cfg = candidate_configs[0]
        best_cv_score = -1.0
        best_oof_proba = None
        for cfg in candidate_configs:
            clf = RandomForestClassifier(random_state=RANDOM_STATE, n_jobs=1, **cfg)
            oof_proba = cross_val_predict(
                clf, X_train, y_tr, cv=cv, method="predict_proba", n_jobs=1
            )[:, 1]
            oof_pred = (oof_proba >= 0.5).astype(int)
            score = 0.5 * balanced_accuracy_score(y_tr, oof_pred) + 0.5 * f1_score(
                y_tr, oof_pred, average="macro", zero_division=0
            )
            if score > best_cv_score:
                best_cv_score = float(score)
                best_cfg = cfg
                best_oof_proba = oof_proba

        threshold = _select_oof_threshold(y_tr, best_oof_proba)
        decision_thresholds[target] = threshold

        tuned_rf = RandomForestClassifier(random_state=RANDOM_STATE, n_jobs=1, **best_cfg)
        tuned_rf.fit(X_train, y_tr)
        tuned_rf_models[target] = tuned_rf

        # 4. Optional XGBoost comparison model
        if HAS_XGBOOST:
            pos_cnt = max(int((y_tr == 1).sum()), 1)
            neg_cnt = max(int((y_tr == 0).sum()), 1)
            xgb = XGBClassifier(
                n_estimators=200,
                max_depth=5,
                learning_rate=0.08,
                scale_pos_weight=float(neg_cnt / pos_cnt),
                random_state=RANDOM_STATE,
                eval_metric="logloss",
                n_jobs=1,
            )
            xgb.fit(X_train, y_tr)
            xgboost_models[target] = xgb

        oof_tuned_pred = (best_oof_proba >= threshold).astype(int)
        cv_summary[target] = {
            "selected_hyperparameters": best_cfg,
            "decision_threshold": threshold,
            "train_positive_count": int((y_tr == 1).sum()),
            "train_negative_count": int((y_tr == 0).sum()),
            "cv_balanced_accuracy": round(float(balanced_accuracy_score(y_tr, oof_tuned_pred)), 4),
            "cv_macro_f1": round(float(f1_score(y_tr, oof_tuned_pred, average="macro", zero_division=0)), 4),
            "cv_positive_f1": round(float(f1_score(y_tr, oof_tuned_pred, zero_division=0)), 4),
            "cv_precision": round(float(precision_score(y_tr, oof_tuned_pred, zero_division=0)), 4),
            "cv_recall": round(float(recall_score(y_tr, oof_tuned_pred, zero_division=0)), 4),
        }

        if verbose:
            print(
                f"[TRAIN] {target:18s} | thresh={threshold:.2f} | "
                f"CV bal_acc={cv_summary[target]['cv_balanced_accuracy']:.4f} | "
                f"CV macro_f1={cv_summary[target]['cv_macro_f1']:.4f} | cfg={best_cfg}"
            )

    bundle = {
        "model_version": MODEL_VERSION,
        "trained_at_utc": datetime.now(timezone.utc).isoformat(),
        "random_state": RANDOM_STATE,
        "test_size": TEST_SIZE,
        "train_samples": int(len(X_train)),
        "test_samples": int(len(X_test_raw)),
        "feature_columns": list(FEATURE_COLUMNS),
        "target_columns": list(TARGET_COLUMNS),
        "active_targets": active_targets,
        "unavailable_targets": unavailable_targets,
        "target_eligibility": eligibility,
        "training_medians": training_medians,
        "preprocessor": preprocessor,
        "baseline_rf_models": baseline_rf_models,
        "tuned_rf_models": tuned_rf_models,
        "xgboost_models": xgboost_models if HAS_XGBOOST else {},
        "dummy_models": dummy_models,
        "decision_thresholds": decision_thresholds,
        "cv_summary": cv_summary,
    }

    bundle_path = MODELS_DIR / MODEL_BUNDLE_FILENAME
    preproc_path = MODELS_DIR / PREPROCESSOR_FILENAME
    meta_path = MODELS_DIR / METADATA_FILENAME

    joblib.dump(bundle, bundle_path, compress=3)
    joblib.dump(preprocessor, preproc_path, compress=3)

    metadata_json = {
        "model_version": MODEL_VERSION,
        "trained_at_utc": bundle["trained_at_utc"],
        "train_samples": bundle["train_samples"],
        "test_samples": bundle["test_samples"],
        "feature_columns": list(FEATURE_COLUMNS),
        "active_targets": active_targets,
        "unavailable_targets": unavailable_targets,
        "training_medians": training_medians,
        "decision_thresholds": decision_thresholds,
        "cv_summary": cv_summary,
        "xgboost_available": HAS_XGBOOST,
        "bundle_file": MODEL_BUNDLE_FILENAME,
    }
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(metadata_json, f, indent=2)

    if verbose:
        print(f"[TRAIN] Saved bundle -> {bundle_path}")
        print(f"[TRAIN] Saved preprocessor -> {preproc_path}")
        print(f"[TRAIN] Saved metadata -> {meta_path}")

    return metadata_json


if __name__ == "__main__":
    train_and_save_models(verbose=True)

