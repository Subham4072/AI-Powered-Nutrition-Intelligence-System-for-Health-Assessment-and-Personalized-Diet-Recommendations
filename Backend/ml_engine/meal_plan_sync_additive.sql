-- ============================================================================
-- Vitanex AI: 7-Day Meal Plan Activation & Food Diary Synchronization
-- Minimal Additive Schema Migration
--
-- SAFETY GUARANTEES:
-- - Additive only (ALTER TABLE ... ADD COLUMN IF NOT EXISTS / CREATE TABLE IF NOT EXISTS).
-- - Preserves all existing meal_plans, meal_plan_items, food_diary, and progress rows.
-- - Never drops, truncates, or recreates tables.
-- - Strict Row Level Security (auth.uid() = user_id) & zero anonymous access.
-- - Do NOT execute automatically; review and run manually in Supabase SQL Editor.
-- ============================================================================

-- 1. Extend public.meal_plans with activation, recurrence start date, and timezone metadata
ALTER TABLE public.meal_plans
    ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS activation_start_date DATE,
    ADD COLUMN IF NOT EXISTS activated_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS deactivated_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS user_timezone TEXT NOT NULL DEFAULT 'UTC';

-- Guarantee at most ONE active meal plan per authenticated user
CREATE UNIQUE INDEX IF NOT EXISTS uq_meal_plans_one_active_per_user
    ON public.meal_plans (user_id)
    WHERE is_active = TRUE;

-- 2. Dated Meal Plan Occurrences (supports per-date overrides & per-date completion statuses
--    across repeating 7-day cycles without duplicating meal_plans or meal_plan_items)
CREATE TABLE IF NOT EXISTS public.meal_plan_occurrences (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    meal_plan_id UUID NOT NULL REFERENCES public.meal_plans(id) ON DELETE CASCADE,
    meal_plan_item_id UUID NOT NULL REFERENCES public.meal_plan_items(id) ON DELETE CASCADE,
    occurrence_date DATE NOT NULL,
    day_number SMALLINT NOT NULL CHECK (day_number BETWEEN 1 AND 7),
    meal_slot TEXT NOT NULL,
    slot_order SMALLINT NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'planned'
        CHECK (status IN ('planned', 'completed', 'skipped', 'modified')),
    override_dish_name TEXT,
    override_ingredients JSONB,
    override_nutritional_totals JSONB,
    override_micronutrient_totals JSONB,
    override_recipe_data JSONB,
    is_modified BOOLEAN NOT NULL DEFAULT FALSE,
    food_diary_entry_id UUID REFERENCES public.food_diary(id) ON DELETE SET NULL,
    completed_at TIMESTAMPTZ,
    notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
    CONSTRAINT uq_meal_plan_occurrence_per_date
        UNIQUE (meal_plan_id, meal_plan_item_id, occurrence_date)
);

CREATE INDEX IF NOT EXISTS idx_meal_plan_occurrences_user_date
    ON public.meal_plan_occurrences (user_id, occurrence_date);

CREATE INDEX IF NOT EXISTS idx_meal_plan_occurrences_plan_date
    ON public.meal_plan_occurrences (meal_plan_id, occurrence_date);

CREATE INDEX IF NOT EXISTS idx_meal_plan_occurrences_diary_link
    ON public.meal_plan_occurrences (food_diary_entry_id)
    WHERE food_diary_entry_id IS NOT NULL;

-- 3. Optional bidirectional traceability from public.food_diary back to planned occurrence
ALTER TABLE public.food_diary
    ADD COLUMN IF NOT EXISTS planned_occurrence_id UUID REFERENCES public.meal_plan_occurrences(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS source_meal_plan_id UUID REFERENCES public.meal_plans(id) ON DELETE SET NULL;

CREATE INDEX IF NOT EXISTS idx_food_diary_planned_occurrence
    ON public.food_diary (planned_occurrence_id)
    WHERE planned_occurrence_id IS NOT NULL;

-- ============================================================================
-- Security & Row Level Security (RLS)
-- ============================================================================
REVOKE ALL ON TABLE public.meal_plan_occurrences FROM anon;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.meal_plan_occurrences TO authenticated;

ALTER TABLE public.meal_plan_occurrences ENABLE ROW LEVEL SECURITY;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE schemaname = 'public' AND tablename = 'meal_plan_occurrences' AND policyname = 'Users can view own meal plan occurrences') THEN
        CREATE POLICY "Users can view own meal plan occurrences"
            ON public.meal_plan_occurrences FOR SELECT TO authenticated
            USING (auth.uid() = user_id);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE schemaname = 'public' AND tablename = 'meal_plan_occurrences' AND policyname = 'Users can insert own meal plan occurrences') THEN
        CREATE POLICY "Users can insert own meal plan occurrences"
            ON public.meal_plan_occurrences FOR INSERT TO authenticated
            WITH CHECK (auth.uid() = user_id);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE schemaname = 'public' AND tablename = 'meal_plan_occurrences' AND policyname = 'Users can update own meal plan occurrences') THEN
        CREATE POLICY "Users can update own meal plan occurrences"
            ON public.meal_plan_occurrences FOR UPDATE TO authenticated
            USING (auth.uid() = user_id) WITH CHECK (auth.uid() = user_id);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE schemaname = 'public' AND tablename = 'meal_plan_occurrences' AND policyname = 'Users can delete own meal plan occurrences') THEN
        CREATE POLICY "Users can delete own meal plan occurrences"
            ON public.meal_plan_occurrences FOR DELETE TO authenticated
            USING (auth.uid() = user_id);
    END IF;
END $$;

NOTIFY pgrst, 'reload schema';

