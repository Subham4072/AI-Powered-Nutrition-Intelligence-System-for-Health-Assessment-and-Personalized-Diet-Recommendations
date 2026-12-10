"""
Dataset Auditing, Reference Cleaning, Leak-Free Preprocessing & Multi-Label Splitting.

Strict integrity guarantees:
1. Original CSV files in `Backend/datasets/` are NEVER modified.
2. Auxiliary food-level datasets (`daily_food_nutrition_dataset.csv`,
   `fssai_icmr_indian_foods.csv`) are NEVER mixed into patient training records.
3. No target columns or target-derived attributes enter `X`.
4. Preprocessors (`SimpleImputer(strategy="median")`) are fit ONLY on training splits.
5. Synthetic/rule-based circularity and extreme class imbalance (`def_vitamin_d`)
   are explicitly measured and disclosed.
"""

from __future__ import annotations

import csv
import json
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline

from ml_engine.config import (
    DAILY_FOOD_CSV,
    FEATURE_BOUNDS,
    FEATURE_COLUMNS,
    FSSAI_ICMR_CSV,
    PRIMARY_TRAINING_CSV,
    RANDOM_STATE,
    REPORTS_DIR,
    TARGET_COLUMNS,
    TEST_SIZE,
)


def _iqr_outlier_count(series: pd.Series) -> int:
    q1 = float(series.quantile(0.25))
    q3 = float(series.quantile(0.75))
    iqr = q3 - q1
    if iqr <= 0:
        return 0
    lower = q1 - 1.5 * iqr
    upper = q3 + 1.5 * iqr
    return int(((series < lower) | (series > upper)).sum())


def inspect_daily_food_csv(csv_path=DAILY_FOOD_CSV) -> Dict[str, Any]:
    """Audit raw `daily_food_nutrition_dataset.csv` and return clean reference stats."""
    malformed_rows: List[Dict[str, Any]] = []
    valid_rows: List[List[str]] = []
    header: List[str] = []

    with open(csv_path, "r", encoding="utf-8-sig", errors="replace", newline="") as f:
        reader = csv.reader(f)
        for line_no, row in enumerate(reader, start=1):
            if line_no == 1:
                header = row
                continue
            if len(row) != len(header):
                malformed_rows.append(
                    {
                        "line_number": line_no,
                        "column_count": len(row),
                        "expected_columns": len(header),
                        "sample_prefix": ",".join(row[:3])[:80],
                    }
                )
            else:
                valid_rows.append(row)

    df_valid = pd.DataFrame(valid_rows, columns=header) if header else pd.DataFrame()
    raw_dups = int(df_valid.duplicated().sum()) if not df_valid.empty else 0

    invalid_meal_types = []
    if "Meal_Type" in df_valid.columns:
        allowed_meals = {"Breakfast", "Lunch", "Dinner", "Snack"}
        bad_mask = ~df_valid["Meal_Type"].isin(allowed_meals)
        invalid_meal_types = df_valid.loc[bad_mask, "Meal_Type"].value_counts().to_dict()

    return {
        "file_name": csv_path.name,
        "role": "auxiliary_food_reference_only_not_for_ml_training",
        "total_data_rows_in_file": len(valid_rows) + len(malformed_rows),
        "well_formed_rows": len(valid_rows),
        "malformed_rows_count": len(malformed_rows),
        "malformed_examples": malformed_rows[:5],
        "exact_duplicate_rows_among_well_formed": raw_dups,
        "invalid_meal_types": invalid_meal_types,
        "notes": (
            "Contains unquoted commas in Food_Item names (causing 13-col splits), "
            "duplicate entries, and non-standardized portion units. Cleaned rows can be "
            "loaded for food recommendation reference only via clean_daily_food_reference_df()."
        ),
    }


def clean_daily_food_reference_df(csv_path=DAILY_FOOD_CSV) -> pd.DataFrame:
    """Load clean, deduplicated rows from `daily_food_nutrition_dataset.csv` for reference."""
    header: List[str] = []
    valid_rows: List[List[str]] = []
    with open(csv_path, "r", encoding="utf-8-sig", errors="replace", newline="") as f:
        reader = csv.reader(f)
        for line_no, row in enumerate(reader, start=1):
            if line_no == 1:
                header = row
            elif len(row) == len(header):
                valid_rows.append(row)

    df = pd.DataFrame(valid_rows, columns=header)
    allowed_meals = {"Breakfast", "Lunch", "Dinner", "Snack"}
    df = df[df["Meal_Type"].isin(allowed_meals)].copy()

    numeric_cols = [
        "Calories (kcal)",
        "Protein (g)",
        "Carbohydrates (g)",
        "Fat (g)",
        "Fiber (g)",
        "Sugars (g)",
        "Sodium (mg)",
        "Cholesterol (mg)",
        "Water_Intake (ml)",
    ]
    for col in numeric_cols:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df = df.dropna(subset=numeric_cols)
    df = df.drop_duplicates().reset_index(drop=True)
    return df


def load_fssai_indian_foods_df(csv_path=FSSAI_ICMR_CSV) -> pd.DataFrame:
    """Load clean ICMR-IFCT / FSSAI Indian food composition table (18 foods per 100g)."""
    return pd.read_csv(csv_path)


def inspect_all_datasets() -> Dict[str, Any]:
    """Generate a structured, honest audit report across all three CSV datasets."""
    df_train = pd.read_csv(PRIMARY_TRAINING_CSV)
    df_fssai = load_fssai_indian_foods_df()

    feature_present = [c for c in FEATURE_COLUMNS if c in df_train.columns]
    target_present = [c for c in TARGET_COLUMNS if c in df_train.columns]

    missing_counts = {c: int(df_train[c].isna().sum()) for c in df_train.columns}
    exact_dups = int(df_train.duplicated().sum())
    feature_dups = int(df_train.duplicated(subset=feature_present).sum())

    # Physical bounds & outlier audit
    feature_audit: Dict[str, Any] = {}
    for col in feature_present:
        s = df_train[col]
        lo, hi = FEATURE_BOUNDS[col]
        out_of_bounds = int(((s < lo) | (s > hi)).sum())
        feature_audit[col] = {
            "dtype": str(s.dtype),
            "missing": int(s.isna().sum()),
            "min": round(float(s.min()), 4),
            "median": round(float(s.median()), 4),
            "max": round(float(s.max()), 4),
            "iqr_outliers": _iqr_outlier_count(s),
            "out_of_physical_bounds": out_of_bounds,
        }

    # Target imbalance & feature-target circularity correlation audit
    target_audit: Dict[str, Any] = {}
    for t in target_present:
        vc = df_train[t].value_counts().to_dict()
        pos = int(vc.get(1, 0))
        neg = int(vc.get(0, 0))
        minority = min(pos, neg)
        majority = max(pos, neg)
        corrs = df_train[feature_present].corrwith(df_train[t]).dropna()
        top_corr_col = str(corrs.abs().idxmax()) if not corrs.empty else None
        top_corr_val = round(float(corrs[top_corr_col]), 4) if top_corr_col else 0.0

        warnings: List[str] = []
        if minority < 30:
            warnings.append(
                f"extreme_class_imbalance (minority_count={minority}, ratio={majority / max(minority, 1):.1f}:1)"
            )
        elif minority < 150:
            warnings.append(
                f"high_class_imbalance (minority_count={minority}, ratio={majority / max(minority, 1):.1f}:1)"
            )
        if abs(top_corr_val) >= 0.60:
            warnings.append(
                f"strong_feature_rule_dependency ({top_corr_col} Pearson r={top_corr_val})"
            )

        target_audit[t] = {
            "present": True,
            "positive_count": pos,
            "negative_count": neg,
            "positive_rate": round(pos / len(df_train), 4),
            "minority_count": minority,
            "top_correlated_feature": top_corr_col,
            "top_correlation": top_corr_val,
            "eligible_for_training": pos >= 10 and neg >= 10,
            "warnings": warnings,
        }

    # Participant/group ID column check
    id_candidates = [c for c in df_train.columns if "id" in c.lower() and c != "vitamin_d_iu"]

    report = {
        "primary_training_dataset": {
            "file_name": PRIMARY_TRAINING_CSV.name,
            "shape": list(df_train.shape),
            "columns": list(df_train.columns),
            "feature_columns": feature_present,
            "target_columns": target_present,
            "participant_id_columns_found": id_candidates,
            "missing_values_total": int(sum(missing_counts.values())),
            "exact_duplicate_rows": exact_dups,
            "feature_only_duplicate_rows": feature_dups,
            "feature_audit": feature_audit,
            "target_audit": target_audit,
        },
        "auxiliary_datasets": {
            "daily_food_nutrition": inspect_daily_food_csv(),
            "fssai_icmr_indian_foods": {
                "file_name": FSSAI_ICMR_CSV.name,
                "role": "auxiliary_indian_food_reference_only_not_for_ml_training",
                "shape": list(df_fssai.shape),
                "missing_values_total": int(df_fssai.isna().sum().sum()),
                "exact_duplicates": int(df_fssai.duplicated().sum()),
            },
        },
    }
    return report


def load_and_validate_training_data(
    csv_path=PRIMARY_TRAINING_CSV,
) -> Tuple[pd.DataFrame, pd.DataFrame, Dict[str, Any]]:
    """
    Load `nutrition_training_data.csv`, validate schema/bounds, deduplicate if needed,
    and return `(X, Y, eligibility_info)`.
    """
    df = pd.read_csv(csv_path)

    missing_feats = [c for c in FEATURE_COLUMNS if c not in df.columns]
    if missing_feats:
        raise ValueError(f"Missing expected feature columns: {missing_feats}")

    available_targets = [c for c in TARGET_COLUMNS if c in df.columns]
    if not available_targets:
        raise ValueError("No valid deficiency target columns found in training CSV.")

    # Drop exact duplicates cleanly if any exist
    df = df.drop_duplicates().reset_index(drop=True)

    # Coerce features and validate physical bounds
    X = df[FEATURE_COLUMNS].apply(pd.to_numeric, errors="coerce")
    for col, (lo, hi) in FEATURE_BOUNDS.items():
        invalid_mask = X[col].notna() & ((X[col] < lo) | (X[col] > hi))
        if invalid_mask.any():
            X.loc[invalid_mask, col] = np.nan

    # Validate binary targets strictly in {0, 1}
    Y_raw = df[available_targets].apply(pd.to_numeric, errors="coerce")
    valid_row_mask = np.ones(len(df), dtype=bool)
    for t in available_targets:
        valid_row_mask &= Y_raw[t].isin([0, 1])

    X = X.loc[valid_row_mask].reset_index(drop=True)
    Y = Y_raw.loc[valid_row_mask].astype(int).reset_index(drop=True)

    eligibility: Dict[str, Any] = {}
    for t in TARGET_COLUMNS:
        if t not in Y.columns:
            eligibility[t] = {
                "trainable": False,
                "reason": "target_column_missing_in_dataset",
            }
            continue
        pos = int((Y[t] == 1).sum())
        neg = int((Y[t] == 0).sum())
        minority = min(pos, neg)
        if minority < 10:
            eligibility[t] = {
                "trainable": False,
                "positive_count": pos,
                "negative_count": neg,
                "reason": f"insufficient_minority_support (min_class={minority} < 10)",
            }
        else:
            eligibility[t] = {
                "trainable": True,
                "positive_count": pos,
                "negative_count": neg,
                "minority_count": minority,
                "low_minority_warning": minority < 50,
            }

    return X, Y, eligibility


def iterative_multilabel_stratified_split(
    X: pd.DataFrame,
    Y: pd.DataFrame,
    test_size: float = TEST_SIZE,
    random_state: int = RANDOM_STATE,
) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """
    Deterministic iterative stratification for multi-label binary targets
    (Sechidis et al., 2011) so rare classes like `def_vitamin_d` negative
    samples are proportionally preserved across train and test splits.
    """
    rng = np.random.default_rng(random_state)
    n_samples = len(X)
    n_test_target = int(round(n_samples * test_size))
    n_train_target = n_samples - n_test_target

    Y_arr = Y.to_numpy(dtype=int)
    n_labels = Y_arr.shape[1]

    # Track BOTH positive and negative occurrences for each label as virtual stratification classes
    # Columns 0..L-1 represent label==1, columns L..2L-1 represent label==0
    strat_matrix = np.hstack([Y_arr, 1 - Y_arr])
    desired_counts = np.vstack(
        [
            strat_matrix.sum(axis=0) * (1.0 - test_size),  # fold 0: train
            strat_matrix.sum(axis=0) * test_size,          # fold 1: test
        ]
    )
    remaining_fold_cap = np.array([n_train_target, n_test_target], dtype=float)

    unassigned = np.ones(n_samples, dtype=bool)
    test_mask = np.zeros(n_samples, dtype=bool)

    while unassigned.any():
        rem_indices = np.flatnonzero(unassigned)
        rem_counts = strat_matrix[rem_indices].sum(axis=0)
        positive_labels = np.flatnonzero(rem_counts > 0)

        if len(positive_labels) == 0:
            break

        # Pick label-state with fewest remaining examples (prioritizing rarest, e.g. def_vitamin_d == 0)
        min_count = rem_counts[positive_labels].min()
        rarest_candidates = positive_labels[rem_counts[positive_labels] == min_count]
        chosen_label = int(rng.choice(rarest_candidates))

        candidate_rows = rem_indices[strat_matrix[rem_indices, chosen_label] == 1]
        for row_idx in candidate_rows:
            # Prefer fold with larger desired remaining count for chosen_label
            if remaining_fold_cap[0] <= 0:
                fold = 1
            elif remaining_fold_cap[1] <= 0:
                fold = 0
            else:
                d0, d1 = desired_counts[0, chosen_label], desired_counts[1, chosen_label]
                if abs(d0 - d1) > 1e-9:
                    fold = 0 if d0 > d1 else 1
                else:
                    # Tie-break by largest remaining total fold capacity ratio
                    r0 = remaining_fold_cap[0] / max(n_train_target, 1)
                    r1 = remaining_fold_cap[1] / max(n_test_target, 1)
                    if abs(r0 - r1) > 1e-9:
                        fold = 0 if r0 > r1 else 1
                    else:
                        fold = int(rng.integers(0, 2))

            unassigned[row_idx] = False
            test_mask[row_idx] = fold == 1
            desired_counts[fold] -= strat_matrix[row_idx]
            remaining_fold_cap[fold] -= 1

    train_idx = np.flatnonzero(~test_mask)
    test_idx = np.flatnonzero(test_mask)

    X_train = X.iloc[train_idx].reset_index(drop=True)
    X_test = X.iloc[test_idx].reset_index(drop=True)
    Y_train = Y.iloc[train_idx].reset_index(drop=True)
    Y_test = Y.iloc[test_idx].reset_index(drop=True)

    return X_train, X_test, Y_train, Y_test


def build_feature_preprocessor() -> Pipeline:
    """
    Build training-only median imputation pipeline preserving physical feature units
    and pandas column names for interpretable Random Forest + SHAP explanations.
    """
    pipeline = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median")),
        ]
    )
    pipeline.set_output(transform="pandas")
    return pipeline


def save_dataset_audit_report() -> Path:
    """Run dataset inspection and save `dataset_audit_report.json` under `ml_engine/reports/`."""
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    report = inspect_all_datasets()
    out_path = REPORTS_DIR / "dataset_audit_report.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    return out_path

