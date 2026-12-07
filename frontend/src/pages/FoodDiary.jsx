import React, { useState, useEffect, useCallback, useMemo } from 'react';
import {
  Plus,
  Calendar,
  Flame,
  Beef,
  Wheat,
  Droplets,
  Sunrise,
  Sun,
  Coffee,
  Moon,
  Trash2,
  Sparkles,
  Loader2,
  UtensilsCrossed,
} from 'lucide-react';
import Modal from '../components/Modal';
import ProgressBar from '../components/ProgressBar';
import { useAuth } from '../context/AuthContext';
import { foodDiaryAPI } from '../services/api';
import { useToast } from '../components/Toast';

const MEAL_ICONS = {
  Breakfast: Sunrise,
  Lunch: Sun,
  'Evening Snack': Coffee,
  Dinner: Moon,
};

const EMPTY_FORM = {
  meal: 'Breakfast',
  name: '',
  serving: '',
  calories: '',
  protein: '',
  carbs: '',
  fat: '',
};

export default function FoodDiary() {
  const todayIso = new Date().toISOString().split('T')[0];
  const { profile } = useAuth();
  const { showToast } = useToast();

  const [selectedDate, setSelectedDate] = useState(todayIso);
  const [meals, setMeals] = useState([]);
  const [totals, setTotals] = useState({ calories: 0, protein: 0, carbohydrates: 0, fat: 0 });
  const [isLoading, setIsLoading] = useState(true);
  const [isSaving, setIsSaving] = useState(false);
  const [deletingId, setDeletingId] = useState(null);
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [formData, setFormData] = useState(EMPTY_FORM);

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

  const loadDiary = useCallback(async (dateStr) => {
    setIsLoading(true);
    try {
      const res = await foodDiaryAPI.getDaily(dateStr);
      const data = res?.data;
      setMeals(data?.meals || []);
      setTotals(data?.totals || { calories: 0, protein: 0, carbohydrates: 0, fat: 0 });
    } catch (err) {
      showToast({
        title: 'Unable to Load Food Diary',
        message: err.message || 'Could not fetch saved meal entries.',
        type: 'error',
      });
      setMeals([]);
      setTotals({ calories: 0, protein: 0, carbohydrates: 0, fat: 0 });
    } finally {
      setIsLoading(false);
    }
  }, [showToast]);

  useEffect(() => {
    loadDiary(selectedDate);
  }, [selectedDate, loadDiary]);

  const handleOpenModal = (defaultMeal = 'Breakfast') => {
    setFormData({ ...EMPTY_FORM, meal: defaultMeal });
    setIsModalOpen(true);
  };

  const handleInputChange = (e) => {
    const { name, value } = e.target;
    setFormData((prev) => ({ ...prev, [name]: value }));
  };

  const handleAddFood = async (e) => {
    e.preventDefault();
    if (!formData.name.trim()) return;

    setIsSaving(true);
    const payload = {
      food_name: formData.name.trim(),
      meal_type: formData.meal,
      meal_category: formData.meal,
      serving: formData.serving.trim() || '1 serving',
      calories: Number(formData.calories) || 0,
      protein: Number(formData.protein) || 0,
      carbohydrates: Number(formData.carbs) || 0,
      fat: Number(formData.fat) || 0,
      consumed_at: selectedDate,
      consumption_date: selectedDate,
    };

    try {
      await foodDiaryAPI.addEntry(payload);
      setIsModalOpen(false);
      setFormData(EMPTY_FORM);
      showToast({
        title: 'Food Added to Diary',
        message: `${payload.food_name} (${payload.calories} kcal) saved to ${payload.meal_type}.`,
        type: 'success',
      });
      await loadDiary(selectedDate);
    } catch (err) {
      showToast({
        title: 'Save Failed',
        message: err.message || 'Could not save food entry.',
        type: 'error',
      });
    } finally {
      setIsSaving(false);
    }
  };

  const handleRemoveFood = async (itemId, itemName) => {
    setDeletingId(itemId);
    try {
      await foodDiaryAPI.deleteEntry(itemId);
      showToast({
        title: 'Entry Removed',
        message: `Removed ${itemName} from your diary.`,
        type: 'info',
      });
      await loadDiary(selectedDate);
    } catch (err) {
      showToast({
        title: 'Delete Failed',
        message: err.message || 'Could not remove food entry.',
        type: 'error',
      });
    } finally {
      setDeletingId(null);
    }
  };

  const hasEntries = meals.some((g) => g.items && g.items.length > 0);

  return (
    <div className="space-y-7">
      {/* Top Toolbar: Date Selector & Add Food Button */}
      <section className="card-floating rounded-3xl p-6 border border-[#176B38]/10 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-[#DDF5D9] px-3 py-0.5 text-xs font-bold text-[#176B38] border border-[#176B38]/15 mb-2">
            <Sparkles className="h-3 w-3" />
            <span>Personal Daily Log</span>
          </div>
          <h2 className="text-xl font-extrabold text-[#202B25] font-display">Daily Meal Log</h2>
          <p className="text-xs text-[#617268] mt-0.5">
            Track your meals, calories, and macronutrient totals for {selectedDate}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <div className="flex items-center gap-2 rounded-2xl border border-[#176B38]/20 bg-[#FAF8F0] px-3.5 py-2 shadow-2xs">
            <Calendar className="h-4 w-4 text-[#176B38]" />
            <input
              type="date"
              value={selectedDate}
              onChange={(e) => setSelectedDate(e.target.value)}
              className="bg-transparent text-xs font-bold text-[#202B25] focus:outline-none"
              aria-label="Select food diary date"
            />
          </div>

          <button
            type="button"
            onClick={() => handleOpenModal('Breakfast')}
            className="inline-flex items-center gap-2 rounded-2xl bg-gradient-to-r from-[#176B38] to-[#1F7A43] hover:from-[#135A2E] hover:to-[#176B38] px-5 py-2.5 text-xs font-bold text-white shadow-md hover:shadow-lg transition-all cursor-pointer"
          >
            <Plus className="h-4 w-4" />
            Add Food
          </button>
        </div>
      </section>

      {/* Daily Totals Summary Bar */}
      <section className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4 sm:gap-5">
        <div className="card-floating rounded-3xl p-5 border border-[#176B38]/10 flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between">
              <span className="text-xs font-bold uppercase tracking-wider text-[#617268]">Total Calories</span>
              <span className="flex h-9 w-9 items-center justify-center rounded-2xl bg-[#DDF5D9] text-[#176B38] border border-[#176B38]/15">
                <Flame className="h-4.5 w-4.5" />
              </span>
            </div>
            <p className="mt-2 text-2xl font-extrabold text-[#202B25] font-display">
              {totals.calories.toLocaleString()}{' '}
              <span className="text-xs font-medium text-[#617268]">
                / {targets.calories.toLocaleString()} kcal
              </span>
            </p>
          </div>
          <ProgressBar value={totals.calories} max={targets.calories} color="emerald" height="h-2" className="mt-4" />
        </div>

        <div className="card-floating rounded-3xl p-5 border border-[#176B38]/10 flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between">
              <span className="text-xs font-bold uppercase tracking-wider text-[#617268]">Protein Total</span>
              <span className="flex h-9 w-9 items-center justify-center rounded-2xl bg-[#DDF5D9] text-[#176B38] border border-[#176B38]/15">
                <Beef className="h-4.5 w-4.5" />
              </span>
            </div>
            <p className="mt-2 text-2xl font-extrabold text-[#202B25] font-display">
              {totals.protein} g{' '}
              <span className="text-xs font-medium text-[#617268]">/ {targets.protein} g</span>
            </p>
          </div>
          <ProgressBar value={totals.protein} max={targets.protein} color="forest" height="h-2" className="mt-4" />
        </div>

        <div className="card-floating rounded-3xl p-5 border border-[#176B38]/10 flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between">
              <span className="text-xs font-bold uppercase tracking-wider text-[#617268]">Carbohydrates Total</span>
              <span className="flex h-9 w-9 items-center justify-center rounded-2xl bg-[#CCFBF1] text-[#0F766E] border border-[#0F766E]/20">
                <Wheat className="h-4.5 w-4.5" />
              </span>
            </div>
            <p className="mt-2 text-2xl font-extrabold text-[#202B25] font-display">
              {totals.carbohydrates} g{' '}
              <span className="text-xs font-medium text-[#617268]">/ {targets.carbs} g</span>
            </p>
          </div>
          <ProgressBar value={totals.carbohydrates} max={targets.carbs} color="teal" height="h-2" className="mt-4" />
        </div>

        <div className="card-floating rounded-3xl p-5 border border-[#176B38]/10 flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between">
              <span className="text-xs font-bold uppercase tracking-wider text-[#617268]">Healthy Fats Total</span>
              <span className="flex h-9 w-9 items-center justify-center rounded-2xl bg-[#FEF3C7] text-[#92400E] border border-[#F59E0B]/20">
                <Droplets className="h-4.5 w-4.5" />
              </span>
            </div>
            <p className="mt-2 text-2xl font-extrabold text-[#202B25] font-display">
              {totals.fat} g{' '}
              <span className="text-xs font-medium text-[#617268]">/ {targets.fat} g</span>
            </p>
          </div>
          <ProgressBar value={totals.fat} max={targets.fat} color="amber" height="h-2" className="mt-4" />
        </div>
      </section>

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
            No meals recorded yet. Start tracking your daily nutrition by logging your first meal for{' '}
            <strong className="text-[#202B25]">{selectedDate}</strong>.
          </p>
          <button
            type="button"
            onClick={() => handleOpenModal('Breakfast')}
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
                        {mealSubtotal.calories} kcal
                      </span>
                      <span className="hidden sm:inline-block text-[#617268] font-medium">
                        P: {mealSubtotal.protein}g &bull; C: {mealSubtotal.carbs}g &bull; F:{' '}
                        {mealSubtotal.fat}g
                      </span>
                    </div>
                    <button
                      type="button"
                      onClick={() => handleOpenModal(mealGroup.meal)}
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
                        <th className="py-3 px-4">Serving</th>
                        <th className="py-3 px-4 text-right">Calories</th>
                        <th className="py-3 px-4 text-right">Protein</th>
                        <th className="py-3 px-4 text-right">Carbs</th>
                        <th className="py-3 px-4 text-right">Fat</th>
                        <th className="py-3 px-4 text-right">Action</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#176B38]/10 text-sm">
                      {mealGroup.items.map((item) => (
                        <tr key={item.id} className="hover:bg-[#DDF5D9]/20 transition-colors">
                          <td className="py-3.5 px-6 font-bold text-[#202B25]">
                            <span className="inline-flex items-center gap-2">
                              <span className="h-2 w-2 rounded-full bg-[#10B981]" />
                              {item.food_name || item.name}
                            </span>
                          </td>
                          <td className="py-3.5 px-4 text-xs text-[#617268]">{item.serving}</td>
                          <td className="py-3.5 px-4 text-right font-extrabold text-[#176B38]">
                            {item.calories} kcal
                          </td>
                          <td className="py-3.5 px-4 text-right text-xs font-medium text-[#4D5E54]">
                            {item.protein} g
                          </td>
                          <td className="py-3.5 px-4 text-right text-xs font-medium text-[#4D5E54]">
                            {item.carbohydrates ?? item.carbs} g
                          </td>
                          <td className="py-3.5 px-4 text-right text-xs font-medium text-[#4D5E54]">
                            {item.fat} g
                          </td>
                          <td className="py-3.5 px-4 text-right">
                            <button
                              type="button"
                              disabled={deletingId === item.id}
                              onClick={() =>
                                handleRemoveFood(item.id, item.food_name || item.name)
                              }
                              className="inline-flex items-center justify-center rounded-xl p-1.5 text-[#617268] hover:bg-rose-50 hover:text-rose-600 disabled:opacity-50 transition-colors cursor-pointer"
                              aria-label={`Remove ${item.food_name || item.name}`}
                            >
                              {deletingId === item.id ? (
                                <Loader2 className="h-4 w-4 animate-spin" />
                              ) : (
                                <Trash2 className="h-4 w-4" />
                              )}
                            </button>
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

      {/* Add Food Modal */}
      <Modal
        isOpen={isModalOpen}
        onClose={() => setIsModalOpen(false)}
        title="Add Food Entry"
        subtitle={`Saving meal entry for ${selectedDate}`}
      >
        <form onSubmit={handleAddFood} className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label htmlFor="meal" className="block text-xs font-bold text-[#202B25] mb-1.5">
                Meal Section
              </label>
              <select
                id="meal"
                name="meal"
                value={formData.meal}
                onChange={handleInputChange}
                className="w-full rounded-2xl border border-[#176B38]/20 bg-[#FAF8F0] px-3.5 py-2.5 text-sm text-[#202B25] font-medium focus:border-[#176B38] focus:bg-white focus:outline-none"
              >
                <option value="Breakfast">Breakfast</option>
                <option value="Lunch">Lunch</option>
                <option value="Evening Snack">Evening Snack</option>
                <option value="Dinner">Dinner</option>
              </select>
            </div>

            <div>
              <label htmlFor="food-name" className="block text-xs font-bold text-[#202B25] mb-1.5">
                Food Name *
              </label>
              <input
                id="food-name"
                name="name"
                type="text"
                required
                placeholder="e.g., Boiled Eggs"
                value={formData.name}
                onChange={handleInputChange}
                className="w-full rounded-2xl border border-[#176B38]/20 bg-[#FAF8F0] px-3.5 py-2.5 text-sm text-[#202B25] font-medium focus:border-[#176B38] focus:bg-white focus:outline-none"
              />
            </div>
          </div>

          <div>
            <label htmlFor="serving" className="block text-xs font-bold text-[#202B25] mb-1.5">
              Serving Size
            </label>
            <input
              id="serving"
              name="serving"
              type="text"
              placeholder="e.g., 2 whole eggs"
              value={formData.serving}
              onChange={handleInputChange}
              className="w-full rounded-2xl border border-[#176B38]/20 bg-[#FAF8F0] px-3.5 py-2.5 text-sm text-[#202B25] font-medium focus:border-[#176B38] focus:bg-white focus:outline-none"
            />
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div>
              <label htmlFor="calories" className="block text-xs font-bold text-[#202B25] mb-1.5">
                Calories
              </label>
              <input
                id="calories"
                name="calories"
                type="number"
                min="0"
                required
                placeholder="140"
                value={formData.calories}
                onChange={handleInputChange}
                className="w-full rounded-2xl border border-[#176B38]/20 bg-[#FAF8F0] px-3 py-2 text-sm text-[#202B25] font-medium focus:border-[#176B38] focus:bg-white focus:outline-none"
              />
            </div>
            <div>
              <label htmlFor="protein" className="block text-xs font-bold text-[#202B25] mb-1.5">
                Protein (g)
              </label>
              <input
                id="protein"
                name="protein"
                type="number"
                min="0"
                placeholder="12"
                value={formData.protein}
                onChange={handleInputChange}
                className="w-full rounded-2xl border border-[#176B38]/20 bg-[#FAF8F0] px-3 py-2 text-sm text-[#202B25] font-medium focus:border-[#176B38] focus:bg-white focus:outline-none"
              />
            </div>
            <div>
              <label htmlFor="carbs" className="block text-xs font-bold text-[#202B25] mb-1.5">
                Carbs (g)
              </label>
              <input
                id="carbs"
                name="carbs"
                type="number"
                min="0"
                placeholder="1"
                value={formData.carbs}
                onChange={handleInputChange}
                className="w-full rounded-2xl border border-[#176B38]/20 bg-[#FAF8F0] px-3 py-2 text-sm text-[#202B25] font-medium focus:border-[#176B38] focus:bg-white focus:outline-none"
              />
            </div>
            <div>
              <label htmlFor="fat" className="block text-xs font-bold text-[#202B25] mb-1.5">
                Fat (g)
              </label>
              <input
                id="fat"
                name="fat"
                type="number"
                min="0"
                placeholder="10"
                value={formData.fat}
                onChange={handleInputChange}
                className="w-full rounded-2xl border border-[#176B38]/20 bg-[#FAF8F0] px-3 py-2 text-sm text-[#202B25] font-medium focus:border-[#176B38] focus:bg-white focus:outline-none"
              />
            </div>
          </div>

          <div className="flex items-center justify-end gap-3 pt-3 border-t border-[#176B38]/10">
            <button
              type="button"
              onClick={() => setIsModalOpen(false)}
              disabled={isSaving}
              className="rounded-2xl border border-[#176B38]/20 bg-white px-4 py-2 text-xs font-bold text-[#617268] hover:bg-[#FAF8F0] transition-colors"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={isSaving}
              className="inline-flex items-center gap-1.5 rounded-2xl bg-gradient-to-r from-[#176B38] to-[#1F7A43] hover:from-[#135A2E] hover:to-[#176B38] px-5 py-2 text-xs font-bold text-white shadow-md hover:shadow-lg transition-all disabled:opacity-70 cursor-pointer"
            >
              {isSaving ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Saving...
                </>
              ) : (
                <>
                  <Plus className="h-4 w-4" />
                  Add Food Item
                </>
              )}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
