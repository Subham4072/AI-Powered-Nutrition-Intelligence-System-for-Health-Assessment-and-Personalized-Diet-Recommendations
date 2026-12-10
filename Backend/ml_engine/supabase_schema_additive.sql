-- Additive Non-Destructive Supabase Migration for Vitanex AI ML Deficiency Engine
-- Execute manually in Supabase Dashboard -> SQL Editor AFTER user review.
-- Creates ONLY `public.deficiency_predictions` and enforces strict user-level RLS.
-- Verified FK compatibility: `public.blood_reports.id` in Supabase Cloud is type UUID.

CREATE TABLE IF NOT EXISTS public.deficiency_predictions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    model_version TEXT NOT NULL,
    result_type TEXT NOT NULL DEFAULT 'experimental_predicted_risk_score',
    clinical_validity TEXT NOT NULL DEFAULT 'unvalidated_experimental_baseline',
    input_features JSONB NOT NULL DEFAULT '{}'::jsonb,
    imputed_features JSONB NOT NULL DEFAULT '[]'::jsonb,
    summary JSONB NOT NULL DEFAULT '{}'::jsonb,
    warnings JSONB NOT NULL DEFAULT '[]'::jsonb,
    predictions JSONB NOT NULL DEFAULT '{}'::jsonb,
    shap_explanations JSONB DEFAULT '{}'::jsonb,
    shap_metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    bayesian_updates JSONB DEFAULT '{}'::jsonb,
    blood_report_id UUID NULL REFERENCES public.blood_reports(id) ON DELETE SET NULL,
    data_sources JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now())
);

-- Additive idempotent column guards in case table existed partially
ALTER TABLE public.deficiency_predictions
    ADD COLUMN IF NOT EXISTS clinical_validity TEXT NOT NULL DEFAULT 'unvalidated_experimental_baseline',
    ADD COLUMN IF NOT EXISTS summary JSONB NOT NULL DEFAULT '{}'::jsonb,
    ADD COLUMN IF NOT EXISTS warnings JSONB NOT NULL DEFAULT '[]'::jsonb,
    ADD COLUMN IF NOT EXISTS shap_metadata JSONB NOT NULL DEFAULT '{}'::jsonb;

-- Performance indexes for user history & blood report linkage
CREATE INDEX IF NOT EXISTS idx_deficiency_predictions_user_created
    ON public.deficiency_predictions(user_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_deficiency_predictions_blood_report_id
    ON public.deficiency_predictions(blood_report_id)
    WHERE blood_report_id IS NOT NULL;

-- Strict Row Level Security & role privileges
REVOKE ALL ON public.deficiency_predictions FROM anon;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.deficiency_predictions TO authenticated;

ALTER TABLE public.deficiency_predictions ENABLE ROW LEVEL SECURITY;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_policies
        WHERE schemaname = 'public'
          AND tablename = 'deficiency_predictions'
          AND policyname = 'Users can view own deficiency predictions'
    ) THEN
        CREATE POLICY "Users can view own deficiency predictions"
            ON public.deficiency_predictions
            FOR SELECT
            USING (auth.uid() = user_id);
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_policies
        WHERE schemaname = 'public'
          AND tablename = 'deficiency_predictions'
          AND policyname = 'Users can insert own deficiency predictions'
    ) THEN
        CREATE POLICY "Users can insert own deficiency predictions"
            ON public.deficiency_predictions
            FOR INSERT
            WITH CHECK (auth.uid() = user_id);
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_policies
        WHERE schemaname = 'public'
          AND tablename = 'deficiency_predictions'
          AND policyname = 'Users can update own deficiency predictions'
    ) THEN
        CREATE POLICY "Users can update own deficiency predictions"
            ON public.deficiency_predictions
            FOR UPDATE
            USING (auth.uid() = user_id)
            WITH CHECK (auth.uid() = user_id);
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_policies
        WHERE schemaname = 'public'
          AND tablename = 'deficiency_predictions'
          AND policyname = 'Users can delete own deficiency predictions'
    ) THEN
        CREATE POLICY "Users can delete own deficiency predictions"
            ON public.deficiency_predictions
            FOR DELETE
            USING (auth.uid() = user_id);
    END IF;
END $$;

NOTIFY pgrst, 'reload schema';

