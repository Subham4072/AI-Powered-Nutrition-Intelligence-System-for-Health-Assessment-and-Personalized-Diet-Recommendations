import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { createPortal } from 'react-dom';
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
  Plus,
  Trash2,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { mealPlansAPI, recipesAPI } from '../services/api';
import { useToast } from '../components/Toast';

function formatNutrientAmount(val, unit = '') {
  if (val === null || val === undefined) return 'Unavailable';
  return `${val}${unit ? ` ${unit}` : ''}`;
}

function formatDelta(val, unit = '') {
  if (val === null || val === undefined) return '—';
  const sign = val > 0 ? '+' : '';
  return `${sign}${val}${unit ? ` ${unit}` : ''}`;
}

/**
 * Renders modals into `document.body` to escape DashboardLayout's `z-10` stacking context,
 * keeping overlays centered above the fixed sidebar with proper Escape, backdrop, and scroll-lock behavior.
 */
function ModalPortal({ isOpen, onClose, maxWidthPx = 1000, ariaLabel = 'Dialog', children }) {
  useEffect(() => {
    if (!isOpen) return undefined;

    const scrollY = window.scrollY;
    const prevHtmlOverflow = document.documentElement.style.overflow;
    const prevBodyOverflow = document.body.style.overflow;
    const prevBodyPaddingRight = document.body.style.paddingRight;
    const scrollbarWidth = window.innerWidth - document.documentElement.clientWidth;

    document.documentElement.style.overflow = 'hidden';
    document.body.style.overflow = 'hidden';
    if (scrollbarWidth > 0) {
      document.body.style.paddingRight = `${scrollbarWidth}px`;
    }

    const handleKeyDown = (event) => {
      if (event.key === 'Escape') {
        onClose();
      }
    };
    window.addEventListener('keydown', handleKeyDown);

    return () => {
      window.removeEventListener('keydown', handleKeyDown);
      document.documentElement.style.overflow = prevHtmlOverflow;
      document.body.style.overflow = prevBodyOverflow;
      document.body.style.paddingRight = prevBodyPaddingRight;
      window.scrollTo(0, scrollY);
    };
  }, [isOpen, onClose]);

  if (!isOpen || typeof document === 'undefined') return null;

  return createPortal(
    <div
      className="fixed inset-0 z-[100] flex items-center justify-center bg-slate-900/55 backdrop-blur-xs p-3 sm:p-6"
      role="dialog"
      aria-modal="true"
      aria-label={ariaLabel}
      onClick={(e) => {
        if (e.target === e.currentTarget) {
          onClose();
        }
      }}
    >
      <div
        onClick={(e) => e.stopPropagation()}
        style={{
          width: `min(${maxWidthPx}px, calc(100vw - 24px))`,
          maxHeight: 'calc(100dvh - 32px)',
        }}
        className="bg-white rounded-3xl border border-slate-200 shadow-2xl flex flex-col overflow-hidden"
      >
        {children}
      </div>
    </div>,
    document.body
  );
}

export default function DietPlan() {
  const { profile } = useAuth();
  const { showToast } = useToast();

  const [isLoading, setIsLoading] = useState(true);
  const [isGeneratingPlan, setIsGeneratingPlan] = useState(false);
  const [busyMealActionId, setBusyMealActionId] = useState(null);
  const [isRegeneratingDay, setIsRegeneratingDay] = useState(false);

  const [mealPlan, setMealPlan] = useState(null);
  const [selectedDay, setSelectedDay] = useState(1);
  const [schemaWarning, setSchemaWarning] = useState(null);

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
  const [selectedAltTemplateId, setSelectedAltTemplateId] = useState(null);

  // Edit Ingredients Modal state
  const [editModalOpen, setEditModalOpen] = useState(false);
  const [editLoading, setEditLoading] = useState(false);
  const [editSaving, setEditSaving] = useState(false);
  const [editTargetMeal, setEditTargetMeal] = useState(null);
  const [editDishName, setEditDishName] = useState('');
  const [editIngredients, setEditIngredients] = useState([]);
  const [compatibleIngredients, setCompatibleIngredients] = useState([]);
  const [newIngFoodId, setNewIngFoodId] = useState('');
  const [newIngGrams, setNewIngGrams] = useState('50');

  const loadLatestPlan = useCallback(async () => {
    setIsLoading(true);
    setSchemaWarning(null);
    try {
      const res = await mealPlansAPI.getLatest();
      const loaded = res?.data || null;
      setMealPlan(loaded);
      if (loaded?.id) {
        try {
          const savedDay = Number(sessionStorage.getItem(`vitanex:dietplan:day:${loaded.id}`));
          if (savedDay >= 1 && savedDay <= 7) {
            setSelectedDay(savedDay);
          }
        } catch {
          // ignore sessionStorage unavailable
        }
      }
    } catch (err) {
      if (err?.status === 503) {
        setSchemaWarning(err.message);
      }
      setMealPlan(null);
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    loadLatestPlan();
  }, [loadLatestPlan]);

  const handleSelectDay = (dayNum) => {
    setSelectedDay(dayNum);
    if (mealPlan?.id) {
      try {
        sessionStorage.setItem(`vitanex:dietplan:day:${mealPlan.id}`, String(dayNum));
      } catch {
        // ignore sessionStorage unavailable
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
          // ignore sessionStorage unavailable
        }
      }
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

  const handleOpenChangeMealModal = async (mealItem) => {
    if (!mealPlan?.id) return;
    setChangeTargetMeal(mealItem);
    setChangePayload(null);
    setSelectedAltTemplateId(null);
    setChangeModalOpen(true);
    setChangeLoading(true);
    try {
      const res = await mealPlansAPI.getAlternatives(mealPlan.id, mealItem.id);
      const data = res?.data || null;
      setChangePayload(data);
      if (data?.alternatives?.length) {
        setSelectedAltTemplateId(data.alternatives[0].template_id);
      }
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

  const handleConfirmMealReplacement = async () => {
    if (!mealPlan?.id || !changeTargetMeal?.id || !selectedAltTemplateId) return;
    setChangeSaving(true);
    try {
      const res = await mealPlansAPI.replaceMeal(mealPlan.id, {
        meal_item_id: changeTargetMeal.id,
        replacement_template_id: selectedAltTemplateId,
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
    setEditDishName(mealItem.dish_name || '');
    setEditIngredients(
      (mealItem.ingredients || []).map((ing) => ({
        food_id: ing.food_id,
        name: ing.name,
        grams: String(ing.grams ?? 100),
      }))
    );
    setCompatibleIngredients([]);
    setNewIngFoodId('');
    setNewIngGrams('50');
    setEditModalOpen(true);
    setEditLoading(true);
    try {
      const res = await mealPlansAPI.getAlternatives(mealPlan.id, mealItem.id);
      const compat = res?.data?.compatible_ingredients || [];
      setCompatibleIngredients(compat);
      if (compat.length) {
        setNewIngFoodId(compat[0].food_id);
        setNewIngGrams(String(compat[0].default_grams || 50));
      }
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

  const handleIngredientGramsChange = (idx, value) => {
    setEditIngredients((prev) =>
      prev.map((row, i) => (i === idx ? { ...row, grams: value } : row))
    );
  };

  const handleRemoveIngredient = (idx) => {
    if (editIngredients.length <= 1) {
      showToast({
        title: 'At Least One Ingredient Required',
        message: 'Keep at least one ingredient in the meal or use Change Meal instead.',
        type: 'info',
      });
      return;
    }
    setEditIngredients((prev) => prev.filter((_, i) => i !== idx));
  };

  const handleAddIngredient = () => {
    if (!newIngFoodId) return;
    const refFood = compatibleIngredients.find((f) => f.food_id === newIngFoodId);
    if (!refFood) return;
    const gNum = Number(newIngGrams);
    if (!Number.isFinite(gNum) || gNum <= 0 || gNum > 2000) {
      showToast({
        title: 'Invalid Quantity',
        message: 'Enter a valid quantity between 1 and 2000 grams.',
        type: 'error',
      });
      return;
    }
    setEditIngredients((prev) => {
      const existingIdx = prev.findIndex((x) => x.food_id === newIngFoodId);
      if (existingIdx >= 0) {
        return prev.map((x, idx) =>
          idx === existingIdx ? { ...x, grams: String(Number(x.grams || 0) + gNum) } : x
        );
      }
      return [...prev, { food_id: refFood.food_id, name: refFood.name, grams: String(gNum) }];
    });
  };

  const handleSaveEditedIngredients = async () => {
    if (!mealPlan?.id || !editTargetMeal?.id) return;
    const cleaned = [];
    for (const item of editIngredients) {
      const g = Number(item.grams);
      if (!Number.isFinite(g) || g <= 0 || g > 2000) {
        showToast({
          title: 'Invalid Ingredient Quantity',
          message: `Quantity for ${item.name} must be between 1 and 2000 g.`,
          type: 'error',
        });
        return;
      }
      cleaned.push({ food_id: item.food_id, grams: g });
    }

    setEditSaving(true);
    try {
      const res = await mealPlansAPI.updateMealIngredients(mealPlan.id, editTargetMeal.id, {
        dish_name: editDishName.trim() || editTargetMeal.dish_name,
        ingredients: cleaned,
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

  const selectedAlternative = useMemo(() => {
    if (!changePayload?.alternatives?.length) return null;
    return (
      changePayload.alternatives.find((a) => a.template_id === selectedAltTemplateId) ||
      changePayload.alternatives[0]
    );
  }, [changePayload, selectedAltTemplateId]);

  // Live verified nutrition preview inside Edit Ingredients modal without inventing unavailable nutrients
  const liveEditedNutrition = useMemo(() => {
    if (!editModalOpen || !editIngredients.length) return null;
    const byId = Object.fromEntries(compatibleIngredients.map((c) => [c.food_id, c]));
    const keys = [
      { key: 'calories', label: 'Calories', unit: 'kcal', kind: 'macro' },
      { key: 'protein', label: 'Protein', unit: 'g', kind: 'macro' },
      { key: 'carbohydrates', label: 'Carbs', unit: 'g', kind: 'macro' },
      { key: 'fat', label: 'Fat', unit: 'g', kind: 'macro' },
      { key: 'fiber', label: 'Fiber', unit: 'g', kind: 'macro' },
      { key: 'iron', label: 'Iron', unit: 'mg', kind: 'micro' },
      { key: 'calcium', label: 'Calcium', unit: 'mg', kind: 'micro' },
      { key: 'vitamin_d', label: 'Vitamin D', unit: 'mcg', kind: 'micro' },
      { key: 'vitamin_b12', label: 'Vitamin B12', unit: 'mcg', kind: 'micro' },
    ];
    const totals = {};
    for (const spec of keys) {
      let sum = 0;
      let count = 0;
      for (const ing of editIngredients) {
        const ref = byId[ing.food_id];
        const g = Number(ing.grams);
        if (!ref || !Number.isFinite(g) || g <= 0) continue;
        const factor = g / 100.0;
        const val =
          spec.kind === 'macro'
            ? ref[`${spec.key}_per_100g`]
            : ref.micronutrients_per_100g?.[spec.key];
        if (val !== null && val !== undefined) {
          sum += Number(val) * factor;
          count += 1;
        }
      }
      totals[spec.key] = {
        label: spec.label,
        unit: spec.unit,
        value: count > 0 ? Number(sum.toFixed(spec.kind === 'macro' ? 1 : 2)) : null,
      };
    }
    return totals;
  }, [editModalOpen, editIngredients, compatibleIngredients]);

  const activeDayObj = useMemo(() => {
    if (!mealPlan?.days?.length) return null;
    return (
      mealPlan.days.find((d) => Number(d.day_number) === Number(selectedDay)) ||
      mealPlan.days[0]
    );
  }, [mealPlan, selectedDay]);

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
              </div>
              <p className="mt-1 text-xs sm:text-sm text-[#64748B] max-w-2xl leading-relaxed">
                Generated using your saved nutritional analysis, dietary preference (
                <strong className="text-[#1E293B]">{dietaryPrefDisplay}</strong>), and allergies (
                <strong className="text-[#1E293B]">{allergiesDisplay}</strong>). Customize any
                individual meal or ingredient without altering the rest of your week.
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
                    Adherence: {mealPlan.adherence?.adherence_percentage ?? 0}% (
                    {mealPlan.adherence?.completed_meals ?? 0}/
                    {mealPlan.adherence?.total_scheduled_meals ?? 35} completed
                    {mealPlan.adherence?.skipped_meals
                      ? ` • ${mealPlan.adherence.skipped_meals} skipped`
                      : ''}
                    )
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

      {/* MODAL 1: CHANGE MEAL WITH NUTRITIONAL COMPARISON */}
      <ModalPortal
        isOpen={Boolean(changeModalOpen && changeTargetMeal)}
        onClose={() => setChangeModalOpen(false)}
        maxWidthPx={1000}
        ariaLabel="Change Meal Modal"
      >
        {changeTargetMeal && (
          <>
            <div className="shrink-0 flex items-start justify-between gap-3 p-4 sm:p-6 border-b border-slate-100 bg-white">
              <div className="min-w-0">
                <span className="inline-flex items-center gap-1 rounded-full bg-[#DCFCE7] px-2.5 py-0.5 text-[11px] font-bold text-[#166534]">
                  Day {changeTargetMeal.day_number} • {changeTargetMeal.meal_slot}
                </span>
                <h3 className="mt-2 text-base sm:text-lg font-extrabold text-[#1E293B] font-display break-words">
                  Change Meal: {changeTargetMeal.dish_name}
                </h3>
                <p className="text-xs text-[#64748B] mt-0.5">
                  Choose a verified {changeTargetMeal.meal_slot.toLowerCase()} alternative tailored
                  to your dietary preferences and allergies. Only this meal will change.
                </p>
              </div>
              <button
                type="button"
                onClick={() => setChangeModalOpen(false)}
                className="shrink-0 rounded-xl p-1.5 text-slate-400 hover:text-slate-700 hover:bg-slate-100 cursor-pointer"
                aria-label="Close change meal modal"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="flex-1 min-h-0 overflow-y-auto p-4 sm:p-6">
              {changeLoading ? (
                <div className="py-12 text-center">
                  <Loader2 className="h-6 w-6 animate-spin text-[#166534] mx-auto mb-2" />
                  <p className="text-xs text-[#64748B]">
                    Loading compatible {changeTargetMeal.meal_slot.toLowerCase()} options and
                    calculating nutritional differences...
                  </p>
                </div>
              ) : !changePayload?.alternatives?.length ? (
                <div className="rounded-2xl bg-[#F8FAF7] border border-dashed border-slate-300 p-6 text-center text-xs text-[#64748B]">
                  No alternative preset templates match all your current dietary/allergy exclusions
                  for {changeTargetMeal.meal_slot}. You can customize this meal directly using{' '}
                  <strong>Edit Ingredients</strong>.
                </div>
              ) : (
                <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
                  {/* Left: Independent Scrollable Alternative Meals List */}
                  <div className="lg:col-span-6 space-y-3 lg:max-h-[56dvh] lg:overflow-y-auto lg:pr-1.5">
                    {changePayload.alternatives.map((alt) => {
                      const isSelected = alt.template_id === selectedAlternative?.template_id;
                      return (
                        <div
                          key={alt.template_id}
                          className={`rounded-2xl border p-4 transition-all ${
                            isSelected
                              ? 'border-[#166534] bg-[#DCFCE7]/35 shadow-xs'
                              : 'border-slate-200 bg-[#F8FAF7] hover:border-[#10B981]/60'
                          }`}
                        >
                          <div className="flex items-start justify-between gap-2">
                            <div className="min-w-0">
                              <h4 className="text-xs sm:text-sm font-extrabold text-[#1E293B] break-words">
                                {alt.dish_name}
                              </h4>
                              <p className="mt-0.5 text-[11px] text-[#475569] leading-relaxed">
                                {alt.explanation}
                              </p>
                            </div>
                            {alt.prep_time_minutes && (
                              <span className="shrink-0 inline-flex items-center gap-1 rounded-full bg-white border border-slate-200 px-2 py-0.5 text-[10px] font-bold text-[#64748B]">
                                <Clock className="h-3 w-3 text-[#166534]" />
                                {alt.prep_time_minutes}m
                              </span>
                            )}
                          </div>

                          <div className="mt-2.5 flex flex-wrap gap-x-2.5 gap-y-1 text-[11px] font-semibold text-[#166534]">
                            <span>
                              {formatNutrientAmount(alt.nutritional_totals?.calories, 'kcal')}
                            </span>
                            <span>•</span>
                            <span>
                              {formatNutrientAmount(alt.nutritional_totals?.protein, 'g pro')}
                            </span>
                            <span>•</span>
                            <span>
                              Carbs: {formatNutrientAmount(alt.nutritional_totals?.carbohydrates, 'g')}
                            </span>
                            <span>•</span>
                            <span>
                              Iron:{' '}
                              {formatNutrientAmount(
                                alt.micronutrient_totals?.iron?.amount,
                                'mg'
                              )}
                            </span>
                          </div>

                          <p className="mt-2 text-[11px] text-[#64748B] leading-relaxed break-words">
                            Ingredients:{' '}
                            {(alt.ingredients || []).map((i) => `${i.name} (${i.grams}g)`).join(', ')}
                          </p>

                          <button
                            type="button"
                            onClick={() => setSelectedAltTemplateId(alt.template_id)}
                            className={`mt-3 w-full rounded-xl px-3 py-2 text-xs font-bold cursor-pointer transition-colors ${
                              isSelected
                                ? 'bg-[#166534] text-white'
                                : 'bg-white border border-slate-200 text-[#166534] hover:bg-[#DCFCE7]'
                            }`}
                          >
                            {isSelected ? 'Selected for Preview' : 'Select Meal'}
                          </button>
                        </div>
                      );
                    })}
                  </div>

                  {/* Right: Nutritional Comparison Preview + Confirmation Controls */}
                  {selectedAlternative && (
                    <div className="lg:col-span-6 rounded-2xl bg-[#F8FAF7] border border-[#166534]/15 p-4 flex flex-col justify-between gap-4">
                      <div className="min-w-0">
                        <h4 className="text-xs font-extrabold uppercase tracking-wider text-[#166534]">
                          Nutritional Comparison Preview
                        </h4>
                        <p className="text-[11px] text-[#64748B] mt-0.5 break-words">
                          Original vs. <strong>{selectedAlternative.dish_name}</strong>
                        </p>

                        <div className="mt-3 overflow-x-auto">
                          <table className="w-full text-xs">
                            <thead>
                              <tr className="border-b border-slate-200 text-[11px] text-[#64748B]">
                                <th className="py-1.5 text-left font-bold">Nutrient</th>
                                <th className="py-1.5 text-right font-bold">Original</th>
                                <th className="py-1.5 text-right font-bold text-[#166534]">
                                  Alternative
                                </th>
                                <th className="py-1.5 text-right font-bold">Diff</th>
                              </tr>
                            </thead>
                            <tbody>
                              {(selectedAlternative.comparison || []).slice(0, 9).map((row) => (
                                <tr key={row.key} className="border-b border-slate-200/50">
                                  <td className="py-1.5 font-semibold text-[#1E293B] pr-2">
                                    {row.label}
                                  </td>
                                  <td className="py-1.5 text-right text-[#64748B] whitespace-nowrap">
                                    {formatNutrientAmount(row.original, row.unit)}
                                  </td>
                                  <td className="py-1.5 text-right font-bold text-[#166534] whitespace-nowrap">
                                    {formatNutrientAmount(row.alternative, row.unit)}
                                  </td>
                                  <td
                                    className={`py-1.5 text-right font-bold whitespace-nowrap pl-2 ${
                                      row.delta > 0
                                        ? 'text-[#10B981]'
                                        : row.delta < 0
                                        ? 'text-amber-700'
                                        : 'text-slate-400'
                                    }`}
                                  >
                                    {formatDelta(row.delta, row.unit)}
                                  </td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      </div>

                      <div className="shrink-0 flex flex-wrap items-center justify-end gap-2 pt-3 border-t border-slate-200">
                        <button
                          type="button"
                          onClick={() => setChangeModalOpen(false)}
                          className="rounded-xl bg-white border border-slate-200 px-4 py-2 text-xs font-bold text-[#475569] hover:bg-slate-50 cursor-pointer"
                        >
                          Cancel
                        </button>
                        <button
                          type="button"
                          onClick={handleConfirmMealReplacement}
                          disabled={changeSaving}
                          className="inline-flex items-center gap-1.5 rounded-xl bg-[#166534] hover:bg-[#14532D] disabled:opacity-60 text-white px-4 py-2 text-xs font-bold cursor-pointer"
                        >
                          {changeSaving && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                          <span>Confirm Replacement</span>
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              )}
            </div>
          </>
        )}
      </ModalPortal>

      {/* MODAL 2: EDIT INGREDIENTS WITH REAL-TIME VERIFIED NUTRITION PREVIEW */}
      <ModalPortal
        isOpen={Boolean(editModalOpen && editTargetMeal)}
        onClose={() => setEditModalOpen(false)}
        maxWidthPx={820}
        ariaLabel="Edit Ingredients Modal"
      >
        {editTargetMeal && (
          <>
            <div className="shrink-0 flex items-start justify-between gap-3 p-4 sm:p-6 border-b border-slate-100 bg-white">
              <div className="min-w-0">
                <span className="inline-flex items-center gap-1 rounded-full bg-[#DCFCE7] px-2.5 py-0.5 text-[11px] font-bold text-[#166534]">
                  Day {editTargetMeal.day_number} • {editTargetMeal.meal_slot}
                </span>
                <h3 className="mt-2 text-base sm:text-lg font-extrabold text-[#1E293B] font-display">
                  Customize Ingredients
                </h3>
                <p className="text-xs text-[#64748B] mt-0.5">
                  Adjust quantities, remove items, or add allergy-compatible ingredients. Nutrition
                  updates dynamically from verified IFCT/USDA records.
                </p>
              </div>
              <button
                type="button"
                onClick={() => setEditModalOpen(false)}
                className="shrink-0 rounded-xl p-1.5 text-slate-400 hover:text-slate-700 hover:bg-slate-100 cursor-pointer"
                aria-label="Close edit ingredients modal"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="flex-1 min-h-0 overflow-y-auto p-4 sm:p-6 space-y-5">
              {editLoading ? (
                <div className="py-10 text-center">
                  <Loader2 className="h-6 w-6 animate-spin text-[#166534] mx-auto mb-2" />
                  <p className="text-xs text-[#64748B]">Loading safe ingredient reference catalog...</p>
                </div>
              ) : (
                <>
                  <div>
                    <label className="block text-[11px] font-bold uppercase tracking-wider text-[#64748B] mb-1">
                      Meal Title
                    </label>
                    <input
                      type="text"
                      value={editDishName}
                      onChange={(e) => setEditDishName(e.target.value)}
                      maxLength={160}
                      className="w-full rounded-xl border border-slate-200 bg-[#F8FAF7] px-3.5 py-2 text-xs font-semibold text-[#1E293B] focus:outline-none focus:ring-2 focus:ring-[#10B981]/30"
                    />
                  </div>

                  {/* Current Ingredients Editor */}
                  <div className="space-y-2">
                    <h4 className="text-xs font-extrabold uppercase tracking-wider text-[#64748B]">
                      Current Ingredients
                    </h4>
                    <div className="space-y-2 max-h-52 overflow-y-auto pr-1">
                      {editIngredients.map((ing, idx) => (
                        <div
                          key={`${ing.food_id}-${idx}`}
                          className="rounded-xl bg-[#F8FAF7] border border-slate-200/80 px-3 py-2 flex items-center justify-between gap-3"
                        >
                          <span className="text-xs font-bold text-[#1E293B] flex-1 truncate">
                            {ing.name}
                          </span>
                          <div className="flex items-center gap-2 shrink-0">
                            <input
                              type="number"
                              min="1"
                              max="2000"
                              step="1"
                              value={ing.grams}
                              onChange={(e) => handleIngredientGramsChange(idx, e.target.value)}
                              className="w-20 rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs font-bold text-right text-[#1E293B]"
                              aria-label={`Quantity in grams for ${ing.name}`}
                            />
                            <span className="text-xs font-medium text-[#64748B]">g</span>
                            <button
                              type="button"
                              onClick={() => handleRemoveIngredient(idx)}
                              className="rounded-lg p-1.5 text-rose-600 hover:bg-rose-50 cursor-pointer"
                              aria-label={`Remove ${ing.name}`}
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                            </button>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>

                  {/* Add Compatible Ingredient */}
                  <div className="rounded-2xl bg-[#F8FAF7] border border-[#166534]/15 p-3.5 space-y-2">
                    <p className="text-[11px] font-bold uppercase tracking-wider text-[#166534]">
                      Add Diet &amp; Allergy-Safe Ingredient
                    </p>
                    <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-2">
                      <select
                        value={newIngFoodId}
                        onChange={(e) => {
                          const val = e.target.value;
                          setNewIngFoodId(val);
                          const match = compatibleIngredients.find((c) => c.food_id === val);
                          if (match?.default_grams) setNewIngGrams(String(match.default_grams));
                        }}
                        className="flex-1 min-w-0 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-[#1E293B]"
                        aria-label="Select safe ingredient to add"
                      >
                        {compatibleIngredients.map((food) => (
                          <option key={food.food_id} value={food.food_id}>
                            {food.name} ({food.calories_per_100g ?? '—'} kcal/100g)
                          </option>
                        ))}
                      </select>
                      <div className="flex items-center gap-2 shrink-0">
                        <input
                          type="number"
                          min="1"
                          max="2000"
                          value={newIngGrams}
                          onChange={(e) => setNewIngGrams(e.target.value)}
                          className="w-20 rounded-xl border border-slate-200 bg-white px-2.5 py-2 text-xs font-bold text-right text-[#1E293B]"
                          aria-label="Grams to add"
                        />
                        <span className="text-xs text-[#64748B]">g</span>
                        <button
                          type="button"
                          onClick={handleAddIngredient}
                          className="inline-flex items-center gap-1 rounded-xl bg-[#10B981] hover:bg-[#059669] text-white px-3.5 py-2 text-xs font-bold cursor-pointer"
                        >
                          <Plus className="h-3.5 w-3.5" />
                          <span>Add</span>
                        </button>
                      </div>
                    </div>
                  </div>

                  {/* Live Recalculated Meal Summary Preview */}
                  {liveEditedNutrition && (
                    <div className="rounded-2xl bg-[#DCFCE7]/40 border border-[#166534]/20 p-4">
                      <p className="text-[11px] font-extrabold uppercase tracking-wider text-[#166534] mb-2">
                        Recalculated Meal Nutrition Preview
                      </p>
                      <div className="grid grid-cols-3 sm:grid-cols-5 gap-3">
                        {Object.values(liveEditedNutrition).map((item) => (
                          <div key={item.label}>
                            <p className="text-[10px] font-bold text-[#64748B]">{item.label}</p>
                            <p className="text-xs font-extrabold text-[#1E293B]">
                              {formatNutrientAmount(item.value, item.unit)}
                            </p>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  <div className="flex items-center justify-end gap-2 pt-2 border-t border-slate-100">
                    <button
                      type="button"
                      onClick={() => setEditModalOpen(false)}
                      className="rounded-xl bg-white border border-slate-200 px-4 py-2 text-xs font-bold text-[#475569] hover:bg-slate-50 cursor-pointer"
                    >
                      Cancel
                    </button>
                    <button
                      type="button"
                      onClick={handleSaveEditedIngredients}
                      disabled={editSaving}
                      className="inline-flex items-center gap-1.5 rounded-xl bg-[#166534] hover:bg-[#14532D] disabled:opacity-60 text-white px-4 py-2 text-xs font-bold cursor-pointer"
                    >
                      {editSaving && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                      <span>Save Meal Changes</span>
                    </button>
                  </div>
                </>
              )}
            </div>
          </>
        )}
      </ModalPortal>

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
