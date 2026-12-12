import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  CalendarDays,
  RefreshCw,
  CheckCircle2,
  SkipForward,
  RotateCcw,
  BookOpen,
  Search,
  AlertTriangle,
  Loader2,
  ShieldCheck,
  ChefHat,
  X,
  Clock,
  ExternalLink,
  ArrowRight,
  Flame,
  Beef,
  Sparkles,
  SlidersHorizontal,
  ArrowLeftRight,
  CalendarCheck2,
  PowerOff,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { mealPlansAPI, recipesAPI } from '../services/api';
import { useToast } from '../components/Toast';
import { getLocalDateIso } from '../utils/dateUtils';
import ModalPortal from '../components/ModalPortal';
import {
  ChangeMealModal,
  EditIngredientsModal,
  formatNutrientAmount,
} from '../components/MealCustomizationModals';

function getBrowserTimezone() {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC';
  } catch {
    return 'UTC';
  }
}

export default function DietPlan() {
  const { profile } = useAuth();
  const { showToast } = useToast();
  const todayIso = getLocalDateIso();
  const userTimezone = useMemo(() => getBrowserTimezone(), []);

  const [isLoading, setIsLoading] = useState(true);
  const [isGeneratingPlan, setIsGeneratingPlan] = useState(false);
  const [busyMealActionId, setBusyMealActionId] = useState(null);
  const [isRegeneratingDay, setIsRegeneratingDay] = useState(false);

  const [mealPlan, setMealPlan] = useState(null);
  const [activePlan, setActivePlan] = useState(null);
  const [selectedDay, setSelectedDay] = useState(1);
  const [schemaWarning, setSchemaWarning] = useState(null);

  // Activation confirmation modal
  const [activateModalOpen, setActivateModalOpen] = useState(false);
  const [activationDateInput, setActivationDateInput] = useState(todayIso);
  const [isActivating, setIsActivating] = useState(false);
  const [isDeactivating, setIsDeactivating] = useState(false);

  // Recipe Modal & Search state
  const [activeRecipe, setActiveRecipe] = useState(null);
  const [recipeLoading, setRecipeLoading] = useState(false);
  const [recipeQuery, setRecipeQuery] = useState('');
  const [recipeSearchResults, setRecipeSearchResults] = useState(null);
  const [isSearchingRecipes, setIsSearchingRecipes] = useState(false);

  // Change Meal Modal state
  const [changeModalOpen, setChangeModalOpen] = useState(false);
  const [changeLoading, setChangeLoading] = useState(false);
  const [changeSaving, setChangeSaving] = useState(false);
  const [changeTargetMeal, setChangeTargetMeal] = useState(null);
  const [changePayload, setChangePayload] = useState(null);

  // Edit Ingredients Modal state
  const [editModalOpen, setEditModalOpen] = useState(false);
  const [editLoading, setEditLoading] = useState(false);
  const [editSaving, setEditSaving] = useState(false);
  const [editTargetMeal, setEditTargetMeal] = useState(null);
  const [compatibleIngredients, setCompatibleIngredients] = useState([]);

  const loadLatestPlan = useCallback(async () => {
    setIsLoading(true);
    setSchemaWarning(null);
    const [latestRes, activeRes] = await Promise.allSettled([
      mealPlansAPI.getLatest(),
      mealPlansAPI.getActive(todayIso, userTimezone),
    ]);

    if (latestRes.status === 'fulfilled') {
      const loaded = latestRes.value?.data || null;
      setMealPlan(loaded);
      if (loaded?.id) {
        try {
          const savedDay = Number(sessionStorage.getItem(`vitanex:dietplan:day:${loaded.id}`));
          if (savedDay >= 1 && savedDay <= 7) {
            setSelectedDay(savedDay);
          }
        } catch {
          // ignore
        }
      }
    } else if (latestRes.reason?.status === 503) {
      setSchemaWarning(latestRes.reason.message);
    }

    if (activeRes.status === 'fulfilled') {
      setActivePlan(activeRes.value?.data || null);
    } else if (activeRes.reason?.status === 503) {
      setSchemaWarning((prev) => prev || activeRes.reason.message);
    }

    setIsLoading(false);
  }, [todayIso, userTimezone]);

  useEffect(() => {
    loadLatestPlan();
  }, [loadLatestPlan]);

  const handleSelectDay = (dayNum) => {
    setSelectedDay(dayNum);
    if (mealPlan?.id) {
      try {
        sessionStorage.setItem(`vitanex:dietplan:day:${mealPlan.id}`, String(dayNum));
      } catch {
        // ignore
      }
    }
  };

  const handleGenerateMealPlan = async () => {
    setIsGeneratingPlan(true);
    setSchemaWarning(null);
    try {
      const res = await mealPlansAPI.generate({});
      const created = res?.data || null;
      setMealPlan(created);
      setSelectedDay(1);
      if (created?.id) {
        try {
          sessionStorage.setItem(`vitanex:dietplan:day:${created.id}`, '1');
        } catch {
          // ignore
        }
      }
      showToast({
        title: '7-Day Meal Plan Ready',
        message: 'Generated 35 balanced meals. Click "Apply This Plan to My Food Diary – 7 Days" when ready to activate.',
        type: 'success',
      });
    } catch (err) {
      if (err?.status === 503) setSchemaWarning(err.message);
      showToast({
        title: 'Meal Planner Error',
        message: err?.message || 'Unable to generate 7-day meal plan.',
        type: 'error',
      });
    } finally {
      setIsGeneratingPlan(false);
    }
  };

  const handleOpenActivateDialog = () => {
    if (!mealPlan?.id) return;
    if (activePlan?.id === mealPlan.id || mealPlan.is_active) {
      showToast({
        title: 'Already Active',
        message: 'This meal plan is already active in your Food Diary.',
        type: 'info',
      });
      return;
    }
    setActivationDateInput(todayIso);
    setActivateModalOpen(true);
  };

  const handleConfirmActivatePlan = async () => {
    if (!mealPlan?.id) return;
    setIsActivating(true);
    try {
      const willReplace = Boolean(activePlan && activePlan.id !== mealPlan.id);
      const res = await mealPlansAPI.activate(mealPlan.id, {
        activation_start_date: activationDateInput || todayIso,
        timezone: userTimezone,
        replace_existing: willReplace,
      });
      const actData = res?.data || {};
      if (actData.plan) {
        setActivePlan(actData.plan);
        setMealPlan(actData.plan);
      } else {
        await loadLatestPlan();
      }
      setActivateModalOpen(false);
      showToast({
        title: actData.already_active ? 'Already Active' : 'Plan Activated for Food Diary',
        message:
          actData.message ||
          'All 35 meals are now synchronized with your Food Diary on a 7-day recurring cycle.',
        type: actData.already_active ? 'info' : 'success',
      });
    } catch (err) {
      if (err?.status === 503) setSchemaWarning(err.message);
      showToast({
        title: 'Activation Failed',
        message:
          (typeof err?.detail === 'object' ? err.detail?.message : err?.message) ||
          'Could not activate meal plan.',
        type: 'error',
      });
    } finally {
      setIsActivating(false);
    }
  };

  const handleDeactivatePlan = async () => {
    if (!mealPlan?.id) return;
    setIsDeactivating(true);
    try {
      const res = await mealPlansAPI.deactivate(mealPlan.id);
      setActivePlan(null);
      if (res?.data) setMealPlan(res.data);
      showToast({
        title: 'Plan Deactivated',
        message: 'Recurring schedule paused cleanly. Your historical Food Diary entries remain preserved.',
        type: 'info',
      });
    } catch (err) {
      showToast({
        title: 'Deactivation Error',
        message: err?.message || 'Unable to deactivate meal plan.',
        type: 'error',
      });
    } finally {
      setIsDeactivating(false);
    }
  };

  const handleOpenChangeMealModal = async (mealItem) => {
    if (!mealPlan?.id) return;
    setChangeTargetMeal(mealItem);
    setChangePayload(null);
    setChangeModalOpen(true);
    setChangeLoading(true);
    try {
      const res = await mealPlansAPI.getAlternatives(mealPlan.id, mealItem.id);
      setChangePayload(res?.data || null);
    } catch (err) {
      showToast({
        title: 'Could Not Load Alternatives',
        message: err?.message || 'Unable to fetch compatible meal options.',
        type: 'error',
      });
      setChangeModalOpen(false);
    } finally {
      setChangeLoading(false);
    }
  };

  const handleConfirmMealReplacement = async (replacementTemplateId) => {
    if (!mealPlan?.id || !changeTargetMeal?.id || !replacementTemplateId) return;
    setChangeSaving(true);
    try {
      const res = await mealPlansAPI.replaceMeal(mealPlan.id, {
        meal_item_id: changeTargetMeal.id,
        replacement_template_id: replacementTemplateId,
      });
      setMealPlan(res?.data || mealPlan);
      setChangeModalOpen(false);
      showToast({
        title: 'Meal Replaced',
        message: `Updated ${changeTargetMeal.meal_slot} on Day ${changeTargetMeal.day_number}. All other meals and statuses remain unchanged.`,
        type: 'success',
      });
    } catch (err) {
      showToast({
        title: 'Replacement Failed',
        message: err?.message || 'Unable to replace meal.',
        type: 'error',
      });
    } finally {
      setChangeSaving(false);
    }
  };

  const handleOpenEditIngredientsModal = async (mealItem) => {
    if (!mealPlan?.id) return;
    setEditTargetMeal(mealItem);
    setCompatibleIngredients([]);
    setEditModalOpen(true);
    setEditLoading(true);
    try {
      const res = await mealPlansAPI.getAlternatives(mealPlan.id, mealItem.id);
      setCompatibleIngredients(res?.data?.compatible_ingredients || []);
    } catch (err) {
      showToast({
        title: 'Could Not Load Safe Ingredients',
        message: err?.message || 'Unable to load compatible nutrition reference foods.',
        type: 'error',
      });
      setEditModalOpen(false);
    } finally {
      setEditLoading(false);
    }
  };

  const handleSaveEditedIngredients = async ({ dish_name, ingredients }) => {
    if (!mealPlan?.id || !editTargetMeal?.id) return;
    setEditSaving(true);
    try {
      const res = await mealPlansAPI.updateMealIngredients(mealPlan.id, editTargetMeal.id, {
        dish_name,
        ingredients,
        preserve_completion_status: true,
      });
      if (res?.data?.meal_plan) {
        setMealPlan(res.data.meal_plan);
      }
      setEditModalOpen(false);
      showToast({
        title: 'Ingredients & Nutrition Updated',
        message: `Saved updated recipe for ${editTargetMeal.meal_slot} on Day ${editTargetMeal.day_number}.`,
        type: 'success',
      });
    } catch (err) {
      showToast({
        title: 'Update Failed',
        message: err?.message || 'Unable to update meal ingredients.',
        type: 'error',
      });
      throw err;
    } finally {
      setEditSaving(false);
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
        title:
          newStatus === 'completed'
            ? 'Meal Marked Completed'
            : newStatus === 'skipped'
            ? 'Meal Marked Skipped'
            : 'Status Reset',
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
      // Keep local snapshot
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

  const activeDayObj = useMemo(() => {
    if (!mealPlan?.days?.length) return null;
    return (
      mealPlan.days.find((d) => Number(d.day_number) === Number(selectedDay)) ||
      mealPlan.days[0]
    );
  }, [mealPlan, selectedDay]);

  const isCurrentPlanActive = Boolean(
    mealPlan?.id && (mealPlan.is_active || activePlan?.id === mealPlan.id)
  );
  const hasDifferentActivePlan = Boolean(activePlan?.id && mealPlan?.id && activePlan.id !== mealPlan.id);

  const dietaryPrefDisplay =
    mealPlan?.profile_snapshot?.dietary_preference ||
    profile?.dietaryPreference ||
    profile?.dietary_preference ||
    'Not configured';
  const allergiesDisplay = mealPlan?.profile_snapshot?.allergies?.length
    ? mealPlan.profile_snapshot.allergies.join(', ')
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
              <CalendarDays className="h-6 w-6" />
            </div>
            <div>
              <div className="flex items-center gap-2 flex-wrap">
                <h2 className="text-xl font-extrabold text-[#1E293B] font-display">
                  My Personalized 7-Day Diet Plan
                </h2>
                <span className="inline-flex items-center gap-1 rounded-full bg-[#DCFCE7] px-2.5 py-0.5 text-[11px] font-bold text-[#166534]">
                  <ShieldCheck className="h-3 w-3" />
                  Allergy &amp; Diet Enforced
                </span>
                {isCurrentPlanActive && (
                  <span className="inline-flex items-center gap-1 rounded-full bg-[#166534] px-2.5 py-0.5 text-[11px] font-bold text-white">
                    <CalendarCheck2 className="h-3 w-3" />
                    Active in Food Diary
                  </span>
                )}
              </div>
              <p className="mt-1 text-xs sm:text-sm text-[#64748B] max-w-2xl leading-relaxed">
                Generated using your saved nutritional analysis, dietary preference (
                <strong className="text-[#1E293B]">{dietaryPrefDisplay}</strong>), and allergies (
                <strong className="text-[#1E293B]">{allergiesDisplay}</strong>). Activate a plan
                to synchronize all 35 meals automatically into your Food Diary.
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-3 shrink-0">
            <Link
              to="/recommendations"
              className="inline-flex items-center gap-1.5 rounded-xl bg-[#F8FAF7] hover:bg-[#DCFCE7] border border-slate-200 text-[#166534] px-3.5 py-2.5 text-xs font-bold transition-colors"
            >
              <Sparkles className="h-4 w-4" />
              <span>Food Recommendations</span>
            </Link>

            <button
              type="button"
              onClick={handleGenerateMealPlan}
              disabled={isGeneratingPlan}
              className="inline-flex items-center gap-2 rounded-xl bg-[#10B981] hover:bg-[#059669] disabled:opacity-60 text-white px-4 py-2.5 text-xs font-bold shadow-xs transition-colors cursor-pointer"
            >
              {isGeneratingPlan ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <CalendarDays className="h-4 w-4" />
              )}
              <span>{mealPlan ? 'New 7-Day Plan' : 'Build 7-Day Meal Plan'}</span>
            </button>
          </div>
        </div>

        {/* Active Schedule Info Bar OR Apply Action Bar */}
        {mealPlan && (
          <div className="mt-5 pt-4 border-t border-slate-100 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            {isCurrentPlanActive ? (
              <div className="text-xs text-[#1E293B] flex flex-wrap items-center gap-x-4 gap-y-1">
                <span>
                  <strong className="text-[#166534]">Activation Date:</strong>{' '}
                  {activePlan?.activation_start_date || mealPlan.activation_start_date} ({userTimezone})
                </span>
                {activePlan?.schedule_context?.schedule_state === 'active' ? (
                  <span>
                    <strong className="text-[#166534]">Current Schedule:</strong> Cycle{' '}
                    {activePlan.schedule_context.cycle_number} • Day{' '}
                    {activePlan.schedule_context.active_day_number} • Next: Day{' '}
                    {activePlan.schedule_context.next_scheduled_day_number} (
                    {activePlan.schedule_context.next_scheduled_date})
                  </span>
                ) : activePlan?.schedule_context?.schedule_state === 'upcoming' ? (
                  <span>
                    <strong className="text-[#166534]">Starts in:</strong>{' '}
                    {activePlan.schedule_context.days_until_start} day(s) on{' '}
                    {activePlan.schedule_context.activation_start_date}
                  </span>
                ) : null}
              </div>
            ) : (
              <div className="text-xs text-[#64748B]">
                {hasDifferentActivePlan ? (
                  <span>
                    Currently active plan in Food Diary:{' '}
                    <strong className="text-[#1E293B]">{activePlan.plan_title}</strong> (started{' '}
                    {activePlan.activation_start_date}).
                  </span>
                ) : (
                  <span>
                    Activate this 7-day plan with one click to automatically schedule all 5 daily
                    meals in your Food Diary (repeats weekly until replaced).
                  </span>
                )}
              </div>
            )}

            <div className="flex flex-wrap items-center gap-2 shrink-0">
              {isCurrentPlanActive ? (
                <>
                  <Link
                    to="/food-diary"
                    className="inline-flex items-center gap-1.5 rounded-xl bg-[#DCFCE7] hover:bg-[#BBF7D0] text-[#166534] px-3.5 py-2 text-xs font-bold transition-colors"
                  >
                    <span>Open Food Diary</span>
                    <ArrowRight className="h-3.5 w-3.5" />
                  </Link>
                  <button
                    type="button"
                    onClick={handleDeactivatePlan}
                    disabled={isDeactivating}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-white hover:bg-slate-50 border border-slate-200 text-slate-700 px-3 py-2 text-xs font-bold cursor-pointer disabled:opacity-50"
                  >
                    {isDeactivating ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    ) : (
                      <PowerOff className="h-3.5 w-3.5" />
                    )}
                    <span>Deactivate</span>
                  </button>
                </>
              ) : (
                <button
                  type="button"
                  onClick={handleOpenActivateDialog}
                  className="inline-flex items-center gap-2 rounded-xl bg-[#166534] hover:bg-[#14532D] text-white px-4 py-2 text-xs font-bold shadow-sm transition-colors cursor-pointer"
                >
                  <CalendarCheck2 className="h-4 w-4" />
                  <span>
                    {hasDifferentActivePlan
                      ? 'Replace Active Plan & Apply – 7 Days'
                      : 'Apply This Plan to My Food Diary – 7 Days'}
                  </span>
                </button>
              )}
            </div>
          </div>
        )}

        {schemaWarning && (
          <div className="mt-4 rounded-2xl bg-amber-50 border border-amber-200 px-4 py-3 flex items-start gap-3 text-xs text-amber-900">
            <AlertTriangle className="h-4 w-4 text-amber-600 shrink-0 mt-0.5" />
            <div>
              <p className="font-bold">Supabase Migration Pending</p>
              <p className="mt-0.5 text-amber-800">{schemaWarning}</p>
            </div>
          </div>
        )}
      </section>

      {isLoading ? (
        <div className="rounded-3xl bg-white p-12 border border-slate-200/70 text-center">
          <Loader2 className="h-7 w-7 animate-spin text-[#166534] mx-auto mb-3" />
          <p className="text-sm font-medium text-[#64748B]">Loading your saved 7-day diet plan...</p>
        </div>
      ) : (
        <>
          {/* SECTION 1: PERSONALIZED 7-DAY MEAL PLANNER */}
          <section
            id="meal-plan"
            className="rounded-3xl bg-white p-6 border border-slate-200/70 shadow-sm space-y-5"
          >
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
                    Template Checklist: {mealPlan.adherence?.adherence_percentage ?? 0}% (
                    {mealPlan.adherence?.completed_meals ?? 0}/
                    {mealPlan.adherence?.total_scheduled_meals ?? 35})
                  </div>
                  {activeDayObj && (
                    <button
                      type="button"
                      onClick={() => handleRegenerateDay(activeDayObj.day_number)}
                      disabled={isRegeneratingDay}
                      className="inline-flex items-center gap-1.5 rounded-xl bg-[#F8FAF7] hover:bg-[#DCFCE7] border border-slate-200 px-3 py-1.5 text-xs font-bold text-[#166534] cursor-pointer disabled:opacity-60"
                    >
                      {isRegeneratingDay ? (
                        <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      ) : (
                        <RefreshCw className="h-3.5 w-3.5" />
                      )}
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
                    const dayAdh = mealPlan.adherence?.by_day?.find(
                      (b) => b.day_number === day.day_number
                    );
                    const isActive = Number(selectedDay) === Number(day.day_number);
                    return (
                      <button
                        key={day.day_number}
                        type="button"
                        onClick={() => handleSelectDay(day.day_number)}
                        className={`shrink-0 rounded-2xl px-4 py-2 text-left border transition-all cursor-pointer ${
                          isActive
                            ? 'bg-[#166534] text-white border-[#166534] shadow-xs'
                            : 'bg-[#F8FAF7] text-[#1E293B] border-slate-200 hover:border-[#166534]/40'
                        }`}
                      >
                        <div className="text-xs font-extrabold">Day {day.day_number}</div>
                        <div
                          className={`text-[10px] ${
                            isActive ? 'text-emerald-100' : 'text-[#64748B]'
                          }`}
                        >
                          {day.scheduled_date} • {dayAdh?.completed ?? 0}/5 done
                        </div>
                      </button>
                    );
                  })}
                </div>

                {/* Selected Day Full Nutrient Summary Strip */}
                {activeDayObj && (
                  <>
                    <div className="grid grid-cols-3 sm:grid-cols-5 lg:grid-cols-9 gap-3 rounded-2xl bg-[#F8FAF7] border border-[#166534]/10 p-4">
                      <div>
                        <p className="text-[10px] font-bold uppercase text-[#64748B]">Calories</p>
                        <p className="text-xs sm:text-sm font-extrabold text-[#1E293B]">
                          {formatNutrientAmount(
                            activeDayObj.daily_nutrition?.macros?.calories,
                            'kcal'
                          )}
                        </p>
                      </div>
                      <div>
                        <p className="text-[10px] font-bold uppercase text-[#64748B]">Protein</p>
                        <p className="text-xs sm:text-sm font-extrabold text-[#166534]">
                          {formatNutrientAmount(activeDayObj.daily_nutrition?.macros?.protein, 'g')}
                        </p>
                      </div>
                      <div>
                        <p className="text-[10px] font-bold uppercase text-[#64748B]">Carbs</p>
                        <p className="text-xs sm:text-sm font-extrabold text-[#1E293B]">
                          {formatNutrientAmount(
                            activeDayObj.daily_nutrition?.macros?.carbohydrates,
                            'g'
                          )}
                        </p>
                      </div>
                      <div>
                        <p className="text-[10px] font-bold uppercase text-[#64748B]">Fat</p>
                        <p className="text-xs sm:text-sm font-extrabold text-[#1E293B]">
                          {formatNutrientAmount(activeDayObj.daily_nutrition?.macros?.fat, 'g')}
                        </p>
                      </div>
                      <div>
                        <p className="text-[10px] font-bold uppercase text-[#64748B]">Fiber</p>
                        <p className="text-xs sm:text-sm font-extrabold text-[#1E293B]">
                          {formatNutrientAmount(activeDayObj.daily_nutrition?.macros?.fiber, 'g')}
                        </p>
                      </div>
                      <div>
                        <p className="text-[10px] font-bold uppercase text-[#64748B]">Iron</p>
                        <p className="text-xs sm:text-sm font-extrabold text-[#1E293B]">
                          {formatNutrientAmount(
                            activeDayObj.daily_nutrition?.micronutrients?.iron?.amount,
                            'mg'
                          )}
                        </p>
                      </div>
                      <div>
                        <p className="text-[10px] font-bold uppercase text-[#64748B]">Calcium</p>
                        <p className="text-xs sm:text-sm font-extrabold text-[#1E293B]">
                          {formatNutrientAmount(
                            activeDayObj.daily_nutrition?.micronutrients?.calcium?.amount,
                            'mg'
                          )}
                        </p>
                      </div>
                      <div>
                        <p className="text-[10px] font-bold uppercase text-[#64748B]">Vitamin D</p>
                        <p className="text-xs sm:text-sm font-extrabold text-[#1E293B]">
                          {formatNutrientAmount(
                            activeDayObj.daily_nutrition?.micronutrients?.vitamin_d?.amount,
                            'mcg'
                          )}
                        </p>
                      </div>
                      <div>
                        <p className="text-[10px] font-bold uppercase text-[#64748B]">
                          Vitamin B12
                        </p>
                        <p className="text-xs sm:text-sm font-extrabold text-[#1E293B]">
                          {formatNutrientAmount(
                            activeDayObj.daily_nutrition?.micronutrients?.vitamin_b12?.amount,
                            'mcg'
                          )}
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
                                <div className="flex items-center gap-1.5">
                                  <span className="rounded-full bg-[#DCFCE7] px-2.5 py-0.5 text-[11px] font-bold text-[#166534]">
                                    {meal.meal_slot}
                                  </span>
                                  {meal.recipe_data?.customized && (
                                    <span className="rounded-full bg-emerald-50 border border-emerald-200 px-2 py-0.5 text-[10px] font-semibold text-emerald-700">
                                      Customized
                                    </span>
                                  )}
                                </div>
                                <span
                                  className={`rounded-full border px-2.5 py-0.5 text-[10px] font-bold capitalize ${statusBadge}`}
                                >
                                  {meal.adherence_status || 'pending'}
                                </span>
                              </div>

                              <h4 className="mt-2.5 text-sm font-extrabold text-[#1E293B]">
                                {meal.dish_name}
                              </h4>

                              <div className="mt-2 flex flex-wrap items-center gap-3 text-xs text-[#475569]">
                                <span className="inline-flex items-center gap-1 font-semibold">
                                  <Flame className="h-3.5 w-3.5 text-[#166534]" />
                                  {formatNutrientAmount(
                                    meal.nutritional_totals?.calories,
                                    'kcal'
                                  )}
                                </span>
                                <span className="inline-flex items-center gap-1 font-semibold">
                                  <Beef className="h-3.5 w-3.5 text-[#10B981]" />
                                  {formatNutrientAmount(
                                    meal.nutritional_totals?.protein,
                                    'g protein'
                                  )}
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
                              <div className="flex flex-wrap items-center gap-1.5">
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
                                  onClick={() => handleOpenChangeMealModal(meal)}
                                  disabled={isBusy}
                                  className="inline-flex items-center gap-1 rounded-lg bg-[#F8FAF7] hover:bg-[#DCFCE7] border border-slate-200 px-2.5 py-1.5 text-[11px] font-bold text-[#166534] cursor-pointer disabled:opacity-50"
                                >
                                  <ArrowLeftRight className="h-3.5 w-3.5" />
                                  <span>Change Meal</span>
                                </button>
                                <button
                                  type="button"
                                  onClick={() => handleOpenEditIngredientsModal(meal)}
                                  disabled={isBusy}
                                  className="inline-flex items-center gap-1 rounded-lg bg-[#F8FAF7] hover:bg-slate-100 border border-slate-200 px-2.5 py-1.5 text-[11px] font-bold text-[#334155] cursor-pointer disabled:opacity-50"
                                >
                                  <SlidersHorizontal className="h-3.5 w-3.5" />
                                  <span>Edit Ingredients</span>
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

                {mealPlan.disclaimer && (
                  <p className="text-[11px] text-[#64748B] italic pt-2">{mealPlan.disclaimer}</p>
                )}
              </>
            ) : (
              <div className="rounded-2xl bg-[#F8FAF7] border border-dashed border-[#166534]/25 p-8 text-center">
                <CalendarDays className="h-8 w-8 text-[#166534] mx-auto mb-2" />
                <h4 className="text-sm font-extrabold text-[#1E293B]">
                  No 7-Day Meal Plan Saved Yet
                </h4>
                <p className="text-xs text-[#64748B] mt-1 max-w-md mx-auto">
                  Click &quot;Build 7-Day Meal Plan&quot; above to schedule 35 safe meals tailored to
                  your nutritional priorities and dietary constraints.
                </p>
                <div className="mt-4">
                  <Link
                    to="/recommendations"
                    className="inline-flex items-center gap-1 text-xs font-bold text-[#166534] hover:text-[#10B981]"
                  >
                    <span>Explore Deficiency-to-Food Recommendations</span>
                    <ArrowRight className="h-3.5 w-3.5" />
                  </Link>
                </div>
              </div>
            )}
          </section>

          {/* SECTION 2: SAFE RECIPE EXPLORER FOR DIET PLANNING */}
          <section className="rounded-3xl bg-white p-6 border border-slate-200/70 shadow-sm space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div>
                <h3 className="text-base font-extrabold text-[#1E293B] font-display flex items-center gap-2">
                  <ChefHat className="h-4.5 w-4.5 text-[#166534]" />
                  <span>Safe Recipe Explorer</span>
                </h3>
                <p className="text-xs text-[#64748B] mt-0.5">
                  Search home-style Indian recipes &amp; open TheMealDB dishes automatically filtered
                  against your allergies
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
                  <p className="text-xs text-[#64748B]">
                    No diet- and allergy-safe recipes matched that query.
                  </p>
                ) : (
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                    {recipeSearchResults.recipes.slice(0, 6).map((rec) => (
                      <div
                        key={rec.recipe_id}
                        className="rounded-2xl bg-[#F8FAF7] border border-slate-200/80 p-3.5 flex flex-col justify-between"
                      >
                        <div>
                          <span className="text-[10px] font-bold text-[#166534] bg-[#DCFCE7] px-2 py-0.5 rounded-full">
                            {rec.source_label}
                          </span>
                          <h4 className="mt-2 text-xs font-extrabold text-[#1E293B]">
                            {rec.title}
                          </h4>
                          <p className="mt-1 text-[11px] text-[#64748B]">
                            {rec.ingredients?.length || 0} ingredients • {rec.steps?.length || 0}{' '}
                            steps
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
          </section>
        </>
      )}

      {/* CONFIRMATION MODAL: ACTIVATE / REPLACE 7-DAY PLAN */}
      <ModalPortal
        isOpen={activateModalOpen && Boolean(mealPlan)}
        onClose={() => setActivateModalOpen(false)}
        maxWidthPx={560}
        ariaLabel="Activate 7-Day Meal Plan Confirmation"
      >
        <div className="shrink-0 flex items-start justify-between gap-3 p-5 border-b border-slate-100">
          <div>
            <span className="inline-flex items-center gap-1 rounded-full bg-[#DCFCE7] px-2.5 py-0.5 text-[11px] font-bold text-[#166534]">
              7-Day Meal Plan Activation
            </span>
            <h3 className="mt-2 text-lg font-extrabold text-[#1E293B] font-display">
              {hasDifferentActivePlan
                ? 'Replace Active Meal Plan & Activate?'
                : 'Apply This Plan to My Food Diary – 7 Days'}
            </h3>
          </div>
          <button
            type="button"
            onClick={() => setActivateModalOpen(false)}
            className="rounded-xl p-1.5 text-slate-400 hover:text-slate-700 hover:bg-slate-100 cursor-pointer"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="p-5 space-y-4 overflow-y-auto">
          {hasDifferentActivePlan && (
            <div className="rounded-2xl bg-amber-50 border border-amber-200 p-3.5 text-xs text-amber-900">
              <p className="font-bold">Replacing Active Schedule</p>
              <p className="mt-0.5">
                Your previous active plan (<strong>{activePlan.plan_title}</strong>) will stop
                scheduling future meals after <strong>{activationDateInput}</strong>. Historical Food
                Diary logs and progress snapshots remain untouched.
              </p>
            </div>
          )}

          <ul className="space-y-2 text-xs text-[#334155] bg-[#F8FAF7] rounded-2xl p-4 border border-slate-200/80">
            <li>• This 7-day plan will become your active recurring Food Diary schedule.</li>
            <li>• All 35 meals across 7 days will automatically appear in Food Diary by date.</li>
            <li>• Planned meals are NOT counted as consumed until you confirm eating them.</li>
            <li>• The 7-day cycle automatically repeats every week until replaced.</li>
          </ul>

          <div>
            <label className="block text-[11px] font-bold uppercase tracking-wider text-[#64748B] mb-1">
              Activation Start Date ({userTimezone})
            </label>
            <input
              type="date"
              value={activationDateInput}
              onChange={(e) => setActivationDateInput(e.target.value || todayIso)}
              className="w-full rounded-xl border border-slate-200 bg-[#F8FAF7] px-3.5 py-2 text-xs font-bold text-[#1E293B]"
            />
          </div>

          <div className="flex items-center justify-end gap-2 pt-2 border-t border-slate-100">
            <button
              type="button"
              onClick={() => setActivateModalOpen(false)}
              className="rounded-xl bg-white border border-slate-200 px-4 py-2 text-xs font-bold text-[#475569] hover:bg-slate-50 cursor-pointer"
            >
              Cancel
            </button>
            <button
              type="button"
              onClick={handleConfirmActivatePlan}
              disabled={isActivating}
              className="inline-flex items-center gap-1.5 rounded-xl bg-[#166534] hover:bg-[#14532D] disabled:opacity-60 text-white px-4 py-2 text-xs font-bold cursor-pointer"
            >
              {isActivating && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
              <span>Confirm &amp; Activate</span>
            </button>
          </div>
        </div>
      </ModalPortal>

      {/* SHARED MODAL 1: CHANGE MEAL */}
      <ChangeMealModal
        isOpen={changeModalOpen}
        onClose={() => setChangeModalOpen(false)}
        targetMeal={changeTargetMeal}
        isLoading={changeLoading}
        isSaving={changeSaving}
        payload={changePayload}
        showScopeSelector={false}
        onConfirm={(tid) => handleConfirmMealReplacement(tid)}
      />

      {/* SHARED MODAL 2: EDIT INGREDIENTS */}
      <EditIngredientsModal
        isOpen={editModalOpen}
        onClose={() => setEditModalOpen(false)}
        targetMeal={editTargetMeal}
        isLoading={editLoading}
        isSaving={editSaving}
        compatibleIngredients={compatibleIngredients}
        showScopeSelector={false}
        onSave={handleSaveEditedIngredients}
      />

      {/* MODAL 3: RECIPE DETAILS */}
      <ModalPortal
        isOpen={Boolean(activeRecipe)}
        onClose={() => setActiveRecipe(null)}
        maxWidthPx={640}
        ariaLabel="Recipe Details Modal"
      >
        {activeRecipe && (
          <>
            <div className="shrink-0 flex items-start justify-between gap-3 p-4 sm:p-6 border-b border-slate-100 bg-white">
              <div className="min-w-0">
                <span className="inline-flex items-center gap-1 rounded-full bg-[#DCFCE7] px-2.5 py-0.5 text-[11px] font-bold text-[#166534]">
                  {activeRecipe.source_label || 'Recipe Guide'}
                </span>
                <h3 className="mt-2 text-base sm:text-lg font-extrabold text-[#1E293B] font-display break-words">
                  {activeRecipe.title}
                </h3>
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
                className="shrink-0 rounded-xl p-1.5 text-slate-400 hover:text-slate-700 hover:bg-slate-100 cursor-pointer"
                aria-label="Close recipe modal"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="flex-1 min-h-0 overflow-y-auto p-4 sm:p-6 space-y-4">
              {recipeLoading && (
                <div className="flex items-center gap-2 text-xs text-[#166534]">
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  <span>Refreshing verified preparation steps...</span>
                </div>
              )}

              <div>
                <h4 className="text-xs font-extrabold uppercase tracking-wider text-[#64748B] mb-2">
                  Ingredients
                </h4>
                <ul className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                  {(activeRecipe.ingredients || []).map((ing, i) => (
                    <li
                      key={i}
                      className="rounded-xl bg-[#F8FAF7] border border-slate-200/70 px-3 py-2 text-xs flex justify-between gap-2"
                    >
                      <span className="font-medium text-[#1E293B]">{ing.name}</span>
                      <span className="font-bold text-[#166534] shrink-0">
                        {ing.measure ||
                          (ing.grams
                            ? `${ing.grams} ${ing.unit || 'g'}`
                            : `${ing.quantity || ''} ${ing.unit || ''}`)}
                      </span>
                    </li>
                  ))}
                </ul>
              </div>

              <div>
                <h4 className="text-xs font-extrabold uppercase tracking-wider text-[#64748B] mb-2">
                  Preparation Steps
                </h4>
                {activeRecipe.steps?.length ? (
                  <ol className="space-y-2">
                    {activeRecipe.steps.map((step, i) => (
                      <li
                        key={i}
                        className="flex items-start gap-2.5 text-xs text-[#334155] leading-relaxed"
                      >
                        <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-[#166534] text-white text-[10px] font-bold">
                          {i + 1}
                        </span>
                        <span>{step}</span>
                      </li>
                    ))}
                  </ol>
                ) : (
                  <p className="text-xs text-[#64748B]">
                    Preparation steps unavailable for this dish.
                  </p>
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
          </>
        )}
      </ModalPortal>
    </div>
  );
}
