-- Additive Non-Destructive Supabase Migration for Vitanex AI ML Deficiency Engine
-- Execute manually in Supabase Dashboard -> SQL Editor.
-- Preserves all existing tables and enforces strict user-level Row Level Security (RLS).

CREATE TABLE IF NOT EXISTS public.deficiency_predictions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    model_version TEXT NOT NULL,
    result_type TEXT NOT NULL DEFAULT 'experimental_predicted_risk_score',
    input_features JSONB NOT NULL DEFAULT '{}'::jsonb,
    imputed_features JSONB NOT NULL DEFAULT '[]'::jsonb,
    predictions JSONB NOT NULL DEFAULT '{}'::jsonb,
    shap_explanations JSONB DEFAULT '{}'::jsonb,
    bayesian_updates JSONB DEFAULT '{}'::jsonb,
    blood_report_id UUID NULL REFERENCES public.blood_reports(id) ON DELETE SET NULL,
    data_sources JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now()),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc', now())
);

CREATE INDEX IF NOT EXISTS idx_deficiency_predictions_user_created
    ON public.deficiency_predictions(user_id, created_at DESC);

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

