import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import {
  AlertCircle,
  Clock,
  Database,
  Loader2,
  Plus,
  Search,
  Trash2,
  X,
} from 'lucide-react';
import ModalPortal from './ModalPortal';
import { foodsAPI } from '../services/api';
import { calculatePortionNutrients } from '../utils/nutritionUtils';

export function formatNutrientAmount(val, unit = '') {
  if (val === null || val === undefined) return 'Unavailable';
  return `${val}${unit ? ` ${unit}` : ''}`;
}

export function formatDelta(val, unit = '') {
  if (val === null || val === undefined) return '—';
  const sign = val > 0 ? '+' : '';
  return `${sign}${val}${unit ? ` ${unit}` : ''}`;
}

export function ChangeMealModal({
  isOpen,
  onClose,
  targetMeal,
  isLoading,
  isSaving,
  payload,
  showScopeSelector = false,
  onConfirm,
}) {
  const [selectedAltTemplateId, setSelectedAltTemplateId] = useState(null);
  const [scope, setScope] = useState('this_date');

  useEffect(() => {
    if (isOpen) {
      setScope('this_date');
      if (payload?.alternatives?.length) {
        setSelectedAltTemplateId(payload.alternatives[0].template_id);
      } else {
        setSelectedAltTemplateId(null);
      }
    }
  }, [isOpen, payload]);

  const selectedAlternative = useMemo(() => {
    if (!payload?.alternatives?.length) return null;
    return (
      payload.alternatives.find((a) => a.template_id === selectedAltTemplateId) ||
      payload.alternatives[0]
    );
  }, [payload, selectedAltTemplateId]);

  return (
    <ModalPortal
      isOpen={Boolean(isOpen && targetMeal)}
      onClose={onClose}
      maxWidthPx={1000}
      ariaLabel="Change Meal Modal"
    >
      {targetMeal && (
        <>
          <div className="shrink-0 flex items-start justify-between gap-3 p-4 sm:p-6 border-b border-slate-100 bg-white">
            <div className="min-w-0">
              <span className="inline-flex items-center gap-1 rounded-full bg-[#DCFCE7] px-2.5 py-0.5 text-[11px] font-bold text-[#166534]">
                Day {targetMeal.day_number} • {targetMeal.meal_slot}
                {targetMeal.occurrence_date ? ` (${targetMeal.occurrence_date})` : ''}
              </span>
              <h3 className="mt-2 text-base sm:text-lg font-extrabold text-[#1E293B] font-display break-words">
                Change Meal: {targetMeal.dish_name}
              </h3>
              <p className="text-xs text-[#64748B] mt-0.5">
                Choose a verified {(targetMeal.meal_slot || '').toLowerCase()} alternative tailored
                to your dietary preferences and allergies.
              </p>
            </div>
            <button
              type="button"
              onClick={onClose}
              className="shrink-0 rounded-xl p-1.5 text-slate-400 hover:text-slate-700 hover:bg-slate-100 cursor-pointer"
              aria-label="Close change meal modal"
            >
              <X className="h-5 w-5" />
            </button>
          </div>

          <div className="flex-1 min-h-0 overflow-y-auto p-4 sm:p-6">
            {isLoading ? (
              <div className="py-12 text-center">
                <Loader2 className="h-6 w-6 animate-spin text-[#166534] mx-auto mb-2" />
                <p className="text-xs text-[#64748B]">
                  Loading compatible {(targetMeal.meal_slot || '').toLowerCase()} options and
                  calculating nutritional differences...
                </p>
              </div>
            ) : !payload?.alternatives?.length ? (
              <div className="rounded-2xl bg-[#F8FAF7] border border-dashed border-slate-300 p-6 text-center text-xs text-[#64748B]">
                No alternative preset templates match all your current dietary/allergy exclusions
                for {targetMeal.meal_slot}. You can customize this meal directly using{' '}
                <strong>Edit Ingredients / Edit Manually</strong>.
              </div>
            ) : (
              <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
                <div className="lg:col-span-6 space-y-3 lg:max-h-[56dvh] lg:overflow-y-auto lg:pr-1.5">
                  {payload.alternatives.map((alt) => {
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
                          <span>{formatNutrientAmount(alt.nutritional_totals?.calories, 'kcal')}</span>
                          <span>•</span>
                          <span>{formatNutrientAmount(alt.nutritional_totals?.protein, 'g pro')}</span>
                          <span>•</span>
                          <span>Carbs: {formatNutrientAmount(alt.nutritional_totals?.carbohydrates, 'g')}</span>
                          <span>•</span>
                          <span>Iron: {formatNutrientAmount(alt.micronutrient_totals?.iron?.amount, 'mg')}</span>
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
                              <th className="py-1.5 text-right font-bold text-[#166534]">Alternative</th>
                              <th className="py-1.5 text-right font-bold">Diff</th>
                            </tr>
                          </thead>
                          <tbody>
                            {(selectedAlternative.comparison || []).slice(0, 9).map((row) => (
                              <tr key={row.key} className="border-b border-slate-200/50">
                                <td className="py-1.5 font-semibold text-[#1E293B] pr-2">{row.label}</td>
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

                    {showScopeSelector && (
                      <div className="rounded-xl bg-white border border-slate-200 p-3 space-y-1.5">
                        <p className="text-[11px] font-extrabold uppercase tracking-wider text-[#64748B]">
                          Customization Scope
                        </p>
                        <label className="flex items-center gap-2 text-xs font-semibold text-[#1E293B] cursor-pointer">
                          <input
                            type="radio"
                            name="replace-scope"
                            checked={scope === 'this_date'}
                            onChange={() => setScope('this_date')}
                            className="accent-[#166534]"
                          />
                          <span>Change Only This Date ({targetMeal.occurrence_date})</span>
                        </label>
                        <label className="flex items-center gap-2 text-xs font-semibold text-[#1E293B] cursor-pointer">
                          <input
                            type="radio"
                            name="replace-scope"
                            checked={scope === 'future_repetitions'}
                            onChange={() => setScope('future_repetitions')}
                            className="accent-[#166534]"
                          />
                          <span>Apply This Change to Future Repetitions</span>
                        </label>
                      </div>
                    )}

                    <div className="shrink-0 flex flex-wrap items-center justify-end gap-2 pt-3 border-t border-slate-200">
                      <button
                        type="button"
                        onClick={onClose}
                        className="rounded-xl bg-white border border-slate-200 px-4 py-2 text-xs font-bold text-[#475569] hover:bg-slate-50 cursor-pointer"
                      >
                        Cancel
                      </button>
                      <button
                        type="button"
                        onClick={() => onConfirm(selectedAlternative.template_id, scope)}
                        disabled={isSaving}
                        className="inline-flex items-center gap-1.5 rounded-xl bg-[#166534] hover:bg-[#14532D] disabled:opacity-60 text-white px-4 py-2 text-xs font-bold cursor-pointer"
                      >
                        {isSaving && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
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
  );
}

function toUnifiedFoodRef(item) {
  if (!item) return null;
  if (item.base_quantity !== undefined && item.base_unit !== undefined) {
    return item;
  }
  const refMicros = {};
  const per100Micros = item.micronutrients_per_100g || {};
  Object.entries(per100Micros).forEach(([k, val]) => {
    refMicros[k] = {
      amount: val !== null && val !== undefined ? Number(val) : null,
      available: val !== null && val !== undefined,
    };
  });
  return {
    food_id: item.food_id,
    name: item.name,
    source: item.source || 'ifct',
    source_label: item.source_label || 'IFCT / USDA Reference',
    base_quantity: 100,
    base_unit: 'g',
    serving_size: item.default_grams || null,
    serving_unit: item.default_grams ? 'g' : null,
    piece_weight: null,
    piece_unit: null,
    density_g_per_ml: null,
    supported_units: ['g'],
    calories: item.calories_per_100g ?? null,
    protein: item.protein_per_100g ?? null,
    carbohydrates: item.carbohydrates_per_100g ?? null,
    fat: item.fat_per_100g ?? null,
    fiber: item.fiber_per_100g ?? null,
    sugar: null,
    saturated_fat: null,
    micronutrients: refMicros,
  };
}

export function EditIngredientsModal({
  isOpen,
  onClose,
  targetMeal,
  isLoading,
  isSaving,
  compatibleIngredients = [],
  showScopeSelector = false,
  onSave,
}) {
  const [dishName, setDishName] = useState('');
  const [ingredients, setIngredients] = useState([]);
  const [foodRefsMap, setFoodRefsMap] = useState({});

  // Live database search state
  const [searchQuery, setSearchQuery] = useState('');
  const [searchResults, setSearchResults] = useState([]);
  const [sourceStatus, setSourceStatus] = useState(null);
  const [profileFiltering, setProfileFiltering] = useState(null);
  const [isSearching, setIsSearching] = useState(false);
  const [hasSearched, setHasSearched] = useState(false);
  const [searchError, setSearchError] = useState('');
  const [isDropdownOpen, setIsDropdownOpen] = useState(false);
  const [activeSuggestionIdx, setActiveSuggestionIdx] = useState(-1);
  const [dropdownCoords, setDropdownCoords] = useState(null);

  // Selected search food + portion state
  const [selectedFood, setSelectedFood] = useState(null);
  const [selectedQty, setSelectedQty] = useState('100');
  const [selectedUnit, setSelectedUnit] = useState('g');

  const [scope, setScope] = useState('this_date');
  const [errorMsg, setErrorMsg] = useState('');

  const searchSectionRef = useRef(null);
  const searchInputWrapperRef = useRef(null);
  const searchInputRef = useRef(null);
  const dropdownPortalRef = useRef(null);
  const optionRefs = useRef([]);
  const debounceTimerRef = useRef(null);
  const searchAbortRef = useRef(null);
  const searchSeqRef = useRef(0);
  const searchCacheRef = useRef({});
  const attemptedHydrateRef = useRef(new Set());

  // Seed ingredients and any embedded/compatible reference nutrition records when modal opens
  useEffect(() => {
    if (isOpen && targetMeal) {
      setDishName(targetMeal.dish_name || '');
      const initialIngs = (targetMeal.ingredients || []).map((ing) => ({
        food_id: ing.food_id,
        name: ing.name,
        grams: String(ing.quantity ?? ing.grams ?? 100),
        unit: (ing.unit || 'g').toLowerCase(),
        source_label: ing.source_label || ing.nutrition_ref?.source_label || null,
      }));
      setIngredients(initialIngs);

      const embeddedRefs = {};
      (targetMeal.ingredients || []).forEach((ing) => {
        if (ing.food_id && ing.nutrition_ref) {
          embeddedRefs[ing.food_id] = ing.nutrition_ref;
        }
      });
      setFoodRefsMap((prev) => ({ ...prev, ...embeddedRefs }));

      setSearchQuery('');
      setSearchResults([]);
      setSourceStatus(null);
      setProfileFiltering(null);
      setHasSearched(false);
      setSearchError('');
      setIsDropdownOpen(false);
      setActiveSuggestionIdx(-1);
      setSelectedFood(null);
      setSelectedQty('100');
      setSelectedUnit('g');
      setScope('this_date');
      setErrorMsg('');
    }
  }, [isOpen, targetMeal]);

  // Cleanup debounce & pending search requests when modal closes
  useEffect(() => {
    if (!isOpen) {
      if (debounceTimerRef.current) clearTimeout(debounceTimerRef.current);
      if (searchAbortRef.current) searchAbortRef.current.abort();
      setIsDropdownOpen(false);
      setIsSearching(false);
    }
  }, [isOpen]);

  // Merge compatible catalog items into foodRefsMap when loaded
  useEffect(() => {
    if (!compatibleIngredients.length) return;
    const mapped = {};
    compatibleIngredients.forEach((c) => {
      if (c?.food_id) mapped[c.food_id] = toUnifiedFoodRef(c);
    });
    setFoodRefsMap((prev) => ({ ...mapped, ...prev }));
  }, [compatibleIngredients]);

  // Hydrate missing nutrition refs for any pre-existing external ingredients in the meal
  useEffect(() => {
    if (!isOpen || !ingredients.length) return;
    let cancelled = false;
    const missingIds = ingredients
      .map((i) => i.food_id)
      .filter((fid) => fid && !foodRefsMap[fid] && !attemptedHydrateRef.current.has(fid));
    if (!missingIds.length) return;
    missingIds.forEach((fid) => attemptedHydrateRef.current.add(fid));

    Promise.allSettled(
      missingIds.slice(0, 8).map(async (fid) => {
        const res = await foodsAPI.getDetails(fid);
        return res?.data ? [fid, res.data] : null;
      })
    ).then((outcomes) => {
      if (cancelled) return;
      const fetched = {};
      outcomes.forEach((o) => {
        if (o.status === 'fulfilled' && o.value) {
          const [fid, detail] = o.value;
          fetched[fid] = detail;
        }
      });
      if (Object.keys(fetched).length) {
        setFoodRefsMap((prev) => ({ ...prev, ...fetched }));
      }
    });
    return () => {
      cancelled = true;
    };
  }, [isOpen, ingredients, foodRefsMap]);

  // Compute viewport coordinates for portal autocomplete dropdown so modal scroll never clips it
  const updateDropdownPosition = useCallback(() => {
    const anchorEl = searchInputWrapperRef.current;
    if (!anchorEl) return;
    const rect = anchorEl.getBoundingClientRect();
    const spaceBelow = window.innerHeight - rect.bottom - 16;
    const spaceAbove = rect.top - 16;
    const openUpward = spaceBelow < 210 && spaceAbove > spaceBelow;
    const availableHeight = openUpward
      ? Math.max(180, Math.min(320, spaceAbove))
      : Math.max(180, Math.min(320, spaceBelow));

    setDropdownCoords({
      left: Math.max(12, rect.left),
      width: Math.min(rect.width, window.innerWidth - 24),
      top: openUpward ? undefined : rect.bottom + 6,
      bottom: openUpward ? window.innerHeight - rect.top + 6 : undefined,
      maxHeight: availableHeight,
    });
  }, []);

  useEffect(() => {
    if (!isDropdownOpen || !isOpen) {
      setDropdownCoords(null);
      return;
    }
    updateDropdownPosition();
    const handleReposition = () => updateDropdownPosition();
    window.addEventListener('resize', handleReposition);
    window.addEventListener('scroll', handleReposition, true);
    return () => {
      window.removeEventListener('resize', handleReposition);
      window.removeEventListener('scroll', handleReposition, true);
    };
  }, [isDropdownOpen, isOpen, searchResults.length, isSearching, selectedFood, updateDropdownPosition]);

  // Outside click closes dropdown without interfering with portaled suggestion clicks
  useEffect(() => {
    if (!isDropdownOpen) return;
    const handleOutsideClick = (event) => {
      const inInputArea = searchSectionRef.current?.contains(event.target);
      const inPortalDropdown = dropdownPortalRef.current?.contains(event.target);
      if (!inInputArea && !inPortalDropdown) {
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

  // Keep keyboard-highlighted item scrolled into view
  useEffect(() => {
    if (activeSuggestionIdx >= 0 && optionRefs.current[activeSuggestionIdx]) {
      optionRefs.current[activeSuggestionIdx].scrollIntoView({ block: 'nearest' });
    }
  }, [activeSuggestionIdx]);

  // Live debounced food search (350ms, >= 2 chars, AbortController + sequence guard, profile-filtered)
  useEffect(() => {
    if (!isOpen || selectedFood) {
      return;
    }
    if (debounceTimerRef.current) clearTimeout(debounceTimerRef.current);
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
      setProfileFiltering(null);
      setHasSearched(false);
      setActiveSuggestionIdx(-1);
      return;
    }

    const cacheKey = `${targetMeal?.id || targetMeal?.occurrence_id || 'meal'}:${cleanQ.toLowerCase()}`;
    const cached = searchCacheRef.current[cacheKey];
    if (cached) {
      setSearchResults(cached.results || []);
      setSourceStatus(cached.source_status || null);
      setProfileFiltering(cached.profile_filtering || null);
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
        const res = await foodsAPI.search(cleanQ, 'all', 10, {
          signal: controller.signal,
          respectProfile: true,
        });
        if (requestSeq !== searchSeqRef.current) return;

        const payload = res?.data || { results: [], source_status: null };
        const cacheKeys = Object.keys(searchCacheRef.current);
        if (cacheKeys.length >= 40) {
          delete searchCacheRef.current[cacheKeys[0]];
        }
        searchCacheRef.current[cacheKey] = payload;

        setSearchResults(payload.results || []);
        setSourceStatus(payload.source_status || null);
        setProfileFiltering(payload.profile_filtering || null);
        setHasSearched(true);
        setActiveSuggestionIdx(-1);
      } catch (err) {
        if (err?.name === 'AbortError' || requestSeq !== searchSeqRef.current) {
          return;
        }
        setSearchResults([]);
        setSourceStatus(null);
        setProfileFiltering(null);
        setHasSearched(true);
        setSearchError(err?.message || 'Unable to search food databases right now.');
      } finally {
        if (requestSeq === searchSeqRef.current) {
          setIsSearching(false);
        }
      }
    }, 350);

    return () => {
      if (debounceTimerRef.current) clearTimeout(debounceTimerRef.current);
    };
  }, [searchQuery, isOpen, selectedFood, targetMeal]);

  const handleSelectFoodSuggestion = (food) => {
    if (debounceTimerRef.current) clearTimeout(debounceTimerRef.current);
    if (searchAbortRef.current) searchAbortRef.current.abort();

    setFoodRefsMap((prev) => ({ ...prev, [food.food_id]: food }));
    setSelectedFood(food);
    setSearchQuery(food.name || '');
    setIsDropdownOpen(false);
    setActiveSuggestionIdx(-1);
    setErrorMsg('');

    const supported = food.supported_units || [food.base_unit || 'g'];
    const defaultUnit = supported.includes(food.base_unit) ? food.base_unit : supported[0];
    setSelectedUnit(defaultUnit);

    if (defaultUnit === 'serving' || defaultUnit === 'piece') {
      setSelectedQty('1');
    } else if (food.serving_size && String(food.serving_unit || '').toLowerCase() === defaultUnit) {
      setSelectedQty(String(food.serving_size));
    } else {
      setSelectedQty(String(food.base_quantity || 100));
    }
  };

  const handleSearchKeyDown = (e) => {
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      if (!isDropdownOpen) setIsDropdownOpen(true);
      if (searchResults.length > 0) {
        setActiveSuggestionIdx((prev) =>
          prev < searchResults.length - 1 ? prev + 1 : 0
        );
      }
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      if (!isDropdownOpen) setIsDropdownOpen(true);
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
        if (chosen) handleSelectFoodSuggestion(chosen);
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

  const selectedPortionPreview = useMemo(() => {
    if (!selectedFood) return null;
    const qtyNum = Number(selectedQty);
    if (!Number.isFinite(qtyNum) || qtyNum <= 0) {
      return { error: 'Enter a positive quantity greater than 0.' };
    }
    if (qtyNum > 2000) {
      return { error: 'Quantity cannot exceed 2000.' };
    }
    try {
      return {
        result: calculatePortionNutrients(selectedFood, qtyNum, selectedUnit),
        error: null,
      };
    } catch (err) {
      return { error: err?.message || 'Incompatible unit for this food.' };
    }
  }, [selectedFood, selectedQty, selectedUnit]);

  const liveEditedNutrition = useMemo(() => {
    if (!isOpen || !ingredients.length) return null;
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
    const sums = Object.fromEntries(keys.map((k) => [k.key, 0]));
    const counts = Object.fromEntries(keys.map((k) => [k.key, 0]));

    for (const ing of ingredients) {
      const ref = foodRefsMap[ing.food_id];
      const q = Number(ing.grams);
      const u = (ing.unit || 'g').toLowerCase();
      if (!ref || !Number.isFinite(q) || q <= 0) continue;

      let scaled;
      try {
        scaled = calculatePortionNutrients(ref, q, u);
      } catch {
        continue;
      }

      for (const spec of keys) {
        const val =
          spec.kind === 'macro'
            ? scaled[spec.key]
            : scaled.micronutrients?.[spec.key]?.amount;
        if (val !== null && val !== undefined) {
          sums[spec.key] += Number(val);
          counts[spec.key] += 1;
        }
      }
    }

    const totalIngs = ingredients.length;
    const totals = {};
    for (const spec of keys) {
      const cnt = counts[spec.key];
      totals[spec.key] = {
        label: spec.label,
        unit: spec.unit,
        value: cnt > 0 ? Number(sums[spec.key].toFixed(spec.kind === 'macro' ? 1 : 2)) : null,
        partial: cnt > 0 && cnt < totalIngs,
      };
    }
    return totals;
  }, [isOpen, ingredients, foodRefsMap]);

  const handleAddIngredient = () => {
    if (!selectedFood) {
      setErrorMsg('Search and select a food item from the autocomplete suggestions first.');
      return;
    }
    if (selectedPortionPreview?.error || !selectedPortionPreview?.result) {
      setErrorMsg(selectedPortionPreview?.error || 'Enter a valid positive quantity.');
      return;
    }
    const qNum = Number(selectedQty);
    const unitNorm = (selectedUnit || 'g').toLowerCase();

    setFoodRefsMap((prev) => ({ ...prev, [selectedFood.food_id]: selectedFood }));
    setErrorMsg('');
    setIngredients((prev) => {
      const existingIdx = prev.findIndex(
        (x) => x.food_id === selectedFood.food_id && (x.unit || 'g').toLowerCase() === unitNorm
      );
      if (existingIdx >= 0) {
        return prev.map((x, idx) =>
          idx === existingIdx
            ? {
                ...x,
                grams: String(Number((Number(x.grams || 0) + qNum).toFixed(2))),
              }
            : x
        );
      }
      return [
        ...prev,
        {
          food_id: selectedFood.food_id,
          name: selectedFood.name,
          grams: String(qNum),
          unit: unitNorm,
          source_label: selectedFood.source_label || null,
        },
      ];
    });

    setSelectedFood(null);
    setSearchQuery('');
    setSearchResults([]);
    setHasSearched(false);
    setSelectedQty('100');
    setSelectedUnit('g');
  };

  const handleSubmit = async () => {
    const cleaned = [];
    for (const item of ingredients) {
      const q = Number(item.grams);
      const u = (item.unit || 'g').toLowerCase();
      if (!Number.isFinite(q) || q <= 0 || q > 2000) {
        setErrorMsg(`Quantity for ${item.name} must be between 1 and 2000 ${u}.`);
        return;
      }
      cleaned.push({
        food_id: item.food_id,
        grams: q,
        quantity: q,
        unit: u,
      });
    }
    setErrorMsg('');
    try {
      await onSave({
        dish_name: dishName.trim() || targetMeal.dish_name,
        ingredients: cleaned,
        scope,
      });
    } catch (err) {
      setErrorMsg(err?.message || 'Unable to save meal changes.');
    }
  };

  return (
    <ModalPortal
      isOpen={Boolean(isOpen && targetMeal)}
      onClose={onClose}
      maxWidthPx={820}
      ariaLabel="Edit Ingredients Modal"
    >
      {targetMeal && (
        <>
          <div className="shrink-0 flex items-start justify-between gap-3 p-4 sm:p-6 border-b border-slate-100 bg-white">
            <div className="min-w-0">
              <span className="inline-flex items-center gap-1 rounded-full bg-[#DCFCE7] px-2.5 py-0.5 text-[11px] font-bold text-[#166534]">
                Day {targetMeal.day_number} • {targetMeal.meal_slot}
                {targetMeal.occurrence_date ? ` (${targetMeal.occurrence_date})` : ''}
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
              onClick={onClose}
              className="shrink-0 rounded-xl p-1.5 text-slate-400 hover:text-slate-700 hover:bg-slate-100 cursor-pointer"
              aria-label="Close edit ingredients modal"
            >
              <X className="h-5 w-5" />
            </button>
          </div>

          <div className="flex-1 min-h-0 overflow-y-auto p-4 sm:p-6 space-y-5">
            {isLoading ? (
              <div className="py-10 text-center">
                <Loader2 className="h-6 w-6 animate-spin text-[#166534] mx-auto mb-2" />
                <p className="text-xs text-[#64748B]">Loading safe ingredient reference catalog...</p>
              </div>
            ) : (
              <>
                {errorMsg && (
                  <div className="rounded-xl bg-rose-50 border border-rose-200 px-3 py-2 text-xs text-rose-800">
                    {errorMsg}
                  </div>
                )}

                <div>
                  <label className="block text-[11px] font-bold uppercase tracking-wider text-[#64748B] mb-1">
                    Meal Title
                  </label>
                  <input
                    type="text"
                    value={dishName}
                    onChange={(e) => setDishName(e.target.value)}
                    maxLength={160}
                    className="w-full rounded-xl border border-slate-200 bg-[#F8FAF7] px-3.5 py-2 text-xs font-semibold text-[#1E293B] focus:outline-none focus:ring-2 focus:ring-[#10B981]/30"
                  />
                </div>

                <div className="space-y-2">
                  <h4 className="text-xs font-extrabold uppercase tracking-wider text-[#64748B]">
                    Current Ingredients
                  </h4>
                  <div className="space-y-2 max-h-52 overflow-y-auto pr-1">
                    {ingredients.map((ing, idx) => (
                      <div
                        key={`${ing.food_id}-${idx}`}
                        className="rounded-xl bg-[#F8FAF7] border border-slate-200/80 px-3 py-2 flex items-center justify-between gap-3"
                      >
                        <div className="min-w-0 flex-1">
                          <span className="text-xs font-bold text-[#1E293B] block truncate">
                            {ing.name}
                          </span>
                          {ing.source_label && (
                            <span className="text-[10px] text-[#64748B] block truncate">
                              {ing.source_label}
                            </span>
                          )}
                        </div>
                        <div className="flex items-center gap-2 shrink-0">
                          <input
                            type="number"
                            min="1"
                            max="2000"
                            step="any"
                            value={ing.grams}
                            onChange={(e) =>
                              setIngredients((prev) =>
                                prev.map((r, i) => (i === idx ? { ...r, grams: e.target.value } : r))
                              )
                            }
                            className="w-20 rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs font-bold text-right text-[#1E293B]"
                            aria-label={`Quantity for ${ing.name}`}
                          />
                          <span className="text-xs font-medium text-[#64748B]">
                            {ing.unit || 'g'}
                          </span>
                          <button
                            type="button"
                            onClick={() => {
                              if (ingredients.length <= 1) {
                                setErrorMsg('Keep at least one ingredient in the meal.');
                                return;
                              }
                              setErrorMsg('');
                              setIngredients((prev) => prev.filter((_, i) => i !== idx));
                            }}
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

                <div
                  ref={searchSectionRef}
                  className="rounded-2xl bg-[#F8FAF7] border border-[#166534]/15 p-3.5 space-y-3"
                >
                  <div className="flex items-center justify-between gap-2 flex-wrap">
                    <p className="text-[11px] font-bold uppercase tracking-wider text-[#166534]">
                      Add Ingredient from Food Database
                    </p>
                    <span className="text-[10px] font-semibold text-[#64748B]">
                      Health Profile diet &amp; allergy filters applied automatically
                    </span>
                  </div>

                  {/* Live Search Input */}
                  <div ref={searchInputWrapperRef} className="relative">
                    <Search
                      className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-[#64748B]"
                      aria-hidden="true"
                    />
                    <input
                      ref={searchInputRef}
                      type="text"
                      role="combobox"
                      aria-autocomplete="list"
                      aria-expanded={isDropdownOpen}
                      aria-controls="customize-ingredient-listbox"
                      aria-activedescendant={
                        activeSuggestionIdx >= 0
                          ? `customize-ingredient-opt-${activeSuggestionIdx}`
                          : undefined
                      }
                      value={searchQuery}
                      onFocus={() => {
                        if (!selectedFood) setIsDropdownOpen(true);
                      }}
                      onChange={(e) => {
                        const val = e.target.value;
                        setSearchQuery(val);
                        if (selectedFood) setSelectedFood(null);
                        setIsDropdownOpen(true);
                      }}
                      onKeyDown={handleSearchKeyDown}
                      placeholder="Search food (e.g., Paneer, Rice, Dal, Apple...)"
                      className="w-full rounded-xl border border-slate-200 bg-white pl-9 pr-14 py-2.5 text-xs font-medium text-[#1E293B] focus:border-[#166534] focus:outline-none focus:ring-2 focus:ring-[#10B981]/25"
                    />
                    <div className="absolute right-2.5 top-1/2 -translate-y-1/2 flex items-center gap-1">
                      {isSearching && (
                        <Loader2
                          className="h-3.5 w-3.5 animate-spin text-[#166534]"
                          aria-label="Searching foods"
                        />
                      )}
                      {(searchQuery || selectedFood) && (
                        <button
                          type="button"
                          onClick={() => {
                            setSelectedFood(null);
                            setSearchQuery('');
                            setSearchResults([]);
                            setHasSearched(false);
                            setSearchError('');
                            setIsDropdownOpen(false);
                            setActiveSuggestionIdx(-1);
                            searchInputRef.current?.focus();
                          }}
                          className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700 cursor-pointer"
                          aria-label="Clear ingredient search"
                        >
                          <X className="h-3.5 w-3.5" />
                        </button>
                      )}
                    </div>
                  </div>

                  {/* Portaled Autocomplete Suggestions Dropdown (unclipped by modal scroll container) */}
                  {isDropdownOpen &&
                    dropdownCoords &&
                    !selectedFood &&
                    createPortal(
                      <div
                        ref={dropdownPortalRef}
                        id="customize-ingredient-listbox"
                        role="listbox"
                        aria-label="Food database ingredient suggestions"
                        style={{
                          position: 'fixed',
                          left: `${dropdownCoords.left}px`,
                          width: `${dropdownCoords.width}px`,
                          top: dropdownCoords.top !== undefined ? `${dropdownCoords.top}px` : undefined,
                          bottom: dropdownCoords.bottom !== undefined ? `${dropdownCoords.bottom}px` : undefined,
                          zIndex: 110,
                        }}
                        className="rounded-2xl border border-[#166534]/20 bg-white shadow-2xl overflow-hidden"
                      >
                        {searchQuery.trim().length < 2 ? (
                          <div className="px-4 py-3 text-xs text-[#64748B] bg-[#F8FAF7]">
                            Type at least 2 characters to search USDA FoodData Central, OpenFoodFacts, and IFCT foods.
                          </div>
                        ) : isSearching && searchResults.length === 0 ? (
                          <div className="flex items-center gap-2 px-4 py-3.5 text-xs font-semibold text-[#166534]">
                            <Loader2 className="h-4 w-4 animate-spin shrink-0" />
                            <span>Searching food databases for &ldquo;{searchQuery.trim()}&rdquo;...</span>
                          </div>
                        ) : searchError ? (
                          <div className="flex items-center gap-2 px-4 py-3 text-xs font-medium text-rose-700 bg-rose-50">
                            <AlertCircle className="h-4 w-4 shrink-0" />
                            <span>{searchError}</span>
                          </div>
                        ) : hasSearched && searchResults.length === 0 ? (
                          <div className="px-4 py-3.5 text-xs text-[#64748B] space-y-1">
                            <p>
                              No compatible foods found for <strong>&ldquo;{searchQuery.trim()}&rdquo;</strong>.
                            </p>
                            {profileFiltering?.excluded_count > 0 && (
                              <p className="text-[11px] text-amber-700 font-medium">
                                {profileFiltering.excluded_count} matching item(s) were hidden because they conflict with your Health Profile diet or allergies.
                              </p>
                            )}
                          </div>
                        ) : searchResults.length > 0 ? (
                          <div>
                            {sourceStatus && (
                              <div className="flex flex-wrap items-center justify-between gap-2 px-3 py-1.5 bg-[#F8FAF7] border-b border-slate-100 text-[10px]">
                                <div className="flex flex-wrap gap-1.5">
                                  {Object.entries(sourceStatus).map(([src, st]) => (
                                    <span
                                      key={src}
                                      className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 font-semibold border ${
                                        st.status === 'ok'
                                          ? 'bg-[#DCFCE7] text-[#166534] border-[#166534]/15'
                                          : 'bg-amber-50 text-amber-800 border-amber-200'
                                      }`}
                                    >
                                      <Database className="h-2.5 w-2.5" />
                                      <span>{src.toUpperCase()}</span>
                                    </span>
                                  ))}
                                </div>
                                <span className="text-[#64748B] hidden sm:inline">
                                  &uarr;&darr; navigate &bull; Enter select &bull; Esc close
                                </span>
                              </div>
                            )}
                            <div
                              style={{ maxHeight: `${Math.max(150, dropdownCoords.maxHeight - 40)}px` }}
                              className="overflow-y-auto divide-y divide-slate-100"
                            >
                              {searchResults.map((food, idx) => {
                                const isActive = idx === activeSuggestionIdx;
                                return (
                                  <button
                                    key={food.food_id}
                                    id={`customize-ingredient-opt-${idx}`}
                                    ref={(el) => {
                                      optionRefs.current[idx] = el;
                                    }}
                                    type="button"
                                    role="option"
                                    aria-selected={isActive}
                                    onMouseEnter={() => setActiveSuggestionIdx(idx)}
                                    onClick={() => handleSelectFoodSuggestion(food)}
                                    className={`w-full text-left px-3.5 py-2.5 transition-colors cursor-pointer ${
                                      isActive
                                        ? 'bg-[#DCFCE7]/70 border-l-4 border-[#166534]'
                                        : 'hover:bg-[#F8FAF7] border-l-4 border-transparent'
                                    }`}
                                  >
                                    <div className="flex items-start justify-between gap-2">
                                      <div className="min-w-0">
                                        <p className="text-xs font-bold text-[#1E293B] truncate">
                                          {food.name}
                                        </p>
                                        <p className="text-[11px] text-[#64748B] truncate">
                                          {food.brand ? `${food.brand} • ` : ''}
                                          Basis: {food.base_quantity} {food.base_unit}
                                          {food.serving_description
                                            ? ` • Serving: ${food.serving_description}`
                                            : ''}
                                        </p>
                                      </div>
                                      <span className="shrink-0 rounded-full bg-white border border-slate-200 px-2 py-0.5 text-[10px] font-bold text-[#166534]">
                                        {food.source_label}
                                      </span>
                                    </div>
                                    <div className="mt-1 flex flex-wrap gap-x-3 gap-y-0.5 text-[11px] text-[#475569]">
                                      <span className="font-bold text-[#166534]">
                                        {food.calories !== null && food.calories !== undefined
                                          ? `${food.calories} kcal`
                                          : 'Calories Unavailable'}
                                      </span>
                                      <span>
                                        Protein:{' '}
                                        {food.protein !== null && food.protein !== undefined
                                          ? `${food.protein} g`
                                          : 'Unavailable'}
                                      </span>
                                      <span>
                                        Carbs:{' '}
                                        {food.carbohydrates !== null && food.carbohydrates !== undefined
                                          ? `${food.carbohydrates} g`
                                          : 'Unavailable'}
                                      </span>
                                      <span>
                                        Fat:{' '}
                                        {food.fat !== null && food.fat !== undefined
                                          ? `${food.fat} g`
                                          : 'Unavailable'}
                                      </span>
                                    </div>
                                  </button>
                                );
                              })}
                            </div>
                          </div>
                        ) : null}
                      </div>,
                      document.body
                    )}

                  {/* Selected Food + Quantity + Add Ingredient */}
                  {selectedFood && (
                    <div className="rounded-xl bg-white border border-[#166534]/20 p-3 space-y-2.5">
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <span className="text-[10px] font-bold uppercase tracking-wider text-[#166534] block">
                            Selected Food
                          </span>
                          <p className="text-xs font-extrabold text-[#1E293B] break-words">
                            {selectedFood.name}
                            {selectedFood.brand ? ` (${selectedFood.brand})` : ''}
                          </p>
                          <p className="text-[10px] text-[#64748B]">
                            Source: {selectedFood.source_label} • Per {selectedFood.base_quantity} {selectedFood.base_unit}:{' '}
                            {selectedFood.calories !== null && selectedFood.calories !== undefined
                              ? `${selectedFood.calories} kcal`
                              : 'Calories Unavailable'}
                          </p>
                        </div>
                        <button
                          type="button"
                          onClick={() => {
                            setSelectedFood(null);
                            setSearchQuery('');
                            searchInputRef.current?.focus();
                          }}
                          className="shrink-0 text-[11px] font-bold text-[#166534] hover:underline cursor-pointer"
                        >
                          Change
                        </button>
                      </div>

                      <div className="flex flex-col sm:flex-row sm:items-center gap-2">
                        <div className="flex items-center gap-2 flex-1">
                          <label className="text-xs font-bold text-[#475569] shrink-0">
                            Quantity:
                          </label>
                          <input
                            type="number"
                            min="0.1"
                            max="2000"
                            step="any"
                            value={selectedQty}
                            onChange={(e) => setSelectedQty(e.target.value)}
                            className="w-24 rounded-xl border border-slate-200 bg-[#F8FAF7] px-2.5 py-1.5 text-xs font-bold text-right text-[#1E293B]"
                            aria-label="Ingredient quantity to add"
                          />
                          {(selectedFood.supported_units || ['g']).length > 1 ? (
                            <select
                              value={selectedUnit}
                              onChange={(e) => {
                                const nextU = e.target.value;
                                setSelectedUnit(nextU);
                                if (nextU === 'serving' || nextU === 'piece') {
                                  setSelectedQty('1');
                                } else if (
                                  selectedFood.serving_size &&
                                  String(selectedFood.serving_unit || '').toLowerCase() === nextU
                                ) {
                                  setSelectedQty(String(selectedFood.serving_size));
                                } else {
                                  setSelectedQty(String(selectedFood.base_quantity || 100));
                                }
                              }}
                              className="rounded-xl border border-slate-200 bg-[#F8FAF7] px-2.5 py-1.5 text-xs font-bold text-[#1E293B]"
                              aria-label="Ingredient unit"
                            >
                              {(selectedFood.supported_units || ['g']).map((u) => (
                                <option key={u} value={u}>
                                  {u}
                                </option>
                              ))}
                            </select>
                          ) : (
                            <span className="text-xs font-semibold text-[#64748B]">
                              {selectedUnit}
                            </span>
                          )}
                        </div>

                        <button
                          type="button"
                          onClick={handleAddIngredient}
                          className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-[#10B981] hover:bg-[#059669] text-white px-3.5 py-2 text-xs font-bold cursor-pointer shrink-0"
                        >
                          <Plus className="h-3.5 w-3.5" />
                          <span>Add Ingredient</span>
                        </button>
                      </div>

                      {selectedPortionPreview?.error ? (
                        <p className="text-[11px] font-medium text-rose-700">
                          {selectedPortionPreview.error}
                        </p>
                      ) : selectedPortionPreview?.result ? (
                        <div className="flex flex-wrap gap-x-3 gap-y-1 text-[11px] text-[#475569] pt-1 border-t border-slate-100">
                          <span className="font-bold text-[#166534]">
                            Added Portion: {formatNutrientAmount(selectedPortionPreview.result.calories, 'kcal')}
                          </span>
                          <span>P: {formatNutrientAmount(selectedPortionPreview.result.protein, 'g')}</span>
                          <span>C: {formatNutrientAmount(selectedPortionPreview.result.carbohydrates, 'g')}</span>
                          <span>F: {formatNutrientAmount(selectedPortionPreview.result.fat, 'g')}</span>
                          <span>Iron: {formatNutrientAmount(selectedPortionPreview.result.micronutrients?.iron?.amount, 'mg')}</span>
                        </div>
                      ) : null}
                    </div>
                  )}
                </div>

                {liveEditedNutrition && (
                  <div className="rounded-2xl bg-[#DCFCE7]/40 border border-[#166534]/20 p-4">
                    <div className="flex items-center justify-between gap-2 mb-2">
                      <p className="text-[11px] font-extrabold uppercase tracking-wider text-[#166534]">
                        Recalculated Meal Nutrition Preview
                      </p>
                      <span className="text-[10px] text-[#64748B]">
                        Missing nutrients remain marked Unavailable
                      </span>
                    </div>
                    <div className="grid grid-cols-3 sm:grid-cols-5 gap-3">
                      {Object.values(liveEditedNutrition).map((item) => (
                        <div key={item.label}>
                          <p className="text-[10px] font-bold text-[#64748B]">
                            {item.label}
                            {item.partial ? ' (Partial)' : ''}
                          </p>
                          <p className="text-xs font-extrabold text-[#1E293B]">
                            {formatNutrientAmount(item.value, item.unit)}
                          </p>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {showScopeSelector && (
                  <div className="rounded-xl bg-[#F8FAF7] border border-slate-200 p-3 space-y-1.5">
                    <p className="text-[11px] font-extrabold uppercase tracking-wider text-[#64748B]">
                      Customization Scope
                    </p>
                    <label className="flex items-center gap-2 text-xs font-semibold text-[#1E293B] cursor-pointer">
                      <input
                        type="radio"
                        name="edit-scope"
                        checked={scope === 'this_date'}
                        onChange={() => setScope('this_date')}
                        className="accent-[#166534]"
                      />
                      <span>Change Only This Date ({targetMeal.occurrence_date})</span>
                    </label>
                    <label className="flex items-center gap-2 text-xs font-semibold text-[#1E293B] cursor-pointer">
                      <input
                        type="radio"
                        name="edit-scope"
                        checked={scope === 'future_repetitions'}
                        onChange={() => setScope('future_repetitions')}
                        className="accent-[#166534]"
                      />
                      <span>Apply This Change to Future Repetitions</span>
                    </label>
                  </div>
                )}

                <div className="flex items-center justify-end gap-2 pt-2 border-t border-slate-100">
                  <button
                    type="button"
                    onClick={onClose}
                    className="rounded-xl bg-white border border-slate-200 px-4 py-2 text-xs font-bold text-[#475569] hover:bg-slate-50 cursor-pointer"
                  >
                    Cancel
                  </button>
                  <button
                    type="button"
                    onClick={handleSubmit}
                    disabled={isSaving}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-[#166534] hover:bg-[#14532D] disabled:opacity-60 text-white px-4 py-2 text-xs font-bold cursor-pointer"
                  >
                    {isSaving && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                    <span>Save Meal Changes</span>
                  </button>
                </div>
              </>
            )}
          </div>
        </>
      )}
    </ModalPortal>
  );
}

