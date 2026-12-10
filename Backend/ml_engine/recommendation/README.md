# Food Reference Datasets (`recommendation/`)

These auxiliary datasets live in `Backend/datasets/` and are **strictly separated** from the patient-level ML training pipeline:

1. **`fssai_icmr_indian_foods.csv`** (18 rows, 14 columns): Clean ICMR-IFCT / FSSAI per-100g nutritional composition reference (`calories`, `protein`, `carbs`, `fats`, `iron`, `calcium`, `vitamin_d_iu`, `vitamin_b12_mcg`, `vitamin_c_mg`, `zinc_mg`) for Indian staple meals (`IND001`–`IND018`).
2. **`daily_food_nutrition_dataset.csv`** (651 raw rows, 12 columns): Food-level dataset containing 6 unquoted-comma malformed lines (e.g. `Milk (2%, 1 cup)`), 54 exact duplicates, invalid `Meal_Type` values (`0`, `20`), and inconsistent portion descriptions (no standard per-100g normalization column). Any use for recommendation reference must apply `clean_daily_food_reference_df()` in `ml_engine/preprocessing/data_preprocessing.py` and verify units explicitly.

**Architectural boundary:** Neither food dataset is ever concatenated or joined onto patient-level `nutrition_training_data.csv` training records.

