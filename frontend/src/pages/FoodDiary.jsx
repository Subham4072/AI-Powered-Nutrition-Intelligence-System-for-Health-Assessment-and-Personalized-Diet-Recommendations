import React, { useState, useEffect, useCallback, useMemo, useRef } from 'react';
import { Link } from 'react-router-dom';
import {
  Plus,
  Calendar,
  CalendarDays,
  ChevronLeft,
  ChevronRight,
  Flame,
  Beef,
  Wheat,
  Droplets,
  Sunrise,
  Sun,
  Coffee,
  Moon,
  Trash2,
  Pencil,
  Sparkles,
  Loader2,
  UtensilsCrossed,
  Search,
  AlertCircle,
  CheckCircle2,
  Database,
  Pill,
  X,
  ArrowLeftRight,
  SlidersHorizontal,
  SkipForward,
  ArrowRight,
  AlertTriangle,
} from 'lucide-react';
import Modal from '../components/Modal';
import ProgressBar from '../components/ProgressBar';
import {
  ChangeMealModal,
  EditIngredientsModal,
  formatNutrientAmount,
} from '../components/MealCustomizationModals';
import { useAuth } from '../context/AuthContext';
import { useNutritionCache } from '../context/NutritionCacheContext';
import { foodDiaryAPI, foodsAPI } from '../services/api';
import { useToast } from '../components/Toast';
import { getLocalDateIso, shiftIsoDate, formatReadableDate } from '../utils/dateUtils';
import {
  calculatePortionNutrients,
  TRACKED_MICRONUTRIENTS,
} from '../utils/nutritionUtils';

const MEAL_CATEGORIES = ['Breakfast', 'Lunch', 'Snacks', 'Dinner'];

const MEAL_ICONS = {
  Breakfast: Sunrise,
  Lunch: Sun,
  Snacks: Coffee,
  'Evening Snack': Coffee,
  Dinner: Moon,
};

const SOURCE_LABELS = {
  ifct: 'IFCT / NIN',
  usda: 'USDA',
  openfoodfacts: 'OpenFoodFacts',
  manual: 'Manual',
};

const EMPTY_MANUAL_FORM = {
  meal: 'Breakfast',
  name: '',
  quantity: '1',
  unit: 'serving',
  calories: '',
  protein: '',
  carbs: '',
  fat: '',
};

function formatMacroCell(val, unit = 'g') {
  if (val === null || val === undefined) {
    return <span className="text-slate-400 italic">N/A</span>;
  }
  return unit ? `${val} ${unit}` : String(val);
}

export default function FoodDiary() {
  const todayIso = getLocalDateIso();
  const userTimezone = useMemo(() => {
    try {
      return Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC';
    } catch {
      return 'UTC';
    }
  }, []);
  const { profile } = useAuth();
  const {
    fetchFoodDiary,
    fetchDashboardSummary,
    getCachedDiary,
    addFoodEntry,
    updateFoodEntry,
    deleteFoodEntry,
  } = useNutritionCache();
  const { showToast } = useToast();

  const [selectedDate, setSelectedDate] = useState(todayIso);
  const cachedDiary = getCachedDiary(selectedDate);
  const [diaryData, setDiaryData] = useState(cachedDiary);
  const [isLoading, setIsLoading] = useState(!cachedDiary);
  const [loadError, setLoadError] = useState('');

  // Modal state: Add Food (Search + Manual)
  const [isAddModalOpen, setIsAddModalOpen] = useState(false);
  const [entryMode, setEntryMode] = useState('search'); // 'search' | 'manual'
  const [defaultMeal, setDefaultMeal] = useState('Breakfast');

  // External Food Search (Live Autocomplete) state
  const [searchQuery, setSearchQuery] = useState('');
  const [sourceFilter, setSourceFilter] = useState('all');
  const [isSearching, setIsSearching] = useState(false);
  const [searchError, setSearchError] = useState('');
  const [searchResults, setSearchResults] = useState([]);
  const [sourceStatus, setSourceStatus] = useState(null);
  const [hasSearched, setHasSearched] = useState(false);
  const [isDropdownOpen, setIsDropdownOpen] = useState(false);
  const [activeSuggestionIdx, setActiveSuggestionIdx] = useState(-1);

  const searchContainerRef = useRef(null);
  const searchInputRef = useRef(null);
  const searchOptionRefs = useRef([]);
  const debounceTimerRef = useRef(null);
  const searchAbortRef = useRef(null);
  const searchSeqRef = useRef(0);
  const searchCacheRef = useRef({});

  // Selected food & portion state
  const [selectedFood, setSelectedFood] = useState(null);
  const [portionQty, setPortionQty] = useState('100');
  const [portionUnit, setPortionUnit] = useState('g');
  const [portionMeal, setPortionMeal] = useState('Breakfast');
  const [manualForm, setManualForm] = useState(EMPTY_MANUAL_FORM);
  const [formError, setFormError] = useState('');
  const [isSaving, setIsSaving] = useState(false);

  // Edit Entry Modal state
  const [editingEntry, setEditingEntry] = useState(null);
  const [editForm, setEditForm] = useState({
    food_name: '',
    meal_type: 'Breakfast',
    quantity: '100',
    unit: 'g',
    calories: '',
    protein: '',
    carbohydrates: '',
    fat: '',
  });
  const [editError, setEditError] = useState('');
  const [isUpdating, setIsUpdating] = useState(false);

  // Delete Confirmation Modal state
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [deletingId, setDeletingId] = useState(null);

  // Synchronized Today's Meal Plan state (Planned vs Actual separation)
  const [plannedData, setPlannedData] = useState(null);
  const [plannedLoading, setPlannedLoading] = useState(true);
  const [plannedSchemaWarning, setPlannedSchemaWarning] = useState(null);
  const [busyOccurrenceId, setBusyOccurrenceId] = useState(null);
  const [changeOccModalOpen, setChangeOccModalOpen] = useState(false);
  const [changeOccLoading, setChangeOccLoading] = useState(false);
  const [changeOccSaving, setChangeOccSaving] = useState(false);
  const [changeOccTarget, setChangeOccTarget] = useState(null);
  const [changeOccPayload, setChangeOccPayload] = useState(null);
  const [editOccModalOpen, setEditOccModalOpen] = useState(false);
  const [editOccLoading, setEditOccLoading] = useState(false);
  const [editOccSaving, setEditOccSaving] = useState(false);
  const [editOccTarget, setEditOccTarget] = useState(null);
  const [editCompatibleIngredients, setEditCompatibleIngredients] = useState([]);

  const actionLockRef = useRef(false);

  // Sync local view when cache updates
  useEffect(() => {
    if (cachedDiary) {
      setDiaryData(cachedDiary);
      setIsLoading(false);
    }
  }, [cachedDiary]);

  // Derive reference targets from user's profile weight/goal
  const targets = useMemo(() => {
    const w = Number(profile?.weightKg) || 0;
    const goal = (profile?.healthGoal || '').toLowerCase();
    if (w <= 0) {
      return { calories: 2000, protein: 100, carbs: 250, fat: 65 };
    }
    const baseCal = Math.round(w * 30);
    const calories = goal.includes('loss')
      ? Math.max(1400, baseCal - 350)
      : goal.includes('gain')
      ? baseCal + 350
      : baseCal;
    const protein = Math.round(w * 1.6);
    const fat = Math.round((calories * 0.25) / 9);
    const carbs = Math.max(50, Math.round((calories - (protein * 4 + fat * 9)) / 4));
    return { calories, protein, carbs, fat };
  }, [profile]);

  const loadDiary = useCallback(
    async (dateStr, force = false) => {
      const existing = getCachedDiary(dateStr);
      if (!existing || force) setIsLoading(true);
      setLoadError('');
      try {
        const data = await fetchFoodDiary(dateStr, { force });
        setDiaryData(data);
      } catch (err) {
        const msg = err.message || 'Could not fetch saved meal entries.';
        setLoadError(msg);
        showToast({
          title: 'Unable to Load Food Diary',
          message: msg,
          type: 'error',
        });
      } finally {
        setIsLoading(false);
      }
    },
    [fetchFoodDiary, getCachedDiary, showToast]
  );

  const loadPlannedMeals = useCallback(
    async (dateStr) => {
      setPlannedLoading(true);
      setPlannedSchemaWarning(null);
      try {
        const res = await foodDiaryAPI.getPlannedMeals(dateStr, userTimezone);
        setPlannedData(res?.data || null);
      } catch (err) {
        if (err?.status === 503) {
          setPlannedSchemaWarning(err.message);
        }
        setPlannedData(null);
      } finally {
        setPlannedLoading(false);
      }
    },
    [userTimezone]
  );

  useEffect(() => {
    loadDiary(selectedDate);
    loadPlannedMeals(selectedDate);
  }, [selectedDate, loadDiary, loadPlannedMeals]);

  const handleConfirmConsumeOccurrence = async (occ) => {
    if (!occ?.occurrence_id || busyOccurrenceId) return;
    setBusyOccurrenceId(occ.occurrence_id);
    try {
      const res = await foodDiaryAPI.consumePlannedMeal(occ.occurrence_id, { servings_consumed: 1.0 });
      const data = res?.data || {};
      await Promise.all([
        loadDiary(selectedDate, true),
        loadPlannedMeals(selectedDate),
        fetchDashboardSummary(selectedDate, { force: true }).catch(() => {}),
      ]);
      showToast({
        title: data.already_recorded ? 'Already Recorded' : 'Logged to Food Diary',
        message: data.message || `${occ.dish_name} recorded as consumed.`,
        type: data.already_recorded ? 'info' : 'success',
      });
    } catch (err) {
      showToast({
        title: 'Could Not Log Meal',
        message: err?.message || 'Unable to mark planned meal as eaten.',
        type: 'error',
      });
    } finally {
      setBusyOccurrenceId(null);
    }
  };

  const handleSkipOccurrence = async (occ) => {
    if (!occ?.occurrence_id || busyOccurrenceId) return;
    setBusyOccurrenceId(occ.occurrence_id);
    try {
      const res = await foodDiaryAPI.skipPlannedMeal(occ.occurrence_id);
      await Promise.all([
        loadDiary(selectedDate, true),
        loadPlannedMeals(selectedDate),
        fetchDashboardSummary(selectedDate, { force: true }).catch(() => {}),
      ]);
      showToast({
        title: 'Meal Skipped',
        message: res?.data?.message || `${occ.meal_slot} marked as skipped (not counted as consumed).`,
        type: 'info',
      });
    } catch (err) {
      showToast({
        title: 'Skip Failed',
        message: err?.message || 'Unable to skip planned meal.',
        type: 'error',
      });
    } finally {
      setBusyOccurrenceId(null);
    }
  };

  const handleOpenChangeOccurrence = async (occ) => {
    if (!occ?.occurrence_id) return;
    setChangeOccTarget(occ);
    setChangeOccPayload(null);
    setChangeOccModalOpen(true);
    setChangeOccLoading(true);
    try {
      const res = await foodDiaryAPI.getPlannedMealAlternatives(occ.occurrence_id);
      setChangeOccPayload(res?.data || null);
    } catch (err) {
      showToast({
        title: 'Alternatives Unavailable',
        message: err?.message || 'Could not load safe alternative suggestions.',
        type: 'error',
      });
      setChangeOccModalOpen(false);
    } finally {
      setChangeOccLoading(false);
    }
  };

  const handleConfirmChangeOccurrence = async (replacementTemplateId, scope) => {
    if (!changeOccTarget?.occurrence_id || !replacementTemplateId) return;
    setChangeOccSaving(true);
    try {
      const res = await foodDiaryAPI.modifyPlannedMeal(changeOccTarget.occurrence_id, {
        scope,
        replacement_template_id: replacementTemplateId,
      });
      setChangeOccModalOpen(false);
      await loadPlannedMeals(selectedDate);
      showToast({
        title: 'Planned Meal Updated',
        message: res?.data?.message || 'Updated scheduled meal.',
        type: 'success',
      });
    } catch (err) {
      showToast({
        title: 'Update Failed',
        message: err?.message || 'Unable to replace planned meal.',
        type: 'error',
      });
    } finally {
      setChangeOccSaving(false);
    }
  };

  const handleOpenEditOccurrence = async (occ) => {
    if (!occ?.occurrence_id) return;
    setEditOccTarget(occ);
    setEditCompatibleIngredients([]);
    setEditOccModalOpen(true);
    setEditOccLoading(true);
    try {
      const res = await foodDiaryAPI.getPlannedMealAlternatives(occ.occurrence_id);
      setEditCompatibleIngredients(res?.data?.compatible_ingredients || []);
    } catch (err) {
      showToast({
        title: 'Catalog Error',
        message: err?.message || 'Could not load verified allergy-safe ingredients.',
        type: 'error',
      });
      setEditOccModalOpen(false);
    } finally {
      setEditOccLoading(false);
    }
  };

  const handleSaveEditOccurrence = async ({ dish_name, ingredients, scope }) => {
    if (!editOccTarget?.occurrence_id) return;
    setEditOccSaving(true);
    try {
      const res = await foodDiaryAPI.modifyPlannedMeal(editOccTarget.occurrence_id, {
        scope,
        dish_name,
        ingredients,
      });
      setEditOccModalOpen(false);
      await loadPlannedMeals(selectedDate);
      showToast({
        title: 'Manual Ingredients Saved',
        message: res?.data?.message || 'Recalculated planned meal nutrition.',
        type: 'success',
      });
    } catch (err) {
      showToast({
        title: 'Save Failed',
        message: err?.message || 'Unable to save manual ingredient changes.',
        type: 'error',
      });
      throw err;
    } finally {
      setEditOccSaving(false);
    }
  };

  const meals = diaryData?.meals || [];
  const totals = diaryData?.totals || { calories: 0, protein: 0, carbohydrates: 0, fat: 0 };
  const summary = diaryData?.summary || null;
  const hasEntries = meals.some((g) => g.items && g.items.length > 0);

  // Live proportional preview for selected external food
  const selectedPreview = useMemo(() => {
    if (!selectedFood) return { result: null, error: '' };
    const qtyNum = Number(portionQty);
    if (!portionQty || Number.isNaN(qtyNum) || qtyNum <= 0) {
      return { result: null, error: 'Enter a quantity greater than 0.' };
    }
    try {
      const calc = calculatePortionNutrients(selectedFood, qtyNum, portionUnit);
      return { result: calc, error: '' };
    } catch (err) {
      return { result: null, error: err.message };
    }
  }, [selectedFood, portionQty, portionUnit]);

  // Live proportional preview when editing an item that carries reference nutrition
  const editPreview = useMemo(() => {
    if (!editingEntry?.reference_nutrition) return { result: null, error: '' };
    const qtyNum = Number(editForm.quantity);
    if (!editForm.quantity || Number.isNaN(qtyNum) || qtyNum <= 0) {
      return { result: null, error: 'Quantity must be greater than 0.' };
    }
    try {
      const calc = calculatePortionNutrients(
        editingEntry.reference_nutrition,
        qtyNum,
        editForm.unit
      );
      return { result: calc, error: '' };
    } catch (err) {
      return { result: null, error: err.message };
    }
  }, [editingEntry, editForm.quantity, editForm.unit]);

  const handleOpenAddModal = (mealName = 'Breakfast') => {
    setDefaultMeal(mealName);
    setEntryMode('search');
    setPortionMeal(mealName);
    setManualForm({ ...EMPTY_MANUAL_FORM, meal: mealName });
    setSelectedFood(null);
    setFormError('');
    setSearchError('');
    setActiveSuggestionIdx(-1);
    setIsDropdownOpen(false);
    setIsAddModalOpen(true);
  };

  // Close autocomplete dropdown on outside click
  useEffect(() => {
    if (!isDropdownOpen) return;
    const handleOutsideClick = (event) => {
      if (
        searchContainerRef.current &&
        !searchContainerRef.current.contains(event.target)
      ) {
        setIsDropdownOpen(false);
        setActiveSuggestionIdx(-1);
      }
    };
    document.addEventListener('mousedown', handleOutsideClick);
    document.addEventListener('touchstart', handleOutsideClick);
    return () => {
      document.removeEventListener('mousedown', handleOutsideClick);
      document.removeEventListener('touchstart', handleOutsideClick);
    };
  }, [isDropdownOpen]);

  // Keep keyboard-highlighted dropdown suggestion visible inside scroll area
  useEffect(() => {
    if (activeSuggestionIdx >= 0 && searchOptionRefs.current[activeSuggestionIdx]) {
      searchOptionRefs.current[activeSuggestionIdx].scrollIntoView({
        block: 'nearest',
      });
    }
  }, [activeSuggestionIdx]);

  // Cleanup debounce & abort handles on unmount or modal close
  useEffect(() => {
    if (!isAddModalOpen) {
      if (debounceTimerRef.current) clearTimeout(debounceTimerRef.current);
      if (searchAbortRef.current) searchAbortRef.current.abort();
      setIsDropdownOpen(false);
      setIsSearching(false);
    }
  }, [isAddModalOpen]);

  // Debounced live autocomplete food search (350ms, min 2 chars, AbortController + sequence guard)
  useEffect(() => {
    if (!isAddModalOpen || entryMode !== 'search' || selectedFood) {
      return;
    }

    if (debounceTimerRef.current) {
      clearTimeout(debounceTimerRef.current);
    }
    if (searchAbortRef.current) {
      searchAbortRef.current.abort();
      searchAbortRef.current = null;
    }

    const cleanQ = searchQuery.trim();
    if (cleanQ.length < 2) {
      setIsSearching(false);
      setSearchError('');
      setSearchResults([]);
      setSourceStatus(null);
      setHasSearched(false);
      setActiveSuggestionIdx(-1);
      return;
    }

    const cacheKey = `${sourceFilter}:${cleanQ.toLowerCase()}`;
    const cached = searchCacheRef.current[cacheKey];
    if (cached) {
      setSearchResults(cached.results || []);
      setSourceStatus(cached.source_status || null);
      setSearchError('');
      setHasSearched(true);
      setIsSearching(false);
      setActiveSuggestionIdx(-1);
      setIsDropdownOpen(true);
      return;
    }

    setIsSearching(true);
    setSearchError('');
    setIsDropdownOpen(true);

    debounceTimerRef.current = setTimeout(async () => {
      const requestSeq = ++searchSeqRef.current;
      const controller = new AbortController();
      searchAbortRef.current = controller;

      try {
        const res = await foodsAPI.search(cleanQ, sourceFilter, 10, controller.signal);
        if (requestSeq !== searchSeqRef.current) return;

        const payload = res?.data || { results: [], source_status: null };
        const cacheKeys = Object.keys(searchCacheRef.current);
        if (cacheKeys.length >= 40) {
          delete searchCacheRef.current[cacheKeys[0]];
        }
        searchCacheRef.current[cacheKey] = payload;

        setSearchResults(payload.results || []);
        setSourceStatus(payload.source_status || null);
        setHasSearched(true);
        setActiveSuggestionIdx(-1);
      } catch (err) {
        if (err?.name === 'AbortError' || requestSeq !== searchSeqRef.current) {
          return;
        }
        setSearchResults([]);
        setSourceStatus(null);
        setHasSearched(true);
        setSearchError(err.message || 'Unable to retrieve results. Please try again.');
      } finally {
        if (requestSeq === searchSeqRef.current) {
          setIsSearching(false);
        }
      }
    }, 350);

    return () => {
      if (debounceTimerRef.current) {
        clearTimeout(debounceTimerRef.current);
      }
    };
  }, [searchQuery, sourceFilter, isAddModalOpen, entryMode, selectedFood]);

  const handleSelectFood = (food) => {
    if (debounceTimerRef.current) clearTimeout(debounceTimerRef.current);
    if (searchAbortRef.current) searchAbortRef.current.abort();
    setSelectedFood(food);
    setIsDropdownOpen(false);
    setActiveSuggestionIdx(-1);
    setFormError('');
    const supported = food.supported_units || [food.base_unit || 'g'];
    const initialUnit = supported.includes(food.base_unit) ? food.base_unit : supported[0];
    setPortionUnit(initialUnit);
    if (initialUnit === 'serving' || initialUnit === 'piece') {
      setPortionQty('1');
    } else {
      setPortionQty(String(food.base_quantity || 100));
    }
    setPortionMeal(defaultMeal);
  };

  const handleSearchKeyDown = (e) => {
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      if (!isDropdownOpen) {
        setIsDropdownOpen(true);
      }
      if (searchResults.length > 0) {
        setActiveSuggestionIdx((prev) =>
          prev < searchResults.length - 1 ? prev + 1 : 0
        );
      }
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      if (!isDropdownOpen) {
        setIsDropdownOpen(true);
      }
      if (searchResults.length > 0) {
        setActiveSuggestionIdx((prev) =>
          prev > 0 ? prev - 1 : searchResults.length - 1
        );
      }
    } else if (e.key === 'Enter') {
      if (isDropdownOpen && searchResults.length > 0) {
        e.preventDefault();
        const chosen =
          activeSuggestionIdx >= 0 ? searchResults[activeSuggestionIdx] : searchResults[0];
        if (chosen) handleSelectFood(chosen);
      }
    } else if (e.key === 'Escape') {
      if (isDropdownOpen) {
        e.preventDefault();
        e.stopPropagation();
        setIsDropdownOpen(false);
        setActiveSuggestionIdx(-1);
      }
    }
  };

  const handleAddSelectedFood = async (e) => {
    e.preventDefault();
    if (actionLockRef.current || isSaving || !selectedFood) return;

    if (selectedPreview.error || !selectedPreview.result) {
      setFormError(selectedPreview.error || 'Enter a valid quantity.');
      return;
    }

    actionLockRef.current = true;
    setIsSaving(true);
    setFormError('');

    const payload = {
      food_name: selectedFood.brand ? `${selectedFood.name} (${selectedFood.brand})` : selectedFood.name,
      food_source: selectedFood.source,
      food_external_id: selectedFood.external_id,
      meal_type: portionMeal,
      meal_category: portionMeal,
      quantity: Number(portionQty),
      unit: portionUnit,
      serving: `${Number(portionQty)} ${portionUnit}`,
      consumed_at: selectedDate,
      consumption_date: selectedDate,
      reference_nutrition: {
        base_quantity: selectedFood.base_quantity,
        base_unit: selectedFood.base_unit,
        serving_size: selectedFood.serving_size,
        serving_unit: selectedFood.serving_unit,
        piece_weight: selectedFood.piece_weight,
        piece_unit: selectedFood.piece_unit,
        density_g_per_ml: selectedFood.density_g_per_ml || null,
        serving_description: selectedFood.serving_description,
        source_food_id: selectedFood.source_food_id || selectedFood.external_id || null,
        category: selectedFood.category || null,
        calories: selectedFood.calories,
        protein: selectedFood.protein,
        carbohydrates: selectedFood.carbohydrates,
        fat: selectedFood.fat,
        fiber: selectedFood.fiber ?? null,
        sugar: selectedFood.sugar ?? null,
        saturated_fat: selectedFood.saturated_fat ?? null,
        micronutrients: selectedFood.micronutrients,
      },
    };

    try {
      await addFoodEntry(payload, selectedDate);
      setIsAddModalOpen(false);
      setSelectedFood(null);
      showToast({
        title: 'Food Added to Diary',
        message: `${payload.food_name} (${payload.serving}) saved to ${portionMeal}.`,
        type: 'success',
      });
    } catch (err) {
      const msg = err.message || 'Could not save food entry.';
      setFormError(msg);
      showToast({
        title: 'Save Failed',
        message: msg,
        type: 'error',
      });
    } finally {
      actionLockRef.current = false;
      setIsSaving(false);
    }
  };

  const handleAddManualFood = async (e) => {
    e.preventDefault();
    if (actionLockRef.current || isSaving) return;

    if (!manualForm.name.trim()) {
      setFormError('Food name is required.');
      return;
    }
    const qtyNum = Number(manualForm.quantity);
    if (!manualForm.quantity || Number.isNaN(qtyNum) || qtyNum <= 0) {
      setFormError('Quantity must be greater than zero.');
      return;
    }

    const toOpt = (val) => {
      if (val === '' || val === null || val === undefined) return null;
      const n = Number(val);
      return Number.isFinite(n) && n >= 0 ? n : null;
    };

    const cal = toOpt(manualForm.calories);
    const pro = toOpt(manualForm.protein);
    const carb = toOpt(manualForm.carbs);
    const fat = toOpt(manualForm.fat);
    if (cal === null && pro === null && carb === null && fat === null) {
      setFormError('Please enter at least calories or one macronutrient value.');
      return;
    }

    actionLockRef.current = true;
    setIsSaving(true);
    setFormError('');

    const payload = {
      food_name: manualForm.name.trim(),
      food_source: 'manual',
      meal_type: manualForm.meal,
      meal_category: manualForm.meal,
      quantity: qtyNum,
      unit: manualForm.unit,
      serving: `${qtyNum} ${manualForm.unit}`,
      calories: cal,
      protein: pro,
      carbohydrates: carb,
      fat: fat,
      consumed_at: selectedDate,
      consumption_date: selectedDate,
    };

    try {
      await addFoodEntry(payload, selectedDate);
      setIsAddModalOpen(false);
      setManualForm(EMPTY_MANUAL_FORM);
      showToast({
        title: 'Food Added to Diary',
        message: `${payload.food_name} saved to ${payload.meal_type}.`,
        type: 'success',
      });
    } catch (err) {
      const msg = err.message || 'Could not save food entry.';
      setFormError(msg);
      showToast({
        title: 'Save Failed',
        message: msg,
        type: 'error',
      });
    } finally {
      actionLockRef.current = false;
      setIsSaving(false);
    }
  };

  const handleOpenEdit = (item) => {
    setEditingEntry(item);
    setEditError('');
    setEditForm({
      food_name: item.food_name || item.name || '',
      meal_type: item.meal_type === 'Evening Snack' ? 'Snacks' : item.meal_type || 'Breakfast',
      quantity: String(item.quantity ?? item.portion_quantity ?? 1),
      unit: item.unit || 'serving',
      calories: item.calories !== null && item.calories !== undefined ? String(item.calories) : '',
      protein: item.protein !== null && item.protein !== undefined ? String(item.protein) : '',
      carbohydrates:
        item.carbohydrates !== null && item.carbohydrates !== undefined
          ? String(item.carbohydrates)
          : '',
      fat: item.fat !== null && item.fat !== undefined ? String(item.fat) : '',
    });
  };

  const handleUpdateFood = async (e) => {
    e.preventDefault();
    if (!editingEntry || actionLockRef.current || isUpdating) return;

    const qtyNum = Number(editForm.quantity);
    if (!editForm.quantity || Number.isNaN(qtyNum) || qtyNum <= 0) {
      setEditError('Quantity must be greater than zero.');
      return;
    }
    if (!editForm.food_name.trim()) {
      setEditError('Food name cannot be empty.');
      return;
    }
    if (editingEntry.reference_nutrition && editPreview.error) {
      setEditError(editPreview.error);
      return;
    }

    actionLockRef.current = true;
    setIsUpdating(true);
    setEditError('');

    const payload = {
      food_name: editForm.food_name.trim(),
      meal_type: editForm.meal_type,
      meal_category: editForm.meal_type,
      quantity: qtyNum,
      unit: editForm.unit,
      serving: `${qtyNum} ${editForm.unit}`,
    };

    // If no proportional reference nutrition exists, pass explicit edited macros
    if (!editingEntry.reference_nutrition) {
      const toOpt = (val) => (val === '' || val === null ? null : Number(val));
      payload.calories = toOpt(editForm.calories);
      payload.protein = toOpt(editForm.protein);
      payload.carbohydrates = toOpt(editForm.carbohydrates);
      payload.fat = toOpt(editForm.fat);
    }

    try {
      await updateFoodEntry(editingEntry.id, payload, selectedDate);
      setEditingEntry(null);
      showToast({
        title: 'Food Entry Updated',
        message: `Updated ${payload.food_name} (${payload.serving}) in ${payload.meal_type}.`,
        type: 'success',
      });
    } catch (err) {
      const msg = err.message || 'Could not update food entry.';
      setEditError(msg);
      showToast({
        title: 'Update Failed',
        message: msg,
        type: 'error',
      });
    } finally {
      actionLockRef.current = false;
      setIsUpdating(false);
    }
  };

  const handleConfirmDelete = async () => {
    if (!deleteTarget || actionLockRef.current) return;
    actionLockRef.current = true;
    setDeletingId(deleteTarget.id);
    try {
      await deleteFoodEntry(deleteTarget.id, selectedDate);
      await loadPlannedMeals(selectedDate);
      showToast({
        title: 'Entry Deleted',
        message: `Removed ${deleteTarget.food_name || deleteTarget.name} from your diary.`,
        type: 'info',
      });
      setDeleteTarget(null);
    } catch (err) {
      showToast({
        title: 'Delete Failed',
        message: err.message || 'Could not remove food entry.',
        type: 'error',
      });
    } finally {
      actionLockRef.current = false;
      setDeletingId(null);
    }
  };

  // Compute allowed edit units when reference_nutrition exists
  const allowedEditUnits = useMemo(() => {
    const ref = editingEntry?.reference_nutrition;
    if (!ref) return ['g', 'ml', 'serving', 'piece'];
    const baseU = ref.base_unit || 'g';
    const units = [baseU];
    if (ref.density_g_per_ml && (baseU === 'g' || baseU === 'ml')) {
      units.push(baseU === 'g' ? 'ml' : 'g');
    }
    if (ref.serving_size && (ref.serving_unit === baseU || ref.density_g_per_ml)) units.push('serving');
    if (ref.piece_weight && ref.piece_unit === baseU) units.push('piece');
    return Array.from(new Set(units));
  }, [editingEntry]);

  return (
    <div className="space-y-7">
      {/* Top Toolbar: Date Navigation & Add Food Button */}
      <section className="card-floating rounded-3xl p-6 border border-[#176B38]/10 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-[#DDF5D9] px-3 py-0.5 text-xs font-bold text-[#176B38] border border-[#176B38]/15 mb-2">
            <Sparkles className="h-3 w-3" />
            <span>Personal Daily Log</span>
          </div>
          <h2 className="text-xl font-extrabold text-[#202B25] font-display">Daily Meal Log</h2>
          <p className="text-xs text-[#617268] mt-0.5">
            Search USDA &amp; OpenFoodFacts databases, log portions, and track nutrients for{' '}
            <strong className="text-[#176B38]">
              {formatReadableDate(selectedDate)} ({selectedDate})
            </strong>
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <div className="inline-flex items-center rounded-2xl border border-[#176B38]/20 bg-[#FAF8F0] p-1 shadow-2xs">
            <button
              type="button"
              onClick={() => setSelectedDate((d) => shiftIsoDate(d, -1))}
              className="rounded-xl p-1.5 text-[#176B38] hover:bg-[#DDF5D9] transition-colors cursor-pointer"
              aria-label="Previous day"
              title="Previous day"
            >
              <ChevronLeft className="h-4 w-4" />
            </button>
            <div className="flex items-center gap-1.5 px-2.5">
              <Calendar className="h-3.5 w-3.5 text-[#176B38]" />
              <input
                type="date"
                value={selectedDate}
                onChange={(e) => e.target.value && setSelectedDate(e.target.value)}
                className="bg-transparent text-xs font-bold text-[#202B25] focus:outline-none"
                aria-label="Select food diary date"
              />
            </div>
            <button
              type="button"
              onClick={() => setSelectedDate((d) => shiftIsoDate(d, 1))}
              className="rounded-xl p-1.5 text-[#176B38] hover:bg-[#DDF5D9] transition-colors cursor-pointer"
              aria-label="Next day"
              title="Next day"
            >
              <ChevronRight className="h-4 w-4" />
            </button>
          </div>

          {selectedDate !== todayIso && (
            <button
              type="button"
              onClick={() => setSelectedDate(todayIso)}
              className="rounded-2xl border border-[#176B38]/20 bg-white px-3.5 py-2 text-xs font-bold text-[#176B38] hover:bg-[#DDF5D9]/60 transition-colors cursor-pointer"
            >
              Today
            </button>
          )}

          <button
            type="button"
            onClick={() => handleOpenAddModal('Breakfast')}
            className="inline-flex items-center gap-2 rounded-2xl bg-gradient-to-r from-[#176B38] to-[#1F7A43] hover:from-[#135A2E] hover:to-[#176B38] px-5 py-2.5 text-xs font-bold text-white shadow-md hover:shadow-lg transition-all cursor-pointer"
          >
            <Plus className="h-4 w-4" />
            Add Food
          </button>
        </div>
      </section>

      {/* ================================================================== */}
      {/* SECTION 1: TODAY'S MEAL PLAN (PLANNED SCHEDULE ONLY)               */}
      {/* ================================================================== */}
      <section className="card-floating rounded-3xl p-5 sm:p-6 border border-[#176B38]/15 bg-white space-y-4">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
          <div className="flex items-start gap-3">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-2xl bg-[#DCFCE7] text-[#166534] border border-[#166534]/15">
              <CalendarDays className="h-5 w-5" />
            </div>
            <div>
              <div className="flex items-center gap-2 flex-wrap">
                <h3 className="text-base font-extrabold text-[#1E293B] font-display">
                  Today&apos;s Meal Plan
                </h3>
                {plannedData?.schedule_state === 'active' && (
                  <span className="rounded-full bg-[#DCFCE7] px-2.5 py-0.5 text-[11px] font-bold text-[#166534]">
                    Cycle {plannedData.cycle_number} • Day {plannedData.day_number}
                  </span>
                )}
                <span className="rounded-full bg-slate-100 border border-slate-200 px-2.5 py-0.5 text-[10px] font-bold text-[#475569]">
                  Planned Only — Confirm eating to add to Actual Intake
                </span>
              </div>
              <p className="text-xs text-[#617268] mt-0.5">
                {plannedData?.active_plan?.plan_title
                  ? `${plannedData.active_plan.plan_title} • ${plannedData.adherence?.today_completed ?? 0}/5 completed${
                      plannedData.adherence?.today_skipped ? ` • ${plannedData.adherence.today_skipped} skipped` : ''
                    }`
                  : 'Synchronized 7-day diet schedule for your selected calendar date.'}
              </p>
            </div>
          </div>

          <Link
            to="/diet-plan"
            className="inline-flex items-center gap-1.5 rounded-xl bg-[#F8FAF7] hover:bg-[#DCFCE7] border border-[#176B38]/15 px-3.5 py-2 text-xs font-bold text-[#166534] shrink-0"
          >
            <span>Manage 7-Day Plan</span>
            <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>

        {plannedSchemaWarning ? (
          <div className="rounded-2xl bg-amber-50 border border-amber-200 p-4 flex items-start gap-2.5 text-xs text-amber-900">
            <AlertTriangle className="h-4 w-4 text-amber-600 shrink-0 mt-0.5" />
            <span>{plannedSchemaWarning}</span>
          </div>
        ) : plannedLoading ? (
          <div className="py-6 flex items-center justify-center text-xs text-[#64748B]">
            <Loader2 className="h-4.5 w-4.5 animate-spin text-[#166534] mr-2" />
            Loading scheduled meals for {selectedDate}...
          </div>
        ) : !plannedData?.has_active_plan ? (
          <div className="rounded-2xl bg-[#FAF8F0] border border-dashed border-[#176B38]/25 p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div>
              <p className="text-xs font-extrabold text-[#202B25]">
                No Active 7-Day Meal Plan Scheduled
              </p>
              <p className="text-[11px] text-[#617268] mt-0.5">
                Activate a generated plan on the Diet Plan page to automatically schedule your 5 daily meals here.
              </p>
            </div>
            <Link
              to="/diet-plan"
              className="inline-flex items-center gap-1.5 rounded-xl bg-[#166534] hover:bg-[#14532D] text-white px-4 py-2 text-xs font-bold shrink-0"
            >
              <span>Activate a Plan</span>
              <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>
        ) : plannedData.schedule_state === 'upcoming' ? (
          <div className="rounded-2xl bg-[#FAF8F0] border border-[#176B38]/15 p-4 text-xs text-[#4D5E54]">
            Your active meal plan (<strong>{plannedData.active_plan?.plan_title}</strong>) begins on{' '}
            <strong>{plannedData.active_plan?.activation_start_date}</strong> ({plannedData.schedule_context?.days_until_start}{' '}
            day(s) from {selectedDate}). Upcoming Day 1 preview includes{' '}
            {(plannedData.upcoming_day1_preview || []).map((m) => m.dish_name).join(', ') || '5 meals'}.
          </div>
        ) : (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            {(plannedData.planned_meals || []).map((meal) => {
              const isBusy = busyOccurrenceId === meal.occurrence_id;
              const isCompleted = meal.status === 'completed';
              const isSkipped = meal.status === 'skipped';
              const statusPill = isCompleted
                ? 'bg-[#DCFCE7] text-[#166534] border-[#166534]/20'
                : isSkipped
                ? 'bg-amber-50 text-amber-800 border-amber-200'
                : meal.is_modified || meal.status === 'modified'
                ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                : 'bg-slate-100 text-slate-600 border-slate-200';

              return (
                <div
                  key={meal.occurrence_id || meal.meal_plan_item_id}
                  className="rounded-2xl border border-slate-200/80 bg-[#FAF8F0]/60 p-4 flex flex-col justify-between gap-3"
                >
                  <div>
                    <div className="flex items-center justify-between gap-2">
                      <span className="rounded-full bg-[#DCFCE7] px-2.5 py-0.5 text-[11px] font-bold text-[#166534]">
                        {meal.meal_slot}
                      </span>
                      <span className={`rounded-full border px-2.5 py-0.5 text-[10px] font-bold capitalize ${statusPill}`}>
                        {isCompleted
                          ? 'Completed & Logged'
                          : meal.is_modified && meal.status !== 'skipped'
                          ? 'Modified'
                          : meal.status}
                      </span>
                    </div>

                    <h4 className="mt-2 text-sm font-extrabold text-[#1E293B]">{meal.dish_name}</h4>

                    <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] font-semibold text-[#475569]">
                      <span className="text-[#166534]">{formatNutrientAmount(meal.nutritional_totals?.calories, 'kcal')}</span>
                      <span>P: {formatNutrientAmount(meal.nutritional_totals?.protein, 'g')}</span>
                      <span>C: {formatNutrientAmount(meal.nutritional_totals?.carbohydrates, 'g')}</span>
                      <span>F: {formatNutrientAmount(meal.nutritional_totals?.fat, 'g')}</span>
                      <span>Fiber: {formatNutrientAmount(meal.nutritional_totals?.fiber, 'g')}</span>
                      <span>Iron: {formatNutrientAmount(meal.micronutrient_totals?.iron?.amount, 'mg')}</span>
                    </div>

                    <p className="mt-2 text-[11px] text-[#64748B]">
                      {(meal.ingredients || []).map((i) => `${i.name} (${i.grams}${i.unit || 'g'})`).join(' • ')}
                    </p>
                  </div>

                  <div className="pt-2.5 border-t border-slate-200/70 flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <button
                        type="button"
                        onClick={() => handleOpenChangeOccurrence(meal)}
                        disabled={isBusy}
                        className="inline-flex items-center gap-1 rounded-lg bg-white hover:bg-[#DCFCE7] border border-slate-200 px-2.5 py-1.5 text-[11px] font-bold text-[#166534] cursor-pointer disabled:opacity-50"
                      >
                        <ArrowLeftRight className="h-3 w-3" />
                        <span>Change with Suggestions</span>
                      </button>
                      <button
                        type="button"
                        onClick={() => handleOpenEditOccurrence(meal)}
                        disabled={isBusy}
                        className="inline-flex items-center gap-1 rounded-lg bg-white hover:bg-slate-100 border border-slate-200 px-2.5 py-1.5 text-[11px] font-bold text-[#334155] cursor-pointer disabled:opacity-50"
                      >
                        <SlidersHorizontal className="h-3 w-3" />
                        <span>Edit Manually</span>
                      </button>
                    </div>

                    <div className="flex items-center gap-1.5">
                      <button
                        type="button"
                        onClick={() => handleConfirmConsumeOccurrence(meal)}
                        disabled={isBusy || isCompleted}
                        className={`inline-flex items-center gap-1 rounded-lg px-2.5 py-1.5 text-[11px] font-bold cursor-pointer disabled:cursor-default ${
                          isCompleted
                            ? 'bg-[#DCFCE7] text-[#166534] border border-[#166534]/20'
                            : 'bg-[#166534] hover:bg-[#14532D] text-white'
                        }`}
                      >
                        {isBusy ? <Loader2 className="h-3 w-3 animate-spin" /> : <CheckCircle2 className="h-3 w-3" />}
                        <span>{isCompleted ? 'Logged' : 'Mark as Eaten'}</span>
                      </button>

                      {!isSkipped && (
                        <button
                          type="button"
                          onClick={() => handleSkipOccurrence(meal)}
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
        )}
      </section>

      {/* ================================================================== */}
      {/* SECTION 2: ACTUAL FOOD CONSUMPTION (LOGGED ENTRIES & TOTALS)       */}
      {/* ================================================================== */}
      <div className="flex items-center justify-between pt-1">
        <div>
          <h3 className="text-base font-extrabold text-[#202B25] font-display">
            Actual Food Consumption ({selectedDate})
          </h3>
          <p className="text-xs text-[#617268]">
            Includes confirmed meal-plan logs and ordinary foods added manually or via food search.
          </p>
        </div>
      </div>

      {/* Daily Macronutrient Totals */}
      <section className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4 sm:gap-5">
        {[
          {
            key: 'calories',
            label: 'Total Calories',
            val: totals.calories,
            target: targets.calories,
            unit: 'kcal',
            icon: Flame,
            iconClass: 'bg-[#DDF5D9] text-[#176B38] border-[#176B38]/15',
            barColor: 'emerald',
          },
          {
            key: 'protein',
            label: 'Protein Total',
            val: totals.protein,
            target: targets.protein,
            unit: 'g',
            icon: Beef,
            iconClass: 'bg-[#DDF5D9] text-[#176B38] border-[#176B38]/15',
            barColor: 'forest',
          },
          {
            key: 'carbohydrates',
            label: 'Carbohydrates Total',
            val: totals.carbohydrates,
            target: targets.carbs,
            unit: 'g',
            icon: Wheat,
            iconClass: 'bg-[#CCFBF1] text-[#0F766E] border-[#0F766E]/20',
            barColor: 'teal',
          },
          {
            key: 'fat',
            label: 'Healthy Fats Total',
            val: totals.fat,
            target: targets.fat,
            unit: 'g',
            icon: Droplets,
            iconClass: 'bg-[#FEF3C7] text-[#92400E] border-[#F59E0B]/20',
            barColor: 'amber',
          },
        ].map((card) => {
          const Icon = card.icon;
          const macroMeta = summary?.macros?.[card.key];
          const isPartial = macroMeta?.status === 'partial';
          const isUnavail = macroMeta?.status === 'unavailable';

          return (
            <div
              key={card.key}
              className="card-floating rounded-3xl p-5 border border-[#176B38]/10 flex flex-col justify-between"
            >
              <div>
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold uppercase tracking-wider text-[#617268]">
                    {card.label}
                  </span>
                  <span className={`flex h-9 w-9 items-center justify-center rounded-2xl border ${card.iconClass}`}>
                    <Icon className="h-4.5 w-4.5" />
                  </span>
                </div>
                <p className="mt-2 text-2xl font-extrabold text-[#202B25] font-display">
                  {isUnavail ? (
                    <span className="text-base text-slate-400">Unavailable</span>
                  ) : (
                    <>
                      {Number(card.val || 0).toLocaleString()}{' '}
                      <span className="text-xs font-medium text-[#617268]">
                        / {card.target.toLocaleString()} {card.unit}
                      </span>
                    </>
                  )}
                </p>
                {isPartial && (
                  <p className="mt-1 text-[11px] font-semibold text-amber-700">
                    Partial total ({macroMeta.available_entries}/{summary.total_entries} items)
                  </p>
                )}
              </div>
              <ProgressBar
                value={isUnavail ? 0 : Number(card.val || 0)}
                max={card.target}
                color={card.barColor}
                height="h-2"
                className="mt-4"
              />
            </div>
          );
        })}
      </section>

      {/* Additional Daily Macro Metrics: Fiber, Sugar, Saturated Fat */}
      <section className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        {[
          { key: 'fiber', label: 'Dietary Fiber', unit: 'g' },
          { key: 'sugar', label: 'Total Sugar', unit: 'g' },
          { key: 'saturated_fat', label: 'Saturated Fat', unit: 'g' },
        ].map((ext) => {
          const meta = summary?.macros?.[ext.key];
          const val = meta?.total;
          const st = meta?.status || 'empty';
          return (
            <div
              key={ext.key}
              className="card-floating rounded-2xl px-4 py-3.5 border border-[#176B38]/10 flex items-center justify-between gap-3"
            >
              <div>
                <p className="text-[11px] font-bold uppercase tracking-wider text-[#617268]">
                  {ext.label}
                </p>
                <p className="mt-0.5 text-base font-extrabold text-[#202B25] font-display">
                  {val !== null && val !== undefined ? `${val} ${ext.unit}` : 'Unavailable'}
                </p>
              </div>
              <span
                className={`rounded-full px-2.5 py-0.5 text-[10px] font-semibold ${
                  st === 'complete'
                    ? 'bg-[#DDF5D9] text-[#176B38]'
                    : st === 'partial'
                    ? 'bg-amber-50 text-amber-700'
                    : 'bg-slate-100 text-slate-500'
                }`}
              >
                {st === 'complete'
                  ? 'Complete'
                  : st === 'partial'
                  ? `Partial (${meta.available_entries}/${summary.total_entries})`
                  : st === 'unavailable'
                  ? 'Unavailable'
                  : 'No entries'}
              </span>
            </div>
          );
        })}
      </section>

      {/* Micronutrient Summary Breakdown */}
      <section className="card-floating rounded-3xl p-5 sm:p-6 border border-[#176B38]/10">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
          <div className="flex items-center gap-2.5">
            <span className="flex h-9 w-9 items-center justify-center rounded-2xl bg-[#DDF5D9] text-[#176B38] border border-[#176B38]/15">
              <Pill className="h-4.5 w-4.5" />
            </span>
            <div>
              <h3 className="text-sm font-extrabold text-[#202B25] font-display">
                Daily Micronutrients Overview
              </h3>
              <p className="text-[11px] text-[#617268]">
                Calculated only from entries with verified data — missing nutrients are marked Unavailable
              </p>
            </div>
          </div>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3">
          {TRACKED_MICRONUTRIENTS.map(({ key, label, unit }) => {
            const item = summary?.micronutrients?.[key];
            const total = item?.total;
            const status = item?.status || 'empty';
            const badgeText =
              status === 'complete'
                ? 'Complete'
                : status === 'partial'
                ? `Partial (${item.available_entries}/${summary.total_entries})`
                : status === 'unavailable'
                ? 'Unavailable'
                : 'No entries';

            return (
              <div
                key={key}
                className="rounded-2xl bg-[#FAF8F0]/90 border border-[#176B38]/10 px-3.5 py-3"
              >
                <p className="text-[11px] font-bold text-[#617268] truncate">{label}</p>
                <p className="mt-1 text-sm font-extrabold text-[#202B25] font-display">
                  {total !== null && total !== undefined ? `${total} ${unit}` : 'Unavailable'}
                </p>
                <span
                  className={`mt-1 inline-block rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                    status === 'complete'
                      ? 'bg-[#DDF5D9] text-[#176B38]'
                      : status === 'partial'
                      ? 'bg-amber-50 text-amber-700'
                      : 'bg-slate-100 text-slate-500'
                  }`}
                >
                  {badgeText}
                </span>
              </div>
            );
          })}
        </div>
      </section>

      {/* Error Banner */}
      {loadError && (
        <div
          role="alert"
          className="rounded-2xl border border-rose-200 bg-rose-50 px-5 py-4 flex items-center justify-between gap-3 text-xs text-rose-700"
        >
          <div className="flex items-center gap-2.5">
            <AlertCircle className="h-4.5 w-4.5 shrink-0" />
            <span className="font-medium">{loadError}</span>
          </div>
          <button
            type="button"
            onClick={() => loadDiary(selectedDate, true)}
            className="rounded-xl bg-white border border-rose-200 px-3 py-1.5 font-bold hover:bg-rose-100 cursor-pointer"
          >
            Retry
          </button>
        </div>
      )}

      {/* Meal Sections / Loading / Empty State */}
      {isLoading ? (
        <div className="card-floating rounded-3xl p-12 text-center border border-[#176B38]/10">
          <Loader2 className="h-7 w-7 animate-spin text-[#166534] mx-auto mb-2.5" />
          <p className="text-sm font-bold text-[#202B25] font-display">Loading your food diary...</p>
        </div>
      ) : !hasEntries ? (
        <div className="card-floating rounded-3xl p-10 text-center border border-[#176B38]/10">
          <div className="inline-flex items-center justify-center h-14 w-14 rounded-2xl bg-[#DDF5D9] text-[#176B38] mb-3">
            <UtensilsCrossed className="h-7 w-7" />
          </div>
          <h3 className="text-base font-extrabold text-[#202B25] font-display">
            No food entries yet.
          </h3>
          <p className="text-xs text-[#617268] mt-1 max-w-md mx-auto leading-relaxed">
            No meals recorded yet for <strong className="text-[#202B25]">{selectedDate}</strong>.
            Search USDA or OpenFoodFacts to log your first meal.
          </p>
          <button
            type="button"
            onClick={() => handleOpenAddModal('Breakfast')}
            className="mt-5 inline-flex items-center gap-2 rounded-2xl bg-[#166534] hover:bg-[#14532D] px-5 py-2.5 text-xs font-bold text-white shadow-sm transition-colors cursor-pointer"
          >
            <Plus className="h-4 w-4" />
            Add Food
          </button>
        </div>
      ) : (
        <section className="space-y-5">
          {meals.map((mealGroup) => {
            const MealIcon = MEAL_ICONS[mealGroup.meal] || Sun;
            const mealSubtotal = mealGroup.items.reduce(
              (acc, item) => ({
                calories: acc.calories + Number(item.calories || 0),
                protein: acc.protein + Number(item.protein || 0),
                carbs: acc.carbs + Number(item.carbohydrates ?? item.carbs ?? 0),
                fat: acc.fat + Number(item.fat || 0),
              }),
              { calories: 0, protein: 0, carbs: 0, fat: 0 }
            );

            return (
              <div
                key={mealGroup.id}
                className="card-floating rounded-3xl border border-[#176B38]/10 overflow-hidden"
              >
                <div className="flex flex-wrap items-center justify-between gap-3 px-6 py-4 bg-[#FAF8F0]/80 border-b border-[#176B38]/10">
                  <div className="flex items-center gap-3">
                    <span className="flex h-10 w-10 items-center justify-center rounded-2xl bg-[#DDF5D9] text-[#176B38] border border-[#176B38]/15">
                      <MealIcon className="h-5 w-5" />
                    </span>
                    <div>
                      <h3 className="text-base font-extrabold text-[#202B25] font-display">
                        {mealGroup.meal}
                      </h3>
                      <p className="text-xs text-[#617268] font-medium">
                        {mealGroup.items.length} item{mealGroup.items.length === 1 ? '' : 's'}
                      </p>
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center gap-3">
                    <div className="flex items-center gap-2 text-xs">
                      <span className="rounded-full bg-[#DDF5D9] border border-[#176B38]/15 px-3 py-1 font-bold text-[#176B38]">
                        {Math.round(mealSubtotal.calories * 10) / 10} kcal
                      </span>
                      <span className="hidden sm:inline-block text-[#617268] font-medium">
                        P: {Math.round(mealSubtotal.protein * 10) / 10}g &bull; C:{' '}
                        {Math.round(mealSubtotal.carbs * 10) / 10}g &bull; F:{' '}
                        {Math.round(mealSubtotal.fat * 10) / 10}g
                      </span>
                    </div>
                    <button
                      type="button"
                      onClick={() =>
                        handleOpenAddModal(
                          mealGroup.meal === 'Evening Snack' ? 'Snacks' : mealGroup.meal
                        )
                      }
                      className="inline-flex items-center gap-1 rounded-2xl bg-white border border-[#176B38]/20 px-3 py-1.5 text-xs font-bold text-[#176B38] hover:bg-[#DDF5D9]/70 transition-colors shadow-2xs cursor-pointer"
                    >
                      <Plus className="h-3.5 w-3.5" />
                      Add
                    </button>
                  </div>
                </div>

                <div className="overflow-x-auto">
                  <table className="w-full text-left border-collapse">
                    <thead>
                      <tr className="border-b border-[#176B38]/10 text-[11px] font-bold uppercase tracking-wider text-[#617268] bg-[#FAF8F0]/40">
                        <th className="py-3 px-6">Food Item</th>
                        <th className="py-3 px-4">Portion</th>
                        <th className="py-3 px-4 text-right">Calories</th>
                        <th className="py-3 px-4 text-right">Protein</th>
                        <th className="py-3 px-4 text-right">Carbs</th>
                        <th className="py-3 px-4 text-right">Fat</th>
                        <th className="py-3 px-4 text-right">Actions</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#176B38]/10 text-sm">
                      {mealGroup.items.map((item) => (
                        <tr key={item.id} className="hover:bg-[#DDF5D9]/20 transition-colors">
                          <td className="py-3.5 px-6 font-bold text-[#202B25]">
                            <div className="flex flex-col">
                              <span className="inline-flex items-center gap-2">
                                <span className="h-2 w-2 rounded-full bg-[#10B981] shrink-0" />
                                <span>{item.food_name || item.name}</span>
                              </span>
                              <span className="ml-4 mt-0.5 text-[10px] font-semibold text-[#617268]">
                                Source: {SOURCE_LABELS[item.food_source] || item.food_source || 'Manual'}
                              </span>
                            </div>
                          </td>
                          <td className="py-3.5 px-4 text-xs font-medium text-[#617268]">
                            {item.serving || `${item.quantity} ${item.unit || 'serving'}`}
                          </td>
                          <td className="py-3.5 px-4 text-right font-extrabold text-[#176B38]">
                            {formatMacroCell(item.calories, 'kcal')}
                          </td>
                          <td className="py-3.5 px-4 text-right text-xs font-medium text-[#4D5E54]">
                            {formatMacroCell(item.protein, 'g')}
                          </td>
                          <td className="py-3.5 px-4 text-right text-xs font-medium text-[#4D5E54]">
                            {formatMacroCell(item.carbohydrates ?? item.carbs, 'g')}
                          </td>
                          <td className="py-3.5 px-4 text-right text-xs font-medium text-[#4D5E54]">
                            {formatMacroCell(item.fat, 'g')}
                          </td>
                          <td className="py-3.5 px-4 text-right">
                            <div className="inline-flex items-center gap-1">
                              <button
                                type="button"
                                onClick={() => handleOpenEdit(item)}
                                className="inline-flex items-center justify-center rounded-xl p-1.5 text-[#617268] hover:bg-[#DDF5D9] hover:text-[#176B38] transition-colors cursor-pointer"
                                aria-label={`Edit ${item.food_name || item.name}`}
                                title="Edit food entry"
                              >
                                <Pencil className="h-4 w-4" />
                              </button>
                              <button
                                type="button"
                                disabled={deletingId === item.id}
                                onClick={() => setDeleteTarget(item)}
                                className="inline-flex items-center justify-center rounded-xl p-1.5 text-[#617268] hover:bg-rose-50 hover:text-rose-600 disabled:opacity-50 transition-colors cursor-pointer"
                                aria-label={`Remove ${item.food_name || item.name}`}
                                title="Delete food entry"
                              >
                                {deletingId === item.id ? (
                                  <Loader2 className="h-4 w-4 animate-spin" />
                                ) : (
                                  <Trash2 className="h-4 w-4" />
                                )}
                              </button>
                            </div>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            );
          })}
        </section>
      )}

      {/* ================================================================== */}
      {/* ADD FOOD MODAL (USDA + OPENFOODFACTS SEARCH OR MANUAL ENTRY)       */}
      {/* ================================================================== */}
      <Modal
        isOpen={isAddModalOpen}
        onClose={() => !isSaving && setIsAddModalOpen(false)}
        title="Add Food to Diary"
        subtitle={`Logging nutrition entry for ${selectedDate}`}
        maxWidth="max-w-3xl"
      >
        <div
          className={`space-y-4 max-h-[75vh] overflow-y-auto pr-1 ${
            entryMode === 'search' && !selectedFood && isDropdownOpen ? 'min-h-[360px]' : ''
          }`}
        >
          {/* Mode Switcher */}
          <div className="inline-flex rounded-2xl border border-[#176B38]/15 bg-[#FAF8F0] p-1">
            {[
              { id: 'search', label: 'Search USDA & OpenFoodFacts' },
              { id: 'manual', label: 'Manual Entry' },
            ].map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => {
                  setEntryMode(tab.id);
                  setFormError('');
                }}
                className={`rounded-xl px-4 py-2 text-xs font-bold transition-all cursor-pointer ${
                  entryMode === tab.id
                    ? 'bg-[#176B38] text-white shadow-xs'
                    : 'text-[#617268] hover:text-[#176B38]'
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>

          {entryMode === 'search' ? (
            <div className="space-y-4">
              {/* Live Autocomplete Search Input + Source Filter */}
              {!selectedFood && (
                <div ref={searchContainerRef} className="relative space-y-2.5">
                  <div className="flex flex-col sm:flex-row gap-2.5">
                    <div className="relative flex-1">
                      <Search
                        className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-[#617268]"
                        aria-hidden="true"
                      />
                      <input
                        ref={searchInputRef}
                        type="text"
                        role="combobox"
                        aria-autocomplete="list"
                        aria-expanded={isDropdownOpen}
                        aria-controls="food-autocomplete-listbox"
                        aria-activedescendant={
                          activeSuggestionIdx >= 0
                            ? `food-suggestion-${activeSuggestionIdx}`
                            : undefined
                        }
                        value={searchQuery}
                        onFocus={() => setIsDropdownOpen(true)}
                        onChange={(e) => {
                          setSearchQuery(e.target.value);
                          setIsDropdownOpen(true);
                        }}
                        onKeyDown={handleSearchKeyDown}
                        placeholder="Start typing a food name (e.g., Chicken, Banana, Oats, Rice)..."
                        className="w-full rounded-2xl border border-[#176B38]/20 bg-[#FAF8F0] pl-10 pr-16 py-2.5 text-sm text-[#202B25] focus:border-[#176B38] focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#DDF5D9]"
                      />
                      <div className="absolute right-3 top-1/2 -translate-y-1/2 flex items-center gap-1.5">
                        {isSearching && (
                          <Loader2
                            className="h-4 w-4 animate-spin text-[#176B38]"
                            aria-label="Searching foods"
                          />
                        )}
                        {searchQuery && (
                          <button
                            type="button"
                            onClick={() => {
                              setSearchQuery('');
                              setSearchResults([]);
                              setHasSearched(false);
                              setSearchError('');
                              setSourceStatus(null);
                              setActiveSuggestionIdx(-1);
                              searchInputRef.current?.focus();
                            }}
                            className="rounded-lg p-1 text-[#617268] hover:bg-[#DDF5D9] hover:text-[#176B38] cursor-pointer"
                            aria-label="Clear food search"
                          >
                            <X className="h-3.5 w-3.5" />
                          </button>
                        )}
                      </div>
                    </div>

                    <select
                      value={sourceFilter}
                      onChange={(e) => setSourceFilter(e.target.value)}
                      className="rounded-2xl border border-[#176B38]/20 bg-[#FAF8F0] px-3.5 py-2.5 text-xs font-bold text-[#202B25] focus:border-[#176B38] focus:outline-none"
                      aria-label="Filter food database source"
                    >
                      <option value="all">All Databases</option>
                      <option value="ifct">Indian &amp; Curated (IFCT)</option>
                      <option value="usda">USDA Only</option>
                      <option value="openfoodfacts">OpenFoodFacts Only</option>
                    </select>
                  </div>

                  {/* Live Autocomplete Dropdown Directly Below Search Input */}
                  {isDropdownOpen && (
                    <div
                      id="food-autocomplete-listbox"
                      role="listbox"
                      aria-label="Food search suggestions"
                      className="absolute left-0 right-0 top-full mt-1.5 z-30 rounded-2xl border border-[#176B38]/20 bg-white shadow-xl overflow-hidden"
                    >
                      {searchQuery.trim().length < 2 ? (
                        <div className="px-4 py-3.5 text-xs text-[#617268] bg-[#FAF8F0]/60">
                          Start typing to search for food (at least 2 characters — results appear automatically).
                        </div>
                      ) : isSearching && searchResults.length === 0 ? (
                        <div className="flex items-center gap-2.5 px-4 py-4 text-xs font-semibold text-[#176B38]">
                          <Loader2 className="h-4 w-4 animate-spin shrink-0" />
                          <span>Searching USDA &amp; OpenFoodFacts for &ldquo;{searchQuery.trim()}&rdquo;...</span>
                        </div>
                      ) : searchError ? (
                        <div className="flex items-center gap-2 px-4 py-3.5 text-xs font-medium text-rose-700 bg-rose-50/70">
                          <AlertCircle className="h-4 w-4 shrink-0" />
                          <span>Unable to retrieve results — {searchError}</span>
                        </div>
                      ) : hasSearched && searchResults.length === 0 ? (
                        <div className="px-4 py-4 text-xs text-[#617268]">
                          No matching foods found for <strong>&ldquo;{searchQuery.trim()}&rdquo;</strong>. Try refining keywords or switch to Manual Entry.
                        </div>
                      ) : searchResults.length > 0 ? (
                        <div>
                          {sourceStatus && (
                            <div className="flex flex-wrap items-center justify-between gap-2 px-3.5 py-2 bg-[#FAF8F0] border-b border-[#176B38]/10 text-[10px]">
                              <div className="flex flex-wrap gap-1.5">
                                {Object.entries(sourceStatus).map(([src, st]) => (
                                  <span
                                    key={src}
                                    className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 font-semibold border ${
                                      st.status === 'ok'
                                        ? 'bg-[#DDF5D9]/60 text-[#176B38] border-[#176B38]/15'
                                        : st.status === 'unconfigured'
                                        ? 'bg-amber-50 text-amber-800 border-amber-200'
                                        : 'bg-rose-50 text-rose-700 border-rose-200'
                                    }`}
                                  >
                                    <Database className="h-2.5 w-2.5" />
                                    <span>{src.toUpperCase()}: {st.message}</span>
                                  </span>
                                ))}
                              </div>
                              <span className="text-[#617268] font-medium">
                                &uarr;&darr; navigate &bull; Enter select &bull; Esc close
                              </span>
                            </div>
                          )}

                          <div className="max-h-64 overflow-y-auto divide-y divide-[#176B38]/10">
                            {searchResults.map((food, idx) => {
                              const isActive = idx === activeSuggestionIdx;
                              return (
                                <button
                                  key={food.food_id}
                                  id={`food-suggestion-${idx}`}
                                  ref={(el) => {
                                    searchOptionRefs.current[idx] = el;
                                  }}
                                  type="button"
                                  role="option"
                                  aria-selected={isActive}
                                  onMouseEnter={() => setActiveSuggestionIdx(idx)}
                                  onClick={() => handleSelectFood(food)}
                                  className={`w-full text-left px-4 py-3 transition-colors cursor-pointer ${
                                    isActive
                                      ? 'bg-[#DDF5D9]/65 border-l-4 border-[#176B38]'
                                      : 'hover:bg-[#FAF8F0] border-l-4 border-transparent'
                                  }`}
                                >
                                  <div className="flex items-start justify-between gap-2">
                                    <div className="min-w-0">
                                      <p className="text-sm font-bold text-[#202B25] truncate">
                                        {food.name}
                                      </p>
                                      <p className="text-[11px] text-[#617268] mt-0.5 truncate">
                                        {food.brand ? `${food.brand} • ` : ''}
                                        Basis: {food.base_quantity} {food.base_unit}
                                        {food.serving_description
                                          ? ` • Serving: ${food.serving_description}`
                                          : ''}
                                      </p>
                                    </div>
                                    <span className="rounded-full bg-[#FAF8F0] border border-[#176B38]/20 px-2.5 py-0.5 text-[10px] font-bold text-[#176B38] shrink-0">
                                      {food.source_label}
                                    </span>
                                  </div>

                                  <div className="mt-1.5 flex flex-wrap gap-3 text-xs text-[#4D5E54]">
                                    <span className="font-bold text-[#176B38]">
                                      {food.calories !== null
                                        ? `${food.calories} kcal`
                                        : 'Calories N/A'}
                                    </span>
                                    <span>P: {food.protein !== null ? `${food.protein}g` : 'N/A'}</span>
                                    <span>
                                      C: {food.carbohydrates !== null ? `${food.carbohydrates}g` : 'N/A'}
                                    </span>
                                    <span>F: {food.fat !== null ? `${food.fat}g` : 'N/A'}</span>
                                  </div>
                                </button>
                              );
                            })}
                          </div>
                        </div>
                      ) : null}
                    </div>
                  )}

                  {!isDropdownOpen && searchQuery.trim().length < 2 && (
                    <p className="text-[11px] text-[#617268]">
                      Start typing any food name above — live suggestions from USDA FoodData Central &amp; OpenFoodFacts will appear automatically.
                    </p>
                  )}
                </div>
              )}

              {/* Step B: Selected Food Portion Calculator & Add Form */}
              {selectedFood && (
                <form onSubmit={handleAddSelectedFood} className="space-y-4 rounded-2xl border border-[#176B38]/20 bg-[#FAF8F0]/80 p-4">
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <span className="inline-flex items-center gap-1 rounded-full bg-[#DDF5D9] px-2.5 py-0.5 text-[10px] font-bold text-[#176B38] mb-1">
                        <CheckCircle2 className="h-3 w-3" />
                        Selected &bull; {selectedFood.source_label}
                      </span>
                      <h4 className="text-sm font-extrabold text-[#202B25]">
                        {selectedFood.name}
                        {selectedFood.brand ? ` (${selectedFood.brand})` : ''}
                      </h4>
                      <p className="text-[11px] text-[#617268] mt-0.5">
                        Original Reference: per {selectedFood.base_quantity} {selectedFood.base_unit}
                        {selectedFood.serving_description ? ` • Serving: ${selectedFood.serving_description}` : ''}
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() => {
                        setSelectedFood(null);
                        setIsDropdownOpen(true);
                        setTimeout(() => searchInputRef.current?.focus(), 0);
                      }}
                      className="rounded-xl border border-[#176B38]/20 bg-white px-3 py-1.5 text-[11px] font-bold text-[#176B38] hover:bg-[#DDF5D9]/50 cursor-pointer"
                    >
                      Change Food
                    </button>
                  </div>

                  {/* Quantity, Unit, Meal Controls */}
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                    <div>
                      <label htmlFor="portion-qty" className="block text-xs font-bold text-[#202B25] mb-1">
                        Quantity *
                      </label>
                      <input
                        id="portion-qty"
                        type="number"
                        min="0.1"
                        step="any"
                        required
                        value={portionQty}
                        onChange={(e) => setPortionQty(e.target.value)}
                        className="w-full rounded-xl border border-[#176B38]/20 bg-white px-3 py-2 text-sm font-semibold text-[#202B25] focus:border-[#176B38] focus:outline-none"
                      />
                    </div>
                    <div>
                      <label htmlFor="portion-unit" className="block text-xs font-bold text-[#202B25] mb-1">
                        Unit *
                      </label>
                      <select
                        id="portion-unit"
                        value={portionUnit}
                        onChange={(e) => setPortionUnit(e.target.value)}
                        className="w-full rounded-xl border border-[#176B38]/20 bg-white px-3 py-2 text-sm font-semibold text-[#202B25] focus:border-[#176B38] focus:outline-none"
                      >
                        {(selectedFood.supported_units || ['g']).map((u) => (
                          <option key={u} value={u}>
                            {u}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div>
                      <label htmlFor="portion-meal" className="block text-xs font-bold text-[#202B25] mb-1">
                        Meal Category *
                      </label>
                      <select
                        id="portion-meal"
                        value={portionMeal}
                        onChange={(e) => setPortionMeal(e.target.value)}
                        className="w-full rounded-xl border border-[#176B38]/20 bg-white px-3 py-2 text-sm font-semibold text-[#202B25] focus:border-[#176B38] focus:outline-none"
                      >
                        {MEAL_CATEGORIES.map((m) => (
                          <option key={m} value={m}>
                            {m}
                          </option>
                        ))}
                      </select>
                    </div>
                  </div>

                  {/* Proportional Calculated Nutrition Preview */}
                  {selectedPreview.result && (
                    <div className="rounded-2xl bg-white border border-[#176B38]/15 p-3.5 space-y-2.5">
                      <p className="text-[11px] font-bold uppercase tracking-wider text-[#176B38]">
                        Calculated Nutrition for {portionQty} {portionUnit}
                      </p>
                      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs">
                        <div className="rounded-xl bg-[#FAF8F0] px-3 py-2">
                          <span className="text-[#617268] block text-[10px]">Calories</span>
                          <strong className="text-[#176B38] text-sm">
                            {formatMacroCell(selectedPreview.result.calories, 'kcal')}
                          </strong>
                        </div>
                        <div className="rounded-xl bg-[#FAF8F0] px-3 py-2">
                          <span className="text-[#617268] block text-[10px]">Protein</span>
                          <strong className="text-[#202B25] text-sm">
                            {formatMacroCell(selectedPreview.result.protein, 'g')}
                          </strong>
                        </div>
                        <div className="rounded-xl bg-[#FAF8F0] px-3 py-2">
                          <span className="text-[#617268] block text-[10px]">Carbohydrates</span>
                          <strong className="text-[#202B25] text-sm">
                            {formatMacroCell(selectedPreview.result.carbohydrates, 'g')}
                          </strong>
                        </div>
                        <div className="rounded-xl bg-[#FAF8F0] px-3 py-2">
                          <span className="text-[#617268] block text-[10px]">Fat</span>
                          <strong className="text-[#202B25] text-sm">
                            {formatMacroCell(selectedPreview.result.fat, 'g')}
                          </strong>
                        </div>
                      </div>

                      {/* Fiber, Sugar & Saturated Fat Preview */}
                      <div className="grid grid-cols-3 gap-2 text-xs">
                        <div className="rounded-xl bg-[#FAF8F0]/70 px-3 py-1.5">
                          <span className="text-[#617268] block text-[10px]">Dietary Fiber</span>
                          <strong className="text-[#202B25]">
                            {formatMacroCell(selectedPreview.result.fiber, 'g')}
                          </strong>
                        </div>
                        <div className="rounded-xl bg-[#FAF8F0]/70 px-3 py-1.5">
                          <span className="text-[#617268] block text-[10px]">Total Sugar</span>
                          <strong className="text-[#202B25]">
                            {formatMacroCell(selectedPreview.result.sugar, 'g')}
                          </strong>
                        </div>
                        <div className="rounded-xl bg-[#FAF8F0]/70 px-3 py-1.5">
                          <span className="text-[#617268] block text-[10px]">Saturated Fat</span>
                          <strong className="text-[#202B25]">
                            {formatMacroCell(selectedPreview.result.saturated_fat, 'g')}
                          </strong>
                        </div>
                      </div>

                      {/* Available Micronutrients Preview */}
                      <div className="flex flex-wrap gap-1.5 pt-1">
                        {Object.entries(selectedPreview.result.micronutrients || {}).map(([k, m]) => (
                          <span
                            key={k}
                            className={`rounded-lg px-2 py-0.5 text-[11px] font-medium border ${
                              m.available
                                ? 'bg-[#DDF5D9]/50 text-[#176B38] border-[#176B38]/15'
                                : 'bg-slate-50 text-slate-400 border-slate-200/70'
                            }`}
                          >
                            {m.label}: {m.available ? `${m.amount} ${m.unit}` : 'Unavailable'}
                          </span>
                        ))}
                      </div>
                    </div>
                  )}

                  {(selectedPreview.error || formError) && (
                    <div className="rounded-xl bg-rose-50 border border-rose-200 px-3 py-2 text-xs font-medium text-rose-700">
                      {selectedPreview.error || formError}
                    </div>
                  )}

                  <div className="flex items-center justify-end gap-3 pt-2 border-t border-[#176B38]/10">
                    <button
                      type="button"
                      onClick={() => setIsAddModalOpen(false)}
                      disabled={isSaving}
                      className="rounded-2xl border border-[#176B38]/20 bg-white px-4 py-2 text-xs font-bold text-[#617268] hover:bg-[#FAF8F0]"
                    >
                      Cancel
                    </button>
                    <button
                      type="submit"
                      disabled={isSaving || Boolean(selectedPreview.error)}
                      className="inline-flex items-center gap-1.5 rounded-2xl bg-gradient-to-r from-[#176B38] to-[#1F7A43] px-5 py-2 text-xs font-bold text-white shadow-md disabled:opacity-70 cursor-pointer"
                    >
                      {isSaving ? (
                        <>
                          <Loader2 className="h-4 w-4 animate-spin" />
                          <span>Adding...</span>
                        </>
                      ) : (
                        <>
                          <Plus className="h-4 w-4" />
                          <span>Add Food</span>
                        </>
                      )}
                    </button>
                  </div>
                </form>
              )}
            </div>
          ) : (
            /* Manual Entry Form */
            <form onSubmit={handleAddManualFood} className="space-y-4">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <label htmlFor="manual-meal" className="block text-xs font-bold text-[#202B25] mb-1.5">
                    Meal Category *
                  </label>
                  <select
                    id="manual-meal"
                    value={manualForm.meal}
                    onChange={(e) => setManualForm((p) => ({ ...p, meal: e.target.value }))}
                    className="w-full rounded-2xl border border-[#176B38]/20 bg-[#FAF8F0] px-3.5 py-2.5 text-sm text-[#202B25] font-medium focus:border-[#176B38] focus:bg-white focus:outline-none"
                  >
                    {MEAL_CATEGORIES.map((m) => (
                      <option key={m} value={m}>
                        {m}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label htmlFor="manual-name" className="block text-xs font-bold text-[#202B25] mb-1.5">
                    Food Name *
                  </label>
                  <input
                    id="manual-name"
                    type="text"
                    required
                    placeholder="e.g., Homemade Lentil Dal"
                    value={manualForm.name}
                    onChange={(e) => setManualForm((p) => ({ ...p, name: e.target.value }))}
                    className="w-full rounded-2xl border border-[#176B38]/20 bg-[#FAF8F0] px-3.5 py-2.5 text-sm text-[#202B25] font-medium focus:border-[#176B38] focus:bg-white focus:outline-none"
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label htmlFor="manual-qty" className="block text-xs font-bold text-[#202B25] mb-1.5">
                    Quantity *
                  </label>
                  <input
                    id="manual-qty"
                    type="number"
                    min="0.1"
                    step="any"
                    required
                    value={manualForm.quantity}
                    onChange={(e) => setManualForm((p) => ({ ...p, quantity: e.target.value }))}
                    className="w-full rounded-2xl border border-[#176B38]/20 bg-[#FAF8F0] px-3.5 py-2.5 text-sm text-[#202B25] font-medium focus:border-[#176B38] focus:bg-white focus:outline-none"
                  />
                </div>
                <div>
                  <label htmlFor="manual-unit" className="block text-xs font-bold text-[#202B25] mb-1.5">
                    Unit *
                  </label>
                  <select
                    id="manual-unit"
                    value={manualForm.unit}
                    onChange={(e) => setManualForm((p) => ({ ...p, unit: e.target.value }))}
                    className="w-full rounded-2xl border border-[#176B38]/20 bg-[#FAF8F0] px-3.5 py-2.5 text-sm text-[#202B25] font-medium focus:border-[#176B38] focus:bg-white focus:outline-none"
                  >
                    <option value="serving">serving</option>
                    <option value="g">g</option>
                    <option value="ml">ml</option>
                    <option value="piece">piece</option>
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                {[
                  { id: 'calories', label: 'Calories (kcal)' },
                  { id: 'protein', label: 'Protein (g)' },
                  { id: 'carbs', label: 'Carbs (g)' },
                  { id: 'fat', label: 'Fat (g)' },
                ].map((f) => (
                  <div key={f.id}>
                    <label htmlFor={`manual-${f.id}`} className="block text-xs font-bold text-[#202B25] mb-1.5">
                      {f.label}
                    </label>
                    <input
                      id={`manual-${f.id}`}
                      type="number"
                      min="0"
                      step="any"
                      placeholder="Optional"
                      value={manualForm[f.id]}
                      onChange={(e) => setManualForm((p) => ({ ...p, [f.id]: e.target.value }))}
                      className="w-full rounded-2xl border border-[#176B38]/20 bg-[#FAF8F0] px-3 py-2 text-sm text-[#202B25] font-medium focus:border-[#176B38] focus:bg-white focus:outline-none"
                    />
                  </div>
                ))}
              </div>

              {formError && (
                <div className="rounded-xl bg-rose-50 border border-rose-200 px-3 py-2 text-xs font-medium text-rose-700">
                  {formError}
                </div>
              )}

              <div className="flex items-center justify-end gap-3 pt-3 border-t border-[#176B38]/10">
                <button
                  type="button"
                  onClick={() => setIsAddModalOpen(false)}
                  disabled={isSaving}
                  className="rounded-2xl border border-[#176B38]/20 bg-white px-4 py-2 text-xs font-bold text-[#617268] hover:bg-[#FAF8F0]"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={isSaving}
                  className="inline-flex items-center gap-1.5 rounded-2xl bg-gradient-to-r from-[#176B38] to-[#1F7A43] px-5 py-2 text-xs font-bold text-white shadow-md disabled:opacity-70 cursor-pointer"
                >
                  {isSaving ? (
                    <>
                      <Loader2 className="h-4 w-4 animate-spin" />
                      <span>Saving...</span>
                    </>
                  ) : (
                    <>
                      <Plus className="h-4 w-4" />
                      <span>Add Food</span>
                    </>
                  )}
                </button>
              </div>
            </form>
          )}
        </div>
      </Modal>

      {/* ================================================================== */}
      {/* EDIT FOOD ENTRY MODAL                                              */}
      {/* ================================================================== */}
      <Modal
        isOpen={Boolean(editingEntry)}
        onClose={() => !isUpdating && setEditingEntry(null)}
        title="Edit Food Entry"
        subtitle={
          editingEntry?.reference_nutrition
            ? 'Changing quantity or unit recalculates nutrients proportionally'
            : 'Update meal category, quantity, or macronutrients'
        }
      >
        {editingEntry && (
          <form onSubmit={handleUpdateFood} className="space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label htmlFor="edit-food-name" className="block text-xs font-bold text-[#202B25] mb-1">
                  Food Name *
                </label>
                <input
                  id="edit-food-name"
                  type="text"
                  required
                  value={editForm.food_name}
                  onChange={(e) => setEditForm((p) => ({ ...p, food_name: e.target.value }))}
                  className="w-full rounded-xl border border-[#176B38]/20 bg-[#FAF8F0] px-3 py-2 text-sm font-medium text-[#202B25] focus:border-[#176B38] focus:bg-white focus:outline-none"
                />
              </div>
              <div>
                <label htmlFor="edit-meal-type" className="block text-xs font-bold text-[#202B25] mb-1">
                  Meal Category *
                </label>
                <select
                  id="edit-meal-type"
                  value={editForm.meal_type}
                  onChange={(e) => setEditForm((p) => ({ ...p, meal_type: e.target.value }))}
                  className="w-full rounded-xl border border-[#176B38]/20 bg-[#FAF8F0] px-3 py-2 text-sm font-medium text-[#202B25] focus:border-[#176B38] focus:bg-white focus:outline-none"
                >
                  {MEAL_CATEGORIES.map((m) => (
                    <option key={m} value={m}>
                      {m}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label htmlFor="edit-qty" className="block text-xs font-bold text-[#202B25] mb-1">
                  Quantity *
                </label>
                <input
                  id="edit-qty"
                  type="number"
                  min="0.1"
                  step="any"
                  required
                  value={editForm.quantity}
                  onChange={(e) => setEditForm((p) => ({ ...p, quantity: e.target.value }))}
                  className="w-full rounded-xl border border-[#176B38]/20 bg-[#FAF8F0] px-3 py-2 text-sm font-medium text-[#202B25] focus:border-[#176B38] focus:bg-white focus:outline-none"
                />
              </div>
              <div>
                <label htmlFor="edit-unit" className="block text-xs font-bold text-[#202B25] mb-1">
                  Unit *
                </label>
                <select
                  id="edit-unit"
                  value={editForm.unit}
                  onChange={(e) => setEditForm((p) => ({ ...p, unit: e.target.value }))}
                  className="w-full rounded-xl border border-[#176B38]/20 bg-[#FAF8F0] px-3 py-2 text-sm font-medium text-[#202B25] focus:border-[#176B38] focus:bg-white focus:outline-none"
                >
                  {allowedEditUnits.map((u) => (
                    <option key={u} value={u}>
                      {u}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {editingEntry.reference_nutrition ? (
              editPreview.result && (
                <div className="rounded-2xl bg-[#FAF8F0] border border-[#176B38]/15 p-3 text-xs grid grid-cols-2 sm:grid-cols-4 gap-2">
                  <div>
                    <span className="text-[#617268] block text-[10px]">Recalculated Calories</span>
                    <strong className="text-[#176B38]">
                      {formatMacroCell(editPreview.result.calories, 'kcal')}
                    </strong>
                  </div>
                  <div>
                    <span className="text-[#617268] block text-[10px]">Protein</span>
                    <strong>{formatMacroCell(editPreview.result.protein, 'g')}</strong>
                  </div>
                  <div>
                    <span className="text-[#617268] block text-[10px]">Carbs</span>
                    <strong>{formatMacroCell(editPreview.result.carbohydrates, 'g')}</strong>
                  </div>
                  <div>
                    <span className="text-[#617268] block text-[10px]">Fat</span>
                    <strong>{formatMacroCell(editPreview.result.fat, 'g')}</strong>
                  </div>
                </div>
              )
            ) : (
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
                {[
                  { key: 'calories', label: 'Calories' },
                  { key: 'protein', label: 'Protein (g)' },
                  { key: 'carbohydrates', label: 'Carbs (g)' },
                  { key: 'fat', label: 'Fat (g)' },
                ].map((m) => (
                  <div key={m.key}>
                    <label htmlFor={`edit-${m.key}`} className="block text-[11px] font-bold text-[#202B25] mb-1">
                      {m.label}
                    </label>
                    <input
                      id={`edit-${m.key}`}
                      type="number"
                      min="0"
                      step="any"
                      value={editForm[m.key]}
                      onChange={(e) => setEditForm((p) => ({ ...p, [m.key]: e.target.value }))}
                      className="w-full rounded-xl border border-[#176B38]/20 bg-[#FAF8F0] px-2.5 py-1.5 text-xs font-medium text-[#202B25]"
                    />
                  </div>
                ))}
              </div>
            )}

            {(editPreview.error || editError) && (
              <div className="rounded-xl bg-rose-50 border border-rose-200 px-3 py-2 text-xs font-medium text-rose-700">
                {editPreview.error || editError}
              </div>
            )}

            <div className="flex items-center justify-end gap-3 pt-3 border-t border-[#176B38]/10">
              <button
                type="button"
                onClick={() => setEditingEntry(null)}
                disabled={isUpdating}
                className="rounded-2xl border border-[#176B38]/20 bg-white px-4 py-2 text-xs font-bold text-[#617268]"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={isUpdating || Boolean(editPreview.error)}
                className="inline-flex items-center gap-1.5 rounded-2xl bg-[#176B38] hover:bg-[#135A2E] px-5 py-2 text-xs font-bold text-white disabled:opacity-70 cursor-pointer"
              >
                {isUpdating ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    <span>Saving...</span>
                  </>
                ) : (
                  <span>Save Changes</span>
                )}
              </button>
            </div>
          </form>
        )}
      </Modal>

      {/* ================================================================== */}
      {/* DELETE CONFIRMATION MODAL                                          */}
      {/* ================================================================== */}
      <Modal
        isOpen={Boolean(deleteTarget)}
        onClose={() => !deletingId && setDeleteTarget(null)}
        title="Delete Food Entry"
        subtitle="Are you sure you want to remove this entry from your diary?"
      >
        {deleteTarget && (
          <div className="space-y-4">
            <div className="rounded-2xl bg-[#FAF8F0] border border-[#176B38]/15 p-4 text-xs text-[#202B25]">
              <p className="font-extrabold text-sm">{deleteTarget.food_name || deleteTarget.name}</p>
              <p className="text-[#617268] mt-1">
                {deleteTarget.meal_type} &bull; {deleteTarget.serving} &bull;{' '}
                {deleteTarget.calories !== null ? `${deleteTarget.calories} kcal` : 'Calories N/A'}
              </p>
            </div>
            <div className="flex items-center justify-end gap-3">
              <button
                type="button"
                onClick={() => setDeleteTarget(null)}
                disabled={Boolean(deletingId)}
                className="rounded-2xl border border-[#176B38]/20 bg-white px-4 py-2 text-xs font-bold text-[#617268]"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleConfirmDelete}
                disabled={Boolean(deletingId)}
                className="inline-flex items-center gap-1.5 rounded-2xl bg-rose-600 hover:bg-rose-700 px-5 py-2 text-xs font-bold text-white disabled:opacity-70 cursor-pointer"
              >
                {deletingId ? <Loader2 className="h-4 w-4 animate-spin" /> : <Trash2 className="h-4 w-4" />}
                <span>{deletingId ? 'Deleting...' : 'Delete Entry'}</span>
              </button>
            </div>
          </div>
        )}
      </Modal>

      {/* Reused Meal Plan Customization Modals (with Date-Only vs Future Repetitions Scope) */}
      <ChangeMealModal
        isOpen={changeOccModalOpen}
        onClose={() => setChangeOccModalOpen(false)}
        targetMeal={changeOccTarget}
        isLoading={changeOccLoading}
        isSaving={changeOccSaving}
        payload={changeOccPayload}
        showScopeSelector={true}
        onConfirm={handleConfirmChangeOccurrence}
      />

      <EditIngredientsModal
        isOpen={editOccModalOpen}
        onClose={() => setEditOccModalOpen(false)}
        targetMeal={editOccTarget}
        isLoading={editOccLoading}
        isSaving={editOccSaving}
        compatibleIngredients={editCompatibleIngredients}
        showScopeSelector={true}
        onSave={handleSaveEditOccurrence}
      />
    </div>
  );
}
