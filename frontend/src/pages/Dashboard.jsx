import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import {
  Flame,
  Beef,
  Wheat,
  Droplets,
  Scale,
  ArrowRight,
  Sunrise,
  Sun,
  Coffee,
  Moon,
  CheckCircle2,
  Sparkles,
  Plus,
  Loader2,
  UtensilsCrossed,
  Activity,
  Calendar,
  CalendarDays,
  LineChart as LineChartIcon,
  Flag,
  AlertTriangle,
  FlaskConical,
  TrendingDown,
  TrendingUp,
} from 'lucide-react';
import {
  ResponsiveContainer,
  LineChart,
  Line,
  BarChart,
  Bar,
  Legend,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
} from 'recharts';
import StatCard from '../components/StatCard';
import ProgressBar from '../components/ProgressBar';
import { NutrientIntakeChart, MacroDistributionChart } from '../components/NutritionChart';
import { useAuth } from '../context/AuthContext';
import { useNutritionCache } from '../context/NutritionCacheContext';
import { dashboardAPI, progressAPI } from '../services/api';
import { getLocalDateIso } from '../utils/dateUtils';
import { useToast } from '../components/Toast';
import nutritionCharacterImg from '../assets/nutrition-character.png';

const STAT_ICONS = {
  calories: Flame,
  protein: Beef,
  carbs: Wheat,
  fat: Droplets,
};

const MEAL_ICONS = {
  Breakfast: Sunrise,
  Lunch: Sun,
  Snacks: Coffee,
  'Morning Snack': Coffee,
  'Evening Snack': Coffee,
  Dinner: Moon,
};

const TREND_METRIC_OPTIONS = [
  { key: 'calories', label: 'Calories (kcal)' },
  { key: 'protein', label: 'Protein (g)' },
  { key: 'iron', label: 'Iron (mg)' },
  { key: 'calcium', label: 'Calcium (mg)' },
  { key: 'vitamin_d', label: 'Vitamin D (mcg)' },
  { key: 'vitamin_b12', label: 'Vitamin B12 (mcg)' },
];

function getGreeting() {
  const hour = new Date().getHours();
  if (hour < 12) return 'Good Morning';
  if (hour < 17) return 'Good Afternoon';
  return 'Good Evening';
}

function TrendTooltip({ active, payload, label }) {
  if (!active || !payload || !payload.length) return null;
  const pt = payload[0]?.payload;
  return (
    <div className="card-floating rounded-2xl px-4 py-2.5 text-xs shadow-xl border border-[#176B38]/15 backdrop-blur-md">
      <p className="font-bold text-[#202B25]">{label}</p>
      {pt?.logged === false ? (
        <p className="text-slate-500 mt-0.5">No meals logged on this day</p>
      ) : (
        <p className="text-[#176B38] font-bold mt-0.5">
          {payload[0].name}: {payload[0].value ?? 'Unavailable'}
        </p>
      )}
    </div>
  );
}

export default function Dashboard() {
  const { user, profile } = useAuth();
  const { fetchDashboardSummary, getCachedDashboard } = useNutritionCache();
  const { showToast } = useToast();
  const location = useLocation();

  const todayIso = getLocalDateIso();
  const userTimezone = useMemo(
    () => Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC',
    []
  );
  const cachedSummary = getCachedDashboard(todayIso);

  const [selectedDate, setSelectedDate] = useState(todayIso);
  const [trendDays, setTrendDays] = useState(7);
  const [trendMetric, setTrendMetric] = useState('calories');
  const [syncChartMode, setSyncChartMode] = useState('macros');

  const [summary, setSummary] = useState(cachedSummary);
  const [overview, setOverview] = useState(null);
  const [isLoading, setIsLoading] = useState(!cachedSummary);
  const [isOverviewLoading, setIsOverviewLoading] = useState(true);

  const [isSavingBaseline, setIsSavingBaseline] = useState(false);
  const [isSavingMilestone, setIsSavingMilestone] = useState(false);
  const [selectedMilestoneWeek, setSelectedMilestoneWeek] = useState(4);

  const loadDashboardData = useCallback(async () => {
    setIsOverviewLoading(true);
    try {
      const [sumRes, ovRes] = await Promise.allSettled([
        selectedDate === todayIso ? fetchDashboardSummary(todayIso) : dashboardAPI.getSummary(selectedDate),
        dashboardAPI.getOverview(selectedDate, trendDays, userTimezone),
      ]);

      if (sumRes.status === 'fulfilled') {
        const sData = sumRes.value?.data || sumRes.value || null;
        if (sData) setSummary(sData);
      }
      if (ovRes.status === 'fulfilled' && ovRes.value?.data) {
        setOverview(ovRes.value.data);
        setSummary(ovRes.value.data);
      }
    } finally {
      setIsLoading(false);
      setIsOverviewLoading(false);
    }
  }, [selectedDate, trendDays, todayIso, userTimezone, fetchDashboardSummary]);

  useEffect(() => {
    loadDashboardData();
  }, [loadDashboardData]);

  useEffect(() => {
    if (location.hash === '#progress') {
      const el = document.getElementById('progress');
      if (el) {
        setTimeout(() => el.scrollIntoView({ behavior: 'smooth', block: 'start' }), 150);
      }
    }
  }, [location.hash, isLoading]);

  const handleCaptureBaseline = async () => {
    setIsSavingBaseline(true);
    try {
      await progressAPI.createBaseline({ recorded_date: todayIso });
      showToast({
        title: 'Baseline Recorded',
        message: 'Baseline health, deficiency, and nutrition snapshot saved for longitudinal tracking.',
        type: 'success',
      });
      await loadDashboardData();
    } catch (err) {
      showToast({
        title: 'Baseline Action',
        message: err?.message || 'Unable to capture baseline snapshot.',
        type: err?.status === 409 ? 'info' : 'error',
      });
    } finally {
      setIsSavingBaseline(false);
    }
  };

  const handleRecordMilestone = async () => {
    setIsSavingMilestone(true);
    try {
      await progressAPI.recordSnapshot({
        milestone_week: Number(selectedMilestoneWeek),
        recorded_date: todayIso,
      });
      showToast({
        title: `Week ${selectedMilestoneWeek} Snapshot Saved`,
        message: 'Milestone snapshot recorded cleanly in your longitudinal timeline.',
        type: 'success',
      });
      await loadDashboardData();
    } catch (err) {
      showToast({
        title: 'Snapshot Error',
        message: err?.message || 'Unable to save milestone snapshot.',
        type: 'error',
      });
    } finally {
      setIsSavingMilestone(false);
    }
  };

  const activeData = overview || summary || {};
  const activeProfile = activeData?.profile || profile || {};
  const displayName =
    activeProfile.full_name || activeProfile.name || user?.full_name || user?.email || 'Member';
  const displayAge = activeProfile.age ?? '—';
  const displayHeight = activeProfile.height ?? activeProfile.heightCm ?? '—';
  const displayWeight = activeProfile.weight ?? activeProfile.weightKg ?? '—';
  const displayDiet = activeProfile.dietary_preference || activeProfile.dietaryPreference || 'Not set';
  const displayGoal = activeProfile.health_goal || activeProfile.healthGoal || 'Set your health goal';

  const targets = activeData?.targets || {
    calories: 2000,
    protein: 100,
    carbohydrates: 250,
    fat: 65,
  };

  const totals = activeData?.totals || {
    calories: 0,
    protein: 0,
    carbohydrates: 0,
    fat: 0,
  };

  const meals = activeData?.meals || [];
  const hasEntries = meals.length > 0;

  const overviewCards = useMemo(() => {
    const calPct = targets.calories ? Math.min(100, Math.round((totals.calories / targets.calories) * 100)) : 0;
    const proPct = targets.protein ? Math.min(100, Math.round((totals.protein / targets.protein) * 100)) : 0;
    const carbPct = targets.carbohydrates ? Math.min(100, Math.round((totals.carbohydrates / targets.carbohydrates) * 100)) : 0;
    const fatPct = targets.fat ? Math.min(100, Math.round((totals.fat / targets.fat) * 100)) : 0;

    return [
      {
        id: 'calories',
        label: 'Calories',
        current: totals.calories,
        target: targets.calories,
        unit: 'kcal',
        percentage: calPct,
        accent: 'emerald',
        subtitle: hasEntries
          ? `${Math.max(0, targets.calories - totals.calories)} kcal remaining`
          : `No meals logged on ${selectedDate}`,
      },
      {
        id: 'protein',
        label: 'Protein',
        current: totals.protein,
        target: targets.protein,
        unit: 'g',
        percentage: proPct,
        accent: 'forest',
        subtitle: hasEntries
          ? `${Math.max(0, targets.protein - totals.protein)} g remaining to target`
          : 'Log meals to track protein',
      },
      {
        id: 'carbs',
        label: 'Carbohydrates',
        current: totals.carbohydrates,
        target: targets.carbohydrates,
        unit: 'g',
        percentage: carbPct,
        accent: 'teal',
        subtitle: hasEntries
          ? `${Math.max(0, targets.carbohydrates - totals.carbohydrates)} g remaining`
          : `0 g recorded on ${selectedDate}`,
      },
      {
        id: 'fat',
        label: 'Fat',
        current: totals.fat,
        target: targets.fat,
        unit: 'g',
        percentage: fatPct,
        accent: 'amber',
        subtitle: hasEntries
          ? `${Math.max(0, targets.fat - totals.fat)} g remaining`
          : `0 g recorded on ${selectedDate}`,
      },
    ];
  }, [totals, targets, hasEntries, selectedDate]);

  const barChartData = useMemo(
    () => [
      { name: 'Protein', consumed: totals.protein, target: targets.protein, unit: 'g' },
      { name: 'Carbohydrates', consumed: totals.carbohydrates, target: targets.carbohydrates, unit: 'g' },
      { name: 'Fat', consumed: totals.fat, target: targets.fat, unit: 'g' },
    ],
    [totals, targets]
  );

  const macroDistributionData = useMemo(() => {
    const pCal = totals.protein * 4;
    const cCal = totals.carbohydrates * 4;
    const fCal = totals.fat * 9;
    const sum = pCal + cCal + fCal;

    if (sum <= 0) {
      return [
        { name: 'Protein', value: 0, color: '#166534' },
        { name: 'Carbohydrates', value: 0, color: '#10B981' },
        { name: 'Fat', value: 0, color: '#6EE7B7' },
      ];
    }

    return [
      { name: 'Protein', value: Math.round((pCal / sum) * 100), color: '#166534' },
      { name: 'Carbohydrates', value: Math.round((cCal / sum) * 100), color: '#10B981' },
      { name: 'Fat', value: Math.round((fCal / sum) * 100), color: '#6EE7B7' },
    ];
  }, [totals]);

  const deficiencyOverview = overview?.deficiency_overview;
  const intakeTrends = overview?.intake_trends;
  const calendarDays = overview?.calendar_days || [];
  const mealPlanOverview = overview?.meal_plan_overview;
  const progressOverview = overview?.progress_overview;
  const progressSummary = progressOverview?.summary;
  const syncOverview = overview?.sync_overview;
  const syncComparison = syncOverview?.comparison;

  const syncBarData = useMemo(() => {
    const items = syncComparison?.comparison || [];
    const wantedKeys =
      syncChartMode === 'micros'
        ? ['iron', 'calcium', 'vitamin_d', 'vitamin_b12']
        : ['protein', 'carbohydrates', 'fat', 'fiber'];
    return wantedKeys
      .map((k) => items.find((item) => item.key === k))
      .filter(Boolean)
      .map((item) => ({
        name: `${item.label} (${item.unit})`,
        Planned: item.planned != null ? Number(item.planned) : 0,
        Actual:
          syncComparison?.has_actual_entries && item.actual != null
            ? Number(item.actual)
            : null,
        hasActual: Boolean(syncComparison?.has_actual_entries && item.actual != null),
      }));
  }, [syncComparison, syncChartMode]);

  const activeMetricMeta =
    TREND_METRIC_OPTIONS.find((m) => m.key === trendMetric) || TREND_METRIC_OPTIONS[0];

  const recentCalendarStrip = useMemo(() => calendarDays.slice(-14), [calendarDays]);

  return (
    <div className="space-y-7">
      {/* Welcome Banner & Authenticated User Summary */}
      <section className="card-floating rounded-3xl p-6 sm:p-7 border border-[#176B38]/10 relative overflow-hidden">
        <div className="flex flex-col lg:flex-row items-center justify-between gap-6 sm:gap-8 relative z-10">
          <div className="flex-1 min-w-0 w-full">
            <div className="inline-flex items-center gap-2 rounded-full bg-[#DDF5D9] px-3.5 py-1 text-xs font-bold text-[#176B38] border border-[#176B38]/15 shadow-2xs">
              <Sparkles className="h-3.5 w-3.5" />
              <span>Goal: {displayGoal}</span>
            </div>

            <h2 className="mt-3 text-2xl sm:text-3xl font-extrabold tracking-tight text-[#202B25] font-display">
              {getGreeting()}, {displayName}! 🌱
            </h2>

            <p className="mt-1.5 text-sm text-[#4D5E54] max-w-xl leading-relaxed">
              Live nutritional tracking, experimental deficiency risk insights, 7-day meal adherence,
              and longitudinal health progress — computed directly from your Supabase records.
            </p>

            <div className="mt-6 grid grid-cols-2 sm:grid-cols-4 gap-3">
              <div className="rounded-2xl bg-[#FAF8F0]/90 border border-[#176B38]/10 px-4 py-3 shadow-2xs">
                <p className="text-[11px] font-bold uppercase tracking-wider text-[#617268]">Age</p>
                <p className="text-base font-extrabold text-[#202B25] font-display mt-0.5">
                  {displayAge !== '—' ? `${displayAge} yrs` : '—'}
                </p>
              </div>
              <div className="rounded-2xl bg-[#FAF8F0]/90 border border-[#176B38]/10 px-4 py-3 shadow-2xs">
                <p className="text-[11px] font-bold uppercase tracking-wider text-[#617268]">Height</p>
                <p className="text-base font-extrabold text-[#202B25] font-display mt-0.5">
                  {displayHeight !== '—' ? `${displayHeight} cm` : '—'}
                </p>
              </div>
              <div className="rounded-2xl bg-[#FAF8F0]/90 border border-[#176B38]/10 px-4 py-3 shadow-2xs">
                <p className="text-[11px] font-bold uppercase tracking-wider text-[#617268]">Weight</p>
                <p className="text-base font-extrabold text-[#202B25] font-display mt-0.5">
                  {displayWeight !== '—' ? `${displayWeight} kg` : '—'}
                </p>
              </div>
              <div className="rounded-2xl bg-[#DDF5D9]/70 border border-[#176B38]/15 px-4 py-3 shadow-2xs">
                <p className="text-[11px] font-bold uppercase tracking-wider text-[#176B38]">Preference</p>
                <p className="text-base font-extrabold text-[#176B38] font-display mt-0.5 truncate">
                  {displayDiet}
                </p>
              </div>
            </div>
          </div>

          <div className="relative shrink-0 flex items-center justify-center self-center pt-2 lg:pt-0">
            <div className="relative w-36 sm:w-44 md:w-48 lg:w-52">
              <img
                src={nutritionCharacterImg}
                alt="Friendly nutrition character enjoying a nutritious bowl of fresh foods"
                className="w-full h-auto object-contain drop-shadow-[0_14px_28px_rgba(23,107,56,0.12)] select-none pointer-events-none"
                loading="eager"
              />
            </div>
          </div>
        </div>
      </section>

      {/* A. Selected-Date Nutrition Overview Cards */}
      <section aria-label="Nutrition Overview">
        <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4 sm:gap-5">
          {overviewCards.map((item) => (
            <StatCard
              key={item.id}
              id={item.id}
              icon={STAT_ICONS[item.id]}
              label={item.label}
              current={item.current}
              target={item.target}
              unit={item.unit}
              percentage={item.percentage}
              subtitle={item.subtitle}
              accent={item.accent}
            />
          ))}
        </div>
      </section>

      {/* A2. Synced 7-Day Meal Plan vs. Actual Food Consumption */}
      {syncOverview && !syncOverview.schema_ready ? (
        <section className="rounded-3xl bg-amber-50 border border-amber-200 p-5 text-xs text-amber-900 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <p className="font-bold text-amber-950">Meal Plan Sync Schema Not Yet Applied</p>
            <p className="mt-0.5 text-amber-800">
              Execute <code className="font-mono">Backend/ml_engine/meal_plan_sync_additive.sql</code> in Supabase SQL Editor to enable Planned vs. Actual synchronized tracking.
            </p>
          </div>
          <Link
            to="/diet-plan"
            className="inline-flex items-center gap-1.5 rounded-xl bg-amber-900 text-white px-3.5 py-2 font-semibold shrink-0"
          >
            <span>Open Diet Plan</span>
            <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </section>
      ) : syncComparison ? (
        <section className="card-floating rounded-3xl p-6 sm:p-7 border border-[#176B38]/10 space-y-5">
          <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
            <div>
              <div className="inline-flex items-center gap-2 rounded-full bg-[#DCFCE7] px-3 py-1 text-[11px] font-bold text-[#166534]">
                <CalendarDays className="h-3.5 w-3.5" />
                <span>
                  {syncComparison.has_active_plan
                    ? syncComparison.schedule_state === 'upcoming'
                      ? `Synced Plan Scheduled (Starts ${syncComparison.active_plan?.activation_start_date})`
                      : `Synced Plan Active • Day ${syncComparison.day_number ?? '-'} (Cycle ${syncComparison.cycle_number ?? 1})`
                    : 'No Active Synced 7-Day Plan'}
                </span>
              </div>
              <h3 className="mt-2 text-lg font-extrabold text-[#202B25] font-display">
                Planned vs. Actual Daily Nutrition
              </h3>
              <p className="text-xs text-[#617268] mt-0.5">
                Strict separation: Planned totals reflect your active 7-day plan schedule; Actual totals reflect only confirmed Food Diary consumption.
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <div className="inline-flex rounded-xl bg-[#FAF8F0] p-1 border border-[#176B38]/10">
                <button
                  type="button"
                  onClick={() => setSyncChartMode('macros')}
                  className={`px-3 py-1.5 rounded-lg text-xs font-bold transition ${
                    syncChartMode === 'macros'
                      ? 'bg-[#166534] text-white shadow-xs'
                      : 'text-[#617268] hover:text-[#202B25]'
                  }`}
                >
                  Macros (g)
                </button>
                <button
                  type="button"
                  onClick={() => setSyncChartMode('micros')}
                  className={`px-3 py-1.5 rounded-lg text-xs font-bold transition ${
                    syncChartMode === 'micros'
                      ? 'bg-[#166534] text-white shadow-xs'
                      : 'text-[#617268] hover:text-[#202B25]'
                  }`}
                >
                  Key Micronutrients
                </button>
              </div>
              <Link
                to="/food-diary"
                className="inline-flex items-center gap-1.5 rounded-xl bg-[#166534] hover:bg-[#14532D] text-white px-3.5 py-2 text-xs font-bold transition"
              >
                <span>Today&apos;s Diary Sync</span>
                <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-stretch">
            <div className="lg:col-span-5 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-1 gap-3.5">
              {/* Planned vs Actual Calories + Macros Card */}
              <div className="rounded-2xl bg-[#FAF8F0] border border-[#176B38]/12 p-4 space-y-3">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold uppercase tracking-wide text-[#4D5E54]">
                    Daily Energy ({selectedDate})
                  </span>
                  <span className="text-[11px] font-semibold text-[#166534]">
                    {syncComparison.actual_entries_count || 0} food log(s)
                  </span>
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <div className="rounded-xl bg-white border border-slate-200/70 p-3">
                    <p className="text-[11px] font-semibold text-[#64748B]">Planned Calories</p>
                    <p className="text-lg font-extrabold text-[#1E293B] mt-0.5 tabular-nums">
                      {syncComparison.has_active_plan && syncComparison.schedule_state === 'active'
                        ? `${Math.round(syncComparison.planned_nutrition?.calories ?? 0)} kcal`
                        : syncComparison.schedule_state === 'upcoming'
                        ? 'Upcoming'
                        : 'No active plan'}
                    </p>
                  </div>
                  <div className="rounded-xl bg-white border border-[#10B981]/25 p-3">
                    <p className="text-[11px] font-semibold text-[#64748B]">Actual Consumed</p>
                    <p className="text-lg font-extrabold text-[#166534] mt-0.5 tabular-nums">
                      {syncComparison.has_actual_entries
                        ? `${Math.round(syncComparison.actual_nutrition?.calories ?? 0)} kcal`
                        : 'No data recorded'}
                    </p>
                  </div>
                </div>
              </div>

              {/* Synced Meal Adherence Card */}
              <div className="rounded-2xl bg-[#F8FAF7] border border-[#176B38]/12 p-4 space-y-2.5">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold uppercase tracking-wide text-[#4D5E54]">
                    Synced Meal Completion
                  </span>
                  {syncComparison.adherence_summary ? (
                    <span className="text-xs font-extrabold text-[#166534]">
                      {syncComparison.adherence_summary.today_adherence_percentage ?? 0}% today
                    </span>
                  ) : null}
                </div>
                {syncComparison.has_active_plan && syncComparison.adherence_summary ? (
                  <>
                    <div className="grid grid-cols-3 gap-2 text-center">
                      <div className="rounded-xl bg-white border border-slate-200/70 py-2 px-1">
                        <p className="text-[10px] font-semibold text-[#64748B]">Completed</p>
                        <p className="text-sm font-extrabold text-[#166534]">
                          {syncComparison.adherence_summary.today_completed ?? 0}/
                          {syncComparison.adherence_summary.today_total_meals ?? 5}
                        </p>
                      </div>
                      <div className="rounded-xl bg-white border border-slate-200/70 py-2 px-1">
                        <p className="text-[10px] font-semibold text-[#64748B]">Skipped</p>
                        <p className="text-sm font-extrabold text-amber-700">
                          {syncComparison.adherence_summary.today_skipped ?? 0}
                        </p>
                      </div>
                      <div className="rounded-xl bg-white border border-slate-200/70 py-2 px-1">
                        <p className="text-[10px] font-semibold text-[#64748B]">Cycle Adherence</p>
                        <p className="text-sm font-extrabold text-[#1E293B]">
                          {syncComparison.adherence_summary.adherence_percentage ?? 0}%
                        </p>
                      </div>
                    </div>
                    <ProgressBar
                      value={syncComparison.adherence_summary.today_completed ?? 0}
                      max={syncComparison.adherence_summary.today_total_meals ?? 5}
                      color="forest"
                      height="h-2"
                    />
                  </>
                ) : (
                  <p className="text-xs text-[#617268]">
                    {syncComparison.schedule_state === 'upcoming'
                      ? `Scheduled to start on ${syncComparison.active_plan?.activation_start_date}.`
                      : 'Activate a 7-day meal plan on the Diet Plan page to track daily completion automatically.'}
                  </p>
                )}
              </div>
            </div>

            <div className="lg:col-span-7 rounded-2xl bg-[#FAF8F0] border border-[#176B38]/12 p-4 flex flex-col justify-between min-h-[230px]">
              <div className="flex items-center justify-between mb-2">
                <p className="text-xs font-bold text-[#202B25]">
                  {syncChartMode === 'micros'
                    ? 'Key Micronutrients: Planned vs. Actual'
                    : 'Macronutrients (g): Planned vs. Actual'}
                </p>
                {!syncComparison.has_actual_entries && (
                  <span className="text-[11px] font-semibold text-amber-700 bg-amber-50 border border-amber-200 rounded-full px-2.5 py-0.5">
                    Actual: No data recorded
                  </span>
                )}
              </div>
              {syncBarData.length > 0 ? (
                <div className="h-[195px] w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={syncBarData} margin={{ top: 8, right: 12, left: -12, bottom: 4 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                      <XAxis dataKey="name" tick={{ fontSize: 11, fill: '#475569' }} />
                      <YAxis tick={{ fontSize: 11, fill: '#475569' }} />
                      <Tooltip
                        formatter={(value, name) =>
                          value == null ? ['No data recorded', name] : [value, name]
                        }
                      />
                      <Legend wrapperStyle={{ fontSize: '11px' }} />
                      <Bar dataKey="Planned" fill="#94A3B8" radius={[6, 6, 0, 0]} />
                      <Bar dataKey="Actual" fill="#166534" radius={[6, 6, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <div className="flex-1 flex items-center justify-center text-xs text-[#617268]">
                  Activate a meal plan or log foods in your Food Diary to view nutrient comparison.
                </div>
              )}
            </div>
          </div>
        </section>
      ) : null}

      {/* B. 10-Nutrient Deficiency Risk Cards */}
      <section className="card-floating rounded-3xl p-6 sm:p-7 border border-[#176B38]/10 bg-white space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <h3 className="text-base font-extrabold text-[#202B25] font-display flex items-center gap-2">
              <Activity className="h-4.5 w-4.5 text-[#176B38]" />
              <span>10-Nutrient Deficiency Risk Overview</span>
            </h3>
            <p className="text-xs text-[#617268] mt-0.5">
              {deficiencyOverview?.has_prediction
                ? `Latest saved analysis (${deficiencyOverview.analysis_mode || 'experimental'}) • Experimental awareness score — non-diagnostic`
                : 'No deficiency analysis saved yet. Run an analysis to populate personalized risk cards.'}
            </p>
          </div>
          <div className="flex items-center gap-3">
            <Link
              to="/recommendations"
              className="inline-flex items-center gap-1 text-xs font-bold text-[#10B981] hover:text-[#166534]"
            >
              <span>Targeted Foods</span>
              <ArrowRight className="h-3.5 w-3.5" />
            </Link>
            <Link
              to="/deficiency-analysis"
              className="inline-flex items-center gap-1.5 rounded-xl bg-[#166534] text-white px-3.5 py-1.5 text-xs font-bold hover:bg-[#14532D] transition-colors"
            >
              <span>{deficiencyOverview?.has_prediction ? 'Full Analysis' : 'Run Analysis'}</span>
              <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>
        </div>

        {deficiencyOverview?.has_prediction && deficiencyOverview.risks?.length > 0 ? (
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3">
            {deficiencyOverview.risks.map((risk) => {
              const tierStyle =
                risk.risk_tier === 'High'
                  ? 'bg-rose-50 border-rose-200 text-rose-800'
                  : risk.risk_tier === 'Moderate'
                  ? 'bg-amber-50 border-amber-200 text-amber-800'
                  : 'bg-[#F8FAF7] border-[#176B38]/15 text-[#176B38]';
              return (
                <Link
                  key={risk.nutrient_key}
                  to="/deficiency-analysis"
                  className="rounded-2xl border border-slate-200/80 bg-[#FAF8F0]/60 p-3.5 hover:border-[#166534]/40 transition-colors flex flex-col justify-between"
                >
                  <div className="flex items-start justify-between gap-2">
                    <span className="text-xs font-extrabold text-[#202B25]">{risk.label}</span>
                    <span className={`rounded-full border px-2 py-0.5 text-[10px] font-bold ${tierStyle}`}>
                      {risk.risk_tier}
                    </span>
                  </div>
                  <div className="mt-2.5">
                    <p className="text-lg font-extrabold text-[#176B38] font-display">
                      {risk.risk_percentage}%
                    </p>
                    <p className="text-[10px] text-[#617268]">
                      {risk.probability_source === 'bayesian_posterior_experimental'
                        ? 'ML + Blood Evidence'
                        : 'ML Baseline'}
                    </p>
                  </div>
                </Link>
              );
            })}
          </div>
        ) : (
          <div className="rounded-2xl bg-[#FAF8F0] border border-dashed border-[#176B38]/25 p-6 text-center text-xs text-[#617268]">
            Run your first <Link to="/deficiency-analysis" className="font-bold text-[#166534] underline">Deficiency Analysis</Link> to inspect all 10 micronutrient risk scores here.
          </div>
        )}
      </section>

      {/* C. Daily Macros + Multi-Day Intake Trends (7 / 30 / 90 days) */}
      <section className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-5">
          {hasEntries ? (
            <MacroDistributionChart data={macroDistributionData} />
          ) : (
            <NutrientIntakeChart data={barChartData} />
          )}
        </div>

        <div className="lg:col-span-7 card-floating rounded-3xl p-6 border border-[#176B38]/10 bg-white flex flex-col justify-between">
          <div>
            <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
              <div>
                <h3 className="text-base font-extrabold text-[#202B25] font-display flex items-center gap-2">
                  <LineChartIcon className="h-4.5 w-4.5 text-[#176B38]" />
                  <span>Nutrient Intake Trends ({trendDays} Days)</span>
                </h3>
                <p className="text-xs text-[#617268] mt-0.5">
                  Logged days only ({intakeTrends?.logged_days_count ?? 0}/{trendDays} days recorded) • Unlogged days stay blank
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <select
                  value={trendMetric}
                  onChange={(e) => setTrendMetric(e.target.value)}
                  className="rounded-xl border border-slate-200 bg-[#F8FAF7] px-2.5 py-1.5 text-xs font-semibold text-[#1E293B]"
                  aria-label="Select nutrient trend metric"
                >
                  {TREND_METRIC_OPTIONS.map((opt) => (
                    <option key={opt.key} value={opt.key}>
                      {opt.label}
                    </option>
                  ))}
                </select>

                {[7, 30, 90].map((dOpt) => (
                  <button
                    key={dOpt}
                    type="button"
                    onClick={() => setTrendDays(dOpt)}
                    className={`rounded-xl px-2.5 py-1.5 text-xs font-bold cursor-pointer transition-colors ${
                      trendDays === dOpt
                        ? 'bg-[#166534] text-white'
                        : 'bg-[#F8FAF7] text-[#4D5E54] hover:bg-[#DCFCE7]'
                    }`}
                  >
                    {dOpt}d
                  </button>
                ))}
              </div>
            </div>

            {isOverviewLoading ? (
              <div className="h-60 flex items-center justify-center text-xs text-[#617268]">
                <Loader2 className="h-5 w-5 animate-spin text-[#166534] mr-2" />
                Loading trend window...
              </div>
            ) : (intakeTrends?.logged_days_count ?? 0) === 0 ? (
              <div className="h-60 rounded-2xl bg-[#FAF8F0] border border-dashed border-[#176B38]/20 flex flex-col items-center justify-center text-center p-6">
                <p className="text-xs font-bold text-[#202B25]">Insufficient intake data for {trendDays}-day trend</p>
                <p className="text-[11px] text-[#617268] mt-1 max-w-sm">
                  No Food Diary logs found in this window. Log meals to see accurate calorie, protein, and micronutrient curves.
                </p>
              </div>
            ) : (
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height={250}>
                  <LineChart data={intakeTrends?.series || []} margin={{ top: 8, right: 12, left: -12, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="rgba(23, 107, 56, 0.08)" />
                    <XAxis
                      dataKey="date"
                      tickFormatter={(val) => String(val).slice(5)}
                      tick={{ fill: '#617268', fontSize: 11 }}
                      axisLine={false}
                      tickLine={false}
                    />
                    <YAxis tick={{ fill: '#617268', fontSize: 11 }} axisLine={false} tickLine={false} />
                    <Tooltip content={<TrendTooltip />} />
                    <Line
                      type="monotone"
                      dataKey={trendMetric}
                      name={activeMetricMeta.label}
                      stroke="#166534"
                      strokeWidth={2.5}
                      dot={{ r: 3.5, fill: '#10B981' }}
                      connectNulls={false}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>
        </div>
      </section>

      {/* D & E. Interactive Food Diary Calendar Viewer + Active 7-Day Meal Plan Card */}
      <section className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-7 card-floating rounded-3xl p-6 sm:p-7 border border-[#176B38]/10 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h3 className="text-base font-extrabold text-[#202B25] font-display flex items-center gap-2">
                <Calendar className="h-4.5 w-4.5 text-[#176B38]" />
                <span>Food Diary Calendar View</span>
              </h3>
              <p className="text-xs text-[#617268] mt-0.5">
                Pick any date to inspect logged meals for that specific day
              </p>
            </div>
            <div className="flex items-center gap-2">
              <input
                type="date"
                value={selectedDate}
                max={todayIso}
                onChange={(e) => setSelectedDate(e.target.value || todayIso)}
                className="rounded-xl border border-[#176B38]/20 bg-[#FAF8F0] px-3 py-1.5 text-xs font-bold text-[#176B38]"
                aria-label="Select diary calendar date"
              />
              <Link
                to="/food-diary"
                className="inline-flex items-center gap-1 rounded-xl bg-[#FAF8F0] border border-[#176B38]/15 px-3 py-1.5 text-xs font-bold text-[#176B38] hover:bg-[#DDF5D9]/70"
              >
                <span>Open Diary</span>
                <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </div>
          </div>

          {/* 14-day quick interactive date strip */}
          {recentCalendarStrip.length > 0 && (
            <div className="grid grid-cols-7 gap-1.5">
              {recentCalendarStrip.map((cd) => {
                const isSel = cd.date === selectedDate;
                return (
                  <button
                    key={cd.date}
                    type="button"
                    onClick={() => setSelectedDate(cd.date)}
                    className={`rounded-xl p-2 text-center border text-[10px] transition-colors cursor-pointer ${
                      isSel
                        ? 'bg-[#166534] text-white border-[#166534]'
                        : cd.has_logs
                        ? 'bg-[#DDF5D9]/70 text-[#176B38] border-[#176B38]/20 hover:bg-[#DDF5D9]'
                        : 'bg-[#FAF8F0] text-slate-500 border-slate-200 hover:border-slate-300'
                    }`}
                  >
                    <div className="font-extrabold">{cd.date.slice(5)}</div>
                    <div className="mt-0.5 truncate">
                      {cd.has_logs ? `${cd.calories ?? 0} cal` : 'Empty'}
                    </div>
                  </button>
                );
              })}
            </div>
          )}

          {isLoading ? (
            <div className="py-10 text-center">
              <Loader2 className="h-6 w-6 animate-spin text-[#166534] mx-auto mb-2" />
              <p className="text-xs text-[#617268]">Loading diary records...</p>
            </div>
          ) : !hasEntries ? (
            <div className="rounded-2xl bg-[#FAF8F0]/90 border border-dashed border-[#176B38]/25 p-6 text-center">
              <UtensilsCrossed className="h-6 w-6 text-[#176B38] mx-auto mb-2" />
              <h4 className="text-xs font-extrabold text-[#202B25]">No meals logged on {selectedDate}</h4>
              <Link
                to="/food-diary"
                className="mt-3 inline-flex items-center gap-1.5 rounded-xl bg-[#166534] text-white px-3.5 py-1.5 text-xs font-semibold"
              >
                <Plus className="h-3.5 w-3.5" />
                Log Meal
              </Link>
            </div>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {meals.map((mealGroup) => {
                const MealIcon = MEAL_ICONS[mealGroup.meal] || Sun;
                const mealCalories = mealGroup.items.reduce((sum, f) => sum + Number(f.calories || 0), 0);
                return (
                  <div key={mealGroup.id} className="rounded-2xl bg-[#FAF8F0]/85 border border-[#176B38]/10 p-3.5">
                    <div className="flex items-center justify-between gap-2 pb-2 border-b border-[#176B38]/10">
                      <div className="flex items-center gap-2">
                        <MealIcon className="h-4 w-4 text-[#176B38]" />
                        <h4 className="text-xs font-extrabold text-[#202B25]">{mealGroup.meal}</h4>
                      </div>
                      <span className="text-[11px] font-bold text-[#176B38]">{mealCalories} kcal</span>
                    </div>
                    <ul className="mt-2 space-y-1">
                      {mealGroup.items.map((food) => (
                        <li key={food.id} className="flex justify-between text-[11px] text-[#4D5E54]">
                          <span className="truncate pr-2">{food.food_name || food.name}</span>
                          <span className="font-semibold shrink-0">{food.calories} kcal</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {/* E. Active 7-Day Meal Plan & Health Records Summary */}
        <div className="lg:col-span-5 card-floating rounded-3xl p-6 sm:p-7 border border-[#176B38]/10 flex flex-col justify-between space-y-4">
          <div className="space-y-4">
            <div className="flex items-center justify-between gap-2">
              <div>
                <h3 className="text-base font-extrabold text-[#202B25] font-display flex items-center gap-2">
                  <CalendarDays className="h-4.5 w-4.5 text-[#176B38]" />
                  <span>7-Day Meal Plan Viewer</span>
                </h3>
                <p className="text-xs text-[#617268] mt-0.5">Active dietary schedule &amp; adherence</p>
              </div>
              <Link
                to="/diet-plan"
                className="text-xs font-bold text-[#176B38] hover:text-[#10B981] inline-flex items-center gap-1"
              >
                <span>Open Planner</span>
                <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </div>

            {mealPlanOverview && !mealPlanOverview.schema_ready ? (
              <div className="rounded-2xl bg-amber-50 border border-amber-200 p-4 text-xs text-amber-900">
                Execute `Backend/ml_engine/weeks5_6_schema_additive.sql` in Supabase to enable persistent 7-Day Meal Plans.
              </div>
            ) : mealPlanOverview?.plan ? (
              <div className="space-y-3">
                <div className="rounded-2xl bg-[#FAF8F0] border border-[#176B38]/15 p-4">
                  <p className="text-xs font-extrabold text-[#202B25]">{mealPlanOverview.plan.plan_title}</p>
                  <p className="text-[11px] text-[#617268] mt-0.5">
                    {mealPlanOverview.plan.start_date} → {mealPlanOverview.plan.end_date}
                  </p>
                  <div className="mt-3">
                    <div className="flex justify-between text-xs font-bold text-[#176B38] mb-1">
                      <span>Plan Adherence</span>
                      <span>
                        {mealPlanOverview.plan.adherence?.adherence_percentage ?? 0}% (
                        {mealPlanOverview.plan.adherence?.completed_meals ?? 0}/
                        {mealPlanOverview.plan.adherence?.total_scheduled_meals ?? 35})
                      </span>
                    </div>
                    <ProgressBar
                      value={mealPlanOverview.plan.adherence?.completed_meals ?? 0}
                      max={mealPlanOverview.plan.adherence?.total_scheduled_meals ?? 35}
                      color="forest"
                      height="h-2"
                    />
                  </div>
                </div>

                {mealPlanOverview.plan.days?.[0]?.meals?.length > 0 && (
                  <div className="space-y-1.5">
                    <p className="text-[11px] font-bold uppercase text-[#617268]">Day 1 Scheduled Preview</p>
                    {mealPlanOverview.plan.days[0].meals.slice(0, 3).map((m) => (
                      <div key={m.id || m.meal_slot} className="rounded-xl bg-[#F8FAF7] border border-slate-200/70 px-3 py-2 flex items-center justify-between text-xs">
                        <span className="font-semibold text-[#1E293B] truncate pr-2">
                          <span className="text-[#166534] font-bold">{m.meal_slot}:</span> {m.dish_name}
                        </span>
                        <span className="text-[11px] text-[#64748B] capitalize shrink-0">{m.adherence_status}</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ) : (
              <div className="rounded-2xl bg-[#FAF8F0] border border-dashed border-[#176B38]/25 p-5 text-center">
                <p className="text-xs font-bold text-[#202B25]">No active 7-day meal plan yet</p>
                <Link
                  to="/diet-plan"
                  className="mt-3 inline-flex items-center gap-1.5 rounded-xl bg-[#166534] text-white px-3.5 py-1.5 text-xs font-semibold"
                >
                  Build Meal Plan
                </Link>
              </div>
            )}

            <div className="grid grid-cols-2 gap-3 text-center pt-1">
              <Link to="/blood-reports" className="rounded-xl bg-[#FAF8F0] p-3 border border-[#176B38]/10">
                <p className="text-[11px] font-bold uppercase text-[#617268]">Blood Reports</p>
                <p className="text-lg font-extrabold text-[#176B38] font-display mt-0.5">
                  {activeData?.reports_count ?? 0}
                </p>
              </Link>
              <Link to="/symptom-assessment" className="rounded-xl bg-[#FAF8F0] p-3 border border-[#176B38]/10">
                <p className="text-[11px] font-bold uppercase text-[#617268]">Assessments</p>
                <p className="text-lg font-extrabold text-[#176B38] font-display mt-0.5">
                  {activeData?.assessments_count ?? 0}
                </p>
              </Link>
            </div>
          </div>
        </div>
      </section>

      {/* F. LONGITUDINAL PROGRESS TRACKER (#progress) */}
      <section id="progress" className="card-floating rounded-3xl p-6 sm:p-7 border border-[#176B38]/10 bg-white space-y-5">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
          <div>
            <h3 className="text-base font-extrabold text-[#202B25] font-display flex items-center gap-2">
              <Flag className="h-4.5 w-4.5 text-[#176B38]" />
              <span>Longitudinal Progress Tracker (Baseline &amp; 4 / 8 / 12-Week Milestones)</span>
            </h3>
            <p className="text-xs text-[#617268] mt-0.5">
              Compares baseline vs follow-up deficiency scores, confirmed blood biomarkers, and real meal plan adherence
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={handleCaptureBaseline}
              disabled={isSavingBaseline || (progressSummary?.has_baseline ?? false)}
              className="inline-flex items-center gap-1.5 rounded-xl bg-[#166534] hover:bg-[#14532D] disabled:opacity-50 text-white px-3.5 py-2 text-xs font-bold cursor-pointer"
            >
              {isSavingBaseline ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <CheckCircle2 className="h-3.5 w-3.5" />}
              <span>{progressSummary?.has_baseline ? 'Baseline Captured' : 'Capture Baseline'}</span>
            </button>

            <div className="inline-flex items-center gap-1.5 rounded-xl bg-[#F8FAF7] border border-slate-200 p-1">
              <select
                value={selectedMilestoneWeek}
                onChange={(e) => setSelectedMilestoneWeek(Number(e.target.value))}
                className="bg-transparent px-2 py-1 text-xs font-bold text-[#1E293B]"
                aria-label="Select milestone week"
              >
                <option value={4}>Week 4</option>
                <option value={8}>Week 8</option>
                <option value={12}>Week 12</option>
              </select>
              <button
                type="button"
                onClick={handleRecordMilestone}
                disabled={isSavingMilestone}
                className="rounded-lg bg-[#10B981] hover:bg-[#059669] text-white px-3 py-1.5 text-xs font-bold cursor-pointer disabled:opacity-50"
              >
                {isSavingMilestone ? 'Saving...' : 'Record Milestone'}
              </button>
            </div>
          </div>
        </div>

        {progressOverview && !progressOverview.schema_ready ? (
          <div className="rounded-2xl bg-amber-50 border border-amber-200 p-4 flex items-start gap-2.5 text-xs text-amber-900">
            <AlertTriangle className="h-4 w-4 text-amber-600 shrink-0 mt-0.5" />
            <span>
              Execute <code className="font-mono font-bold">Backend/ml_engine/weeks5_6_schema_additive.sql</code> in Supabase SQL Editor to enable baseline and 4/8/12-week progress persistence.
            </span>
          </div>
        ) : (
          <>
            {progressSummary?.reliability_warnings?.length > 0 && (
              <div className="rounded-2xl bg-amber-50 border border-amber-200 p-3.5 space-y-1">
                {progressSummary.reliability_warnings.map((w, idx) => (
                  <p key={idx} className="text-xs text-amber-900 flex items-start gap-2">
                    <AlertTriangle className="h-3.5 w-3.5 text-amber-600 shrink-0 mt-0.5" />
                    <span>{w}</span>
                  </p>
                ))}
              </div>
            )}

            {/* 4 Milestone Checkpoint Cards */}
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
              {(progressSummary?.milestones || [
                { milestone_week: 0, label: 'Baseline', status: 'pending' },
                { milestone_week: 4, label: 'Week 4', status: 'Insufficient data' },
                { milestone_week: 8, label: 'Week 8', status: 'Insufficient data' },
                { milestone_week: 12, label: 'Week 12', status: 'Insufficient data' },
              ]).map((ms) => {
                const recorded = ms.status === 'recorded' && ms.snapshot;
                return (
                  <div
                    key={ms.milestone_week}
                    className={`rounded-2xl p-4 border ${
                      recorded ? 'bg-[#DDF5D9]/55 border-[#176B38]/25' : 'bg-[#FAF8F0] border-slate-200'
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-extrabold text-[#202B25]">{ms.label}</span>
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${
                          recorded ? 'bg-[#166534] text-white' : 'bg-slate-200 text-slate-600'
                        }`}
                      >
                        {recorded ? 'Recorded' : ms.status}
                      </span>
                    </div>
                    {recorded ? (
                      <div className="mt-2 text-[11px] text-[#4D5E54] space-y-0.5">
                        <p>Date: <strong className="text-[#1E293B]">{ms.snapshot.recorded_date}</strong></p>
                        <p>
                          Avg kcal (7d):{' '}
                          <strong className="text-[#176B38]">
                            {ms.snapshot.intake_averages?.avg_calories ?? 'Insufficient data'}
                          </strong>
                        </p>
                        <p>
                          Adherence:{' '}
                          <strong className="text-[#176B38]">
                            {ms.snapshot.adherence_metrics?.adherence_percentage !== null &&
                            ms.snapshot.adherence_metrics?.adherence_percentage !== undefined
                              ? `${ms.snapshot.adherence_metrics.adherence_percentage}%`
                              : 'Insufficient data'}
                          </strong>
                        </p>
                      </div>
                    ) : (
                      <p className="mt-2 text-[11px] text-[#64748B]">
                        {ms.milestone_week === 0
                          ? 'Click "Capture Baseline" when ready to begin tracking.'
                          : 'Insufficient data — capture after completing this milestone window.'}
                      </p>
                    )}
                  </div>
                );
              })}
            </div>

            {/* Comparisons Grid: Deficiency Deltas + Confirmed Blood Biomarkers */}
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              {/* Deficiency Score Changes */}
              <div className="rounded-2xl bg-[#FAF8F0]/80 border border-[#176B38]/10 p-4 space-y-3">
                <h4 className="text-xs font-extrabold text-[#202B25] uppercase tracking-wider">
                  Deficiency Risk Score Progression
                </h4>
                {progressSummary?.deficiency_comparison?.status === 'available' ? (
                  <div className="space-y-1.5 max-h-60 overflow-y-auto pr-1">
                    {progressSummary.deficiency_comparison.deltas.map((d) => (
                      <div key={d.nutrient_key} className="rounded-xl bg-white border border-slate-200/70 px-3 py-2 flex items-center justify-between text-xs">
                        <span className="font-bold text-[#1E293B]">{d.label}</span>
                        <div className="flex items-center gap-2">
                          <span className="text-[#64748B]">{d.baseline_risk_pct ?? '—'}% → {d.current_risk_pct ?? '—'}%</span>
                          {d.delta_pct !== null && (
                            <span
                              className={`inline-flex items-center gap-0.5 font-bold ${
                                d.delta_pct < 0 ? 'text-[#166534]' : d.delta_pct > 0 ? 'text-rose-700' : 'text-slate-600'
                              }`}
                            >
                              {d.delta_pct < 0 ? <TrendingDown className="h-3 w-3" /> : d.delta_pct > 0 ? <TrendingUp className="h-3 w-3" /> : null}
                              {d.delta_pct > 0 ? `+${d.delta_pct}%` : `${d.delta_pct}%`}
                            </span>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="text-xs text-[#64748B]">
                    {progressSummary?.deficiency_comparison?.message ||
                      'Insufficient data — capture a baseline and a follow-up analysis to compare risk scores.'}
                  </p>
                )}
              </div>

              {/* Confirmed Blood Report Changes */}
              <div className="rounded-2xl bg-[#FAF8F0]/80 border border-[#176B38]/10 p-4 space-y-3">
                <h4 className="text-xs font-extrabold text-[#202B25] uppercase tracking-wider flex items-center gap-1.5">
                  <FlaskConical className="h-3.5 w-3.5 text-[#176B38]" />
                  <span>Confirmed Blood Report Changes</span>
                </h4>
                {progressSummary?.biomarker_comparison?.status === 'available' ? (
                  <div className="space-y-1.5">
                    <p className="text-[11px] text-[#617268]">
                      Confirmed reports: {progressSummary.biomarker_comparison.baseline_report_date} →{' '}
                      {progressSummary.biomarker_comparison.latest_report_date}
                    </p>
                    {progressSummary.biomarker_comparison.markers.map((m) => (
                      <div key={m.biomarker} className="rounded-xl bg-white border border-slate-200/70 px-3 py-2 flex items-center justify-between text-xs">
                        <span className="font-bold capitalize text-[#1E293B]">{m.biomarker.replace('_', ' ')}</span>
                        <span className="text-[#4D5E54] font-semibold">
                          {m.baseline_value} → {m.latest_value} {m.unit || ''}
                        </span>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="text-xs text-[#64748B]">
                    {progressSummary?.biomarker_comparison?.message ||
                      'Insufficient data — at least two confirmed blood reports on separate dates are needed.'}
                  </p>
                )}
              </div>
            </div>
          </>
        )}
      </section>
    </div>
  );
}
