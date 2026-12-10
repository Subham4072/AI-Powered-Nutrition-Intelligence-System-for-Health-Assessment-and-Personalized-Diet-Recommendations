"""
Central configuration, feature/target registries, and safety constants for Vitanex AI ML Engine.
"""

import os
import tempfile
from pathlib import Path

ML_ENGINE_DIR = Path(__file__).resolve().parent
BACKEND_DIR = ML_ENGINE_DIR.parent
DATASETS_DIR = BACKEND_DIR / "datasets"
MODELS_DIR = ML_ENGINE_DIR / "models"
REPORTS_DIR = ML_ENGINE_DIR / "reports"

# Ensure matplotlib caches fonts in a writable directory inside workspace/temp
os.environ.setdefault("MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "vitanex_mplconfig"))

PRIMARY_TRAINING_CSV = DATASETS_DIR / "nutrition_training_data.csv"
DAILY_FOOD_CSV = DATASETS_DIR / "daily_food_nutrition_dataset.csv"
FSSAI_ICMR_CSV = DATASETS_DIR / "fssai_icmr_indian_foods.csv"

MODEL_VERSION = "1.0.0"
RANDOM_STATE = 42
TEST_SIZE = 0.20

DEMOGRAPHIC_FEATURES = ["age", "gender_female"]
DIETARY_FEATURES = [
    "calories",
    "protein_g",
    "iron_mg",
    "calcium_mg",
    "vitamin_d_iu",
    "vitamin_b12_mcg",
]
SYMPTOM_FEATURES = [
    "fatigue_score",
    "hair_loss_score",
    "skin_issues_score",
    "muscle_weakness_score",
    "mood_changes_score",
]
FEATURE_COLUMNS = DEMOGRAPHIC_FEATURES + DIETARY_FEATURES + SYMPTOM_FEATURES

FEATURE_DISPLAY_NAMES = {
    "age": "Age (years)",
    "gender_female": "Female Sex Indicator",
    "calories": "Daily Calories (kcal)",
    "protein_g": "Daily Protein Intake (g)",
    "iron_mg": "Daily Iron Intake (mg)",
    "calcium_mg": "Daily Calcium Intake (mg)",
    "vitamin_d_iu": "Daily Vitamin D Intake (IU)",
    "vitamin_b12_mcg": "Daily Vitamin B12 Intake (mcg)",
    "fatigue_score": "Fatigue Severity (0-3)",
    "hair_loss_score": "Hair Loss Severity (0-3)",
    "skin_issues_score": "Skin Issues Severity (0-3)",
    "muscle_weakness_score": "Muscle Weakness Severity (0-3)",
    "mood_changes_score": "Mood Changes Severity (0-3)",
}

# Physical sanity validation bounds for inference inputs
FEATURE_BOUNDS = {
    "age": (1.0, 120.0),
    "gender_female": (0.0, 1.0),
    "calories": (0.0, 10000.0),
    "protein_g": (0.0, 600.0),
    "iron_mg": (0.0, 200.0),
    "calcium_mg": (0.0, 5000.0),
    "vitamin_d_iu": (0.0, 20000.0),
    "vitamin_b12_mcg": (0.0, 500.0),
    "fatigue_score": (0.0, 3.0),
    "hair_loss_score": (0.0, 3.0),
    "skin_issues_score": (0.0, 3.0),
    "muscle_weakness_score": (0.0, 3.0),
    "mood_changes_score": (0.0, 3.0),
}

TARGET_COLUMNS = [
    "def_iron",
    "def_vitamin_d",
    "def_vitamin_b12",
    "def_calcium",
    "def_protein",
    "def_vitamin_c",
    "def_zinc",
    "def_magnesium",
    "def_folate_b9",
    "def_vitamin_a",
]

TARGET_METADATA = {
    "def_iron": {
        "nutrient_key": "iron",
        "display_name": "Iron Deficiency Risk",
        "direct_intake_feature": "iron_mg",
        "feature_basis": "direct_intake_plus_symptoms",
        "imbalance_status": "mild_imbalance",
        "bayesian_biomarkers": ["serum_iron", "hemoglobin"],
    },
    "def_vitamin_d": {
        "nutrient_key": "vitamin_d",
        "display_name": "Vitamin D Deficiency Risk",
        "direct_intake_feature": "vitamin_d_iu",
        "feature_basis": "direct_intake_plus_symptoms",
        "imbalance_status": "extreme_class_imbalance",
        "imbalance_detail": "2380 positive vs 20 negative samples in training dataset (only 4 negatives in held-out test set).",
        "bayesian_biomarkers": ["vitamin_d"],
    },
    "def_vitamin_b12": {
        "nutrient_key": "vitamin_b12",
        "display_name": "Vitamin B12 Deficiency Risk",
        "direct_intake_feature": "vitamin_b12_mcg",
        "feature_basis": "direct_intake_plus_symptoms",
        "imbalance_status": "moderate_class_imbalance",
        "bayesian_biomarkers": ["vitamin_b12"],
    },
    "def_calcium": {
        "nutrient_key": "calcium",
        "display_name": "Calcium Deficiency Risk",
        "direct_intake_feature": "calcium_mg",
        "feature_basis": "direct_intake_plus_symptoms",
        "imbalance_status": "moderate_class_imbalance",
        "bayesian_biomarkers": ["calcium"],
    },
    "def_protein": {
        "nutrient_key": "protein",
        "display_name": "Protein Insufficiency Risk",
        "direct_intake_feature": "protein_g",
        "feature_basis": "direct_intake_plus_symptoms",
        "imbalance_status": "mild_imbalance",
        "bayesian_biomarkers": [],
    },
    "def_vitamin_c": {
        "nutrient_key": "vitamin_c",
        "display_name": "Vitamin C Deficiency Risk",
        "direct_intake_feature": None,
        "feature_basis": "proxy_correlated_no_direct_intake",
        "imbalance_status": "high_class_imbalance",
        "imbalance_detail": "2280 positive vs 120 negative samples in training dataset (24 negatives in held-out test set).",
        "bayesian_biomarkers": [],
    },
    "def_zinc": {
        "nutrient_key": "zinc",
        "display_name": "Zinc Deficiency Risk",
        "direct_intake_feature": None,
        "feature_basis": "proxy_correlated_no_direct_intake",
        "imbalance_status": "mild_imbalance",
        "bayesian_biomarkers": [],
    },
    "def_magnesium": {
        "nutrient_key": "magnesium",
        "display_name": "Magnesium Deficiency Risk",
        "direct_intake_feature": None,
        "feature_basis": "proxy_correlated_no_direct_intake",
        "imbalance_status": "balanced",
        "bayesian_biomarkers": [],
    },
    "def_folate_b9": {
        "nutrient_key": "folate_b9",
        "display_name": "Folate (Vitamin B9) Deficiency Risk",
        "direct_intake_feature": None,
        "feature_basis": "proxy_correlated_no_direct_intake",
        "imbalance_status": "mild_imbalance",
        "bayesian_biomarkers": [],
    },
    "def_vitamin_a": {
        "nutrient_key": "vitamin_a",
        "display_name": "Vitamin A Deficiency Risk",
        "direct_intake_feature": None,
        "feature_basis": "proxy_correlated_no_direct_intake",
        "imbalance_status": "balanced",
        "bayesian_biomarkers": [],
    },
}

MODEL_BUNDLE_FILENAME = "deficiency_rf_bundle_v1.joblib"
PREPROCESSOR_FILENAME = "feature_preprocessor_v1.joblib"
METADATA_FILENAME = "training_metadata_v1.json"

EXPERIMENTAL_DISCLAIMER = (
    "These results represent experimental ML-estimated nutritional risk scores for "
    "educational wellness awareness only — NOT a clinical diagnosis or medical advice. "
    "Consult a qualified healthcare professional before starting supplements or making "
    "medical decisions."
)
