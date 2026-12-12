import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import {
  Sparkles,
  Utensils,
  CalendarDays,
  RefreshCw,
  CheckCircle2,
  SkipForward,
  RotateCcw,
  BookOpen,
  Search,
  AlertTriangle,
  Info,
  Loader2,
  ShieldCheck,
  ChefHat,
  X,
  Clock,
  ExternalLink,
  ArrowRight,
  Flame,
  Beef,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { mealPlansAPI, recipesAPI, recommendationsAPI } from '../services/api';
import { useToast } from '../components/Toast';
import { GENERAL_EDUCATIONAL_FOODS, NUTRITION_TIPS } from '../data/mockData';

function formatNutrientAmount(val, unit = '') {
  if (val === null || val === undefined) return 'Unavailable';
  return `${val}${unit ? ` ${unit}` : ''}`;
}

export default function Recommendations() {
  const { profile } = useAuth();
  const { showToast } = useToast();
  const location = useLocation();

  const [isLoading, setIsLoading] = useState(true);
  const [isGeneratingRecs, setIsGeneratingRecs] = useState(false);
  const [isGeneratingPlan, setIsGeneratingPlan] = useState(false);
  const [busyMealActionId, setBusyMealActionId] = useState(null);
  const [isRegeneratingDay, setIsRegeneratingDay] = useState(false);

  const [recData, setRecData] = useState(null);
  const [selectedNutrient, setSelectedNutrient] = useState('all');

  const [mealPlan, setMealPlan] = useState(null);
  const [selectedDay, setSelectedDay] = useState(1);
  const [schemaWarning, setSchemaWarning] = useState(null);

  // Recipe Modal & Search state
  const [activeRecipe, setActiveRecipe] = useState(null);
  const [recipeLoading, setRecipeLoading] = useState(false);
  const [recipeQuery, setRecipeQuery] = useState('');
  const [recipeSearchResults, setRecipeSearchResults] = useState(null);
  const [isSearchingRecipes, setIsSearchingRecipes] = useState(false);

  const loadInitialData = useCallback(async () => {
    setIsLoading(true);
    setSchemaWarning(null);
    const [latestRecRes, latestPlanRes] = await Promise.allSettled([
      recommendationsAPI.getLatest(),
      mealPlansAPI.getLatest(),
    ]);

    if (latestRecRes.status === 'fulfilled') {
      setRecData(latestRecRes.value?.data || null);
    } else if (latestRecRes.reason?.status === 503) {
      setSchemaWarning(latestRecRes.reason.message);
    }

    if (latestPlanRes.status === 'fulfilled') {
      setMealPlan(latestPlanRes.value?.data || null);
    } else if (latestPlanRes.reason?.status === 503) {
      setSchemaWarning(latestPlanRes.reason.message);
    }

    setIsLoading(false);
  }, []);

  useEffect(() => {
    loadInitialData();
  }, [loadInitialData]);

  useEffect(() => {
    if (location.hash === '#meal-plan') {
      const el = document.getElementById('meal-plan');
      if (el) {
        setTimeout(() => el.scrollIntoView({ behavior: 'smooth', block: 'start' }), 120);
      }
    }
  }, [location.hash, isLoading]);

  const handleGenerateRecommendations = async () => {
    setIsGeneratingRecs(true);
    setSchemaWarning(null);
    try {
      const res = await recommendationsAPI.generate({});
      setRecData(res?.data || null);
      setSelectedNutrient('all');
      showToast({
        title: 'Recommendations Updated',
        message: res?.data?.is_personalized
          ? 'Personalized deficiency-to-food recommendations saved safely for your profile.'
          : 'Profile-filtered food recommendations generated.',
        type: 'success',
      });
    } catch (err) {
      if (err?.status === 503) {
        setSchemaWarning(err.message);
      }
      showToast({
        title: 'Generation Issue',
        message: err?.message || 'Unable to generate food recommendations.',
        type: 'error',
      });
    } finally {
      setIsGeneratingRecs(false);
    }
  };

  const handleGenerateMealPlan = async () => {
    setIsGeneratingPlan(true);
    setSchemaWarning(null);
    try {
      const res = await mealPlansAPI.generate({
        recommendation_id: recData?.id || undefined,
      });
      setMealPlan(res?.data || null);
      setSelectedDay(1);
      showToast({
        title: '7-Day Meal Plan Ready',
        message: 'Generated 35 balanced meals aligned with your dietary preferences and allergies.',
        type: 'success',
      });
    } catch (err) {
      if (err?.status === 503) {
        setSchemaWarning(err.message);
      }
      showToast({
        title: 'Meal Planner Error',
        message: err?.message || 'Unable to generate 7-day meal plan.',
        type: 'error',
      });
    } finally {
      setIsGeneratingPlan(false);
    }
  };

  const handleReplaceMeal = async (mealItem) => {
    if (!mealPlan?.id) return;
    setBusyMealActionId(mealItem.id);
    try {
      const res = await mealPlansAPI.replaceMeal(mealPlan.id, {
        meal_item_id: mealItem.id,
      });
      setMealPlan(res?.data || mealPlan);
      showToast({
        title: 'Meal Swapped',
        message: `Replaced ${mealItem.meal_slot} on Day ${mealItem.day_number} while keeping all other meals intact.`,
        type: 'success',
      });
    } catch (err) {
      showToast({
        title: 'Cannot Replace Meal',
        message: err?.message || 'No alternative safe meal template is available.',
        type: 'error',
      });
    } finally {
      setBusyMealActionId(null);
    }
  };

  const handleMealAdherence = async (mealItem, newStatus) => {
    if (!mealPlan?.id) return;
    setBusyMealActionId(mealItem.id);
    try {
      const res = await mealPlansAPI.completeMeal(mealPlan.id, {
        meal_item_id: mealItem.id,
        status: newStatus,
      });
      setMealPlan(res?.data || mealPlan);
      showToast({
        title: newStatus === 'completed' ? 'Meal Marked Completed' : newStatus === 'skipped' ? 'Meal Marked Skipped' : 'Status Reset',
        message: `${mealItem.dish_name} marked as ${newStatus}.`,
        type: newStatus === 'completed' ? 'success' : 'info',
      });
    } catch (err) {
      showToast({
        title: 'Update Failed',
        message: err?.message || 'Could not update meal completion status.',
        type: 'error',
      });
    } finally {
      setBusyMealActionId(null);
    }
  };

  const handleRegenerateDay = async (dayNum) => {
    if (!mealPlan?.id) return;
    setIsRegeneratingDay(true);
    try {
      const res = await mealPlansAPI.regenerateDay(mealPlan.id, dayNum);
      setMealPlan(res?.data || mealPlan);
      showToast({
        title: `Day ${dayNum} Refreshed`,
        message: 'Updated all 5 meals for this day while keeping the rest of the week unchanged.',
        type: 'success',
      });
    } catch (err) {
      showToast({
        title: 'Regenerate Failed',
        message: err?.message || 'Could not regenerate day.',
        type: 'error',
      });
    } finally {
      setIsRegeneratingDay(false);
    }
  };

  const handleOpenRecipeModal = async (mealItem) => {
    setRecipeLoading(true);
    setActiveRecipe({
      title: mealItem.dish_name,
      ingredients: mealItem.ingredients || [],
      steps: mealItem.recipe_data?.steps || [],
      prep_time_minutes: mealItem.recipe_data?.prep_time_minutes,
      servings: mealItem.recipe_data?.servings || 1,
      source_label: mealItem.recipe_data?.source_label || 'Vitanex Nutrition Kitchen Guide',
      source_url: mealItem.recipe_data?.source_url,
    });
    try {
      const res = await recipesAPI.getDetails(mealItem.dish_name, false);
      if (res?.data && res.data.status !== 'no_match') {
        setActiveRecipe(res.data);
      }
    } catch {
      // Keep local recipe_data snapshot already embedded on the meal item
    } finally {
      setRecipeLoading(false);
    }
  };

  const handleSearchRecipes = async (e) => {
    e.preventDefault();
    setIsSearchingRecipes(true);
    try {
      const res = await recipesAPI.search(recipeQuery.trim(), true);
      setRecipeSearchResults(res?.data || null);
    } catch (err) {
      showToast({
        title: 'Recipe Lookup Issue',
        message: err?.message || 'Could not search recipes.',
        type: 'error',
      });
    } finally {
      setIsSearchingRecipes(false);
    }
  };

  const targetNutrients = useMemo(() => recData?.target_nutrients || [], [recData]);

  const displayedFoods = useMemo(() => {
    if (!recData) return [];
    if (selectedNutrient === 'all') {
      return recData.recommended_foods || [];
    }
    return recData.nutrient_food_map?.[selectedNutrient] || [];
  }, [recData, selectedNutrient]);

  const activeDayObj = useMemo(() => {
    if (!mealPlan?.days?.length) return null;
    return mealPlan.days.find((d) => Number(d.day_number) === Number(selectedDay)) || mealPlan.days[0];
  }, [mealPlan, selectedDay]);

  const dietaryPrefDisplay =
    recData?.dietary_constraints?.dietary_preference ||
    profile?.dietaryPreference ||
    profile?.dietary_preference ||
    'Not configured';
  const allergiesDisplay =
    recData?.dietary_constraints?.allergies?.length
      ? recData.dietary_constraints.allergies.join(', ')
      : profile?.allergies?.length
      ? profile.allergies.join(', ')
      : 'None recorded';

  return (
    <div className="space-y-7">
      {/* Header Banner */}
      <section className="card-floating rounded-3xl p-6 sm:p-7 border border-[#176B38]/10 bg-white">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-5">
          <div className="flex items-start gap-4">
            <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl bg-[#DCFCE7] text-[#166534] border border-[#166534]/15">
              <Sparkles className="h-6 w-6" />
            </div>
            <div>
              <div className="flex items-center gap-2 flex-wrap">
                <h2 className="text-xl font-extrabold text-[#1E293B] font-display">
                  Personalized Food &amp; 7-Day Diet Planner
                </h2>
                <span className="inline-flex items-center gap-1 rounded-full bg-[#DCFCE7] px-2.5 py-0.5 text-[11px] font-bold text-[#166534]">
                  <ShieldCheck className="h-3 w-3" />
                  Allergy &amp; Diet Enforced
                </span>
              </div>
              <p className="mt-1 text-xs sm:text-sm text-[#64748B] max-w-2xl leading-relaxed">
                Targeted ICMR-IFCT &amp; USDA whole foods and structured 7-day meal plans aligned with your
                saved deficiency analysis, dietary preference (<strong className="text-[#1E293B]">{dietaryPrefDisplay}</strong>),
                and allergies (<strong className="text-[#1E293B]">{allergiesDisplay}</strong>).
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-3 shrink-0">
            <button
              type="button"
              onClick={handleGenerateRecommendations}
              disabled={isGeneratingRecs}
              className="inline-flex items-center gap-2 rounded-xl bg-[#166534] hover:bg-[#14532D] disabled:opacity-60 text-white px-4 py-2.5 text-xs font-bold shadow-xs transition-colors cursor-pointer"
            >
              {isGeneratingRecs ? <Loader2 className="h-4 w-4 animate-spin" /> : <Utensils className="h-4 w-4" />}
              <span>{recData ? 'Refresh Food Guide' : 'Generate Recommendations'}</span>
            </button>

            <button
              type="button"
              onClick={handleGenerateMealPlan}
              disabled={isGeneratingPlan}
              className="inline-flex items-center gap-2 rounded-xl bg-[#10B981] hover:bg-[#059669] disabled:opacity-60 text-white px-4 py-2.5 text-xs font-bold shadow-xs transition-colors cursor-pointer"
            >
              {isGeneratingPlan ? <Loader2 className="h-4 w-4 animate-spin" /> : <CalendarDays className="h-4 w-4" />}
              <span>{mealPlan ? 'New 7-Day Plan' : 'Build 7-Day Meal Plan'}</span>
            </button>
          </div>
        </div>

        {schemaWarning && (
          <div className="mt-4 rounded-2xl bg-amber-50 border border-amber-200 px-4 py-3 flex items-start gap-3 text-xs text-amber-900">
            <AlertTriangle className="h-4 w-4 text-amber-600 shrink-0 mt-0.5" />
            <div>
              <p className="font-bold">Supabase Weeks 5–6 Schema Migration Pending</p>
              <p className="mt-0.5 text-amber-800">{schemaWarning}</p>
            </div>
          </div>
        )}
      </section>

      {isLoading ? (
        <div className="rounded-3xl bg-white p-12 border border-slate-200/70 text-center">
          <Loader2 className="h-7 w-7 animate-spin text-[#166534] mx-auto mb-3" />
          <p className="text-sm font-medium text-[#64748B]">Loading your recommendations and meal plans...</p>
        </div>
      ) : (
        <>
          {/* SECTION 1: DEFICIENCY-TO-FOOD RECOMMENDATIONS */}
          <section className="rounded-3xl bg-white p-6 border border-slate-200/70 shadow-sm space-y-5">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div>
                <h3 className="text-base font-extrabold text-[#1E293B] font-display flex items-center gap-2">
                  <span className="h-2.5 w-2.5 rounded-full bg-[#166534]" />
                  Deficiency-to-Food Recommendations
                </h3>
                <p className="text-xs text-[#64748B] mt-0.5">
                  {recData
                    ? recData.is_personalized
                      ? 'Matched to your latest ML / Bayesian deficiency risk profile'
                      : 'Profile-filtered reference foods (run Deficiency Analysis to personalize further)'
                    : 'Click "Generate Recommendations" to map your latest deficiency profile to verified safe foods.'}
                </p>
              </div>
              <Link
                to="/deficiency-analysis"
                className="inline-flex items-center gap-1.5 text-xs font-bold text-[#166534] hover:text-[#10B981]"
              >
                <span>Open Deficiency Analysis</span>
                <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </div>

            {recData ? (
              <>
                {recData.warnings?.length > 0 && (
                  <div className="rounded-2xl bg-[#F8FAF7] border border-[#166534]/15 p-3.5 space-y-1">
                    {recData.warnings.map((w, idx) => (
                      <p key={idx} className="text-xs text-[#4D5E54] flex items-start gap-2">
                        <Info className="h-3.5 w-3.5 text-[#166534] shrink-0 mt-0.5" />
                        <span>{w}</span>
                      </p>
                    ))}
                  </div>
                )}

                {/* Priority Nutrient Filter Pills */}
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setSelectedNutrient('all')}
                    className={`rounded-full px-3.5 py-1.5 text-xs font-bold transition-colors cursor-pointer ${
                      selectedNutrient === 'all'
                        ? 'bg-[#166534] text-white'
                        : 'bg-[#F8FAF7] text-[#4D5E54] hover:bg-[#DCFCE7]'
                    }`}
                  >
                    All Priority Nutrients ({recData.recommended_foods?.length || 0})
                  </button>
                  {targetNutrients.map((tn) => (
                    <button
                      key={tn.nutrient_key}
                      type="button"
                      onClick={() => setSelectedNutrient(tn.nutrient_key)}
                      className={`rounded-full px-3.5 py-1.5 text-xs font-bold transition-colors cursor-pointer inline-flex items-center gap-1.5 ${
                        selectedNutrient === tn.nutrient_key
                          ? 'bg-[#166534] text-white'
                          : 'bg-[#DCFCE7]/70 text-[#166534] hover:bg-[#DCFCE7]'
                      }`}
                    >
                      <span>{tn.label}</span>
                      {tn.risk_percentage !== null && tn.risk_percentage !== undefined && (
                        <span className="text-[10px] opacity-85">({tn.risk_percentage}%)</span>
                      )}
                    </button>
                  ))}
                </div>

                {/* Recommended Foods Grid */}
                {displayedFoods.length === 0 ? (
                  <div className="rounded-2xl bg-[#F8FAF7] border border-dashed border-slate-300 p-6 text-center text-xs text-[#64748B]">
                    No compatible whole foods remained for this nutrient after applying your strict dietary &amp; allergy exclusions.
                  </div>
                ) : (
                  <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
                    {displayedFoods.map((food) => (
                      <div
                        key={`${food.food_id}-${food.target_nutrient_key}`}
                        className="rounded-2xl bg-[#F8FAF7] border border-slate-200/80 p-4 flex flex-col justify-between hover:border-[#10B981]/50 transition-colors"
                      >
                        <div>
                          <div className="flex items-start justify-between gap-2">
                            <h4 className="text-sm font-extrabold text-[#1E293B]">{food.name}</h4>
                            <span className="shrink-0 rounded-full bg-[#DCFCE7] px-2.5 py-0.5 text-[10px] font-bold text-[#166534]">
                              {food.target_nutrient_label}
                            </span>
                          </div>
                          <p className="text-[11px] text-[#64748B] mt-0.5">
                            {food.category} • {food.serving_description}
                          </p>
                          <p className="mt-2.5 text-xs text-[#334155] leading-relaxed">{food.reason}</p>
                        </div>

                        <div className="mt-4 pt-3 border-t border-slate-200/70 flex items-center justify-between text-[11px]">
                          <span className="font-bold text-[#166534]">
                            {food.target_nutrient_label}:{' '}
                            {formatNutrientAmount(food.target_nutrient_per_serving, food.target_nutrient_unit)}
                          </span>
                          <span className="text-[#64748B] font-medium">
                            {formatNutrientAmount(food.calories_per_serving, 'kcal')} •{' '}
                            {formatNutrientAmount(food.protein_per_serving, 'g pro')}
                          </span>
                        </div>
                      </div>
                    ))}
                  </div>
                )}

                {/* Absorption & Pairing Tips */}
                {recData.pairing_tips?.length > 0 && (
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3 pt-2">
                    {recData.pairing_tips.slice(0, 4).map((tip) => (
                      <div
                        key={tip.nutrient_key}
                        className="rounded-2xl bg-white border border-[#166534]/15 p-3.5 text-xs"
                      >
                        <p className="font-bold text-[#166534]">{tip.label} Absorption Tip</p>
                        <p className="mt-1 text-[#475569] leading-relaxed">{tip.pairing_tip}</p>
                        {tip.caution_note && (
                          <p className="mt-1 text-[11px] text-amber-700 font-medium">{tip.caution_note}</p>
                        )}
                      </div>
                    ))}
                  </div>
                )}

                <p className="text-[11px] text-[#64748B] italic">{recData.disclaimer}</p>
              </>
            ) : (
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
                {GENERAL_EDUCATIONAL_FOODS.slice(0, 4).map((food) => (
                  <div key={food.id} className="rounded-2xl bg-[#F8FAF7] border border-slate-200/70 p-4">
                    <div className="text-2xl mb-2">{food.emoji}</div>
                    <h4 className="text-sm font-bold text-[#1E293B]">{food.name}</h4>
                    <p className="text-xs font-semibold text-[#10B981] mt-0.5">{food.highlight}</p>
                    <p className="text-xs text-[#64748B] mt-1">{food.benefit}</p>
                  </div>
                ))}
              </div>
            )}
          </section>

          {/* SECTION 2: PERSONALIZED 7-DAY MEAL PLANNER (#meal-plan) */}
          <section id="meal-plan" className="rounded-3xl bg-white p-6 border border-slate-200/70 shadow-sm space-y-5">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div>
                <h3 className="text-base font-extrabold text-[#1E293B] font-display flex items-center gap-2">
                  <CalendarDays className="h-4.5 w-4.5 text-[#166534]" />
                  <span>{mealPlan?.plan_title || 'Personalized 7-Day Meal Planner'}</span>
                </h3>
                <p className="text-xs text-[#64748B] mt-0.5">
                  {mealPlan
                    ? `${mealPlan.start_date} to ${mealPlan.end_date} • 5 daily meal slots computed strictly from verified ingredient weights`
                    : 'Build a complete 7-day × 5-meal plan honoring your dietary rules, allergies, and nutrient gaps.'}
                </p>
              </div>

              {mealPlan && (
                <div className="flex flex-wrap items-center gap-3">
                  <div className="rounded-2xl bg-[#DCFCE7]/80 border border-[#166534]/15 px-3.5 py-1.5 text-xs font-bold text-[#166534]">
                    Adherence: {mealPlan.adherence?.adherence_percentage ?? 0}% (
                    {mealPlan.adherence?.completed_meals ?? 0}/{mealPlan.adherence?.total_scheduled_meals ?? 35} completed
                    {mealPlan.adherence?.skipped_meals ? ` • ${mealPlan.adherence.skipped_meals} skipped` : ''})
                  </div>
                  {activeDayObj && (
                    <button
                      type="button"
                      onClick={() => handleRegenerateDay(activeDayObj.day_number)}
                      disabled={isRegeneratingDay}
                      className="inline-flex items-center gap-1.5 rounded-xl bg-[#F8FAF7] hover:bg-[#DCFCE7] border border-slate-200 px-3 py-1.5 text-xs font-bold text-[#166534] cursor-pointer disabled:opacity-60"
                    >
                      {isRegeneratingDay ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />}
                      <span>Refresh Day {activeDayObj.day_number}</span>
                    </button>
                  )}
                </div>
              )}
            </div>

            {mealPlan ? (
              <>
                {mealPlan.warnings?.length > 0 && (
                  <div className="rounded-2xl bg-[#F8FAF7] border border-amber-200/80 p-3.5 space-y-1">
                    {mealPlan.warnings.map((w, i) => (
                      <p key={i} className="text-xs text-amber-900 flex items-start gap-2">
                        <AlertTriangle className="h-3.5 w-3.5 text-amber-600 shrink-0 mt-0.5" />
                        <span>{w}</span>
                      </p>
                    ))}
                  </div>
                )}

                {/* Day Selector Tabs */}
                <div className="flex items-center gap-2 overflow-x-auto pb-1">
                  {mealPlan.days.map((day) => {
                    const dayAdh = mealPlan.adherence?.by_day?.find((b) => b.day_number === day.day_number);
                    const isActive = Number(selectedDay) === Number(day.day_number);
                    return (
                      <button
                        key={day.day_number}
                        type="button"
                        onClick={() => setSelectedDay(day.day_number)}
                        className={`shrink-0 rounded-2xl px-4 py-2 text-left border transition-all cursor-pointer ${
                          isActive
                            ? 'bg-[#166534] text-white border-[#166534] shadow-xs'
                            : 'bg-[#F8FAF7] text-[#1E293B] border-slate-200 hover:border-[#166534]/40'
                        }`}
                      >
                        <div className="text-xs font-extrabold">Day {day.day_number}</div>
                        <div className={`text-[10px] ${isActive ? 'text-emerald-100' : 'text-[#64748B]'}`}>
                          {day.scheduled_date} • {dayAdh?.completed ?? 0}/5 done
                        </div>
                      </button>
                    );
                  })}
                </div>

                {/* Selected Day Nutrient Summary Strip */}
                {activeDayObj && (
                  <>
                    <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-6 gap-3 rounded-2xl bg-[#F8FAF7] border border-[#166534]/10 p-4">
                      <div>
                        <p className="text-[10px] font-bold uppercase text-[#64748B]">Calories</p>
                        <p className="text-sm font-extrabold text-[#1E293B]">
                          {formatNutrientAmount(activeDayObj.daily_nutrition?.macros?.calories, 'kcal')}
                        </p>
                      </div>
                      <div>
                        <p className="text-[10px] font-bold uppercase text-[#64748B]">Protein</p>
                        <p className="text-sm font-extrabold text-[#166534]">
                          {formatNutrientAmount(activeDayObj.daily_nutrition?.macros?.protein, 'g')}
                        </p>
                      </div>
                      <div>
                        <p className="text-[10px] font-bold uppercase text-[#64748B]">Iron</p>
                        <p className="text-sm font-extrabold text-[#1E293B]">
                          {formatNutrientAmount(activeDayObj.daily_nutrition?.micronutrients?.iron?.amount, 'mg')}
                        </p>
                      </div>
                      <div>
                        <p className="text-[10px] font-bold uppercase text-[#64748B]">Calcium</p>
                        <p className="text-sm font-extrabold text-[#1E293B]">
                          {formatNutrientAmount(activeDayObj.daily_nutrition?.micronutrients?.calcium?.amount, 'mg')}
                        </p>
                      </div>
                      <div>
                        <p className="text-[10px] font-bold uppercase text-[#64748B]">Vitamin D</p>
                        <p className="text-sm font-extrabold text-[#1E293B]">
                          {formatNutrientAmount(activeDayObj.daily_nutrition?.micronutrients?.vitamin_d?.amount, 'mcg')}
                        </p>
                      </div>
                      <div>
                        <p className="text-[10px] font-bold uppercase text-[#64748B]">Vitamin B12</p>
                        <p className="text-sm font-extrabold text-[#1E293B]">
                          {formatNutrientAmount(activeDayObj.daily_nutrition?.micronutrients?.vitamin_b12?.amount, 'mcg')}
                        </p>
                      </div>
                    </div>

                    {/* 5 Meals List */}
                    <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                      {activeDayObj.meals.map((meal) => {
                        const isBusy = busyMealActionId === meal.id;
                        const statusBadge =
                          meal.adherence_status === 'completed'
                            ? 'bg-[#DCFCE7] text-[#166534] border-[#166534]/20'
                            : meal.adherence_status === 'skipped'
                            ? 'bg-amber-50 text-amber-800 border-amber-200'
                            : 'bg-slate-100 text-slate-600 border-slate-200';

                        return (
                          <div
                            key={meal.id || `${meal.day_number}-${meal.meal_slot}`}
                            className="rounded-2xl border border-slate-200/80 bg-white p-4 shadow-2xs flex flex-col justify-between gap-3"
                          >
                            <div>
                              <div className="flex items-center justify-between gap-2">
                                <span className="rounded-full bg-[#DCFCE7] px-2.5 py-0.5 text-[11px] font-bold text-[#166534]">
                                  {meal.meal_slot}
                                </span>
                                <span className={`rounded-full border px-2.5 py-0.5 text-[10px] font-bold capitalize ${statusBadge}`}>
                                  {meal.adherence_status || 'pending'}
                                </span>
                              </div>

                              <h4 className="mt-2.5 text-sm font-extrabold text-[#1E293B]">{meal.dish_name}</h4>

                              <div className="mt-2 flex flex-wrap items-center gap-3 text-xs text-[#475569]">
                                <span className="inline-flex items-center gap-1 font-semibold">
                                  <Flame className="h-3.5 w-3.5 text-[#166534]" />
                                  {formatNutrientAmount(meal.nutritional_totals?.calories, 'kcal')}
                                </span>
                                <span className="inline-flex items-center gap-1 font-semibold">
                                  <Beef className="h-3.5 w-3.5 text-[#10B981]" />
                                  {formatNutrientAmount(meal.nutritional_totals?.protein, 'g protein')}
                                </span>
                              </div>

                              <ul className="mt-3 space-y-1 text-[11px] text-[#64748B]">
                                {(meal.ingredients || []).map((ing, idx) => (
                                  <li key={idx} className="flex items-center justify-between">
                                    <span>• {ing.name}</span>
                                    <span className="font-semibold text-[#334155]">
                                      {ing.grams} {ing.unit}
                                    </span>
                                  </li>
                                ))}
                              </ul>
                            </div>

                            <div className="pt-3 border-t border-slate-100 flex flex-wrap items-center justify-between gap-2">
                              <div className="flex items-center gap-1.5">
                                <button
                                  type="button"
                                  onClick={() => handleOpenRecipeModal(meal)}
                                  className="inline-flex items-center gap-1 rounded-lg bg-[#F8FAF7] hover:bg-[#DCFCE7] border border-slate-200 px-2.5 py-1.5 text-[11px] font-bold text-[#166534] cursor-pointer"
                                >
                                  <BookOpen className="h-3.5 w-3.5" />
                                  <span>Recipe</span>
                                </button>
                                <button
                                  type="button"
                                  onClick={() => handleReplaceMeal(meal)}
                                  disabled={isBusy}
                                  className="inline-flex items-center gap-1 rounded-lg bg-[#F8FAF7] hover:bg-slate-100 border border-slate-200 px-2.5 py-1.5 text-[11px] font-bold text-[#334155] cursor-pointer disabled:opacity-50"
                                >
                                  {isBusy ? <Loader2 className="h-3 w-3 animate-spin" /> : <RefreshCw className="h-3 w-3" />}
                                  <span>Swap Meal</span>
                                </button>
                              </div>

                              <div className="flex items-center gap-1.5">
                                {meal.adherence_status !== 'completed' ? (
                                  <button
                                    type="button"
                                    onClick={() => handleMealAdherence(meal, 'completed')}
                                    disabled={isBusy}
                                    className="inline-flex items-center gap-1 rounded-lg bg-[#166534] hover:bg-[#14532D] text-white px-2.5 py-1.5 text-[11px] font-bold cursor-pointer disabled:opacity-50"
                                  >
                                    <CheckCircle2 className="h-3.5 w-3.5" />
                                    <span>Complete</span>
                                  </button>
                                ) : (
                                  <button
                                    type="button"
                                    onClick={() => handleMealAdherence(meal, 'pending')}
                                    disabled={isBusy}
                                    className="inline-flex items-center gap-1 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700 px-2.5 py-1.5 text-[11px] font-bold cursor-pointer"
                                  >
                                    <RotateCcw className="h-3 w-3" />
                                    <span>Undo</span>
                                  </button>
                                )}

                                {meal.adherence_status !== 'skipped' && (
                                  <button
                                    type="button"
                                    onClick={() => handleMealAdherence(meal, 'skipped')}
                                    disabled={isBusy}
                                    className="inline-flex items-center gap-1 rounded-lg bg-amber-50 hover:bg-amber-100 text-amber-800 border border-amber-200 px-2.5 py-1.5 text-[11px] font-bold cursor-pointer disabled:opacity-50"
                                  >
                                    <SkipForward className="h-3 w-3" />
                                    <span>Skip</span>
                                  </button>
                                )}
                              </div>
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </>
                )}
              </>
            ) : (
              <div className="rounded-2xl bg-[#F8FAF7] border border-dashed border-[#166534]/25 p-8 text-center">
                <CalendarDays className="h-8 w-8 text-[#166534] mx-auto mb-2" />
                <h4 className="text-sm font-extrabold text-[#1E293B]">No 7-Day Meal Plan Saved Yet</h4>
                <p className="text-xs text-[#64748B] mt-1 max-w-md mx-auto">
                  Click &quot;Build 7-Day Meal Plan&quot; above to schedule 35 safe meals tailored to your nutritional priorities and dietary constraints.
                </p>
              </div>
            )}
          </section>

          {/* SECTION 3: SAFE RECIPE FINDER & NUTRITION TIPS */}
          <section className="rounded-3xl bg-white p-6 border border-slate-200/70 shadow-sm space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div>
                <h3 className="text-base font-extrabold text-[#1E293B] font-display flex items-center gap-2">
                  <ChefHat className="h-4.5 w-4.5 text-[#166534]" />
                  <span>Safe Recipe Explorer</span>
                </h3>
                <p className="text-xs text-[#64748B] mt-0.5">
                  Search home-style Indian recipes &amp; open TheMealDB dishes automatically filtered against your allergies
                </p>
              </div>

              <form onSubmit={handleSearchRecipes} className="flex items-center gap-2">
                <div className="relative">
                  <Search className="h-3.5 w-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                  <input
                    type="text"
                    value={recipeQuery}
                    onChange={(e) => setRecipeQuery(e.target.value)}
                    placeholder="Search dish or nutrient (e.g. dal, iron)..."
                    className="rounded-xl border border-slate-200 bg-[#F8FAF7] pl-8 pr-3 py-2 text-xs text-[#1E293B] focus:outline-none focus:ring-2 focus:ring-[#10B981]/30 w-56 sm:w-64"
                  />
                </div>
                <button
                  type="submit"
                  disabled={isSearchingRecipes}
                  className="rounded-xl bg-[#166534] hover:bg-[#14532D] text-white px-3.5 py-2 text-xs font-bold cursor-pointer disabled:opacity-60"
                >
                  {isSearchingRecipes ? 'Searching...' : 'Find Recipes'}
                </button>
              </form>
            </div>

            {recipeSearchResults && (
              <div className="space-y-3">
                {recipeSearchResults.external_note && (
                  <p className="text-[11px] text-amber-700">{recipeSearchResults.external_note}</p>
                )}
                {recipeSearchResults.recipes?.length === 0 ? (
                  <p className="text-xs text-[#64748B]">No diet- and allergy-safe recipes matched that query.</p>
                ) : (
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                    {recipeSearchResults.recipes.slice(0, 6).map((rec) => (
                      <div key={rec.recipe_id} className="rounded-2xl bg-[#F8FAF7] border border-slate-200/80 p-3.5 flex flex-col justify-between">
                        <div>
                          <span className="text-[10px] font-bold text-[#166534] bg-[#DCFCE7] px-2 py-0.5 rounded-full">
                            {rec.source_label}
                          </span>
                          <h4 className="mt-2 text-xs font-extrabold text-[#1E293B]">{rec.title}</h4>
                          <p className="mt-1 text-[11px] text-[#64748B]">
                            {rec.ingredients?.length || 0} ingredients • {rec.steps?.length || 0} steps
                          </p>
                        </div>
                        <button
                          type="button"
                          onClick={() => setActiveRecipe(rec)}
                          className="mt-3 text-left text-xs font-bold text-[#166534] hover:text-[#10B981] cursor-pointer"
                        >
                          View Preparation Steps →
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-2">
              {NUTRITION_TIPS.slice(0, 2).map((tip, idx) => (
                <div key={tip.id} className="rounded-2xl bg-[#F8FAF7] border border-slate-200/60 p-3.5 flex items-start gap-3">
                  <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-[#166534] text-white text-xs font-bold">
                    {idx + 1}
                  </span>
                  <div>
                    <h4 className="text-xs font-bold text-[#1E293B]">{tip.title}</h4>
                    <p className="mt-0.5 text-[11px] text-[#64748B] leading-relaxed">{tip.description}</p>
                  </div>
                </div>
              ))}
            </div>
          </section>
        </>
      )}

      {/* Recipe Details Modal */}
      {activeRecipe && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 backdrop-blur-xs p-4"
          role="dialog"
          aria-modal="true"
        >
          <div className="bg-white rounded-3xl max-w-xl w-full max-h-[85vh] overflow-y-auto border border-slate-200 shadow-2xl p-6 space-y-4">
            <div className="flex items-start justify-between gap-3">
              <div>
                <span className="inline-flex items-center gap-1 rounded-full bg-[#DCFCE7] px-2.5 py-0.5 text-[11px] font-bold text-[#166534]">
                  {activeRecipe.source_label || 'Recipe Guide'}
                </span>
                <h3 className="mt-2 text-lg font-extrabold text-[#1E293B] font-display">{activeRecipe.title}</h3>
                <div className="mt-1 flex items-center gap-3 text-xs text-[#64748B]">
                  {activeRecipe.prep_time_minutes && (
                    <span className="inline-flex items-center gap-1">
                      <Clock className="h-3.5 w-3.5 text-[#166534]" />
                      {activeRecipe.prep_time_minutes} min
                    </span>
                  )}
                  <span>Servings: {activeRecipe.servings || 1}</span>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setActiveRecipe(null)}
                className="rounded-xl p-1.5 text-slate-400 hover:text-slate-700 hover:bg-slate-100 cursor-pointer"
                aria-label="Close recipe modal"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            {recipeLoading && (
              <div className="flex items-center gap-2 text-xs text-[#166534]">
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                <span>Refreshing verified preparation steps...</span>
              </div>
            )}

            <div>
              <h4 className="text-xs font-extrabold uppercase tracking-wider text-[#64748B] mb-2">Ingredients</h4>
              <ul className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                {(activeRecipe.ingredients || []).map((ing, i) => (
                  <li key={i} className="rounded-xl bg-[#F8FAF7] border border-slate-200/70 px-3 py-2 text-xs flex justify-between gap-2">
                    <span className="font-medium text-[#1E293B]">{ing.name}</span>
                    <span className="font-bold text-[#166534]">
                      {ing.measure || (ing.grams ? `${ing.grams} ${ing.unit || 'g'}` : `${ing.quantity || ''} ${ing.unit || ''}`)}
                    </span>
                  </li>
                ))}
              </ul>
            </div>

            <div>
              <h4 className="text-xs font-extrabold uppercase tracking-wider text-[#64748B] mb-2">Preparation Steps</h4>
              {activeRecipe.steps?.length ? (
                <ol className="space-y-2">
                  {activeRecipe.steps.map((step, i) => (
                    <li key={i} className="flex items-start gap-2.5 text-xs text-[#334155] leading-relaxed">
                      <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-[#166534] text-white text-[10px] font-bold">
                        {i + 1}
                      </span>
                      <span>{step}</span>
                    </li>
                  ))}
                </ol>
              ) : (
                <p className="text-xs text-[#64748B]">Preparation steps unavailable for this dish.</p>
              )}
            </div>

            {activeRecipe.source_url && (
              <div className="pt-2 border-t border-slate-100">
                <a
                  href={activeRecipe.source_url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1.5 text-xs font-bold text-[#166534] hover:text-[#10B981]"
                >
                  <span>View Original Attribution Source</span>
                  <ExternalLink className="h-3.5 w-3.5" />
                </a>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
