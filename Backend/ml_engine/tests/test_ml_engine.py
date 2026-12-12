"""
Comprehensive Verification Suite for Vitanex AI ML Nutritional Deficiency Detection Engine.

Covers:
1. Dataset integrity & strict separation between patient-level vs auxiliary food-level CSVs
2. Leak-free multi-label stratification & training-only preprocessing
3. Serialized RF bundle inference, bounds checking & missing-feature handling
4. Held-out test evaluation metrics (RF vs Dummy vs XGBoost) & saved artifacts
5. TreeSHAP local explanations & global summary artifacts
6. Bayesian blood-biomarker probability updating, unit conversion, & unconfigured target guards
7. FastAPI `/api/deficiency/*` endpoints, JWT enforcement, and strict two-user isolation
"""

import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parents[2]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from fastapi.testclient import TestClient

from main import app
from ml_engine.bayesian.probability_updating import update_predictions_with_blood_evidence
from ml_engine.config import (
    FEATURE_COLUMNS,
    METADATA_FILENAME,
    MODEL_BUNDLE_FILENAME,
    MODELS_DIR,
    PREPROCESSOR_FILENAME,
    REPORTS_DIR,
    TARGET_COLUMNS,
)
from ml_engine.explainability.shap_explainer import explain_prediction
from ml_engine.prediction.prediction_service import (
    clear_model_cache,
    get_loaded_bundle,
    predict_deficiency_risks,
)
from ml_engine.preprocessing.data_preprocessing import (
    build_feature_preprocessor,
    clean_daily_food_reference_df,
    inspect_all_datasets,
    iterative_multilabel_stratified_split,
    load_and_validate_training_data,
    load_fssai_indian_foods_df,
)
from utils.auth_deps import AuthenticatedUser, get_current_user


class FakeSupabaseQuery:
    def __init__(self, table_name, db_store):
        self.table_name = table_name
        self.db_store = db_store
        self.op = "select"
        self.payload = None
        self.filters = []
        self.limit_n = None
        self.order_col = None
        self.order_desc = False

    def select(self, *_args, **_kwargs):
        self.op = "select"
        return self

    def insert(self, rows):
        self.op = "insert"
        self.payload = rows
        return self

    def update(self, patch_dict):
        self.op = "update"
        self.payload = patch_dict
        return self

    def eq(self, col, val):
        self.filters.append(("eq", col, val))
        return self

    def gte(self, col, val):
        self.filters.append(("gte", col, val))
        return self

    def lte(self, col, val):
        self.filters.append(("lte", col, val))
        return self

    def order(self, col, desc=False):
        self.order_col = col
        self.order_desc = desc
        return self

    def limit(self, n):
        self.limit_n = n
        return self

    def _matches(self, r):
        for op, c, v in self.filters:
            rv = r.get(c)
            if op == "eq" and rv != v:
                return False
            if op == "gte" and str(rv or "") < str(v):
                return False
            if op == "lte" and str(rv or "") > str(v):
                return False
        return True

    def execute(self):
        rows = self.db_store.setdefault(self.table_name, [])

        class Resp:
            def __init__(self, data):
                self.data = data

        if self.op == "insert":
            inserted = []
            for idx, r in enumerate(self.payload, start=1):
                rec = dict(r)
                rec.setdefault("id", f"pred-uuid-{len(rows) + idx}")
                rows.append(rec)
                inserted.append(rec)
            return Resp(inserted)

        if self.op == "update":
            updated = []
            for r in rows:
                if self._matches(r):
                    r.update(self.payload)
                    updated.append(dict(r))
            return Resp(updated)

        matched = [dict(r) for r in rows if self._matches(r)]
        if self.order_col:
            matched.sort(key=lambda x: str(x.get(self.order_col) or ""), reverse=self.order_desc)
        if self.limit_n is not None:
            matched = matched[: self.limit_n]
        return Resp(matched)


class FakeSupabaseClient:
    def __init__(self, db_store):
        self.db_store = db_store

    def from_(self, table_name):
        return FakeSupabaseQuery(table_name, self.db_store)


class TestDatasetsAndPreprocessing(unittest.TestCase):
    def test_dataset_audit_and_auxiliary_separation(self):
        audit = inspect_all_datasets()
        primary = audit["primary_training_dataset"]
        self.assertEqual(primary["shape"], [2400, 23])
        self.assertEqual(primary["missing_values_total"], 0)
        self.assertEqual(primary["exact_duplicate_rows"], 0)
        self.assertEqual(len(primary["feature_columns"]), 13)
        self.assertEqual(len(primary["target_columns"]), 10)
        self.assertEqual(primary["participant_id_columns_found"], [])

        # Food reference datasets stay cleanly separate
        clean_daily = clean_daily_food_reference_df()
        self.assertGreater(len(clean_daily), 550)
        self.assertLess(len(clean_daily), 651)
        fssai = load_fssai_indian_foods_df()
        self.assertEqual(len(fssai), 18)

    def test_leak_free_multilabel_split_and_imputer(self):
        X, Y, elig = load_and_validate_training_data()
        self.assertEqual(list(X.columns), FEATURE_COLUMNS)
        self.assertEqual(list(Y.columns), TARGET_COLUMNS)
        for t in TARGET_COLUMNS:
            self.assertTrue(elig[t]["trainable"])
            self.assertNotIn(t, X.columns)

        X_tr, X_te, Y_tr, Y_te = iterative_multilabel_stratified_split(X, Y)
        self.assertEqual(len(X_tr), 1920)
        self.assertEqual(len(X_te), 480)

        # Ensure every single target retains both classes in both splits
        for t in TARGET_COLUMNS:
            self.assertEqual(set(Y_tr[t].unique()), {0, 1})
            self.assertEqual(set(Y_te[t].unique()), {0, 1})

        pre = build_feature_preprocessor()
        X_tr_t = pre.fit_transform(X_tr)
        X_te_t = pre.transform(X_te)
        self.assertEqual(list(X_tr_t.columns), FEATURE_COLUMNS)
        self.assertEqual(list(X_te_t.columns), FEATURE_COLUMNS)
        self.assertFalse(X_tr_t.isna().any().any())
        self.assertFalse(X_te_t.isna().any().any())


class TestModelArtifactsAndEvaluation(unittest.TestCase):
    def test_serialized_artifacts_and_reports_exist(self):
        self.assertTrue((MODELS_DIR / MODEL_BUNDLE_FILENAME).exists())
        self.assertTrue((MODELS_DIR / PREPROCESSOR_FILENAME).exists())
        self.assertTrue((MODELS_DIR / METADATA_FILENAME).exists())
        self.assertTrue((REPORTS_DIR / "dataset_audit_report.json").exists())
        self.assertTrue((REPORTS_DIR / "model_evaluation_report.json").exists())
        self.assertTrue((REPORTS_DIR / "model_evaluation_report.md").exists())
        self.assertTrue((REPORTS_DIR / "model_comparison_f1.png").exists())
        self.assertTrue((REPORTS_DIR / "confusion_matrices_grid.png").exists())
        self.assertTrue((REPORTS_DIR / "roc_curves_multilabel.png").exists())
        self.assertTrue((REPORTS_DIR / "shap_global_summary.json").exists())
        self.assertTrue((REPORTS_DIR / "shap_global_importance_heatmap.png").exists())

        with open(REPORTS_DIR / "model_evaluation_report.json", "r", encoding="utf-8") as f:
            eval_rep = json.load(f)

        self.assertGreater(eval_rep["aggregate_metrics"]["macro_balanced_accuracy"], 0.95)
        for t in TARGET_COLUMNS:
            rf_bal = eval_rep["per_target_evaluation"][t]["tuned_rf"]["balanced_accuracy"]
            dum_bal = eval_rep["per_target_evaluation"][t]["dummy"]["balanced_accuracy"]
            self.assertGreater(rf_bal, dum_bal)


class TestPredictionShapAndBayesian(unittest.TestCase):
    def setUp(self):
        clear_model_cache()

    def test_prediction_and_shap_explanations(self):
        low_intake_profile = {
            "age": 28,
            "gender_female": 1,
            "calories": 950.0,
            "protein_g": 28.0,
            "iron_mg": 5.2,
            "calcium_mg": 240.0,
            "vitamin_d_iu": 25.0,
            "vitamin_b12_mcg": 0.4,
            "fatigue_score": 3,
            "hair_loss_score": 3,
            "skin_issues_score": 2,
            "muscle_weakness_score": 3,
            "mood_changes_score": 2,
        }
        res = predict_deficiency_risks(low_intake_profile)
        self.assertEqual(res["result_type"], "experimental_predicted_risk_score")
        self.assertEqual(res["clinical_validity"], "unvalidated_experimental_baseline")
        self.assertEqual(res["imputed_features"], [])
        self.assertGreaterEqual(len(res["warnings"]), 3)
        self.assertEqual(len(res["predictions"]), 10)
        self.assertEqual(res["predictions"]["def_vitamin_d"]["imbalance_status"], "extreme_class_imbalance")
        self.assertEqual(res["predictions"]["def_vitamin_c"]["imbalance_status"], "high_class_imbalance")
        self.assertEqual(res["predictions"]["def_iron"]["feature_basis"], "direct_intake_plus_symptoms")
        self.assertEqual(res["predictions"]["def_folate_b9"]["feature_basis"], "proxy_correlated_no_direct_intake")
        for t in TARGET_COLUMNS:
            p = res["predictions"][t]["risk_probability"]
            self.assertGreaterEqual(p, 0.0)
            self.assertLessEqual(p, 1.0)

        shap_res = explain_prediction(low_intake_profile, top_k=3)
        self.assertEqual(shap_res["baseline_type"], "class_weighted_training_expectation")
        self.assertFalse(shap_res["is_causal_evidence"])
        self.assertEqual(len(shap_res["explanations"]), 10)
        self.assertIsNone(shap_res["explanations"]["def_iron"]["proxy_feature_warning"])
        self.assertIsNotNone(shap_res["explanations"]["def_folate_b9"]["proxy_feature_warning"])
        self.assertEqual(shap_res["explanations"]["def_folate_b9"]["baseline_type"], "class_weighted_training_expectation")
        iron_factors = shap_res["explanations"]["def_iron"]["top_contributing_factors"]
        self.assertEqual(len(iron_factors), 3)
        self.assertIn(iron_factors[0]["direction"], ("increases_risk", "decreases_risk", "neutral"))

    def test_partial_input_imputation_and_bounds_rejection(self):
        res = predict_deficiency_risks({"age": 35, "iron_mg": 6.0})
        self.assertIn("calories", res["imputed_features"])
        self.assertNotIn("age", res["imputed_features"])
        with self.assertRaises(ValueError):
            predict_deficiency_risks({"age": -5})

    def test_bayesian_updating_unit_conversions_and_unconfigured_targets(self):
        prior = {
            "def_iron": {"risk_probability": 0.65, "status": "predicted_risk_score"},
            "def_vitamin_d": {"risk_probability": 0.70, "status": "predicted_risk_score"},
            "def_vitamin_b12": {"risk_probability": 0.50, "status": "predicted_risk_score"},
            "def_calcium": {"risk_probability": 0.60, "status": "predicted_risk_score"},
            "def_zinc": {"risk_probability": 0.45, "status": "predicted_risk_score"},
        }
        # Exact biomarkers matching Part 4 lab findings:
        # Vitamin D 8.98 ng/mL (deficient), Vitamin B12 <148 pg/mL (deficient),
        # Hemoglobin 14.5 g/dL + Serum Iron 103.0 ug/dL (normal, no naive LR multiplication!),
        # Calcium 9.10 mg/dL (normal -> neutral LR=1.0, must NOT lower dietary calcium risk!)
        updated = update_predictions_with_blood_evidence(
            prior_predictions=prior,
            blood_biomarkers={
                "hemoglobin": 14.5,
                "vitamin_d": 8.98,
                "vitamin_b12": "<148",
                "serum_iron": 103.0,
                "calcium": 9.10,
            },
            units={
                "hemoglobin": "g/dL",
                "vitamin_d": "ng/mL",
                "vitamin_b12": "pg/mL",
                "serum_iron": "micro g/dL",
                "calcium": "mg/dL",
            },
            gender_female=0.0,
        )
        self.assertEqual(updated["likelihood_basis"], "experimental_heuristic_clinical_bands")
        self.assertEqual(updated["clinical_validity"], "unvalidated_experimental_heuristic")
        up = updated["updated_predictions"]
        self.assertGreater(up["def_vitamin_b12"]["posterior_probability"], 0.85)
        self.assertGreater(up["def_vitamin_d"]["posterior_probability"], 0.90)
        # Normal serum calcium MUST be neutral (LR=1.0)
        self.assertEqual(up["def_calcium"]["combined_likelihood_ratio"], 1.0)
        self.assertEqual(up["def_calcium"]["posterior_probability"], 0.60)
        self.assertEqual(up["def_calcium"]["risk_delta"], 0.0)
        # Simultaneous hemoglobin + serum_iron MUST NOT multiply LRs together
        self.assertEqual(up["def_iron"]["combined_likelihood_ratio"], 0.25)
        self.assertEqual(len(up["def_iron"]["evidence_applied"]), 1)
        self.assertEqual(up["def_iron"]["evidence_applied"][0]["biomarker"], "serum_iron")
        self.assertEqual(len(up["def_iron"]["corroborating_evidence_not_multiplied"]), 1)
        self.assertEqual(up["def_iron"]["corroborating_evidence_not_multiplied"][0]["biomarker"], "hemoglobin")

        self.assertEqual(up["def_zinc"]["bayesian_status"], "not_configured")
        self.assertEqual(up["def_zinc"]["posterior_probability"], 0.45)

        # nmol/L -> ng/mL unit conversion: 125 nmol/L * 0.40064 = 50.08 ng/mL (sufficient -> lowers risk!)
        high_d = update_predictions_with_blood_evidence(
            prior_predictions=prior,
            blood_biomarkers={"vitamin_d": 125.0},
            units={"vitamin_d": "nmol/L"},
        )
        self.assertLess(
            high_d["updated_predictions"]["def_vitamin_d"]["posterior_probability"],
            0.30,
        )

        # Unknown gender must NOT apply male cutoff (e.g., 12.5 g/dL Hb & 55 ug/dL iron -> neutral LR=1.0)
        unknown_gender_res = update_predictions_with_blood_evidence(
            prior_predictions=prior,
            blood_biomarkers={"hemoglobin": 12.5, "serum_iron": 55.0},
            units={"hemoglobin": "g/dL", "serum_iron": "ug/dL"},
            gender_female=None,
        )
        iron_ev = unknown_gender_res["updated_predictions"]["def_iron"]["evidence_applied"][0]
        hb_excl = unknown_gender_res["updated_predictions"]["def_iron"]["corroborating_evidence_not_multiplied"][0]
        self.assertEqual(iron_ev["likelihood_ratio"], 1.0)
        self.assertIn("Gender unknown", iron_ev["gender_assumption_note"])
        self.assertEqual(hb_excl["likelihood_ratio"], 1.0)
        self.assertIn("Gender unknown", hb_excl["gender_assumption_note"])

        # Missing unit must fail cleanly without guessing
        with self.assertRaises(ValueError):
            update_predictions_with_blood_evidence(
                prior_predictions=prior,
                blood_biomarkers={"vitamin_d": 20.0},
                units={},
            )

        # Invalid unit must fail cleanly without guessing
        with self.assertRaises(ValueError):
            update_predictions_with_blood_evidence(
                prior_predictions=prior,
                blood_biomarkers={"vitamin_d": 20.0},
                units={"vitamin_d": "invalid_unit"},
            )


class TestFastAPIDeficiencyRoutes(unittest.TestCase):
    def setUp(self):
        clear_model_cache()
        self.client = TestClient(app)
        self.fake_db = {"deficiency_predictions": []}
        self.user_a = AuthenticatedUser(
            id="user-a-uuid-1111",
            email="usera@example.com",
            full_name="User A",
            access_token="token-a",
        )
        self.user_b = AuthenticatedUser(
            id="user-b-uuid-2222",
            email="userb@example.com",
            full_name="User B",
            access_token="token-b",
        )
        app.dependency_overrides.clear()

    def tearDown(self):
        app.dependency_overrides.clear()

    def test_requires_authentication(self):
        resp = self.client.post("/api/deficiency/predict", json={})
        self.assertEqual(resp.status_code, 401)
        resp2 = self.client.get("/api/deficiency/results")
        self.assertEqual(resp2.status_code, 401)

    def test_predict_explain_bayesian_and_two_user_isolation(self):
        active_user = {"current": self.user_a}
        app.dependency_overrides[get_current_user] = lambda: active_user["current"]

        fake_profile = {"age": 29, "gender": "Female"}
        # Partial-day diary: only 1 meal logged (Breakfast, total_entries=2)
        fake_diary_partial = {
            "date": "2026-12-10",
            "meals": [{"id": "meal-breakfast", "meal": "Breakfast", "items": [{"id": "f1"}, {"id": "f2"}]}],
            "summary": {
                "total_entries": 2,
                "calories": 1150.0,
                "protein": 34.0,
                "micronutrients": {
                    "iron": {"total": 7.5},
                    "calcium": {"total": 310.0},
                    "vitamin_d": {"total": 2.0},  # 2 mcg -> 80 IU conversion!
                    "vitamin_b12": {"total": 0.9},
                },
            },
        }
        fake_assessments = [
            {
                "id": "assess-1",
                "selected_categories": ["fatigue", "hair_loss"],
                "no_symptoms_reported": False,
                "fatigue_responses": {"q1": "Frequently"},
                "hair_loss_responses": {"q1": "Sometimes"},
            }
        ]
        confirmed_report = {
            "id": "report-1",
            "user_id": self.user_a.id,
            "processing_status": "confirmed",
            "hemoglobin": 14.5,
            "vitamin_d": 8.98,
            "vitamin_b12": 148,
            "serum_iron": 103.0,
            "calcium": 9.10,
            "display_values": {"vitamin_b12": "<148"},
            "units": {
                "hemoglobin": "g/dL",
                "vitamin_d": "ng/mL",
                "vitamin_b12": "pg/mL",
                "serum_iron": "micro g/dL",
                "calcium": "mg/dL",
            },
        }
        unconfirmed_report = {
            "id": "report-draft-99",
            "user_id": self.user_a.id,
            "processing_status": "review_required",
            "vitamin_d": 10.0,
            "units": {"vitamin_d": "ng/mL"},
        }

        def get_rep_side_effect(rid, _u):
            if rid == "report-1":
                return confirmed_report
            if rid == "report-draft-99":
                return unconfirmed_report
            return None

        with (
            patch("services.deficiency_service.get_authed_supabase_client", return_value=FakeSupabaseClient(self.fake_db)),
            patch("services.deficiency_service.HealthService.get_profile", return_value=fake_profile),
            patch("services.deficiency_service.NutritionService.get_food_diary", return_value=fake_diary_partial),
            patch("services.deficiency_service.SymptomService.get_assessments", return_value=fake_assessments),
            patch("services.deficiency_service.ReportService.get_report_by_id", side_effect=get_rep_side_effect),
            patch("services.deficiency_service.ReportService.get_reports", return_value=[unconfirmed_report]),
        ):
            # 1. User A predicts with partial food diary + auto-include skipping unconfirmed draft
            resp = self.client.post(
                "/api/deficiency/predict",
                json={"use_saved_data": True, "include_shap": True, "include_blood_evidence": True},
            )
            self.assertEqual(resp.status_code, 200)
            body = resp.json()["data"]
            self.assertTrue(body["persisted"])
            self.assertEqual(body["user_id"], self.user_a.id)
            self.assertEqual(body["feature_values_used"]["vitamin_d_iu"], 80.0)
            self.assertEqual(body["feature_values_used"]["fatigue_score"], 3.0)
            self.assertEqual(body["feature_values_used"]["hair_loss_score"], 2.0)
            obs = body["data_sources"]["food_diary_observation"]
            self.assertEqual(obs["completeness_status"], "partial_day_intake")
            self.assertIsNotNone(obs["completeness_warning"])
            self.assertEqual(body["data_sources"]["blood_evidence_skipped_reason"], "Found unconfirmed blood report drafts only; skipping Bayesian updating until user confirms biomarker values.")
            self.assertEqual(body["bayesian_updates"], {})
            self.assertEqual(body["shap_metadata"]["baseline_type"], "class_weighted_training_expectation")
            pred_id = body["id"]

            # 2. Unconfirmed blood report must be rejected (400 Bad Request)
            draft_upd = self.client.post(
                "/api/deficiency/update-blood-evidence",
                json={"prediction_id": pred_id, "blood_report_id": "report-draft-99"},
            )
            self.assertEqual(draft_upd.status_code, 400)

            # 3. Missing laboratory units must be rejected (400 Bad Request)
            missing_unit_upd = self.client.post(
                "/api/deficiency/update-blood-evidence",
                json={"prediction_id": pred_id, "biomarkers": {"vitamin_d": 15.0}, "units": {}},
            )
            self.assertEqual(missing_unit_upd.status_code, 400)

            # 4. User A updates with confirmed blood report
            upd = self.client.post(
                "/api/deficiency/update-blood-evidence",
                json={"prediction_id": pred_id, "blood_report_id": "report-1"},
            )
            self.assertEqual(upd.status_code, 200)
            upd_data = upd.json()["data"]
            self.assertTrue(upd_data["persisted"])
            self.assertEqual(upd_data["blood_report_id"], "report-1")
            self.assertGreater(
                upd_data["bayesian_updates"]["updated_predictions"]["def_vitamin_b12"]["posterior_probability"],
                0.85,
            )

            # 5. Re-applying same blood_report_id prevents duplicate work (already_applied=True)
            dup_upd = self.client.post(
                "/api/deficiency/update-blood-evidence",
                json={"prediction_id": pred_id, "blood_report_id": "report-1"},
            )
            self.assertEqual(dup_upd.status_code, 200)
            self.assertTrue(dup_upd.json()["data"]["already_applied"])

            # 6. Manual biomarker update omitting blood_report_id MUST preserve existing 'report-1'
            manual_upd = self.client.post(
                "/api/deficiency/update-blood-evidence",
                json={
                    "prediction_id": pred_id,
                    "biomarkers": {"vitamin_d": 45.0},
                    "units": {"vitamin_d": "ng/mL"},
                },
            )
            self.assertEqual(manual_upd.status_code, 200)
            self.assertEqual(manual_upd.json()["data"]["blood_report_id"], "report-1")
            self.assertEqual(manual_upd.json()["data"]["bayesian_updates"]["blood_report_id"], "report-1")

            # 7. User A fetches saved record and explanations cleanly (full metadata round-trip)
            get_resp = self.client.get(f"/api/deficiency/results/{pred_id}")
            self.assertEqual(get_resp.status_code, 200)
            saved_rec = get_resp.json()["data"]
            self.assertEqual(saved_rec["blood_report_id"], "report-1")
            self.assertEqual(saved_rec["clinical_validity"], "unvalidated_experimental_baseline")
            self.assertTrue(len(saved_rec["warnings"]) >= 3)
            self.assertEqual(saved_rec["shap_metadata"]["baseline_type"], "class_weighted_training_expectation")
            self.assertIn("high_risk_targets", saved_rec["summary"])

            exp_resp = self.client.get(f"/api/deficiency/explanations/{pred_id}")
            self.assertEqual(exp_resp.status_code, 200)
            self.assertIn("def_iron", exp_resp.json()["data"]["explanations"])
            self.assertEqual(exp_resp.json()["data"]["shap_metadata"]["baseline_type"], "class_weighted_training_expectation")

            # 8. User B cannot see or mutate User A's prediction or explanations (strict isolation)
            active_user["current"] = self.user_b
            b_list = self.client.get("/api/deficiency/results")
            self.assertEqual(b_list.status_code, 200)
            self.assertEqual(b_list.json()["data"], [])

            b_get = self.client.get(f"/api/deficiency/results/{pred_id}")
            self.assertEqual(b_get.status_code, 404)

            b_exp = self.client.get(f"/api/deficiency/explanations/{pred_id}")
            self.assertEqual(b_exp.status_code, 404)

            b_upd = self.client.post(
                "/api/deficiency/update-blood-evidence",
                json={"prediction_id": pred_id, "blood_report_id": "report-1"},
            )
            self.assertEqual(b_upd.status_code, 404)

    def test_missing_table_and_postgres_error_mapping(self):
        app.dependency_overrides[get_current_user] = lambda: self.user_a

        class MissingTableClient:
            def from_(self, _table):
                class Q:
                    def select(self, *_a, **_kw): return self
                    def eq(self, *_a): return self
                    def order(self, *_a, **_kw): return self
                    def execute(self):
                        raise Exception("{'code': 'PGRST205', 'message': \"Could not find the table 'public.deficiency_predictions' in the schema cache\"}")
                return Q()

        class InvalidUuidClient:
            def from_(self, _table):
                class Q:
                    def select(self, *_a, **_kw): return self
                    def eq(self, *_a): return self
                    def limit(self, *_a): return self
                    def execute(self):
                        raise Exception("{'code': '22P02', 'message': 'invalid input syntax for type uuid: \"bad-id\"'}")
                return Q()

        with patch("services.deficiency_service.get_authed_supabase_client", return_value=MissingTableClient()):
            resp_503 = self.client.get("/api/deficiency/results")
            self.assertEqual(resp_503.status_code, 503)
            self.assertIn("supabase_schema_additive.sql", resp_503.json()["detail"])

        with patch("services.deficiency_service.get_authed_supabase_client", return_value=InvalidUuidClient()):
            resp_400 = self.client.get("/api/deficiency/results/bad-id")
            self.assertEqual(resp_400.status_code, 400)

    def test_optional_input_scenarios_a_through_e_and_lineage(self):
        app.dependency_overrides[get_current_user] = lambda: self.user_a

        empty_diary = {
            "date": "2026-12-10",
            "meals": [],
            "summary": {"total_entries": 0, "calories": 0.0, "protein": 0.0, "micronutrients": {}},
        }
        profile_dob_other = {
            "age": None,
            "dob": "1996-05-15",
            "gender": "Other",
            "height": 170.0,
            "weight": 65.0,
            "dietary_preference": "Vegetarian",
        }
        empty_profile = {
            "age": None,
            "dob": None,
            "gender": None,
            "height": None,
            "weight": None,
            "dietary_preference": None,
        }
        symptoms_active = [
            {
                "id": "assess-a",
                "assessment_date": "2026-12-10",
                "selected_categories": ["fatigue"],
                "no_symptoms_reported": False,
                "fatigue_responses": {"q1": "Always"},
            }
        ]
        confirmed_rep = {
            "id": "rep-conf-1",
            "user_id": self.user_a.id,
            "processing_status": "confirmed",
            "vitamin_d": 12.5,
            "units": {"vitamin_d": "ng/mL"},
        }
        # 3 entries all in Breakfast -> still MUST be partial_day_intake, plus explicit zero B12 vs missing Vit D
        single_meal_three_items_diary = {
            "date": "2026-12-10",
            "meals": [
                {"id": "meal-breakfast", "meal": "Breakfast", "items": [{"id": "1"}, {"id": "2"}, {"id": "3"}]}
            ],
            "summary": {
                "total_entries": 3,
                "calories": 650.0,
                "protein": 18.0,
                "macros": {
                    "calories": {"total": 650.0, "status": "complete"},
                    "protein": {"total": 18.0, "status": "complete"},
                },
                "micronutrients": {
                    "iron": {"total": 4.2, "unit": "mg", "status": "complete"},
                    "calcium": {"total": 180.0, "unit": "mg", "status": "complete"},
                    "vitamin_d": {"total": None, "unit": "mcg", "status": "unavailable"},
                    "vitamin_b12": {"total": 0.0, "unit": "mcg", "status": "complete"},  # explicit 0!
                },
            },
        }
        full_three_meal_diary = {
            **single_meal_three_items_diary,
            "meals": [
                {"id": "m1", "meal": "Breakfast", "items": [{"id": "1"}]},
                {"id": "m2", "meal": "Lunch", "items": [{"id": "2"}]},
                {"id": "m3", "meal": "Dinner", "items": [{"id": "3"}]},
            ],
        }

        # Scenario E: Insufficient data -> HTTP 422 & readiness False
        with (
            patch("services.deficiency_service.HealthService.get_profile", return_value=empty_profile),
            patch("services.deficiency_service.NutritionService.get_food_diary", return_value=empty_diary),
            patch("services.deficiency_service.SymptomService.get_assessments", return_value=[]),
            patch("services.deficiency_service.ReportService.get_reports", return_value=[]),
        ):
            r_ready = self.client.get("/api/deficiency/readiness")
            self.assertEqual(r_ready.status_code, 200)
            self.assertFalse(r_ready.json()["data"]["can_run_prediction"])
            self.assertEqual(r_ready.json()["data"]["data_availability"], "insufficient_data")

            r_422 = self.client.post("/api/deficiency/predict", json={"use_saved_data": True})
            self.assertEqual(r_422.status_code, 422)
            self.assertEqual(r_422.json()["detail"]["data_availability"], "insufficient_data")

            # Invalid bounds -> HTTP 422
            r_bad = self.client.post("/api/deficiency/predict", json={"age": -5, "fatigue_score": 2})
            self.assertEqual(r_bad.status_code, 422)

        # Scenario A: Symptoms Only (no Food Diary, no Blood Reports, DOB age + non-binary gender)
        with (
            patch("services.deficiency_service.get_authed_supabase_client", return_value=FakeSupabaseClient(self.fake_db)),
            patch("services.deficiency_service.HealthService.get_profile", return_value=profile_dob_other),
            patch("services.deficiency_service.NutritionService.get_food_diary", return_value=empty_diary),
            patch("services.deficiency_service.SymptomService.get_assessments", return_value=symptoms_active),
            patch("services.deficiency_service.ReportService.get_reports", return_value=[]),
        ):
            r_a = self.client.post("/api/deficiency/predict", json={"use_saved_data": True})
            self.assertEqual(r_a.status_code, 200)
            d_a = r_a.json()["data"]
            self.assertEqual(d_a["data_availability"], "symptoms_only")
            self.assertFalse(d_a["dietary_data_available"])
            self.assertFalse(d_a["blood_report_available"])
            self.assertEqual(d_a["prediction_reliability"], "limited_data_experimental")
            self.assertGreaterEqual(d_a["feature_values_used"]["age"], 29.0)
            # All 6 dietary features + unselected symptom categories + Other gender imputed cleanly
            self.assertIn("iron_mg", d_a["imputed_features"])
            self.assertIn("hair_loss_score", d_a["imputed_features"])  # unselected != denied
            self.assertEqual(d_a["feature_values_used"]["fatigue_score"], 3.0)
            self.assertTrue(any("not a validated symptom-only diagnostic model" in w for w in d_a["warnings"]))

        # Scenario B: Symptoms + Partial Food Diary (3 entries in 1 meal STILL partial; explicit zero B12 preserved; missing Vit D imputed)
        with (
            patch("services.deficiency_service.get_authed_supabase_client", return_value=FakeSupabaseClient(self.fake_db)),
            patch("services.deficiency_service.HealthService.get_profile", return_value={"age": 31, "gender": "Female"}),
            patch("services.deficiency_service.NutritionService.get_food_diary", return_value=single_meal_three_items_diary),
            patch("services.deficiency_service.SymptomService.get_assessments", return_value=symptoms_active),
            patch("services.deficiency_service.ReportService.get_reports", return_value=[]),
        ):
            r_b = self.client.post("/api/deficiency/predict", json={"use_saved_data": True})
            self.assertEqual(r_b.status_code, 200)
            d_b = r_b.json()["data"]
            self.assertEqual(d_b["data_availability"], "symptoms_and_food_diary")
            self.assertEqual(d_b["observation_metadata"]["food_diary"]["completeness_status"], "partial_day_intake")
            # Explicit 0.0 mcg Vitamin B12 is NOT imputed, whereas unavailable Vitamin D IS imputed!
            self.assertNotIn("vitamin_b12_mcg", d_b["imputed_features"])
            self.assertEqual(d_b["feature_values_used"]["vitamin_b12_mcg"], 0.0)
            self.assertIn("vitamin_d_iu", d_b["imputed_features"])
            lineage_map = {item["feature"]: item for item in d_b["observation_metadata"]["feature_lineage"]}
            self.assertEqual(lineage_map["vitamin_b12_mcg"]["availability_status"], "explicit_zero")
            self.assertEqual(lineage_map["vitamin_d_iu"]["availability_status"], "unavailable_in_logged_foods")

        # Scenario C: Symptoms + Confirmed Blood Reports (empty Food Diary)
        with (
            patch("services.deficiency_service.get_authed_supabase_client", return_value=FakeSupabaseClient(self.fake_db)),
            patch("services.deficiency_service.HealthService.get_profile", return_value={"age": 31, "gender": "Female"}),
            patch("services.deficiency_service.NutritionService.get_food_diary", return_value=empty_diary),
            patch("services.deficiency_service.SymptomService.get_assessments", return_value=symptoms_active),
            patch("services.deficiency_service.ReportService.get_reports", return_value=[confirmed_rep]),
        ):
            r_c = self.client.post("/api/deficiency/predict", json={"use_saved_data": True})
            self.assertEqual(r_c.status_code, 200)
            d_c = r_c.json()["data"]
            self.assertEqual(d_c["data_availability"], "symptoms_and_blood_reports")
            self.assertFalse(d_c["dietary_data_available"])
            self.assertTrue(d_c["blood_report_available"])
            self.assertEqual(d_c["blood_report_id"], "rep-conf-1")
            self.assertEqual(d_c["bayesian_updates"]["targets_updated_count"], 1)

        # Scenario D: All Data Available (full 3-meal diary + confirmed report + explicit no-symptoms assessment)
        no_sym_assess = [{"id": "assess-none", "assessment_date": "2026-12-10", "selected_categories": [], "no_symptoms_reported": True}]
        with (
            patch("services.deficiency_service.get_authed_supabase_client", return_value=FakeSupabaseClient(self.fake_db)),
            patch("services.deficiency_service.HealthService.get_profile", return_value={"age": 31, "gender": "Female"}),
            patch("services.deficiency_service.NutritionService.get_food_diary", return_value=full_three_meal_diary),
            patch("services.deficiency_service.SymptomService.get_assessments", return_value=no_sym_assess),
            patch("services.deficiency_service.ReportService.get_reports", return_value=[confirmed_rep]),
        ):
            r_d = self.client.post("/api/deficiency/predict", json={"use_saved_data": True})
            self.assertEqual(r_d.status_code, 200)
            d_d = r_d.json()["data"]
            self.assertEqual(d_d["data_availability"], "all_data_available")
            self.assertEqual(d_d["prediction_reliability"], "multi_source_experimental_unvalidated")
            self.assertEqual(d_d["observation_metadata"]["food_diary"]["completeness_status"], "multi_meal_single_day_recorded")
            self.assertNotIn("fatigue_score", d_d["imputed_features"])
            self.assertEqual(d_d["feature_values_used"]["fatigue_score"], 0.0)

    def test_phase1_to_7_regression_fixes_and_multiday_diary(self):
        from services.nutrition_service import NutritionService
        from utils.nutrition_calc import TRACKED_MICRONUTRIENTS

        app.dependency_overrides[get_current_user] = lambda: self.user_a

        # 1. Verify Food Diary 18-micronutrient persistence & multi-day range retrieval (with explicit 0 vs missing)
        all_18_ref_micros = {
            key: {"amount": 0.0 if key == "vitamin_b12" else (12.0 if key == "iron" else (500.0 if key == "calcium" else (5.0 if key == "vitamin_d" else 10.0))), "unit": unit}
            for key, _lbl, unit in TRACKED_MICRONUTRIENTS
        }
        all_18_ref_micros["vitamin_k"] = {"amount": None, "unit": "mcg"}  # explicitly unavailable!
        fake_db = {"food_diary": [], "deficiency_predictions": []}

        with patch("services.nutrition_service.get_authed_supabase_client", return_value=FakeSupabaseClient(fake_db)):
            # Day 1 (2026-12-09): Complete 3-meal day -> 1800 kcal, 75g protein
            for meal, kcal, prot in [("Breakfast", 500, 20), ("Lunch", 700, 30), ("Dinner", 600, 25)]:
                NutritionService.add_entry(
                    {
                        "food_name": f"Complete {meal}",
                        "meal_type": meal,
                        "quantity": 100,
                        "unit": "g",
                        "consumed_at": "2026-12-09",
                        "reference_nutrition": {
                            "base_quantity": 100.0,
                            "base_unit": "g",
                            "calories": kcal,
                            "protein": prot,
                            "carbohydrates": 50.0,
                            "fat": 10.0,
                            "fiber": 4.0,
                            "sugar": 3.0,
                            "saturated_fat": 2.0,
                            "micronutrients": all_18_ref_micros,
                        },
                    },
                    self.user_a,
                )
            # Day 2 (2026-12-10): Partial 1-meal day -> 400 kcal, 10g protein (MUST be excluded from averaging!)
            NutritionService.add_entry(
                {
                    "food_name": "Partial Breakfast",
                    "meal_type": "Breakfast",
                    "quantity": 100,
                    "unit": "g",
                    "calories": 400.0,
                    "protein": 10.0,
                    "consumed_at": "2026-12-10",
                },
                self.user_a,
            )

            rng = NutritionService.get_food_diary_range(self.user_a, end_date_str="2026-12-10", lookback_days=7)
            self.assertEqual(rng["recorded_dates"], ["2026-12-09", "2026-12-10"])
            # All 18 micros stored on day 1 entries; vitamin_k remains unavailable while vitamin_b12=0.0
            day1_micros = rng["daily_records"][0]["summary"]["micronutrients"]
            self.assertEqual(len(day1_micros), 18)
            self.assertEqual(day1_micros["vitamin_b12"]["total"], 0.0)
            self.assertIsNone(day1_micros["vitamin_k"]["total"])

        # 2. Full integrated analysis with:
        #    - Profile with medical_conditions, health_concerns, allergies, restrictions, BMI
        #    - Hair loss "Rarely" + "More than 3 months" -> MUST equal 1.0 (NOT 3.0!), "No changes" -> 0.0, "Not applicable" -> skipped
        #    - Confirmed blood report with unit ONLY inside confirmed_report_data.biomarkers
        #    - Multi-day lookback_days=7 excluding partial day from daily average!
        full_profile = {
            "age": 34,
            "gender": "Female",
            "height": 162.0,
            "weight": 58.0,
            "bmi": 22.1,
            "bmi_category": "Normal Weight",
            "dietary_preference": "Vegetarian",
            "health_goal": "Overall Health Improvement",
            "activity_level": "Moderately Active",
            "medical_conditions": ["Hypothyroidism"],
            "health_concerns": ["Low Energy"],
            "food_allergies": ["Peanuts"],
            "food_restrictions": ["No red meat"],
        }
        symptom_regression = [
            {
                "id": "assess-reg",
                "assessment_date": "2026-12-10",
                "selected_categories": ["hair_loss", "skin_condition", "other_symptoms"],
                "no_symptoms_reported": False,
                "hair_loss_responses": {
                    "hair_excessive_fall": "Rarely",            # 1.0
                    "hair_thinning": "Not applicable",          # skipped!
                    "hair_duration": "More than 3 months",      # excluded from max()!
                },
                "skin_condition_responses": {
                    "skin_dryness": "No changes",               # -> 0.0 explicit_zero!
                    "skin_other_concerns": "Dry knuckles",      # qualitative only!
                },
                "other_symptoms": {"other_selected": ["Dizziness"]},
                "additional_notes": "Occurs occasionally in winter",
            }
        ]
        confirmed_nested_unit_report = {
            "id": "rep-nested-1",
            "user_id": self.user_a.id,
            "processing_status": "confirmed",
            "report_date": "2026-12-01",
            "laboratory_name": "Metropolis Labs",
            "vitamin_d": 35.0,
            "units": {},  # empty top-level units; verified unit stored in confirmed_report_data!
            "confirmed_report_data": {
                "confirmed_at": "2026-12-02T10:00:00Z",
                "biomarkers": {
                    "vitamin_d": {"value": 35.0, "display_value": "35.0", "unit": "nmol/L"}
                },
            },
        }

        with (
            patch("services.deficiency_service.get_authed_supabase_client", return_value=FakeSupabaseClient(fake_db)),
            patch("services.nutrition_service.get_authed_supabase_client", return_value=FakeSupabaseClient(fake_db)),
            patch("services.deficiency_service.HealthService.get_profile", return_value=full_profile),
            patch("services.deficiency_service.SymptomService.get_assessments", return_value=symptom_regression),
            patch("services.deficiency_service.ReportService.get_reports", return_value=[confirmed_nested_unit_report]),
        ):
            r_full = self.client.post(
                "/api/deficiency/predict",
                json={"use_saved_data": True, "diary_date": "2026-12-10", "lookback_days": 7},
            )
            self.assertEqual(r_full.status_code, 200)
            data = r_full.json()["data"]

            # Comprehensive analysis mode achieved cleanly when all 4 modules + complete day + all dietary micros exist
            self.assertEqual(data["analysis_mode"], "comprehensive_data_analysis")
            # Hair loss MUST be 1.0 ("Rarely"), NOT 3.0 ("More than 3 months")!
            self.assertEqual(data["feature_values_used"]["hair_loss_score"], 1.0)
            # Skin issues MUST be 0.0 ("No changes")!
            self.assertEqual(data["feature_values_used"]["skin_issues_score"], 0.0)
            # Partial day (2026-12-10, 400 kcal) excluded; complete day (2026-12-09, 1800 kcal) averaged!
            self.assertEqual(data["feature_values_used"]["calories"], 1800.0)
            self.assertEqual(data["feature_values_used"]["vitamin_b12_mcg"], 0.0)  # explicit 0.0 preserved
            fd_obs = data["observation_metadata"]["food_diary"]
            self.assertEqual(fd_obs["window_type"], "multi_day")
            self.assertEqual(fd_obs["complete_days_dates"], ["2026-12-09"])
            self.assertEqual(fd_obs["partial_days_dates"], ["2026-12-10"])
            self.assertEqual(fd_obs["micronutrient_availability"]["vitamin_k"]["status"], "unavailable")
            # Profile & qualitative symptom context preserved without entering ML
            self.assertEqual(data["contextual_data_not_in_ml"]["health_profile"]["medical_conditions"], ["Hypothyroidism"])
            self.assertEqual(data["observation_metadata"]["symptom_assessment"]["duration_context"]["hair_duration"], "More than 3 months")
            self.assertEqual(data["contextual_data_not_in_ml"]["symptoms_qualitative"]["additional_notes"], "Occurs occasionally in winter")
            # Blood report metadata & fallback unit nmol/L applied cleanly
            self.assertEqual(data["bayesian_updates"]["report_date"], "2026-12-01")
            self.assertEqual(data["bayesian_updates"]["targets_updated_count"], 1)
            self.assertIn("hemoglobin", data["bayesian_updates"]["missing_biomarkers"])


if __name__ == "__main__":
    unittest.main(verbosity=2)

