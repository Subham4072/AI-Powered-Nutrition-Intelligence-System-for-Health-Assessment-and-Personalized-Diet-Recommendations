import React, { useEffect, useState, useMemo } from 'react';
import { Link } from 'react-router-dom';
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
} from 'lucide-react';
import StatCard from '../components/StatCard';
import ProgressBar from '../components/ProgressBar';
import { NutrientIntakeChart, MacroDistributionChart } from '../components/NutritionChart';
import { useAuth } from '../context/AuthContext';
import { useNutritionCache } from '../context/NutritionCacheContext';
import { getLocalDateIso } from '../utils/dateUtils';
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
  'Evening Snack': Coffee,
  Dinner: Moon,
};

function getGreeting() {
  const hour = new Date().getHours();
  if (hour < 12) return 'Good Morning';
  if (hour < 17) return 'Good Afternoon';
  return 'Good Evening';
}

export default function Dashboard() {
  const { user, profile } = useAuth();
  const { fetchDashboardSummary, getCachedDashboard } = useNutritionCache();
  const todayIso = getLocalDateIso();
  const cachedSummary = getCachedDashboard(todayIso);
  const [summary, setSummary] = useState(cachedSummary);
  const [isLoading, setIsLoading] = useState(!cachedSummary);

  useEffect(() => {
    let active = true;
    if (!cachedSummary) setIsLoading(true);

    fetchDashboardSummary(todayIso)
      .then((data) => {
        if (active) {
          setSummary(data || null);
        }
      })
      .catch(() => {
        if (active && !cachedSummary) setSummary(null);
      })
      .finally(() => {
        if (active) setIsLoading(false);
      });

    return () => {
      active = false;
    };
  }, [todayIso, fetchDashboardSummary, cachedSummary]);

  const activeProfile = summary?.profile || profile || {};
  const displayName =
    activeProfile.full_name || activeProfile.name || user?.full_name || user?.email || 'Member';
  const displayAge = activeProfile.age ?? '—';
  const displayHeight = activeProfile.height ?? activeProfile.heightCm ?? '—';
  const displayWeight = activeProfile.weight ?? activeProfile.weightKg ?? '—';
  const displayDiet = activeProfile.dietary_preference || activeProfile.dietaryPreference || 'Not set';
  const displayGoal = activeProfile.health_goal || activeProfile.healthGoal || 'Set your health goal';

  const targets = summary?.targets || {
    calories: 2000,
    protein: 100,
    carbohydrates: 250,
    fat: 65,
  };

  const totals = summary?.totals || {
    calories: 0,
    protein: 0,
    carbohydrates: 0,
    fat: 0,
  };

  const meals = summary?.meals || [];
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
          ? `${Math.max(0, targets.calories - totals.calories)} kcal remaining today`
          : 'No meals logged today yet',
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
          : 'Start logging meals to track protein',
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
          ? `${Math.max(0, targets.carbohydrates - totals.carbohydrates)} g remaining today`
          : '0 g recorded today',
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
          ? `${Math.max(0, targets.fat - totals.fat)} g remaining today`
          : '0 g recorded today',
      },
    ];
  }, [totals, targets, hasEntries]);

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

  return (
    <div className="space-y-7">
      {/* Welcome Banner & Authenticated User Summary */}
      <section className="card-floating rounded-3xl p-6 sm:p-7 border border-[#176B38]/10 relative overflow-hidden">
        <div className="absolute top-0 right-0 w-72 h-72 opacity-5 pointer-events-none text-[#176B38]">
          <svg viewBox="0 0 100 100" fill="currentColor">
            <path d="M50 0 C70 30, 90 40, 100 70 C90 90, 70 100, 50 100 C30 100, 10 90, 0 70 C10 40, 30 30, 50 0 Z" />
          </svg>
        </div>

        <div className="flex flex-col lg:flex-row items-center justify-between gap-6 sm:gap-8 relative z-10">
          {/* Left: User Welcome & Metrics Cards */}
          <div className="flex-1 min-w-0 w-full">
            <div className="inline-flex items-center gap-2 rounded-full bg-[#DDF5D9] px-3.5 py-1 text-xs font-bold text-[#176B38] border border-[#176B38]/15 shadow-2xs">
              <Sparkles className="h-3.5 w-3.5" />
              <span>Goal: {displayGoal}</span>
            </div>

            <h2 className="mt-3 text-2xl sm:text-3xl font-extrabold tracking-tight text-[#202B25] font-display">
              {getGreeting()}, {displayName}! 🌱
            </h2>

            <p className="mt-1.5 text-sm text-[#4D5E54] max-w-xl leading-relaxed">
              {hasEntries
                ? "Here's your live nutritional overview based on today's logged meals."
                : 'Your nutrition journey starts here. Log your first meal or upload a blood report to build your personalized insights.'}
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

          {/* Right: Illustration */}
          <div className="relative shrink-0 flex items-center justify-center self-center lg:self-center pt-2 lg:pt-0">
            <div
              className="absolute inset-0 m-auto w-40 h-40 sm:w-48 sm:h-48 lg:w-56 lg:h-56 rounded-full bg-gradient-to-tr from-[#DDF5D9]/90 via-[#EAF2DF]/70 to-[#FAF8F0]/40 blur-xl -z-10"
              aria-hidden="true"
            />
            <div
              className="absolute -top-2 right-2 flex items-center justify-center h-7 w-7 rounded-full bg-[#DDF5D9] text-[#176B38] border border-[#176B38]/20 shadow-xs pointer-events-none"
              aria-hidden="true"
            >
              <Sparkles className="h-3.5 w-3.5" />
            </div>
            <div className="relative w-36 sm:w-44 md:w-48 lg:w-56 xl:w-60">
              <img
                src={nutritionCharacterImg}
                alt="Friendly nutrition character enjoying a nutritious bowl of fresh foods"
                className="w-full h-auto object-contain drop-shadow-[0_14px_28px_rgba(23,107,56,0.12)] select-none pointer-events-none transition-transform duration-300 hover:scale-105"
                loading="eager"
              />
            </div>
          </div>
        </div>
      </section>

      {/* A. Nutrition Overview Cards */}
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

      {/* B & C. Charts Row */}
      <section id="progress" className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-7">
          <NutrientIntakeChart data={barChartData} />
        </div>
        <div className="lg:col-span-5">
          {hasEntries ? (
            <MacroDistributionChart data={macroDistributionData} />
          ) : (
            <div className="card-floating rounded-3xl p-6 sm:p-7 border border-[#176B38]/10 h-full flex flex-col items-center justify-center text-center min-h-[300px]">
              <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-[#DDF5D9] text-[#176B38] mb-3">
                <Scale className="h-6 w-6" />
              </div>
              <h3 className="text-base font-extrabold text-[#202B25] font-display">
                Macronutrient Split
              </h3>
              <p className="mt-1.5 text-xs text-[#617268] max-w-xs leading-relaxed">
                No food entries recorded today yet. Once you log meals in Food Diary, your real
                caloric split will appear here.
              </p>
              <Link
                to="/food-diary"
                className="mt-4 inline-flex items-center gap-1.5 rounded-xl bg-[#166534] text-white px-4 py-2 text-xs font-semibold hover:bg-[#14532D] transition-colors"
              >
                <Plus className="h-3.5 w-3.5" />
                Add Food Entry
              </Link>
            </div>
          )}
        </div>
      </section>

      {/* D & E. Today's Food Diary + Daily Health Summary */}
      <section className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* D. Today's Food Diary */}
        <div className="lg:col-span-7 card-floating rounded-3xl p-6 sm:p-7 border border-[#176B38]/10">
          <div className="flex items-center justify-between gap-4 mb-5">
            <div>
              <h3 className="text-base font-extrabold text-[#202B25] font-display flex items-center gap-2">
                <span className="h-2 w-2 rounded-full bg-[#176B38]" />
                Today&apos;s Food Diary
              </h3>
              <p className="text-xs text-[#617268] mt-0.5">
                Logged meals and food items for today
              </p>
            </div>
            <Link
              to="/food-diary"
              className="inline-flex items-center gap-1.5 rounded-2xl bg-[#FAF8F0] border border-[#176B38]/15 px-3.5 py-1.5 text-xs font-bold text-[#176B38] hover:bg-[#DDF5D9]/70 transition-colors shadow-2xs"
            >
              <span>Full Diary</span>
              <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>

          {isLoading ? (
            <div className="py-12 text-center">
              <Loader2 className="h-6 w-6 animate-spin text-[#166534] mx-auto mb-2" />
              <p className="text-xs text-[#617268]">Loading your food diary...</p>
            </div>
          ) : !hasEntries ? (
            <div className="rounded-2xl bg-[#FAF8F0]/90 border border-dashed border-[#176B38]/25 p-8 text-center">
              <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-[#DDF5D9] text-[#176B38] mx-auto mb-3">
                <UtensilsCrossed className="h-6 w-6" />
              </div>
              <h4 className="text-sm font-extrabold text-[#202B25] font-display">
                Your nutrition journey starts here.
              </h4>
              <p className="text-xs text-[#617268] mt-1 max-w-sm mx-auto leading-relaxed">
                No meals recorded yet today. Add your breakfast, lunch, or snacks to track your
                daily calories and macronutrients.
              </p>
              <Link
                to="/food-diary"
                className="mt-4 inline-flex items-center gap-1.5 rounded-xl bg-[#166534] hover:bg-[#14532D] text-white px-4 py-2 text-xs font-semibold transition-colors"
              >
                <Plus className="h-3.5 w-3.5" />
                Log First Meal
              </Link>
            </div>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              {meals.map((mealGroup) => {
                const MealIcon = MEAL_ICONS[mealGroup.meal] || Sun;
                const mealCalories = mealGroup.items.reduce((sum, f) => sum + Number(f.calories || 0), 0);

                return (
                  <div
                    key={mealGroup.id}
                    className="rounded-2xl bg-[#FAF8F0]/85 border border-[#176B38]/10 p-4 hover:border-[#176B38]/30 transition-all shadow-2xs"
                  >
                    <div className="flex items-center justify-between gap-2 pb-2.5 border-b border-[#176B38]/10">
                      <div className="flex items-center gap-2">
                        <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-[#DDF5D9] text-[#176B38] border border-[#176B38]/15">
                          <MealIcon className="h-4 w-4" />
                        </span>
                        <div>
                          <h4 className="text-sm font-extrabold text-[#202B25] font-display">
                            {mealGroup.meal}
                          </h4>
                          <span className="text-[11px] text-[#617268] font-medium">
                            {mealGroup.items.length} item{mealGroup.items.length === 1 ? '' : 's'}
                          </span>
                        </div>
                      </div>
                      <span className="text-xs font-bold text-[#176B38] bg-[#DDF5D9]/60 px-2 py-0.5 rounded-full border border-[#176B38]/10">
                        {mealCalories} kcal
                      </span>
                    </div>

                    <ul className="mt-3 space-y-1.5">
                      {mealGroup.items.map((food) => (
                        <li
                          key={food.id}
                          className="flex items-center justify-between text-xs text-[#4D5E54]"
                        >
                          <span className="flex items-center gap-2 font-medium text-[#202B25] truncate pr-2">
                            <span className="h-1.5 w-1.5 rounded-full bg-[#10B981] shrink-0" />
                            <span className="truncate">{food.food_name || food.name}</span>
                          </span>
                          <span className="text-[#617268] font-medium shrink-0">
                            {food.calories} kcal
                          </span>
                        </li>
                      ))}
                    </ul>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {/* E. Daily Health Summary */}
        <div className="lg:col-span-5 card-floating rounded-3xl p-6 sm:p-7 border border-[#176B38]/10 flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between gap-2 mb-5">
              <div>
                <h3 className="text-base font-extrabold text-[#202B25] font-display flex items-center gap-2">
                  <span className="h-2 w-2 rounded-full bg-[#10B981]" />
                  Daily Health Summary
                </h3>
                <p className="text-xs text-[#617268] mt-0.5">
                  Calculated directly from your saved records
                </p>
              </div>
              <span className="inline-flex items-center gap-1 rounded-full bg-[#DDF5D9] border border-[#176B38]/15 px-3 py-1 text-xs font-bold text-[#176B38]">
                <CheckCircle2 className="h-3.5 w-3.5" />
                {hasEntries ? 'Active Log' : 'Ready'}
              </span>
            </div>

            <div className="space-y-4">
              {/* Calorie Consumption */}
              <div className="rounded-2xl bg-[#FAF8F0]/85 p-4 border border-[#176B38]/10">
                <div className="flex items-center justify-between text-xs mb-2">
                  <span className="flex items-center gap-2 font-bold text-[#202B25]">
                    <Flame className="h-4 w-4 text-[#176B38]" />
                    Daily Calorie Consumption
                  </span>
                  <span className="font-extrabold text-[#176B38]">
                    {totals.calories.toLocaleString()} / {targets.calories.toLocaleString()} kcal
                  </span>
                </div>
                <ProgressBar value={totals.calories} max={targets.calories} color="forest" height="h-2" />
              </div>

              {/* Protein Progress */}
              <div className="rounded-2xl bg-[#FAF8F0]/85 p-4 border border-[#176B38]/10">
                <div className="flex items-center justify-between text-xs mb-2">
                  <span className="flex items-center gap-2 font-bold text-[#202B25]">
                    <Beef className="h-4 w-4 text-[#176B38]" />
                    Protein Progress
                  </span>
                  <span className="font-extrabold text-[#176B38]">
                    {totals.protein} / {targets.protein} g (
                    {targets.protein ? Math.round((totals.protein / targets.protein) * 100) : 0}%)
                  </span>
                </div>
                <ProgressBar value={totals.protein} max={targets.protein} color="emerald" height="h-2" />
              </div>

              {/* Saved Health Records Snapshot */}
              <div className="rounded-2xl bg-[#FAF8F0]/85 p-4 border border-[#176B38]/10 grid grid-cols-2 gap-3 text-center">
                <Link
                  to="/blood-reports"
                  className="rounded-xl bg-white p-3 border border-[#176B38]/10 hover:border-[#176B38]/30 transition-colors"
                >
                  <p className="text-[11px] font-bold uppercase text-[#617268]">Blood Reports</p>
                  <p className="text-lg font-extrabold text-[#176B38] font-display mt-0.5">
                    {summary?.reports_count ?? 0}
                  </p>
                </Link>
                <Link
                  to="/symptom-assessment"
                  className="rounded-xl bg-white p-3 border border-[#176B38]/10 hover:border-[#176B38]/30 transition-colors"
                >
                  <p className="text-[11px] font-bold uppercase text-[#617268]">Assessments</p>
                  <p className="text-lg font-extrabold text-[#176B38] font-display mt-0.5">
                    {summary?.assessments_count ?? 0}
                  </p>
                </Link>
              </div>

              {/* Profile Context Note */}
              <div className="rounded-2xl bg-[#DDF5D9]/60 p-4 border border-[#176B38]/20">
                <div className="flex items-start gap-3">
                  <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-2xl bg-white text-[#176B38] shadow-xs border border-[#176B38]/15">
                    <Scale className="h-5 w-5" />
                  </div>
                  <div>
                    <p className="text-xs font-extrabold text-[#176B38] font-display">
                      Target Reference ({displayGoal})
                    </p>
                    <p className="mt-1 text-xs text-[#4D5E54] leading-relaxed">
                      Daily macro targets are calculated transparently from your saved weight and goal.
                    </p>
                  </div>
                </div>
              </div>
            </div>
          </div>

          <div className="mt-5 pt-4 border-t border-[#176B38]/10 flex items-center justify-between text-xs">
            <span className="text-[#617268] font-medium">Educational nutrition guide</span>
            <Link
              to="/recommendations"
              className="font-bold text-[#176B38] hover:text-[#10B981] inline-flex items-center gap-1 transition-colors"
            >
              View Guide
              <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>
        </div>
      </section>
    </div>
  );
}
