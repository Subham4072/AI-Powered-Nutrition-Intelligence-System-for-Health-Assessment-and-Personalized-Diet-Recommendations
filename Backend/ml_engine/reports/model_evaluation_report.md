# Vitanex AI Multi-Label Deficiency Model Evaluation Report

- **Model Version**: `1.0.0`
- **Held-Out Test Samples**: `480` (20% iterative multi-label stratified split)
- **Active Targets**: `10` / 10
- **Macro Balanced Accuracy**: `0.9969`
- **Macro F1 Score**: `0.999`
- **Hamming Loss**: `0.001`
- **Exact Subset Match Accuracy**: `0.9896`

## Per-Target Comparison (Tuned RF vs XGBoost vs Dummy)

| Target | Test Pos/Neg | RF Acc | RF Bal Acc | RF F1 | RF ROC-AUC | XGB Bal Acc | Dummy Bal Acc |
|---|---:|---:|---:|---:|---:|---:|---:|
| `def_iron` | 329/151 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 0.5 |
| `def_vitamin_d` | 476/4 | 1.0 | 1.0 | 1.0 | 1.0 | 0.9979 | 0.5 |
| `def_vitamin_b12` | 398/82 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 0.5 |
| `def_calcium` | 422/58 | 1.0 | 1.0 | 1.0 | 1.0 | 0.9988 | 0.5 |
| `def_protein` | 340/140 | 0.9958 | 0.9929 | 0.9971 | 0.9988 | 0.9929 | 0.5 |
| `def_vitamin_c` | 456/24 | 0.9979 | 0.9792 | 0.9989 | 1.0 | 1.0 | 0.5 |
| `def_zinc` | 157/323 | 1.0 | 1.0 | 1.0 | 1.0 | 0.9968 | 0.5 |
| `def_magnesium` | 230/250 | 0.9979 | 0.9978 | 0.9978 | 1.0 | 0.9978 | 0.5 |
| `def_folate_b9` | 120/360 | 0.9979 | 0.9986 | 0.9959 | 0.9999 | 1.0 | 0.5 |
| `def_vitamin_a` | 216/264 | 1.0 | 1.0 | 1.0 | 1.0 | 0.9954 | 0.5 |

## Important Limitations

- def_vitamin_d has extreme class imbalance in nutrition_training_data.csv (2380 positive vs 20 negative; only 4 negatives in held-out test set), limiting specificity reliability.
- Observed near-perfect accuracy (0.99-1.00) reflects strong deterministic/rule structure between dietary intake / symptom scores and deficiency labels in nutrition_training_data.csv.
- Outputs represent experimental pattern risk scores, not clinical diagnostic confirmations.
