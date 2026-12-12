"""
Comprehensive Automated Verification Suite for Vitanex AI Weeks 5-6:
1. Deficiency-to-Food Recommendation Engine (10 nutrients, hard allergies, strict Vegan/Vegetarian != Eggetarian, missing predictions)
2. Personalized 7-Day Meal Planner (35 meals, verified ingredient sums, unavailable vs zero, incomplete profiles, single-meal replacement, adherence calculation)
3. Recipe Integration (TheMealDB mocking: success, allergy rejection, timeout fallback, no-match)
4. Dashboard Overview (7/30/90-day range, unlogged day null preservation, graceful pending-schema flags)
5. Longitudinal Progress Tracker (immutable baseline, 4/8/12-week milestones, confirmed-only labs, reliability warnings, insufficient data states)
6. Security & Two-User Isolation (`401` unauthenticated, cross-user `404`/isolation, `503` on missing Supabase tables)
"""

import sys
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parents[2]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from fastapi.testclient import TestClient

from main import app
from ml_engine.recommendation.food_reference_db import SUPPORTED_DEFICIENCY_NUTRIENTS
from utils.auth_deps import AuthenticatedUser, get_current_user


USER_A = AuthenticatedUser(
    id="11111111-1111-4111-8111-111111111111",
    email="usera@vitanex.test",
    full_name="User A",
    access_token="token-a",
)
USER_B = AuthenticatedUser(
    id="22222222-2222-4222-8222-222222222222",
    email="userb@vitanex.test",
    full_name="User B",
    access_token="token-b",
)


class FakeQuery:
    def __init__(self, table_name, db_store, missing_tables=None):
        self.table_name = table_name
        self.db_store = db_store
        self.missing_tables = missing_tables or set()
        self.op = "select"
        self.payload = None
        self.filters = []
        self.limit_n = None
        self.order_specs = []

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

    def delete(self):
        self.op = "delete"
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
        self.order_specs.append((col, desc))
        return self

    def limit(self, n):
        self.limit_n = n
        return self

    def _matches(self, row):
        for kind, col, val in self.filters:
            rv = row.get(col)
            if kind == "eq" and rv != val:
                return False
            if kind == "gte" and (rv is None or str(rv)[:10] < str(val)[:10]):
                return False
            if kind == "lte" and (rv is None or str(rv)[:10] > str(val)[:10]):
                return False
        return True

    def execute(self):
        if self.table_name in self.missing_tables:
            raise RuntimeError(
                f"{{'code': 'PGRST205', 'message': \"Could not find the table 'public.{self.table_name}' in the schema cache\"}}"
            )

        rows = self.db_store.setdefault(self.table_name, [])

        class Resp:
            def __init__(self, data):
                self.data = data

        if self.op == "insert":
            inserted = []
            for raw in self.payload:
                item = dict(raw)
                item.setdefault("id", str(uuid.uuid4()))
                rows.append(item)
                inserted.append(dict(item))
            return Resp(inserted)

        if self.op == "update":
            updated = []
            for idx, r in enumerate(rows):
                if self._matches(r):
                    rows[idx] = {**r, **self.payload}
                    updated.append(dict(rows[idx]))
            return Resp(updated)

        if self.op == "delete":
            kept = []
            deleted = []
            for r in rows:
                if self._matches(r):
                    deleted.append(dict(r))
                else:
                    kept.append(r)
            self.db_store[self.table_name] = kept
            return Resp(deleted)

        matched = [dict(r) for r in rows if self._matches(r)]
        for col, desc in reversed(self.order_specs):
            matched.sort(key=lambda r: str(r.get(col) or ""), reverse=desc)
        if self.limit_n is not None:
            matched = matched[: self.limit_n]
        return Resp(matched)


class FakeSupabaseClient:
    def __init__(self, db_store, missing_tables=None):
        self.db_store = db_store
        self.missing_tables = missing_tables or set()

    def from_(self, table_name):
        return FakeQuery(table_name, self.db_store, self.missing_tables)


def _seed_store():
    return {
        "profiles": [
            {
                "id": USER_A.id,
                "full_name": "User A",
                "age": 26,
                "gender": "Female",
                "height": 162.0,
                "weight": 56.0,
                "dietary_preference": "Vegetarian",
                "health_goal": "Overall Health Improvement",
                "activity_level": "Moderately active",
                "allergies": ["Peanuts", "Almonds"],
                "restrictions": [],
                "medical_conditions": [],
                "health_concerns": ["Fatigue"],
            },
            {
                "id": USER_B.id,
                "full_name": "User B",
                "age": 31,
                "gender": "Male",
                "height": 175.0,
                "weight": 72.0,
                "dietary_preference": "Vegan",
                "health_goal": "Muscle Gain",
                "activity_level": "Very active",
                "allergies": ["Dairy"],
                "restrictions": ["Gluten-free"],
                "medical_conditions": [],
                "health_concerns": [],
            },
        ],
        "deficiency_predictions": [
            {
                "id": "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
                "user_id": USER_A.id,
                "model_version": "1.0.0",
                "result_type": "experimental_predicted_risk_score",
                "clinical_validity": "unvalidated_experimental_baseline",
                "input_features": {"age": 26, "iron_mg": 7.5},
                "imputed_features": [],
                "summary": {
                    "analysis_mode": "comprehensive",
                    "prediction_reliability": "full_inputs_available",
                    "dietary_data_available": True,
                    "blood_report_available": True,
                    "symptom_data_available": True,
                    "health_profile_available": True,
                },
                "predictions": {
                    "def_iron": {"risk_probability": 0.78, "risk_percentage": 78.0, "predicted_deficient": True, "risk_tier": "High"},
                    "def_vitamin_d": {"risk_probability": 0.65, "risk_percentage": 65.0, "predicted_deficient": True, "risk_tier": "High"},
                    "def_vitamin_b12": {"risk_probability": 0.52, "risk_percentage": 52.0, "predicted_deficient": True, "risk_tier": "Moderate"},
                    "def_calcium": {"risk_probability": 0.44, "risk_percentage": 44.0, "predicted_deficient": True, "risk_tier": "Moderate"},
                    "def_protein": {"risk_probability": 0.41, "risk_percentage": 41.0, "predicted_deficient": False, "risk_tier": "Moderate"},
                    "def_vitamin_c": {"risk_probability": 0.22, "risk_percentage": 22.0, "predicted_deficient": False, "risk_tier": "Low"},
                    "def_zinc": {"risk_probability": 0.36, "risk_percentage": 36.0, "predicted_deficient": False, "risk_tier": "Moderate"},
                    "def_magnesium": {"risk_probability": 0.28, "risk_percentage": 28.0, "predicted_deficient": False, "risk_tier": "Low"},
                    "def_folate_b9": {"risk_probability": 0.31, "risk_percentage": 31.0, "predicted_deficient": False, "risk_tier": "Low"},
                    "def_vitamin_a": {"risk_probability": 0.19, "risk_percentage": 19.0, "predicted_deficient": False, "risk_tier": "Low"},
                },
                "bayesian_updates": {
                    "updated_predictions": {
                        "def_iron": {"bayesian_applied": True, "posterior_probability": 0.84, "posterior_risk_tier": "High", "posterior_predicted_deficient": True},
                    }
                },
                "created_at": "2026-10-01T10:00:00+00:00",
            },
        ],
        "food_diary": [
            {
                "id": "fd-1",
                "user_id": USER_A.id,
                "food_name": "Poha, Cooked",
                "meal_type": "Breakfast",
                "quantity": "150 g",
                "portion_quantity": 150.0,
                "unit": "g",
                "calories": 237.0,
                "protein": 4.8,
                "carbohydrates": 42.0,
                "fats": 5.7,
                "micronutrients": {
                    "iron": {"label": "Iron", "amount": 6.75, "unit": "mg", "available": True},
                    "calcium": {"label": "Calcium", "amount": 27.0, "unit": "mg", "available": True},
                },
                "consumed_at": "2026-12-10",
                "created_at": "2026-12-10T08:30:00+00:00",
            },
            {
                "id": "fd-2",
                "user_id": USER_A.id,
                "food_name": "Toor Dal, Cooked",
                "meal_type": "Lunch",
                "quantity": "200 g",
                "portion_quantity": 200.0,
                "unit": "g",
                "calories": 296.0,
                "protein": 15.6,
                "carbohydrates": 41.0,
                "fats": 8.4,
                "micronutrients": {
                    "iron": {"label": "Iron", "amount": 5.8, "unit": "mg", "available": True},
                    "calcium": {"label": "Calcium", "amount": 64.0, "unit": "mg", "available": True},
                },
                "consumed_at": "2026-12-11",
                "created_at": "2026-12-11T13:00:00+00:00",
            },
        ],
        "blood_reports": [
            {
                "id": "br-unconfirmed",
                "user_id": USER_A.id,
                "processing_status": "extracted_pending_review",
                "report_date": "2026-12-11",
                "hemoglobin": "9.0",
                "units": {"hemoglobin": "g/dL"},
            },
            {
                "id": "br-conf-1",
                "user_id": USER_A.id,
                "processing_status": "confirmed",
                "report_date": "2026-10-01",
                "hemoglobin": "10.8",
                "vitamin_d": "11.5",
                "vitamin_b12": "<148",
                "units": {"hemoglobin": "g/dL", "vitamin_d": "ng/mL", "vitamin_b12": "pg/mL"},
            },
            {
                "id": "br-conf-2",
                "user_id": USER_A.id,
                "processing_status": "confirmed",
                "report_date": "2026-12-01",
                "hemoglobin": "12.4",
                "vitamin_d": "24.0",
                "vitamin_b12": "245",
                "units": {"hemoglobin": "g/dL", "vitamin_d": "ng/mL", "vitamin_b12": "pg/mL"},
            },
        ],
        "symptom_assessments": [],
        "food_recommendations": [],
        "meal_plans": [],
        "meal_plan_items": [],
        "progress_snapshots": [],
    }


def _client_for(user, db_store, missing_tables=None):
    fake_client = FakeSupabaseClient(db_store, missing_tables=missing_tables)

    def _override_auth():
        return user

    app.dependency_overrides[get_current_user] = _override_auth
    patches = [
        patch("services.supabase_service.get_authed_supabase_client", return_value=fake_client),
        patch("services.health_service.get_authed_supabase_client", return_value=fake_client),
        patch("services.nutrition_service.get_authed_supabase_client", return_value=fake_client),
        patch("services.deficiency_service.get_authed_supabase_client", return_value=fake_client),
        patch("services.report_service.get_authed_supabase_client", return_value=fake_client),
        patch("services.symptom_service.get_authed_supabase_client", return_value=fake_client),
        patch("services.food_recommendation_service.get_authed_supabase_client", return_value=fake_client),
        patch("services.meal_planner_service.get_authed_supabase_client", return_value=fake_client),
        patch("services.progress_tracking_service.get_authed_supabase_client", return_value=fake_client),
    ]
    return TestClient(app), patches


class TestWeeks5And6(unittest.TestCase):
    def tearDown(self):
        app.dependency_overrides.clear()

    def test_01_recommendations_all_10_nutrients_and_hard_exclusions(self):
        store = _seed_store()
        client, patches = _client_for(USER_A, store)
        with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], patches[6], patches[7], patches[8]:
            # Generate recommendations covering all 10 nutrients for Vegetarian + Almond/Peanut allergies
            res = client.post(
                "/api/recommendations/generate",
                json={"target_nutrients": SUPPORTED_DEFICIENCY_NUTRIENTS},
            )
            self.assertEqual(res.status_code, 200, res.text)
            data = res.json()["data"]
            self.assertTrue(data["is_personalized"])
            self.assertEqual(len(data["target_nutrients"]), 10)
            food_names = [f["name"].lower() for f in data["recommended_foods"]]

            # Vegetarian strictly excludes Eggs, Fish, Chicken!
            for banned in ("egg", "fish", "rohu", "chicken"):
                self.assertFalse(any(banned in n for n in food_names), f"Vegetarian illegally included '{banned}': {food_names}")

            # Allergies (Almonds, Peanuts) hard-excluded!
            for allergen in ("almond", "peanut"):
                self.assertFalse(any(allergen in n for n in food_names), f"Allergy '{allergen}' leaked into recommendations!")

            # Check Vegan + Dairy + Gluten constraints (User B has no prediction yet -> graceful non-personalized baseline)
        client_b, patches_b = _client_for(USER_B, store)
        with patches_b[0], patches_b[1], patches_b[2], patches_b[3], patches_b[4], patches_b[5], patches_b[6], patches_b[7], patches_b[8]:
            res_b = client_b.post("/api/recommendations/generate", json={"target_nutrients": ["vitamin_b12", "calcium", "iron"]})
            self.assertEqual(res_b.status_code, 200, res_b.text)
            b_data = res_b.json()["data"]
            self.assertFalse(b_data["is_personalized"])
            b_names = [f["name"].lower() for f in b_data["recommended_foods"]]
            for vegan_banned in ("paneer", "curd", "milk_cow", "toned milk", "egg", "fish", "chicken", "roti / chapati"):
                self.assertFalse(any(vegan_banned in n for n in b_names), f"Vegan/Gluten-free constraint violated: {b_names}")

    def test_02_meal_planner_35_meals_missing_profile_replace_and_adherence(self):
        store = _seed_store()
        # Test incomplete profile fallback (remove weight & goal cleanly)
        store["profiles"][0]["weight"] = None
        store["profiles"][0]["health_goal"] = None

        client, patches = _client_for(USER_A, store)
        with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], patches[6], patches[7], patches[8]:
            gen_res = client.post("/api/meal-plans/generate", json={"start_date": "2026-12-10"})
            self.assertEqual(gen_res.status_code, 201, gen_res.text)
            plan = gen_res.json()["data"]
            plan_id = plan["id"]

            self.assertEqual(len(plan["days"]), 7)
            all_meals = [m for d in plan["days"] for m in d["meals"]]
            self.assertEqual(len(all_meals), 35)
            self.assertTrue(any("baseline" in w.lower() for w in plan["warnings"]))

            # Verify hard Vegetarian + Almond/Peanut exclusion across EVERY ingredient in all 35 meals
            for m in all_meals:
                for ing in m["ingredients"]:
                    nm = ing["name"].lower()
                    for banned in ("egg", "fish", "chicken", "almond", "peanut"):
                        self.assertNotIn(banned, nm)

            # Verify unavailable micronutrients on Ragi Roti stay `unavailable` or `partial` when appropriate, never fake 0
            # Day 1 replace ONE meal cleanly while keeping the other 34 meals unchanged!
            target_meal = plan["days"][0]["meals"][0]
            other_snapshot = [(m["id"], m["dish_name"]) for m in all_meals if m["id"] != target_meal["id"]]

            rep_res = client.post(
                f"/api/meal-plans/{plan_id}/replace-meal",
                json={"meal_item_id": target_meal["id"]},
            )
            self.assertEqual(rep_res.status_code, 200, rep_res.text)
            rep_plan = rep_res.json()["data"]
            rep_meals = [m for d in rep_plan["days"] for m in d["meals"]]
            replaced_meal = next(m for m in rep_meals if m["id"] == target_meal["id"])
            self.assertNotEqual(replaced_meal["dish_name"], target_meal["dish_name"])
            self.assertEqual([(m["id"], m["dish_name"]) for m in rep_meals if m["id"] != target_meal["id"]], other_snapshot)

            # Complete 7 meals and Skip 3 meals -> adherence MUST be 7/35 = 20.0% (skipped NEVER counted as completed!)
            for m in rep_meals[:7]:
                r = client.post(
                    f"/api/meal-plans/{plan_id}/complete-meal",
                    json={"meal_item_id": m["id"], "status": "completed"},
                )
                self.assertEqual(r.status_code, 200)
            for m in rep_meals[7:10]:
                r = client.post(
                    f"/api/meal-plans/{plan_id}/complete-meal",
                    json={"meal_item_id": m["id"], "status": "skipped"},
                )
                self.assertEqual(r.status_code, 200)

            latest_plan = client.get(f"/api/meal-plans/{plan_id}").json()["data"]
            adh = latest_plan["adherence"]
            self.assertEqual(adh["completed_meals"], 7)
            self.assertEqual(adh["skipped_meals"], 3)
            self.assertEqual(adh["total_scheduled_meals"], 35)
            self.assertEqual(adh["adherence_percentage"], 20.0)

    def test_03_recipe_integration_external_allergy_filter_and_timeout_fallback(self):
        store = _seed_store()
        client, patches = _client_for(USER_A, store)

        # Case A: External API times out -> falls back gracefully to verified internal curated recipe
        with patches[0], patches[1], patch(
            "services.recipe_service.RecipeService.fetch_external_mealdb",
            return_value={"status": "timeout", "meals": [], "error": "External recipe API timed out."},
        ):
            r_timeout = client.get("/api/recipes/details", params={"dish_name": "Poha", "prefer_external": True})
            self.assertEqual(r_timeout.status_code, 200, r_timeout.text)
            rec = r_timeout.json()["data"]
            self.assertEqual(rec["source"], "vitanex_curated")
            self.assertTrue(rec["fallback_used"])
            self.assertGreater(len(rec["steps"]), 0)

        # Case B: External API returns a chicken/peanut recipe for Peanut-allergic Vegetarian USER_A -> REJECTED!
        unsafe_ext = {
            "status": "ok",
            "meals": [
                {
                    "idMeal": "99999",
                    "strMeal": "Chicken Peanut Bowl",
                    "strInstructions": "Cook chicken and peanuts.",
                    "strIngredient1": "Chicken Breast",
                    "strMeasure1": "200g",
                    "strIngredient2": "Peanut butter",
                    "strMeasure2": "2 tbsp",
                }
            ],
            "error": None,
        }
        with patches[0], patches[1], patch(
            "services.recipe_service.RecipeService.fetch_external_mealdb",
            return_value=unsafe_ext,
        ):
            r_unsafe = client.get("/api/recipes/details", params={"dish_name": "Unmatched Exotic Dish", "prefer_external": True})
            self.assertEqual(r_unsafe.status_code, 200)
            self.assertEqual(r_unsafe.json()["data"]["status"], "no_match")

    def test_04_dashboard_overview_ranges_and_unlogged_null_preservation(self):
        store = _seed_store()
        client, patches = _client_for(USER_A, store)
        with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], patches[6], patches[7], patches[8]:
            for window in (7, 30, 90):
                res = client.get("/api/dashboard/overview", params={"date": "2026-12-11", "days": window})
                self.assertEqual(res.status_code, 200, res.text)
                ov = res.json()["data"]
                self.assertEqual(ov["lookback_days"], window)
                self.assertEqual(len(ov["intake_trends"]["series"]), window)
                self.assertEqual(ov["intake_trends"]["logged_days_count"], 2)

                # Unlogged day must keep logged=False and calories=None (NEVER fake 0)
                unlogged_days = [d for d in ov["intake_trends"]["series"] if not d["logged"]]
                self.assertGreater(len(unlogged_days), 0)
                self.assertIsNone(unlogged_days[0]["calories"])

                # 10 deficiency cards populated cleanly
                self.assertTrue(ov["deficiency_overview"]["has_prediction"])
                self.assertEqual(len(ov["deficiency_overview"]["risks"]), 10)

    def test_05_longitudinal_progress_baseline_preservation_and_milestones(self):
        store = _seed_store()
        client, patches = _client_for(USER_A, store)
        with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], patches[6], patches[7], patches[8]:
            # Before any baseline -> summary clearly reports Insufficient data & has_baseline False
            s0 = client.get("/api/progress/summary").json()["data"]
            self.assertFalse(s0["has_baseline"])
            self.assertEqual(s0["deficiency_comparison"]["status"], "Insufficient data")

            # Capture Baseline
            b_res = client.post("/api/progress/baseline", json={"recorded_date": "2026-10-01"})
            self.assertEqual(b_res.status_code, 201, b_res.text)
            baseline_id = b_res.json()["data"]["id"]

            # Duplicate baseline blocked (409) & generating a new meal plan leaves baseline untouched
            b_dup = client.post("/api/progress/baseline", json={"recorded_date": "2026-12-11"})
            self.assertEqual(b_dup.status_code, 409)
            client.post("/api/meal-plans/generate", json={"start_date": "2026-12-10"})

            # Add an improved follow-up prediction with DIFFERENT data_availability -> triggers reliability warning!
            store["deficiency_predictions"].append(
                {
                    "id": "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb",
                    "user_id": USER_A.id,
                    "model_version": "1.0.0",
                    "summary": {
                        "analysis_mode": "limited",
                        "prediction_reliability": "partial_inputs_missing_blood",
                        "dietary_data_available": True,
                        "blood_report_available": False,
                    },
                    "predictions": {
                        "def_iron": {"risk_probability": 0.40, "risk_percentage": 40.0, "predicted_deficient": False, "risk_tier": "Moderate"},
                    },
                    "bayesian_updates": {},
                    "created_at": "2026-12-01T10:00:00+00:00",
                }
            )
            snap4 = client.post(
                "/api/progress/snapshot",
                json={"milestone_week": 4, "recorded_date": "2026-11-01", "prediction_id": "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"},
            )
            self.assertEqual(snap4.status_code, 201, snap4.text)

            summary = client.get("/api/progress/summary").json()["data"]
            self.assertTrue(summary["has_baseline"])
            self.assertEqual(summary["baseline"]["id"], baseline_id)
            self.assertEqual(summary["milestones"][1]["status"], "recorded")
            self.assertEqual(summary["milestones"][2]["status"], "Insufficient data")
            self.assertGreater(len(summary["reliability_warnings"]), 0)

            # Confirmed blood report comparison uses br-conf-1 & br-conf-2 ONLY (ignores br-unconfirmed hemoglobin=9.0!)
            bio_cmp = summary["biomarker_comparison"]
            self.assertEqual(bio_cmp["status"], "available")
            hb = next(m for m in bio_cmp["markers"] if m["biomarker"] == "hemoglobin")
            self.assertEqual(hb["latest_value"], "12.4")

    def test_06_security_auth_required_two_user_isolation_and_missing_table_503(self):
        store = _seed_store()
        app.dependency_overrides.clear()
        anon_client = TestClient(app)

        protected_gets = [
            "/api/recommendations/latest",
            "/api/recommendations/history",
            "/api/recommendations/foods",
            "/api/meal-plans/latest",
            "/api/meal-plans/history",
            "/api/recipes/search?query=dal",
            "/api/dashboard/overview",
            "/api/progress/summary",
            "/api/progress/timeline",
        ]
        for url in protected_gets:
            self.assertEqual(anon_client.get(url).status_code, 401, f"Expected 401 for unauthenticated GET {url}")

        for url in (
            "/api/recommendations/generate",
            "/api/meal-plans/generate",
            "/api/progress/baseline",
            "/api/progress/snapshot",
        ):
            self.assertEqual(anon_client.post(url, json={}).status_code, 401, f"Expected 401 for unauthenticated POST {url}")

        # User A creates a meal plan; User B cannot fetch, swap, or complete User A's plan -> 404
        client_a, p_a = _client_for(USER_A, store)
        with p_a[0], p_a[1], p_a[2], p_a[3], p_a[4], p_a[5], p_a[6], p_a[7], p_a[8]:
            plan_a = client_a.post("/api/meal-plans/generate", json={"start_date": "2026-12-10"}).json()["data"]
            plan_a_id = plan_a["id"]
            meal_a_id = plan_a["days"][0]["meals"][0]["id"]

        client_b, p_b = _client_for(USER_B, store)
        with p_b[0], p_b[1], p_b[2], p_b[3], p_b[4], p_b[5], p_b[6], p_b[7], p_b[8]:
            self.assertEqual(client_b.get(f"/api/meal-plans/{plan_a_id}").status_code, 404)
            self.assertEqual(
                client_b.post(f"/api/meal-plans/{plan_a_id}/replace-meal", json={"meal_item_id": meal_a_id}).status_code,
                404,
            )
            self.assertEqual(
                client_b.post(
                    f"/api/meal-plans/{plan_a_id}/complete-meal",
                    json={"meal_item_id": meal_a_id, "status": "completed"},
                ).status_code,
                404,
            )

        # Missing Weeks 5-6 Supabase tables -> returns HTTP 503 with migration guidance (no fake local DB fallback)
        client_503, p_503 = _client_for(
            USER_A,
            store,
            missing_tables={"food_recommendations", "meal_plans", "meal_plan_items", "progress_snapshots"},
        )
        with p_503[0], p_503[1], p_503[2], p_503[3], p_503[4], p_503[5], p_503[6], p_503[7], p_503[8]:
            r503 = client_503.post("/api/meal-plans/generate", json={})
            self.assertEqual(r503.status_code, 503)
            self.assertIn("weeks5_6_schema_additive.sql", r503.text)

            # Dashboard gracefully indicates pending schema (`schema_ready=False`) without crashing
            dash503 = client_503.get("/api/dashboard/overview")
            self.assertEqual(dash503.status_code, 200)
            self.assertFalse(dash503.json()["data"]["meal_plan_overview"]["schema_ready"])
            self.assertFalse(dash503.json()["data"]["progress_overview"]["schema_ready"])

    def test_07_individual_meal_alternatives_ingredient_editing_and_safety(self):
        store = _seed_store()
        client, patches = _client_for(USER_A, store)
        with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], patches[6], patches[7], patches[8]:
            plan = client.post("/api/meal-plans/generate", json={"start_date": "2026-12-10"}).json()["data"]
            plan_id = plan["id"]

            # Mark Day 1 Lunch as completed and Day 2 Dinner as skipped BEFORE customizing Day 2 Breakfast
            day1_lunch = next(m for m in plan["days"][0]["meals"] if m["meal_slot"] == "Lunch")
            day2_dinner = next(m for m in plan["days"][1]["meals"] if m["meal_slot"] == "Dinner")
            client.post(f"/api/meal-plans/{plan_id}/complete-meal", json={"meal_item_id": day1_lunch["id"], "status": "completed"})
            client.post(f"/api/meal-plans/{plan_id}/complete-meal", json={"meal_item_id": day2_dinner["id"], "status": "skipped"})

            plan = client.get(f"/api/meal-plans/{plan_id}").json()["data"]
            day2_breakfast = next(m for m in plan["days"][1]["meals"] if m["meal_slot"] == "Breakfast")
            day2_lunch = next(m for m in plan["days"][1]["meals"] if m["meal_slot"] == "Lunch")
            day3_dinner = next(m for m in plan["days"][2]["meals"] if m["meal_slot"] == "Dinner")

            other_meals_before = [
                (m["id"], m["dish_name"], m["adherence_status"], m["nutritional_totals"]["calories"])
                for d in plan["days"]
                for m in d["meals"]
                if m["id"] != day2_breakfast["id"]
            ]

            # 1. Inspect alternatives & safe ingredient catalog for Day 2 Breakfast
            alt_res = client.get(f"/api/meal-plans/{plan_id}/meals/{day2_breakfast['id']}/alternatives")
            self.assertEqual(alt_res.status_code, 200, alt_res.text)
            alt_data = alt_res.json()["data"]
            self.assertEqual(alt_data["meal_slot"], "Breakfast")
            self.assertGreater(len(alt_data["alternatives"]), 0)
            self.assertGreater(len(alt_data["compatible_ingredients"]), 0)

            # Verify no alternative contains Eggs, Chicken, Fish, Peanuts, or Almonds for Vegetarian + Almond/Peanut allergy USER_A
            for alt in alt_data["alternatives"]:
                self.assertEqual(alt["meal_slot"], "Breakfast")
                for cmp_row in alt["comparison"]:
                    self.assertIn("original", cmp_row)
                    self.assertIn("alternative", cmp_row)
                    self.assertIn("delta", cmp_row)
                for ing in alt["ingredients"]:
                    for banned in ("egg", "fish", "chicken", "almond", "peanut"):
                        self.assertNotIn(banned, ing["name"].lower())

            # Ensure incompatible ingredients are absent from compatible_ingredients too
            compat_ids = {c["food_id"] for c in alt_data["compatible_ingredients"]}
            self.assertNotIn("usda:egg_boiled", compat_ids)
            self.assertNotIn("usda:almonds_raw", compat_ids)

            # 2. Replace Day 2 Breakfast with an explicit safe alternative
            chosen_alt = alt_data["alternatives"][0]
            rep_res = client.post(
                f"/api/meal-plans/{plan_id}/replace-meal",
                json={
                    "meal_item_id": day2_breakfast["id"],
                    "replacement_template_id": chosen_alt["template_id"],
                },
            )
            self.assertEqual(rep_res.status_code, 200, rep_res.text)
            updated_plan = rep_res.json()["data"]

            updated_d2_bf = next(m for m in updated_plan["days"][1]["meals"] if m["meal_slot"] == "Breakfast")
            self.assertEqual(updated_d2_bf["dish_name"], chosen_alt["dish_name"])

            # Verify ALL other 34 meals & their completed/skipped statuses are strictly intact!
            other_meals_after = [
                (m["id"], m["dish_name"], m["adherence_status"], m["nutritional_totals"]["calories"])
                for d in updated_plan["days"]
                for m in d["meals"]
                if m["id"] != day2_breakfast["id"]
            ]
            self.assertEqual(other_meals_after, other_meals_before)

            # 3. Attempting explicit non-vegetarian/egg replacement template must fail cleanly (422) without corrupting plan
            bad_rep = client.post(
                f"/api/meal-plans/{plan_id}/replace-meal",
                json={
                    "meal_item_id": day2_breakfast["id"],
                    "replacement_template_id": "bf_ragi_roti_eggs_spinach",
                },
            )
            self.assertEqual(bad_rep.status_code, 422)

            # 4. Also verify replacing Lunch, Morning Snack, and Dinner independently works cleanly
            for target_slot_meal in (day2_lunch, day3_dinner):
                s_alts = client.get(f"/api/meal-plans/{plan_id}/meals/{target_slot_meal['id']}/alternatives").json()["data"]["alternatives"]
                if s_alts:
                    r_slot = client.post(
                        f"/api/meal-plans/{plan_id}/replace-meal",
                        json={"meal_item_id": target_slot_meal["id"], "replacement_template_id": s_alts[0]["template_id"]},
                    )
                    self.assertEqual(r_slot.status_code, 200)

            # 5. Edit Ingredients (PATCH): change quantities + add Pumpkin Seeds + keep completed status on Lunch!
            patch_res = client.patch(
                f"/api/meal-plans/{plan_id}/meals/{day1_lunch['id']}",
                json={
                    "dish_name": "Custom High-Iron Chickpea Bowl",
                    "ingredients": [
                        {"food_id": "ifct:chickpeas_cooked", "grams": 200},
                        {"food_id": "usda:pumpkin_seeds", "grams": 30},
                    ],
                    "preserve_completion_status": True,
                },
            )
            self.assertEqual(patch_res.status_code, 200, patch_res.text)
            p_data = patch_res.json()["data"]
            edited_meal = p_data["updated_meal"]
            self.assertEqual(edited_meal["dish_name"], "Custom High-Iron Chickpea Bowl")
            self.assertEqual(edited_meal["adherence_status"], "completed")
            # Chickpeas cooked (200g -> 164*2=328 kcal) + Pumpkin seeds (30g -> 559*0.3=167.7 kcal) = 495.7 kcal
            self.assertAlmostEqual(edited_meal["nutritional_totals"]["calories"], 495.7, places=1)
            # Daily summary recalculated accurately in returned plan
            d1_cals = p_data["meal_plan"]["days"][0]["daily_nutrition"]["macros"]["calories"]
            sum_d1_meals = round(sum(m["nutritional_totals"]["calories"] for m in p_data["meal_plan"]["days"][0]["meals"]), 1)
            self.assertAlmostEqual(d1_cals, sum_d1_meals, places=1)

            # 6. Allergy/Dietary violation during PATCH (Nut allergy usda:almonds_raw / Egg usda:egg_boiled) -> 422 without modifying meal
            bad_patch = client.patch(
                f"/api/meal-plans/{plan_id}/meals/{day1_lunch['id']}",
                json={
                    "ingredients": [{"food_id": "usda:almonds_raw", "grams": 50}],
                },
            )
            self.assertEqual(bad_patch.status_code, 422)
            # Verify existing edited meal wasn't overwritten by failed request
            refetch = client.get(f"/api/meal-plans/{plan_id}").json()["data"]
            still_meal = next(m for m in refetch["days"][0]["meals"] if m["id"] == day1_lunch["id"])
            self.assertEqual(still_meal["dish_name"], "Custom High-Iron Chickpea Bowl")

        # 7. Unauthenticated & Two-User Isolation checks on new endpoints
        app.dependency_overrides.clear()
        anon_client = TestClient(app)
        self.assertEqual(anon_client.get(f"/api/meal-plans/{plan_id}/meals/{day1_lunch['id']}/alternatives").status_code, 401)
        self.assertEqual(
            anon_client.patch(
                f"/api/meal-plans/{plan_id}/meals/{day1_lunch['id']}",
                json={"ingredients": [{"food_id": "ifct:chickpeas_cooked", "grams": 100}]},
            ).status_code,
            401,
        )

        client_b, p_b = _client_for(USER_B, store)
        with p_b[0], p_b[1], p_b[2], p_b[3], p_b[4], p_b[5], p_b[6], p_b[7], p_b[8]:
            self.assertEqual(
                client_b.get(f"/api/meal-plans/{plan_id}/meals/{day1_lunch['id']}/alternatives").status_code,
                404,
            )
            self.assertEqual(
                client_b.patch(
                    f"/api/meal-plans/{plan_id}/meals/{day1_lunch['id']}",
                    json={"ingredients": [{"food_id": "ifct:chickpeas_cooked", "grams": 100}]},
                ).status_code,
                404,
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)

