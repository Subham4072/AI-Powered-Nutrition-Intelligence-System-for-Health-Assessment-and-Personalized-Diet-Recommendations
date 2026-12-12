import React, { useState, useEffect, useCallback, useMemo } from 'react';
import { Link } from 'react-router-dom';
import {
  Activity,
  AlertTriangle,
  ArrowDownRight,
  ArrowUpRight,
  Calendar,
  CheckCircle2,
  ClipboardList,
  Clock,
  Droplets,
  FileHeart,
  HelpCircle,
  History,
  Info,
  Layers,
  Loader2,
  Minus,
  RefreshCw,
  ShieldAlert,
  Sparkles,
  UserCheck,
  UtensilsCrossed,
} from 'lucide-react';
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Cell,
} from 'recharts';
import { deficiencyAPI } from '../services/api';
import { useToast } from '../components/Toast';
import { getLocalDateIso } from '../utils/dateUtils';

const TARGET_ORDER = [
  'def_iron',
  'def_vitamin_d',
  'def_vitamin_b12',
  'def_calcium',
  'def_protein',
  'def_vitamin_c',
  'def_zinc',
  'def_magnesium',
  'def_folate_b9',
  'def_vitamin_a',
];

const SHORT_NUTRIENT_LABELS = {
  def_iron: 'Iron',
  def_vitamin_d: 'Vitamin D',
  def_vitamin_b12: 'Vitamin B12',
  def_calcium: 'Calcium',
  def_protein: 'Protein',
  def_vitamin_c: 'Vitamin C',
  def_zinc: 'Zinc',
  def_magnesium: 'Magnesium',
  def_folate_b9: 'Folate (Vitamin B9)',
  def_vitamin_a: 'Vitamin A',
};

const TARGET_SUPPORTING_FEATURES = {
  def_iron: ['iron_mg', 'gender_female', 'fatigue_score'],
  def_vitamin_d: ['vitamin_d_iu', 'muscle_weakness_score'],
  def_vitamin_b12: ['vitamin_b12_mcg', 'fatigue_score', 'mood_changes_score'],
  def_calcium: ['calcium_mg', 'muscle_weakness_score'],
  def_protein: ['protein_g', 'hair_loss_score', 'muscle_weakness_score'],
  def_vitamin_c: ['calories', 'skin_issues_score'],
  def_zinc: ['protein_g', 'hair_loss_score'],
  def_magnesium: ['calories', 'muscle_weakness_score'],
  def_folate_b9: ['iron_mg', 'fatigue_score'],
  def_vitamin_a: ['calories', 'skin_issues_score'],
};

const DATA_AVAILABILITY_LABELS = {
  all_data_available: 'All Sources Available',
  symptoms_and_food_diary: 'Symptoms + Food Diary',
  symptoms_and_blood_reports: 'Symptoms + Blood Reports',
  symptoms_only: 'Symptoms Only (Limited Data)',
  food_diary_and_blood_reports: 'Food Diary + Blood Reports',
  food_diary_only: 'Food Diary Only (Limited Data)',
  insufficient_data: 'Insufficient Data',
};

const ANALYSIS_MODE_LABELS = {
  comprehensive_data_analysis: 'Comprehensive Data Analysis',
  limited_data_analysis: 'Limited Data Analysis',
};

const RELIABILITY_LABELS = {
  multi_source_experimental_unvalidated: 'Multi-Source Experimental Baseline',
  partial_or_observational_experimental: 'Partial Observational Experimental Baseline',
  limited_data_experimental: 'Limited-Data Experimental Estimate',
  insufficient_for_prediction: 'Insufficient Information',
};

function formatDateTime(iso) {
  if (!iso) return 'Just now';
  try {
    return new Date(iso).toLocaleString(undefined, {
      year: 'numeric',
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    });
  } catch {
    return String(iso);
  }
}

function getTierStyles(tier) {
  switch (tier) {
    case 'high':
      return {
        badge: 'bg-rose-50 text-rose-700 border-rose-200',
        bar: '#E11D48',
        label: 'High Model Score',
      };
    case 'moderate':
      return {
        badge: 'bg-amber-50 text-amber-800 border-amber-200',
        bar: '#D97706',
        label: 'Moderate Model Score',
      };
    case 'low':
      return {
        badge: 'bg-emerald-50 text-emerald-700 border-emerald-200',
        bar: '#10B981',
        label: 'Low Model Score',
      };
    default:
      return {
        badge: 'bg-slate-100 text-slate-600 border-slate-200',
        bar: '#94A3B8',
        label: 'Unavailable',
      };
  }
}

function getSourceBadge(statusKind) {
  if (statusKind === 'available') {
    return {
      cls: 'bg-[#DCFCE7] text-[#166534] border-[#10B981]/30',
      label: 'Available & Used',
    };
  }
  if (statusKind === 'partial') {
    return {
      cls: 'bg-amber-50 text-amber-800 border-amber-200',
      label: 'Partially Available',
    };
  }
  if (statusKind === 'not_provided') {
    return {
      cls: 'bg-slate-100 text-slate-600 border-slate-200',
      label: 'Not Provided',
    };
  }
  return {
    cls: 'bg-slate-100 text-slate-500 border-slate-200',
    label: 'Not Applicable',
  };
}

export default function DeficiencyAnalysis() {
  const { showToast } = useToast();

  const [diaryDate, setDiaryDate] = useState(() => getLocalDateIso());
  const [lookbackDays, setLookbackDays] = useState(1);
  const [readiness, setReadiness] = useState(null);
  const [history, setHistory] = useState([]);
  const [activeAnalysis, setActiveAnalysis] = useState(null);
  const [selectedTarget, setSelectedTarget] = useState('def_iron');

  const [isInitialLoading, setIsInitialLoading] = useState(true);
  const [isRunningAnalysis, setIsRunningAnalysis] = useState(false);
  const [isLoadingDetail, setIsLoadingDetail] = useState(false);

  const [pageError, setPageError] = useState(null);
  const [validation422, setValidation422] = useState(null);

  const formatApiError = (err, fallback) => {
    const status = err?.status;
    if (status === 422) {
      return {
        status: 422,
        title: 'More Information Needed to Run Analysis',
        message:
          err?.detail?.message ||
          err?.message ||
          'Please complete a Symptom Assessment or log Food Diary entries before running analysis.',
        required: err?.detail?.required_information || [
          'Completed Symptom Assessment (or confirmed symptom status)',
          'Or logged Food Diary entries for nutritional intake',
        ],
      };
    }
    if (status === 401) {
      return {
        status: 401,
        title: 'Authentication Session Expired',
        message: 'Please sign in again to run or inspect your deficiency analyses.',
      };
    }
    if (status === 403) {
      return {
        status: 403,
        title: 'Access Denied',
        message: 'You do not have permission to access the requested record.',
      };
    }
    if (status === 503) {
      return {
        status: 503,
        title: 'Deficiency Service Unavailable',
        message:
          'The prediction storage service is currently unavailable. Please verify Supabase setup and try again.',
      };
    }
    return {
      status: status || 500,
      title: 'Unable to Complete Request',
      message: err?.message || fallback || 'A temporary server error occurred. Please retry.',
    };
  };

  const loadReadinessAndHistory = useCallback(async () => {
    setPageError(null);
    try {
      const [readyRes, listRes] = await Promise.allSettled([
        deficiencyAPI.getReadiness(diaryDate, lookbackDays),
        deficiencyAPI.listResults(),
      ]);

      if (readyRes.status === 'fulfilled') {
        setReadiness(readyRes.value?.data || null);
      } else {
        const formatted = formatApiError(readyRes.reason, 'Failed to check data readiness.');
        if (formatted.status !== 503) {
          setPageError(formatted);
        }
      }

      if (listRes.status === 'fulfilled') {
        const items = Array.isArray(listRes.value?.data) ? listRes.value.data : [];
        setHistory(items);
        setActiveAnalysis((prev) => {
          if (prev && items.some((x) => x.id === prev.id)) {
            return items.find((x) => x.id === prev.id) || prev;
          }
          return items[0] || null;
        });
      } else {
        const formatted = formatApiError(listRes.reason, 'Failed to load analysis history.');
        setPageError(formatted);
      }
    } finally {
      setIsInitialLoading(false);
    }
  }, [diaryDate, lookbackDays]);

  useEffect(() => {
    loadReadinessAndHistory();
  }, [loadReadinessAndHistory]);

  const handleRunAnalysis = async () => {
    if (isRunningAnalysis) return;
    setIsRunningAnalysis(true);
    setPageError(null);
    setValidation422(null);

    try {
      const res = await deficiencyAPI.predict({
        use_saved_data: true,
        diary_date: diaryDate,
        lookback_days: lookbackDays,
        include_shap: true,
        include_blood_evidence: true,
        save_result: true,
      });
      const result = res?.data;
      if (result) {
        setActiveAnalysis(result);
        setHistory((prev) => {
          if (!result.id) return prev;
          return [result, ...prev.filter((item) => item.id !== result.id)];
        });
        showToast({
          title: 'Experimental Analysis Complete',
          message:
            ANALYSIS_MODE_LABELS[result.analysis_mode] ||
            DATA_AVAILABILITY_LABELS[result.data_availability] ||
            'Deficiency risk scores updated from your available health data.',
          type: 'success',
        });
      }
      deficiencyAPI
        .getReadiness(diaryDate, lookbackDays)
        .then((r) => setReadiness(r?.data || null))
        .catch(() => {});
    } catch (err) {
      const formatted = formatApiError(err, 'Failed to run nutritional deficiency analysis.');
      if (formatted.status === 422) {
        setValidation422(formatted);
      } else {
        setPageError(formatted);
      }
      showToast({
        title: formatted.title,
        message: formatted.message,
        type: 'error',
      });
    } finally {
      setIsRunningAnalysis(false);
    }
  };

  const handleSelectHistoryItem = async (itemId) => {
    if (!itemId || isLoadingDetail) return;
    setIsLoadingDetail(true);
    setPageError(null);
    try {
      const res = await deficiencyAPI.getResult(itemId);
      if (res?.data) {
        setActiveAnalysis(res.data);
      }
    } catch (err) {
      const formatted = formatApiError(err, 'Unable to load the selected historical analysis.');
      setPageError(formatted);
    } finally {
      setIsLoadingDetail(false);
    }
  };

  const sourceCards = useMemo(() => {
    const src = activeAnalysis?.data_sources || {};
    const obs = activeAnalysis?.observation_metadata || {};

    const hpAvail = activeAnalysis
      ? Boolean(activeAnalysis.health_profile_available ?? src.health_profile_available)
      : Boolean(readiness?.health_profile_available);
    const hpCtx = src.health_profile_context || readiness?.health_profile_context || null;
    const hpMissingCore =
      hpAvail && (!hpCtx?.age || !hpCtx?.gender || !hpCtx?.dietary_preference);

    const fdAvail = activeAnalysis
      ? Boolean(activeAnalysis.dietary_data_available ?? src.food_diary_available)
      : Boolean(readiness?.dietary_data_available);
    const fdObs = obs.food_diary || src.food_diary_observation || readiness?.food_diary_observation || null;
    const fdPartial =
      fdAvail &&
      (fdObs?.completeness_status === 'partial_day_intake' ||
        fdObs?.completeness_status === 'multi_day_partial_only' ||
        fdObs?.completeness_status === 'multi_day_mixed_complete_and_partial' ||
        Object.values(fdObs?.micronutrient_availability || {}).some((v) => v?.status === 'unavailable'));

    const symAvail = activeAnalysis
      ? Boolean(activeAnalysis.symptom_data_available ?? src.symptom_assessment_available)
      : Boolean(readiness?.symptom_data_available);
    const symObs = obs.symptom_assessment || src.symptom_observation || readiness?.symptom_observation || null;
    const symPartial =
      symAvail &&
      !symObs?.no_symptoms_reported &&
      Array.isArray(symObs?.unanswered_symptom_features) &&
      symObs.unanswered_symptom_features.length > 0;

    const brAvail = activeAnalysis
      ? Boolean(activeAnalysis.blood_report_available ?? src.blood_report_available)
      : Boolean(readiness?.blood_report_available);
    const brObs = obs.blood_report || src.blood_report_observation || readiness?.blood_report_observation || null;
    const brStatus = brObs?.status || readiness?.blood_report_status || (brAvail ? 'confirmed_available' : 'not_provided');

    const fdLabelWindow =
      fdObs?.window_type === 'multi_day'
        ? `${fdObs.start_date} to ${fdObs.end_date} (${fdObs.recorded_days_count || 0} logged days)`
        : `${fdObs?.end_date || diaryDate}`;

    return [
      {
        key: 'health_profile',
        title: 'Health Profile',
        icon: UserCheck,
        status: !hpAvail ? 'not_provided' : hpMissingCore ? 'partial' : 'available',
        detail: !hpAvail
          ? 'No usable profile demographics recorded.'
          : [
              hpCtx?.age ? `Age ${hpCtx.age}` : 'Age missing',
              hpCtx?.gender || 'Gender missing',
              hpCtx?.dietary_preference || null,
            ]
              .filter(Boolean)
              .join(' • '),
        link: '/health-profile',
        linkLabel: hpAvail ? 'Review Profile' : 'Complete Profile',
      },
      {
        key: 'food_diary',
        title: 'Food Diary',
        icon: UtensilsCrossed,
        status: !fdAvail ? 'not_provided' : fdPartial ? 'partial' : 'available',
        detail: !fdAvail
          ? `No food entries logged (${fdLabelWindow}).`
          : `${fdLabelWindow} • ${fdObs?.total_entries || 0} entries (${
              (fdObs?.logged_meals || []).join(', ') || 'Logged meals'
            })`,
        link: '/food-diary',
        linkLabel: fdAvail ? 'View Food Diary' : 'Log Meals (Optional)',
      },
      {
        key: 'symptom_assessment',
        title: 'Symptom Assessment',
        icon: ClipboardList,
        status: !symAvail ? 'not_provided' : symPartial ? 'partial' : 'available',
        detail: !symAvail
          ? 'No completed symptom questionnaire.'
          : symObs?.no_symptoms_reported
            ? `Confirmed no current symptoms (${symObs?.assessment_date || 'Latest'})`
            : `${(symObs?.selected_categories || []).length} categories (${
                (symObs?.answered_symptom_features || []).length
              } answered, ${(symObs?.unanswered_symptom_features || []).length} unanswered)`,
        link: '/symptom-assessment',
        linkLabel: symAvail ? 'Update Symptoms' : 'Start Assessment',
      },
      {
        key: 'blood_reports',
        title: 'Blood Reports',
        icon: FileHeart,
        status: brAvail
          ? (brObs?.missing_biomarkers?.length > 0 ? 'partial' : 'available')
          : brStatus === 'unconfirmed_only' || brStatus === 'confirmed_without_usable_biomarkers'
            ? 'partial'
            : 'not_provided',
        detail: brAvail
          ? `Confirmed report${brObs?.report_date ? ` (${brObs.report_date})` : ''} applied via Bayesian update.`
          : brStatus === 'unconfirmed_only'
            ? 'Unconfirmed OCR draft present; confirm values to include.'
            : brObs?.skipped_reason || readiness?.blood_report_note || 'No confirmed blood report attached (optional).',
        link: '/blood-reports',
        linkLabel: brAvail ? 'View Reports' : 'Upload / Confirm (Optional)',
      },
    ];
  }, [activeAnalysis, readiness, diaryDate]);

  const sourcesUsedCount = useMemo(
    () => sourceCards.filter((s) => s.status === 'available' || s.status === 'partial').length,
    [sourceCards]
  );

  const chartData = useMemo(() => {
    if (!activeAnalysis?.predictions) return [];
    const bayesMap = activeAnalysis?.bayesian_updates?.updated_predictions || {};
    return TARGET_ORDER.map((key) => {
      const pred = activeAnalysis.predictions[key] || {};
      const bay = bayesMap[key];
      const hasPosterior =
        bay?.bayesian_status === 'updated_with_blood_evidence' &&
        typeof bay?.posterior_probability === 'number';
      const pct = hasPosterior
        ? Math.round(bay.posterior_probability * 1000) / 10
        : pred.risk_percentage ?? 0;
      return {
        target: key,
        name: SHORT_NUTRIENT_LABELS[key] || key,
        score: pct,
        tier: pred.risk_tier || 'unavailable',
      };
    });
  }, [activeAnalysis]);

  const selectedPrediction = activeAnalysis?.predictions?.[selectedTarget] || null;
  const selectedExplanation = activeAnalysis?.shap_explanations?.[selectedTarget] || null;
  const bayesianUpdates = activeAnalysis?.bayesian_updates || {};
  const hasBloodUpdates =
    bayesianUpdates &&
    Array.isArray(bayesianUpdates.biomarkers_parsed) &&
    bayesianUpdates.biomarkers_parsed.length > 0;

  const obsMeta = activeAnalysis?.observation_metadata || {};
  const lineageList = obsMeta.feature_lineage || [];
  const lineageByFeature = useMemo(() => {
    const map = {};
    lineageList.forEach((item) => {
      map[item.feature] = item;
    });
    return map;
  }, [lineageList]);

  const hpContext = activeAnalysis?.data_sources?.health_profile_context || {};
  const fdObs = obsMeta.food_diary || activeAnalysis?.data_sources?.food_diary_observation || {};
  const symObs = obsMeta.symptom_assessment || activeAnalysis?.data_sources?.symptom_observation || {};
  const brObs = obsMeta.blood_report || activeAnalysis?.data_sources?.blood_report_observation || {};
  const macroList = Object.entries(fdObs.macro_availability || {});
  const microList = Object.entries(fdObs.micronutrient_availability || {});
  const contextual = activeAnalysis?.contextual_data_not_in_ml || {};

  return (
    <div className="space-y-6 pb-8">
      {/* Mandatory Experimental & Non-Diagnostic Banner */}
      <section className="rounded-2xl bg-[#DCFCE7]/60 border border-[#166534]/20 p-4 sm:p-5 flex items-start gap-3.5 shadow-sm">
        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-[#166534] text-white">
          <ShieldAlert className="h-5 w-5" />
        </div>
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-sm sm:text-base font-bold text-[#1E293B]">
              Experimental Nutritional Deficiency Risk Intelligence
            </h2>
            <span className="inline-flex items-center rounded-full bg-white border border-[#166534]/25 px-2.5 py-0.5 text-[11px] font-semibold text-[#166534]">
              Unvalidated Experimental Baseline
            </span>
          </div>
          <p className="mt-1 text-xs sm:text-sm text-slate-700 leading-relaxed">
            {activeAnalysis?.disclaimer ||
              'These outputs represent experimental ML-estimated nutritional risk scores for educational wellness awareness only — NOT a clinical diagnosis or medical advice. Consult a qualified healthcare professional before starting supplements or making medical decisions.'}
          </p>
        </div>
      </section>

      {/* Header Controls & Action Card */}
      <section className="rounded-2xl bg-white p-5 sm:p-6 border border-slate-200/70 shadow-sm">
        <div className="flex flex-col xl:flex-row xl:items-center justify-between gap-4">
          <div className="flex items-start gap-3.5">
            <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-[#DCFCE7] text-[#166534]">
              <Activity className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-lg sm:text-xl font-bold text-[#1E293B]">
                Nutritional Deficiency Analysis
              </h1>
              <p className="mt-0.5 text-xs sm:text-sm text-[#64748B] max-w-2xl">
                Combines your available Health Profile, Food Diary, Symptom Assessment, and confirmed
                Blood Reports — clearly separating direct user inputs from imputed features.
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2.5 shrink-0">
            <label className="inline-flex items-center gap-2 rounded-xl bg-[#F8FAF7] border border-slate-200 px-3 py-2 text-xs font-medium text-[#1E293B]">
              <Calendar className="h-4 w-4 text-[#166534]" />
              <span>End Date:</span>
              <input
                type="date"
                value={diaryDate}
                onChange={(e) => setDiaryDate(e.target.value)}
                className="bg-transparent text-xs font-semibold text-[#1E293B] focus:outline-none"
                aria-label="Food Diary observation date"
              />
            </label>

            <label className="inline-flex items-center gap-2 rounded-xl bg-[#F8FAF7] border border-slate-200 px-3 py-2 text-xs font-medium text-[#1E293B]">
              <Clock className="h-4 w-4 text-[#166534]" />
              <select
                value={lookbackDays}
                onChange={(e) => setLookbackDays(Number(e.target.value))}
                className="bg-transparent text-xs font-semibold text-[#1E293B] focus:outline-none"
                aria-label="Food Diary observation window"
              >
                <option value={1}>Single Day (1 day)</option>
                <option value={3}>Recent 3 Days</option>
                <option value={7}>Recent 7 Days</option>
              </select>
            </label>

            <button
              type="button"
              onClick={loadReadinessAndHistory}
              disabled={isRunningAnalysis || isInitialLoading}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-[#1E293B] hover:bg-slate-50 transition-colors disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${isInitialLoading ? 'animate-spin' : ''}`} />
              <span>Refresh</span>
            </button>

            <button
              type="button"
              onClick={handleRunAnalysis}
              disabled={isRunningAnalysis}
              className="inline-flex items-center gap-2 rounded-xl bg-[#166534] hover:bg-[#14532D] px-4 py-2 text-xs sm:text-sm font-semibold text-white shadow-sm transition-colors disabled:opacity-60"
            >
              {isRunningAnalysis ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  <span>Analyzing...</span>
                </>
              ) : (
                <>
                  <Sparkles className="h-4 w-4" />
                  <span>Run Deficiency Analysis</span>
                </>
              )}
            </button>
          </div>
        </div>
      </section>

      {/* Error / 422 Insufficient Data State */}
      {validation422 && (
        <section
          role="alert"
          className="rounded-2xl bg-amber-50 border border-amber-300 p-5 space-y-3 shadow-sm"
        >
          <div className="flex items-start gap-3">
            <AlertTriangle className="h-5 w-5 text-amber-700 shrink-0 mt-0.5" />
            <div className="space-y-2 flex-1">
              <h3 className="text-sm font-bold text-amber-900">{validation422.title}</h3>
              <p className="text-xs sm:text-sm text-amber-800">{validation422.message}</p>
              <ul className="list-disc list-inside text-xs text-amber-900 space-y-1">
                {validation422.required.map((req, idx) => (
                  <li key={idx}>{req}</li>
                ))}
              </ul>
              <div className="flex flex-wrap gap-2 pt-1">
                <Link
                  to="/symptom-assessment"
                  className="inline-flex items-center gap-1.5 rounded-lg bg-[#166534] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#14532D]"
                >
                  <ClipboardList className="h-3.5 w-3.5" />
                  Complete Symptom Assessment
                </Link>
                <Link
                  to="/food-diary"
                  className="inline-flex items-center gap-1.5 rounded-lg bg-white border border-amber-300 px-3 py-1.5 text-xs font-semibold text-amber-900 hover:bg-amber-100/50"
                >
                  <UtensilsCrossed className="h-3.5 w-3.5" />
                  Log Food Diary
                </Link>
                <Link
                  to="/health-profile"
                  className="inline-flex items-center gap-1.5 rounded-lg bg-white border border-amber-300 px-3 py-1.5 text-xs font-semibold text-amber-900 hover:bg-amber-100/50"
                >
                  <UserCheck className="h-3.5 w-3.5" />
                  Update Health Profile
                </Link>
              </div>
            </div>
          </div>
        </section>
      )}

      {pageError && (
        <section
          role="alert"
          className="rounded-2xl bg-rose-50 border border-rose-200 p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
        >
          <div className="flex items-start gap-3">
            <AlertTriangle className="h-5 w-5 text-rose-600 shrink-0 mt-0.5" />
            <div>
              <h3 className="text-sm font-bold text-rose-900">{pageError.title}</h3>
              <p className="text-xs sm:text-sm text-rose-800 mt-0.5">{pageError.message}</p>
            </div>
          </div>
          <button
            type="button"
            onClick={loadReadinessAndHistory}
            className="inline-flex items-center gap-1.5 rounded-xl bg-white border border-rose-200 px-3.5 py-2 text-xs font-semibold text-rose-700 hover:bg-rose-100/50 shrink-0"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Retry
          </button>
        </section>
      )}

      {/* Module Readiness Cards */}
      <section className="space-y-3">
        <div className="flex items-center justify-between flex-wrap gap-2">
          <div>
            <h2 className="text-base font-bold text-[#1E293B]">Data Sources Contributing to Analysis</h2>
            <p className="text-xs text-[#64748B]">
              Optional modules can be omitted cleanly — missing fields are never treated as zero intake or denied symptoms.
            </p>
          </div>
          <span className="inline-flex items-center rounded-full bg-[#F8FAF7] border border-slate-200 px-3 py-1 text-xs font-semibold text-[#1E293B]">
            {sourcesUsedCount} of 4 Modules Available
          </span>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
          {sourceCards.map((card) => {
            const Icon = card.icon;
            const badge = getSourceBadge(card.status);
            return (
              <div
                key={card.key}
                className="rounded-2xl bg-white p-4 border border-slate-200/70 shadow-sm flex flex-col justify-between gap-3"
              >
                <div className="space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#DCFCE7]/70 text-[#166534]">
                        <Icon className="h-4 w-4" />
                      </div>
                      <h3 className="text-sm font-bold text-[#1E293B]">{card.title}</h3>
                    </div>
                    <span
                      className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-semibold ${badge.cls}`}
                    >
                      {badge.label}
                    </span>
                  </div>
                  <p className="text-xs text-[#64748B] leading-relaxed">{card.detail}</p>
                </div>

                <Link
                  to={card.link}
                  className="text-xs font-semibold text-[#166534] hover:text-[#10B981] inline-flex items-center gap-1"
                >
                  <span>{card.linkLabel}</span>
                </Link>
              </div>
            );
          })}
        </div>
      </section>

      {/* Loading / Empty / Result Content */}
      {isInitialLoading ? (
        <section className="rounded-2xl bg-white p-10 border border-slate-200/70 shadow-sm flex flex-col items-center justify-center text-center gap-3">
          <Loader2 className="h-8 w-8 animate-spin text-[#166534]" />
          <p className="text-sm font-medium text-[#1E293B]">
            Checking your data sources and loading saved analyses...
          </p>
        </section>
      ) : !activeAnalysis ? (
        <section className="rounded-2xl bg-white p-8 sm:p-10 border border-slate-200/70 shadow-sm text-center space-y-3">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-[#DCFCE7] text-[#166534]">
            <Sparkles className="h-6 w-6" />
          </div>
          <h3 className="text-base font-bold text-[#1E293B]">No Previous Deficiency Analysis Yet</h3>
          <p className="text-xs sm:text-sm text-[#64748B] max-w-lg mx-auto">
            {readiness?.can_run_prediction
              ? 'Your available health information is ready. Click "Run Deficiency Analysis" above to compute experimental risk scores and SHAP explanations.'
              : 'Complete at least a Symptom Assessment or log Food Diary meals, then click "Run Deficiency Analysis" above.'}
          </p>
          {readiness && (
            <p className="text-xs font-medium text-[#166534]">
              Current Readiness:{' '}
              {DATA_AVAILABILITY_LABELS[readiness.data_availability] || readiness.data_availability}
            </p>
          )}
        </section>
      ) : (
        <>
          {/* Section 1: Analysis Overview */}
          <section className="rounded-2xl bg-white p-5 sm:p-6 border border-slate-200/70 shadow-sm space-y-5">
            <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-slate-100 pb-4">
              <div className="space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="text-base sm:text-lg font-bold text-[#1E293B]">
                    Analysis Overview
                  </h2>
                  <span
                    className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${
                      activeAnalysis.analysis_mode === 'comprehensive_data_analysis'
                        ? 'bg-[#DCFCE7] text-[#166534] border-[#10B981]/30'
                        : 'bg-amber-50 text-amber-800 border-amber-200'
                    }`}
                  >
                    {ANALYSIS_MODE_LABELS[activeAnalysis.analysis_mode] ||
                      (activeAnalysis.prediction_reliability === 'limited_data_experimental'
                        ? 'Limited Data Analysis'
                        : 'Experimental Analysis')}
                  </span>
                  <span className="inline-flex items-center rounded-full bg-[#F8FAF7] border border-slate-200 px-2.5 py-0.5 text-[11px] font-semibold text-[#1E293B]">
                    {DATA_AVAILABILITY_LABELS[activeAnalysis.data_availability] ||
                      activeAnalysis.data_availability}
                  </span>
                </div>
                <div className="flex flex-wrap items-center gap-4 text-xs text-[#64748B]">
                  <span className="inline-flex items-center gap-1">
                    <Clock className="h-3.5 w-3.5" />
                    {formatDateTime(activeAnalysis.created_at)}
                  </span>
                  <span>
                    Sources Used: <strong className="text-[#1E293B]">{sourcesUsedCount} / 4</strong>
                  </span>
                  <span>
                    Validity:{' '}
                    <strong className="text-[#1E293B]">
                      {RELIABILITY_LABELS[activeAnalysis.prediction_reliability] ||
                        activeAnalysis.prediction_reliability}
                    </strong>
                  </span>
                  <span>
                    Direct vs Imputed Features:{' '}
                    <strong className="text-[#1E293B]">
                      {13 - (activeAnalysis.imputed_features || []).length} Direct /{' '}
                      {(activeAnalysis.imputed_features || []).length} Imputed
                    </strong>
                  </span>
                </div>
              </div>
              {isLoadingDetail && (
                <div className="inline-flex items-center gap-2 text-xs text-[#166534] font-medium">
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Loading analysis...
                </div>
              )}
            </div>

            <div className="w-full h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chartData} margin={{ top: 8, right: 16, left: 0, bottom: 20 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                  <XAxis
                    dataKey="name"
                    tick={{ fontSize: 11, fill: '#475569' }}
                    angle={-20}
                    textAnchor="end"
                    interval={0}
                    height={48}
                  />
                  <YAxis domain={[0, 100]} tick={{ fontSize: 11, fill: '#475569' }} unit="%" />
                  <Tooltip
                    formatter={(val) => [`${val}% (Experimental Score)`, 'Model Output']}
                    contentStyle={{
                      borderRadius: '12px',
                      borderColor: '#E2E8F0',
                      fontSize: '12px',
                    }}
                  />
                  <Bar
                    dataKey="score"
                    radius={[6, 6, 0, 0]}
                    onClick={(entry) => {
                      if (entry?.target) setSelectedTarget(entry.target);
                    }}
                    className="cursor-pointer"
                  >
                    {chartData.map((entry) => (
                      <Cell key={entry.target} fill={getTierStyles(entry.tier).bar} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          </section>

          {/* Section 2: INPUT DATA SUMMARY (Visible by Default) */}
          <section className="rounded-2xl bg-white p-5 sm:p-6 border border-slate-200/70 shadow-sm space-y-5">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-slate-100 pb-3">
              <div className="flex items-center gap-2">
                <Layers className="h-5 w-5 text-[#166534]" />
                <div>
                  <h2 className="text-base font-bold text-[#1E293B]">
                    Input Data Summary (Available vs. Optional / Imputed &amp; Contextual Data)
                  </h2>
                  <p className="text-xs text-[#64748B]">
                    Exact breakdown of user-provided inputs, missing/imputed model features, and contextual data preserved outside the 13-feature Random Forest.
                  </p>
                </div>
              </div>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              {/* 1. Health Profile Information (ML + Contextual) */}
              <div className="rounded-xl bg-[#F8FAF7] border border-slate-200/80 p-4 space-y-2.5">
                <h3 className="text-xs font-bold uppercase tracking-wider text-[#166534]">
                  Health Profile (Demographics &amp; Context)
                </h3>
                {activeAnalysis.health_profile_available ? (
                  <div className="grid grid-cols-2 gap-2 text-xs text-slate-700">
                    <div>
                      <span className="text-slate-500">Age / DOB:</span>{' '}
                      <strong>
                        {hpContext.age ?? 'Missing'}
                        {hpContext.dob ? ` (${hpContext.dob})` : ''}
                      </strong>
                    </div>
                    <div>
                      <span className="text-slate-500">Gender:</span>{' '}
                      <strong>{hpContext.gender || 'Missing'}</strong>
                    </div>
                    <div>
                      <span className="text-slate-500">Height / Weight:</span>{' '}
                      <strong>
                        {hpContext.height_cm ? `${hpContext.height_cm} cm` : '—'} /{' '}
                        {hpContext.weight_kg ? `${hpContext.weight_kg} kg` : '—'}
                      </strong>
                    </div>
                    <div>
                      <span className="text-slate-500">BMI:</span>{' '}
                      <strong>
                        {hpContext.bmi ? `${hpContext.bmi} (${hpContext.bmi_category || ''})` : '—'}
                      </strong>
                    </div>
                    <div>
                      <span className="text-slate-500">Diet:</span>{' '}
                      <strong>{hpContext.dietary_preference || '—'}</strong>
                    </div>
                    <div>
                      <span className="text-slate-500">Goal / Activity:</span>{' '}
                      <strong>
                        {[hpContext.health_goal, hpContext.activity_level].filter(Boolean).join(' • ') || '—'}
                      </strong>
                    </div>
                    <div className="col-span-2">
                      <span className="text-slate-500">Medical Conditions:</span>{' '}
                      <strong>
                        {(hpContext.medical_conditions || []).length > 0
                          ? hpContext.medical_conditions.join(', ')
                          : 'None recorded'}
                      </strong>
                    </div>
                    <div className="col-span-2">
                      <span className="text-slate-500">Health Concerns:</span>{' '}
                      <strong>
                        {(hpContext.health_concerns || []).length > 0
                          ? hpContext.health_concerns.join(', ')
                          : 'None recorded'}
                      </strong>
                    </div>
                    <div className="col-span-2">
                      <span className="text-slate-500">Allergies / Restrictions:</span>{' '}
                      <strong>
                        {[...(hpContext.allergies || []), ...(hpContext.restrictions || [])].length > 0
                          ? [...(hpContext.allergies || []), ...(hpContext.restrictions || [])].join(', ')
                          : 'None recorded'}
                      </strong>
                    </div>
                  </div>
                ) : (
                  <p className="text-xs text-slate-600">
                    Health Profile demographics unavailable. `age` and `gender_female` were median-imputed.
                  </p>
                )}
              </div>

              {/* 2. Symptom Assessment + Blood Report Snapshot */}
              <div className="space-y-4">
                <div className="rounded-xl bg-[#F8FAF7] border border-slate-200/80 p-4 space-y-2">
                  <h3 className="text-xs font-bold uppercase tracking-wider text-[#166534]">
                    Symptom Assessment Responses
                  </h3>
                  {activeAnalysis.symptom_data_available ? (
                    <div className="text-xs text-slate-700 space-y-1">
                      <p>
                        <strong>Status:</strong>{' '}
                        {symObs.no_symptoms_reported
                          ? 'Explicitly confirmed NO current symptoms (all 5 modeled scores = 0)'
                          : `Selected ${(symObs.selected_categories || []).join(', ') || 'categories'}`}
                      </p>
                      {!symObs.no_symptoms_reported && (
                        <>
                          <p>
                            <strong>Answered:</strong>{' '}
                            {(symObs.answered_symptom_features || []).join(', ') || 'None'}
                          </p>
                          <p>
                            <strong>Unanswered / Missing:</strong>{' '}
                            {(symObs.unanswered_symptom_features || []).join(', ') || 'None'}
                          </p>
                        </>
                      )}
                      {symObs.duration_context &&
                        Object.keys(symObs.duration_context).length > 0 && (
                          <p>
                            <strong>Duration Context (not in severity max):</strong>{' '}
                            {Object.entries(symObs.duration_context)
                              .map(([k, v]) => `${k}: ${v}`)
                              .join(', ')}
                          </p>
                        )}
                      {symObs.qualitative_context?.other_symptoms &&
                        Object.keys(symObs.qualitative_context.other_symptoms).length > 0 && (
                          <p>
                            <strong>Other Symptoms (Context Only):</strong>{' '}
                            {JSON.stringify(symObs.qualitative_context.other_symptoms)}
                          </p>
                        )}
                    </div>
                  ) : (
                    <p className="text-xs text-slate-600">
                      No completed Symptom Assessment found. All 5 symptom severity features were median-imputed.
                    </p>
                  )}
                </div>

                <div className="rounded-xl bg-[#F8FAF7] border border-slate-200/80 p-4 space-y-1.5">
                  <h3 className="text-xs font-bold uppercase tracking-wider text-[#166534]">
                    Confirmed Blood Report Status
                  </h3>
                  {activeAnalysis.blood_report_available ? (
                    <div className="text-xs text-slate-700 space-y-1">
                      <p>
                        <strong>Report Date:</strong> {brObs.report_date || 'Not specified'} •{' '}
                        <strong>Lab:</strong> {brObs.laboratory_name || 'Not specified'}
                      </p>
                      <p>
                        <strong>Available Biomarkers:</strong>{' '}
                        {(brObs.available_biomarkers || []).join(', ')}
                      </p>
                      {(brObs.missing_biomarkers || []).length > 0 && (
                        <p className="text-amber-800">
                          <strong>Missing Biomarkers (not treated as normal):</strong>{' '}
                          {brObs.missing_biomarkers.join(', ')}
                        </p>
                      )}
                    </div>
                  ) : (
                    <p className="text-xs text-slate-600">
                      {brObs.skipped_reason || 'No confirmed blood report used (optional).'}
                    </p>
                  )}
                </div>
              </div>
            </div>

            {/* 3. Food Diary Observation Window, Macro & Micronutrient Availability */}
            <div className="rounded-xl bg-[#F8FAF7] border border-slate-200/80 p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-xs font-bold uppercase tracking-wider text-[#166534]">
                  Food Diary Observation ({fdObs.window_type === 'multi_day' ? 'Multi-Day Lookback' : 'Single Day'}:{' '}
                  {fdObs.start_date} {fdObs.start_date !== fdObs.end_date ? `→ ${fdObs.end_date}` : ''})
                </h3>
                <span className="text-[11px] font-semibold text-slate-600">
                  Status: {fdObs.completeness_status || 'unknown'} • Logged Days:{' '}
                  {fdObs.recorded_days_count ?? 0}
                </span>
              </div>

              {macroList.length > 0 ? (
                <div className="space-y-3">
                  <div>
                    <p className="text-[11px] font-semibold text-slate-600 mb-1.5">
                      Macronutrient Availability:
                    </p>
                    <div className="flex flex-wrap gap-1.5">
                      {macroList.map(([k, info]) => (
                        <span
                          key={k}
                          className={`inline-flex items-center rounded-lg border px-2 py-1 text-[11px] font-medium ${
                            info.status === 'unavailable'
                              ? 'bg-amber-50 border-amber-200 text-amber-800'
                              : 'bg-white border-slate-200 text-[#1E293B]'
                          }`}
                        >
                          {k}:{' '}
                          {info.value !== null && info.value !== undefined
                            ? `${info.value} ${info.unit}${info.status === 'explicit_zero' ? ' (explicit 0)' : ''}`
                            : 'Unavailable'}
                        </span>
                      ))}
                    </div>
                  </div>

                  {microList.length > 0 && (
                    <div>
                      <p className="text-[11px] font-semibold text-slate-600 mb-1.5">
                        Micronutrient Availability (All 18 Tracked Nutrients):
                      </p>
                      <div className="flex flex-wrap gap-1.5">
                        {microList.map(([k, info]) => (
                          <span
                            key={k}
                            className={`inline-flex items-center rounded-lg border px-2 py-0.5 text-[11px] ${
                              info.status === 'unavailable'
                                ? 'bg-amber-50/80 border-amber-200 text-amber-800'
                                : 'bg-[#DCFCE7]/60 border-[#10B981]/30 text-[#166534] font-medium'
                            }`}
                          >
                            {info.label || k}:{' '}
                            {info.value !== null && info.value !== undefined
                              ? `${info.value} ${info.unit}${info.status === 'explicit_zero' ? ' (0)' : ''}`
                              : 'Unavailable'}
                          </span>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              ) : (
                <p className="text-xs text-slate-600">
                  No Food Diary entries recorded in the selected observation window. Dietary features were median-imputed.
                </p>
              )}

              {contextual.health_profile && (
                <p className="text-[11px] text-[#64748B] pt-1 border-t border-slate-200/70">
                  <strong>Contextual Data Not Used by ML Model:</strong> Height/Weight/BMI, Dietary Preference, Health Goal, Activity Level, Medical Conditions, Health Concerns, Allergies, Restrictions, Non-model Food Diary Macros (Carbs/Fats/Fiber/Sugar), and Non-modeled Symptom Notes.
                </p>
              )}
            </div>

            {/* 4. All 13 Model Features: Direct vs Imputed Table (Visible by Default) */}
            {lineageList.length > 0 && (
              <div className="overflow-x-auto border border-slate-200 rounded-xl">
                <table className="min-w-full text-left text-xs">
                  <thead className="bg-[#F8FAF7] text-slate-600 border-b border-slate-200">
                    <tr>
                      <th className="py-2.5 px-3 font-semibold">ML Model Feature (13)</th>
                      <th className="py-2.5 px-3 font-semibold">Source Module</th>
                      <th className="py-2.5 px-3 font-semibold">Normalized Value</th>
                      <th className="py-2.5 px-3 font-semibold">Unit</th>
                      <th className="py-2.5 px-3 font-semibold">Availability / Imputation</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {lineageList.map((row) => (
                      <tr key={row.feature} className="hover:bg-slate-50/70">
                        <td className="py-2 px-3 font-mono text-[11px] text-[#1E293B]">
                          {row.feature}
                        </td>
                        <td className="py-2 px-3 text-slate-600">{row.source_module}</td>
                        <td className="py-2 px-3 font-semibold text-[#1E293B]">
                          {row.normalized_value ?? '—'}
                        </td>
                        <td className="py-2 px-3 text-slate-500">{row.model_unit || '—'}</td>
                        <td className="py-2 px-3">
                          {row.imputed ? (
                            <span className="inline-flex items-center rounded-full bg-amber-50 border border-amber-200 px-2 py-0.5 text-[10px] font-semibold text-amber-800">
                              Imputed ({row.availability_status})
                            </span>
                          ) : (
                            <span className="inline-flex items-center rounded-full bg-[#DCFCE7] px-2 py-0.5 text-[10px] font-semibold text-[#166534]">
                              {row.availability_status}
                            </span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          {/* Section 3: Ten Nutritional Deficiency Predictions */}
          <section className="space-y-3.5">
            <div className="flex items-center justify-between flex-wrap gap-2">
              <div>
                <h2 className="text-base font-bold text-[#1E293B]">
                  All 10 Nutritional Deficiency Risk Estimates
                </h2>
                <p className="text-xs text-[#64748B]">
                  Displays model baseline score alongside experimental Bayesian blood-adjusted score when available. Click any card for SHAP attributions.
                </p>
              </div>
              <span className="text-xs text-[#64748B]">Model v{activeAnalysis.model_version}</span>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-5 gap-4">
              {TARGET_ORDER.map((targetKey) => {
                const pred = activeAnalysis.predictions?.[targetKey];
                if (!pred) return null;
                const bay = bayesianUpdates?.updated_predictions?.[targetKey];
                const hasPost =
                  bay?.bayesian_status === 'updated_with_blood_evidence' &&
                  typeof bay?.posterior_probability === 'number';
                const tierStyle = getTierStyles(pred.risk_tier);
                const isSelected = selectedTarget === targetKey;
                const isProxy = pred.feature_basis === 'proxy_correlated_no_direct_intake';
                const hasImbalance =
                  pred.imbalance_status === 'extreme_class_imbalance' ||
                  pred.imbalance_status === 'high_class_imbalance';

                const supportFeats = TARGET_SUPPORTING_FEATURES[targetKey] || [];
                const directSupport = supportFeats.filter(
                  (f) => lineageByFeature[f] && !lineageByFeature[f].imputed
                );
                const imputedSupport = supportFeats.filter(
                  (f) => lineageByFeature[f] && lineageByFeature[f].imputed
                );

                return (
                  <button
                    key={targetKey}
                    type="button"
                    onClick={() => setSelectedTarget(targetKey)}
                    className={`text-left rounded-2xl bg-white p-4 border transition-all shadow-sm flex flex-col justify-between gap-2.5 ${
                      isSelected
                        ? 'border-[#166534] ring-2 ring-[#166534]/20'
                        : 'border-slate-200/70 hover:border-[#10B981]'
                    }`}
                  >
                    <div className="space-y-2 w-full">
                      <div className="flex items-start justify-between gap-2">
                        <h3 className="text-sm font-bold text-[#1E293B]">
                          {SHORT_NUTRIENT_LABELS[targetKey] || pred.display_name}
                        </h3>
                        <span
                          className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[10px] font-semibold shrink-0 ${tierStyle.badge}`}
                        >
                          {tierStyle.label}
                        </span>
                      </div>

                      <div className="space-y-0.5">
                        <div className="text-2xl font-extrabold text-[#1E293B]">
                          {pred.risk_percentage !== null && pred.risk_percentage !== undefined
                            ? `${pred.risk_percentage}%`
                            : 'Unavailable'}
                        </div>
                        {hasPost && (
                          <div className="text-xs font-semibold text-[#166534]">
                            Bayesian Adjusted: {(bay.posterior_probability * 100).toFixed(1)}%
                          </div>
                        )}
                      </div>

                      {typeof pred.decision_threshold === 'number' && (
                        <p className="text-[11px] text-[#64748B]">
                          Model Threshold: {(pred.decision_threshold * 100).toFixed(0)}%
                        </p>
                      )}

                      <div className="text-[11px] space-y-0.5 text-slate-600">
                        <p>
                          <strong>Available Inputs:</strong>{' '}
                          {directSupport.length > 0 ? directSupport.join(', ') : 'None direct'}
                        </p>
                        <p>
                          <strong>Imputed Inputs:</strong>{' '}
                          {imputedSupport.length > 0 ? imputedSupport.join(', ') : 'None'}
                        </p>
                      </div>

                      <div className="flex flex-wrap gap-1 pt-0.5">
                        {isProxy ? (
                          <span className="inline-flex items-center rounded-md bg-amber-50 border border-amber-200 px-1.5 py-0.5 text-[10px] font-medium text-amber-800">
                            Proxy features only
                          </span>
                        ) : (
                          <span className="inline-flex items-center rounded-md bg-[#F8FAF7] border border-slate-200 px-1.5 py-0.5 text-[10px] font-medium text-slate-600">
                            Direct intake + symptoms
                          </span>
                        )}
                        {hasImbalance && (
                          <span className="inline-flex items-center rounded-md bg-rose-50 border border-rose-200 px-1.5 py-0.5 text-[10px] font-medium text-rose-700">
                            {pred.imbalance_status === 'extreme_class_imbalance'
                              ? 'Extreme imbalance'
                              : 'High imbalance'}
                          </span>
                        )}
                      </div>

                      {Array.isArray(pred.notes) && pred.notes.length > 0 && (
                        <p className="text-[11px] text-slate-600 leading-snug line-clamp-3">
                          {pred.notes[0]}
                        </p>
                      )}
                    </div>
                  </button>
                );
              })}
            </div>
          </section>

          {/* Section 4 & 5: SHAP Explanations + Blood Report Summary */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
            {/* SHAP Explanations */}
            <section className="lg:col-span-7 rounded-2xl bg-white p-5 sm:p-6 border border-slate-200/70 shadow-sm space-y-4">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-slate-100 pb-3">
                <div>
                  <h2 className="text-base font-bold text-[#1E293B]">
                    Model Explanation (TreeSHAP Attribution)
                  </h2>
                  <p className="text-xs text-[#64748B] mt-0.5">
                    Explains how the trained Random Forest scored{' '}
                    <strong className="text-[#1E293B]">
                      {SHORT_NUTRIENT_LABELS[selectedTarget]}
                    </strong>{' '}
                    — describes model behavior only, NOT medical causation.
                  </p>
                </div>
                {activeAnalysis.shap_metadata?.baseline_type && (
                  <span className="inline-flex items-center rounded-lg bg-[#F8FAF7] border border-slate-200 px-2.5 py-1 text-[11px] font-medium text-slate-600 shrink-0">
                    Baseline: {activeAnalysis.shap_metadata.baseline_type}
                  </span>
                )}
              </div>

              <div className="flex flex-wrap gap-1.5">
                {TARGET_ORDER.map((tKey) => (
                  <button
                    key={tKey}
                    type="button"
                    onClick={() => setSelectedTarget(tKey)}
                    className={`rounded-lg px-2.5 py-1 text-xs font-semibold transition-colors ${
                      selectedTarget === tKey
                        ? 'bg-[#166534] text-white'
                        : 'bg-[#F8FAF7] text-slate-600 hover:bg-[#DCFCE7] hover:text-[#166534]'
                    }`}
                  >
                    {SHORT_NUTRIENT_LABELS[tKey]}
                  </button>
                ))}
              </div>

              {selectedExplanation?.proxy_feature_warning && (
                <div className="rounded-xl bg-amber-50 border border-amber-200 p-3 flex items-start gap-2.5 text-xs text-amber-900">
                  <AlertTriangle className="h-4 w-4 text-amber-700 shrink-0 mt-0.5" />
                  <span>{selectedExplanation.proxy_feature_warning}</span>
                </div>
              )}

              {selectedPrediction?.notes?.length > 0 && (
                <div className="rounded-xl bg-[#F8FAF7] border border-slate-200/80 p-3 space-y-1 text-xs text-slate-700">
                  {selectedPrediction.notes.map((n, i) => (
                    <div key={i} className="flex items-start gap-2">
                      <Info className="h-3.5 w-3.5 text-[#166534] shrink-0 mt-0.5" />
                      <span>{n}</span>
                    </div>
                  ))}
                </div>
              )}

              {selectedExplanation?.top_contributing_factors?.length ? (
                <div className="space-y-2.5">
                  {selectedExplanation.top_contributing_factors.map((factor) => {
                    const inc = factor.direction === 'increases_risk';
                    const dec = factor.direction === 'decreases_risk';
                    return (
                      <div
                        key={factor.feature}
                        className="rounded-xl border border-slate-200/70 bg-[#F8FAF7]/70 p-3 flex flex-col sm:flex-row sm:items-center justify-between gap-2"
                      >
                        <div className="space-y-1">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="text-xs font-bold text-[#1E293B]">
                              {factor.display_name}
                            </span>
                            <span className="text-xs font-semibold text-slate-600">
                              Value: {factor.feature_value}
                            </span>
                            {factor.imputed ? (
                              <span className="inline-flex items-center rounded-full bg-amber-50 border border-amber-200 px-2 py-0.5 text-[10px] font-semibold text-amber-800">
                                Imputed (Training Median)
                              </span>
                            ) : (
                              <span className="inline-flex items-center rounded-full bg-[#DCFCE7] px-2 py-0.5 text-[10px] font-semibold text-[#166534]">
                                Direct User Value
                              </span>
                            )}
                          </div>
                          <p className="text-[11px] text-[#64748B]">{factor.human_summary}</p>
                        </div>

                        <div className="flex items-center gap-1.5 shrink-0">
                          {inc ? (
                            <ArrowUpRight className="h-4 w-4 text-rose-600" />
                          ) : dec ? (
                            <ArrowDownRight className="h-4 w-4 text-emerald-600" />
                          ) : (
                            <Minus className="h-4 w-4 text-slate-400" />
                          )}
                          <span
                            className={`text-xs font-bold ${
                              inc
                                ? 'text-rose-700'
                                : dec
                                  ? 'text-emerald-700'
                                  : 'text-slate-500'
                            }`}
                          >
                            {factor.shap_contribution > 0 ? '+' : ''}
                            {factor.shap_contribution.toFixed(3)}
                          </span>
                        </div>
                      </div>
                    );
                  })}
                </div>
              ) : (
                <p className="text-xs text-[#64748B] py-4">
                  No SHAP feature attributions available for this target.
                </p>
              )}
            </section>

            {/* Blood Report Summary & Experimental Bayesian Updating */}
            <section className="lg:col-span-5 rounded-2xl bg-white p-5 sm:p-6 border border-slate-200/70 shadow-sm space-y-4">
              <div className="flex items-start justify-between gap-2 border-b border-slate-100 pb-3">
                <div className="flex items-start gap-2.5">
                  <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-[#DCFCE7] text-[#166534]">
                    <Droplets className="h-4 w-4" />
                  </div>
                  <div>
                    <h2 className="text-base font-bold text-[#1E293B]">
                      Blood Report Summary &amp; Bayesian Updating
                    </h2>
                    <p className="text-xs text-[#64748B]">
                      Experimental heuristic log-odds adjustments from confirmed laboratory reports
                      (not clinically validated).
                    </p>
                  </div>
                </div>
              </div>

              {hasBloodUpdates ? (
                <div className="space-y-3">
                  <div className="rounded-xl bg-amber-50 border border-amber-200 p-3 text-xs text-amber-900 space-y-1">
                    <div>
                      <strong>Basis:</strong>{' '}
                      {bayesianUpdates.likelihood_basis || 'experimental_heuristic_clinical_bands'}
                    </div>
                    {bayesianUpdates.report_date && (
                      <div>
                        <strong>Report Date:</strong> {bayesianUpdates.report_date}
                        {bayesianUpdates.laboratory_name
                          ? ` • ${bayesianUpdates.laboratory_name}`
                          : ''}
                      </div>
                    )}
                    <div>Normal serum calcium remains neutral (LR = 1.0).</div>
                  </div>

                  <div className="space-y-2">
                    {Object.values(bayesianUpdates.updated_predictions || {})
                      .filter((item) => item.bayesian_status === 'updated_with_blood_evidence')
                      .map((item) => (
                        <div
                          key={item.target}
                          className="rounded-xl border border-slate-200/80 bg-[#F8FAF7] p-3 space-y-1.5"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="text-xs font-bold text-[#1E293B]">
                              {SHORT_NUTRIENT_LABELS[item.target] || item.display_name}
                            </span>
                            <span className="text-xs font-semibold text-[#166534]">
                              Prior {(item.prior_probability * 100).toFixed(1)}% →{' '}
                              {(item.posterior_probability * 100).toFixed(1)}% (LR{' '}
                              {item.combined_likelihood_ratio})
                            </span>
                          </div>
                          {(item.evidence_applied || []).map((ev, idx) => (
                            <p key={idx} className="text-[11px] text-slate-600">
                              Biomarker <strong>{ev.biomarker}</strong>: {ev.comparator || ''}
                              {ev.canonical_value} {ev.canonical_unit} ({ev.clinical_band})
                              {ev.clinical_note ? ` — ${ev.clinical_note}` : ''}
                            </p>
                          ))}
                          {(item.corroborating_evidence_not_multiplied || []).map((ev, idx) => (
                            <p key={idx} className="text-[11px] text-slate-500">
                              Corroborating {ev.biomarker} ({ev.canonical_value}{' '}
                              {ev.canonical_unit}) noted without multiplying LR.
                            </p>
                          ))}
                        </div>
                      ))}
                  </div>
                </div>
              ) : (
                <div className="rounded-xl bg-[#F8FAF7] border border-slate-200/70 p-4 space-y-2 text-xs text-[#64748B]">
                  <div className="flex items-center gap-2 font-semibold text-[#1E293B]">
                    <HelpCircle className="h-4 w-4 text-[#166534]" />
                    <span>No Confirmed Blood Evidence Applied</span>
                  </div>
                  <p>
                    {activeAnalysis.data_sources?.blood_evidence_skipped_reason ||
                      'No user-confirmed blood test report is attached to this analysis. Current scores reflect the dietary/symptom ML baseline only.'}
                  </p>
                  <Link
                    to="/blood-reports"
                    className="inline-flex items-center gap-1 font-semibold text-[#166534] hover:text-[#10B981]"
                  >
                    Upload or confirm a Blood Report
                  </Link>
                </div>
              )}
            </section>
          </div>

          {/* Section 6: Visible Warnings */}
          <section className="rounded-2xl bg-white p-5 sm:p-6 border border-slate-200/70 shadow-sm space-y-3">
            <div className="flex items-center gap-2">
              <AlertTriangle className="h-5 w-5 text-amber-600" />
              <h2 className="text-base font-bold text-[#1E293B]">
                Data Quality &amp; Reliability Warnings ({(activeAnalysis.warnings || []).length})
              </h2>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
              {(activeAnalysis.warnings || []).map((warning, idx) => (
                <div
                  key={idx}
                  className="rounded-xl bg-amber-50/70 border border-amber-200/80 px-3.5 py-2.5 text-xs text-amber-950 flex items-start gap-2"
                >
                  <Info className="h-3.5 w-3.5 text-amber-700 shrink-0 mt-0.5" />
                  <span>{warning}</span>
                </div>
              ))}
            </div>
          </section>
        </>
      )}

      {/* Section 7: Previous Analysis History */}
      <section className="rounded-2xl bg-white p-5 sm:p-6 border border-slate-200/70 shadow-sm space-y-4">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <History className="h-5 w-5 text-[#166534]" />
            <h2 className="text-base font-bold text-[#1E293B]">Previous Analysis History</h2>
          </div>
          <span className="text-xs text-[#64748B]">{history.length} Saved Runs</span>
        </div>

        {history.length === 0 ? (
          <p className="text-xs text-[#64748B]">
            No saved deficiency analyses found for your account yet.
          </p>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
            {history.map((item) => {
              const isActive = activeAnalysis?.id === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => handleSelectHistoryItem(item.id)}
                  className={`text-left rounded-xl p-3.5 border transition-all ${
                    isActive
                      ? 'bg-[#DCFCE7]/50 border-[#166534] shadow-sm'
                      : 'bg-[#F8FAF7] border-slate-200/70 hover:border-[#10B981]'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-bold text-[#1E293B]">
                      {formatDateTime(item.created_at)}
                    </span>
                    {isActive && <CheckCircle2 className="h-4 w-4 text-[#166534] shrink-0" />}
                  </div>
                  <div className="mt-1.5 flex flex-wrap items-center gap-1.5 text-[11px]">
                    <span className="rounded-md bg-white border border-slate-200 px-2 py-0.5 font-medium text-slate-700">
                      {ANALYSIS_MODE_LABELS[item.analysis_mode] ||
                        DATA_AVAILABILITY_LABELS[item.data_availability] ||
                        'Saved Analysis'}
                    </span>
                    {item.blood_report_id && (
                      <span className="rounded-md bg-[#DCFCE7] px-2 py-0.5 font-semibold text-[#166534]">
                        + Blood Evidence
                      </span>
                    )}
                  </div>
                </button>
              );
            })}
          </div>
        )}
      </section>
    </div>
  );
}
