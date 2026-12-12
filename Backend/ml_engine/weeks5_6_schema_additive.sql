-- ============================================================================
-- Vitanex AI (Weeks 5-6): Additive Schema Migration
-- Tables:
--   1. public.food_recommendations
--   2. public.meal_plans
--   3. public.meal_plan_items
--   4. public.progress_snapshots
--
-- SAFETY GUARANTEES:
-- - Additive only (CREATE TABLE IF NOT EXISTS / CREATE INDEX IF NOT EXISTS).
-- - Never drops, truncates, alters, or overwrites existing tables or rows.
-- - Strict Row Level Security (auth.uid() = user_id) & zero anonymous access.
-- - Do NOT execute automatically; review and run manually in Supabase SQL Editor.
-- ============================================================================

-- 1. Personalized Deficiency-to-Food Recommendations
CREATE TABLE IF NOT EXISTS public.food_recommendations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    prediction_id UUID REFERENCES public.deficiency_predictions(id) ON DELETE SET NULL,
    target_nutrients JSONB NOT NULL DEFAULT '[]'::jsonb,
    dietary_constraints JSONB NOT NULL DEFAULT '{}'::jsonb,
    recommended_foods JSONB NOT NULL DEFAULT '[]'::jsonb,
    nutrient_food_map JSONB NOT NULL DEFAULT '{}'::jsonb,
    pairing_tips JSONB NOT NULL DEFAULT '[]'::jsonb,
    warnings JSONB NOT NULL DEFAULT '[]'::jsonb,
    is_personalized BOOLEAN NOT NULL DEFAULT FALSE,
    disclaimer TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now())
);

CREATE INDEX IF NOT EXISTS idx_food_recommendations_user_created
    ON public.food_recommendations (user_id, created_at DESC);

-- 2. Personalized 7-Day Meal Plans
CREATE TABLE IF NOT EXISTS public.meal_plans (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    prediction_id UUID REFERENCES public.deficiency_predictions(id) ON DELETE SET NULL,
    recommendation_id UUID REFERENCES public.food_recommendations(id) ON DELETE SET NULL,
    plan_title TEXT NOT NULL DEFAULT 'Personalized 7-Day Nutrition Plan',
    start_date DATE NOT NULL,
    end_date DATE NOT NULL,
    status TEXT NOT NULL DEFAULT 'active',
    profile_snapshot JSONB NOT NULL DEFAULT '{}'::jsonb,
    daily_targets JSONB NOT NULL DEFAULT '{}'::jsonb,
    target_nutrients JSONB NOT NULL DEFAULT '[]'::jsonb,
    nutrition_summary JSONB NOT NULL DEFAULT '{}'::jsonb,
    warnings JSONB NOT NULL DEFAULT '[]'::jsonb,
    disclaimer TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now())
);

CREATE INDEX IF NOT EXISTS idx_meal_plans_user_created
    ON public.meal_plans (user_id, created_at DESC);

-- 3. Individual Scheduled Meal Items (35 meals across 7 days x 5 slots)
CREATE TABLE IF NOT EXISTS public.meal_plan_items (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    meal_plan_id UUID NOT NULL REFERENCES public.meal_plans(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    day_number SMALLINT NOT NULL CHECK (day_number BETWEEN 1 AND 7),
    scheduled_date DATE NOT NULL,
    meal_slot TEXT NOT NULL,
    slot_order SMALLINT NOT NULL DEFAULT 1,
    dish_name TEXT NOT NULL,
    ingredients JSONB NOT NULL DEFAULT '[]'::jsonb,
    nutritional_totals JSONB NOT NULL DEFAULT '{}'::jsonb,
    micronutrient_totals JSONB NOT NULL DEFAULT '{}'::jsonb,
    target_nutrients_addressed JSONB NOT NULL DEFAULT '[]'::jsonb,
    recipe_data JSONB NOT NULL DEFAULT '{}'::jsonb,
    adherence_status TEXT NOT NULL DEFAULT 'pending'
        CHECK (adherence_status IN ('pending', 'completed', 'skipped')),
    completed_at TIMESTAMPTZ,
    notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now())
);

CREATE INDEX IF NOT EXISTS idx_meal_plan_items_plan_day
    ON public.meal_plan_items (meal_plan_id, day_number, slot_order);
CREATE INDEX IF NOT EXISTS idx_meal_plan_items_user_date
    ON public.meal_plan_items (user_id, scheduled_date);

-- 4. Longitudinal Progress Snapshots (Baseline + 4/8/12-Week & Ad-Hoc Milestones)
CREATE TABLE IF NOT EXISTS public.progress_snapshots (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    snapshot_type TEXT NOT NULL DEFAULT 'milestone'
        CHECK (snapshot_type IN ('baseline', 'milestone', 'manual')),
    milestone_week SMALLINT CHECK (milestone_week IN (0, 4, 8, 12) OR milestone_week IS NULL),
    is_baseline BOOLEAN NOT NULL DEFAULT FALSE,
    recorded_date DATE NOT NULL DEFAULT CURRENT_DATE,
    deficiency_prediction_id UUID REFERENCES public.deficiency_predictions(id) ON DELETE SET NULL,
    blood_report_id UUID REFERENCES public.blood_reports(id) ON DELETE SET NULL,
    meal_plan_id UUID REFERENCES public.meal_plans(id) ON DELETE SET NULL,
    deficiency_scores JSONB NOT NULL DEFAULT '{}'::jsonb,
    intake_averages JSONB NOT NULL DEFAULT '{}'::jsonb,
    biomarker_snapshot JSONB NOT NULL DEFAULT '{}'::jsonb,
    adherence_metrics JSONB NOT NULL DEFAULT '{}'::jsonb,
    data_availability JSONB NOT NULL DEFAULT '{}'::jsonb,
    warnings JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now())
);

CREATE INDEX IF NOT EXISTS idx_progress_snapshots_user_date
    ON public.progress_snapshots (user_id, recorded_date ASC, created_at ASC);

-- Partial unique index: guarantee at most ONE active baseline snapshot per user
CREATE UNIQUE INDEX IF NOT EXISTS uq_progress_snapshots_user_baseline
    ON public.progress_snapshots (user_id)
    WHERE is_baseline = TRUE;

-- ============================================================================
-- Security & Row Level Security (RLS)
-- ============================================================================
REVOKE ALL ON TABLE public.food_recommendations FROM anon;
REVOKE ALL ON TABLE public.meal_plans FROM anon;
REVOKE ALL ON TABLE public.meal_plan_items FROM anon;
REVOKE ALL ON TABLE public.progress_snapshots FROM anon;

GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.food_recommendations TO authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.meal_plans TO authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.meal_plan_items TO authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.progress_snapshots TO authenticated;

ALTER TABLE public.food_recommendations ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.meal_plans ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.meal_plan_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.progress_snapshots ENABLE ROW LEVEL SECURITY;

-- Policies for food_recommendations
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE schemaname = 'public' AND tablename = 'food_recommendations' AND policyname = 'Users can view own food recommendations') THEN
        CREATE POLICY "Users can view own food recommendations"
            ON public.food_recommendations FOR SELECT TO authenticated
            USING (auth.uid() = user_id);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE schemaname = 'public' AND tablename = 'food_recommendations' AND policyname = 'Users can insert own food recommendations') THEN
        CREATE POLICY "Users can insert own food recommendations"
            ON public.food_recommendations FOR INSERT TO authenticated
            WITH CHECK (auth.uid() = user_id);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE schemaname = 'public' AND tablename = 'food_recommendations' AND policyname = 'Users can update own food recommendations') THEN
        CREATE POLICY "Users can update own food recommendations"
            ON public.food_recommendations FOR UPDATE TO authenticated
            USING (auth.uid() = user_id) WITH CHECK (auth.uid() = user_id);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE schemaname = 'public' AND tablename = 'food_recommendations' AND policyname = 'Users can delete own food recommendations') THEN
        CREATE POLICY "Users can delete own food recommendations"
            ON public.food_recommendations FOR DELETE TO authenticated
            USING (auth.uid() = user_id);
    END IF;
END $$;

-- Policies for meal_plans
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE schemaname = 'public' AND tablename = 'meal_plans' AND policyname = 'Users can view own meal plans') THEN
        CREATE POLICY "Users can view own meal plans"
            ON public.meal_plans FOR SELECT TO authenticated
            USING (auth.uid() = user_id);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE schemaname = 'public' AND tablename = 'meal_plans' AND policyname = 'Users can insert own meal plans') THEN
        CREATE POLICY "Users can insert own meal plans"
            ON public.meal_plans FOR INSERT TO authenticated
            WITH CHECK (auth.uid() = user_id);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE schemaname = 'public' AND tablename = 'meal_plans' AND policyname = 'Users can update own meal plans') THEN
        CREATE POLICY "Users can update own meal plans"
            ON public.meal_plans FOR UPDATE TO authenticated
            USING (auth.uid() = user_id) WITH CHECK (auth.uid() = user_id);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE schemaname = 'public' AND tablename = 'meal_plans' AND policyname = 'Users can delete own meal plans') THEN
        CREATE POLICY "Users can delete own meal plans"
            ON public.meal_plans FOR DELETE TO authenticated
            USING (auth.uid() = user_id);
    END IF;
END $$;

-- Policies for meal_plan_items
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE schemaname = 'public' AND tablename = 'meal_plan_items' AND policyname = 'Users can view own meal plan items') THEN
        CREATE POLICY "Users can view own meal plan items"
            ON public.meal_plan_items FOR SELECT TO authenticated
            USING (auth.uid() = user_id);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE schemaname = 'public' AND tablename = 'meal_plan_items' AND policyname = 'Users can insert own meal plan items') THEN
        CREATE POLICY "Users can insert own meal plan items"
            ON public.meal_plan_items FOR INSERT TO authenticated
            WITH CHECK (auth.uid() = user_id);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE schemaname = 'public' AND tablename = 'meal_plan_items' AND policyname = 'Users can update own meal plan items') THEN
        CREATE POLICY "Users can update own meal plan items"
            ON public.meal_plan_items FOR UPDATE TO authenticated
            USING (auth.uid() = user_id) WITH CHECK (auth.uid() = user_id);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE schemaname = 'public' AND tablename = 'meal_plan_items' AND policyname = 'Users can delete own meal plan items') THEN
        CREATE POLICY "Users can delete own meal plan items"
            ON public.meal_plan_items FOR DELETE TO authenticated
            USING (auth.uid() = user_id);
    END IF;
END $$;

-- Policies for progress_snapshots
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE schemaname = 'public' AND tablename = 'progress_snapshots' AND policyname = 'Users can view own progress snapshots') THEN
        CREATE POLICY "Users can view own progress snapshots"
            ON public.progress_snapshots FOR SELECT TO authenticated
            USING (auth.uid() = user_id);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE schemaname = 'public' AND tablename = 'progress_snapshots' AND policyname = 'Users can insert own progress snapshots') THEN
        CREATE POLICY "Users can insert own progress snapshots"
            ON public.progress_snapshots FOR INSERT TO authenticated
            WITH CHECK (auth.uid() = user_id);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE schemaname = 'public' AND tablename = 'progress_snapshots' AND policyname = 'Users can update own progress snapshots') THEN
        CREATE POLICY "Users can update own progress snapshots"
            ON public.progress_snapshots FOR UPDATE TO authenticated
            USING (auth.uid() = user_id) WITH CHECK (auth.uid() = user_id);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE schemaname = 'public' AND tablename = 'progress_snapshots' AND policyname = 'Users can delete own progress snapshots') THEN
        CREATE POLICY "Users can delete own progress snapshots"
            ON public.progress_snapshots FOR DELETE TO authenticated
            USING (auth.uid() = user_id);
    END IF;
END $$;

NOTIFY pgrst, 'reload schema';

