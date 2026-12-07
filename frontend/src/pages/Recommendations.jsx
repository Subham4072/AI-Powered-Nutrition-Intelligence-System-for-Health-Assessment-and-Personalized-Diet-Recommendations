import React, { useEffect, useState } from 'react';
import { Sparkles, Lightbulb, Check, Info, Loader2 } from 'lucide-react';
import FoodCard from '../components/FoodCard';
import {
  GENERAL_EDUCATIONAL_FOODS,
  GENERAL_MEAL_TEMPLATES,
  NUTRITION_TIPS,
} from '../data/mockData';
import { useAuth } from '../context/AuthContext';
import { recommendationsAPI } from '../services/api';
import { useToast } from '../components/Toast';

export default function Recommendations() {
  const { profile } = useAuth();
  const [savedFoodIds, setSavedFoodIds] = useState([]);
  const [backendData, setBackendData] = useState(null);
  const [isLoading, setIsLoading] = useState(true);
  const { showToast } = useToast();

  useEffect(() => {
    let active = true;
    recommendationsAPI
      .get()
      .then((res) => {
        if (active) setBackendData(res?.data || null);
      })
      .catch(() => {
        if (active) setBackendData(null);
      })
      .finally(() => {
        if (active) setIsLoading(false);
      });

    return () => {
      active = false;
    };
  }, []);

  const toggleSaveFood = (food) => {
    const isAlreadySaved = savedFoodIds.includes(food.id);
    setSavedFoodIds((prev) =>
      isAlreadySaved ? prev.filter((id) => id !== food.id) : [...prev, food.id]
    );
    showToast({
      title: isAlreadySaved ? 'Removed from Reference List' : 'Added to Reference List',
      message: isAlreadySaved
        ? `${food.name} removed from your educational reference list.`
        : `${food.name} highlighted in your educational nutrition guide.`,
      type: isAlreadySaved ? 'info' : 'success',
    });
  };

  const dietaryPref =
    backendData?.profile_context?.dietary_preference || profile?.dietaryPreference || 'Balanced';
  const healthGoal =
    backendData?.profile_context?.health_goal || profile?.healthGoal || 'Overall Wellness';

  return (
    <div className="space-y-6">
      {/* Header Banner */}
      <section className="rounded-2xl bg-white p-6 border border-slate-200/70 shadow-sm">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div className="flex items-start gap-3.5">
            <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-[#DCFCE7] text-[#166534]">
              <Sparkles className="h-5 w-5" />
            </div>
            <div>
              <div className="flex items-center gap-2 flex-wrap">
                <h2 className="text-lg font-bold text-[#1E293B]">
                  Nutrition Education &amp; Food Guide
                </h2>
                <span className="inline-flex items-center rounded-full bg-[#DCFCE7] px-2.5 py-0.5 text-[11px] font-semibold text-[#166534]">
                  General Educational Reference
                </span>
              </div>
              <p className="mt-1 text-xs text-slate-500 leading-relaxed max-w-2xl">
                General whole-food nutritional reference aligned with your saved{' '}
                <strong className="text-[#1E293B]">{healthGoal}</strong> goal and{' '}
                <strong className="text-[#1E293B]">{dietaryPref}</strong> profile context.
              </p>
            </div>
          </div>

          <div className="inline-flex items-center gap-2 rounded-xl bg-[#F8FAF7] border border-slate-200/70 px-3.5 py-2 text-xs text-slate-500 shrink-0">
            {isLoading ? (
              <Loader2 className="h-4 w-4 animate-spin text-[#166534]" />
            ) : (
              <Info className="h-4 w-4 text-[#10B981]" />
            )}
            <span>General educational guide (Non-ML)</span>
          </div>
        </div>
      </section>

      {/* A. General Educational Whole Foods */}
      <section className="space-y-3.5">
        <div className="flex items-center justify-between">
          <div>
            <h3 className="text-base font-bold text-[#1E293B]">Nutrient-Dense Whole Foods</h3>
            <p className="text-xs text-slate-500 mt-0.5">
              General educational examples supporting balanced macronutrient and micronutrient intake
            </p>
          </div>
          <span className="text-xs font-medium text-slate-400">
            {GENERAL_EDUCATIONAL_FOODS.length} Foods
          </span>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {GENERAL_EDUCATIONAL_FOODS.map((food) => {
            const isSaved = savedFoodIds.includes(food.id);
            return (
              <div
                key={food.id}
                className="group rounded-2xl bg-white p-4 border border-slate-200/70 shadow-sm hover:shadow-md hover:border-emerald-200 transition-all duration-200 flex flex-col justify-between"
              >
                <div>
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-[#F8FAF7] border border-slate-200/60 text-2xl">
                      {food.emoji}
                    </div>
                    <span className="rounded-full bg-[#DCFCE7] px-2.5 py-0.5 text-[10px] font-semibold text-[#166534]">
                      {food.category}
                    </span>
                  </div>

                  <h4 className="mt-3 text-base font-bold text-[#1E293B]">{food.name}</h4>
                  <p className="mt-0.5 text-xs font-semibold text-[#10B981]">{food.highlight}</p>
                  <p className="mt-1.5 text-xs text-slate-500 leading-relaxed">{food.benefit}</p>
                </div>

                <button
                  type="button"
                  onClick={() => toggleSaveFood(food)}
                  className={`mt-4 w-full inline-flex items-center justify-center gap-1.5 rounded-xl px-3 py-2 text-xs font-semibold transition-colors cursor-pointer ${
                    isSaved
                      ? 'bg-[#DCFCE7] text-[#166534]'
                      : 'bg-[#F8FAF7] text-slate-600 hover:bg-[#DCFCE7]/60 hover:text-[#166534]'
                  }`}
                >
                  {isSaved ? (
                    <>
                      <Check className="h-3.5 w-3.5" />
                      Highlighted
                    </>
                  ) : (
                    <span>Bookmark Reference</span>
                  )}
                </button>
              </div>
            );
          })}
        </div>
      </section>

      {/* B. General Daily Meal Structure */}
      <section id="meal-plan" className="space-y-3.5">
        <div className="flex items-center justify-between">
          <div>
            <h3 className="text-base font-bold text-[#1E293B]">General Meal Structure Guide</h3>
            <p className="text-xs text-slate-500 mt-0.5">
              Educational reference meal templates across Breakfast, Lunch, Evening Snacks, and Dinner
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
          {GENERAL_MEAL_TEMPLATES.map((meal) => (
            <FoodCard
              key={meal.id}
              mealType={meal.mealType}
              foodName={meal.foodName}
              description={meal.description}
              calories={meal.calories}
              protein={meal.protein}
              prepTime={meal.prepTime}
              illustrationType={meal.illustrationType}
            />
          ))}
        </div>
      </section>

      {/* C. General Nutrition Tips */}
      <section className="rounded-2xl bg-white p-6 border border-slate-200/70 shadow-sm">
        <div className="flex items-center gap-2.5 mb-4">
          <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#DCFCE7] text-[#166534]">
            <Lightbulb className="h-4.5 w-4.5" />
          </span>
          <div>
            <h3 className="text-base font-bold text-[#1E293B]">Simple Nutrition Principles</h3>
            <p className="text-xs text-slate-500">
              Practical everyday habits for steady energy and nutritional balance
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          {NUTRITION_TIPS.map((tip, index) => (
            <div
              key={tip.id}
              className="rounded-xl bg-[#F8FAF7] border border-slate-200/60 p-4 flex items-start gap-3"
            >
              <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-[#166534] text-white text-xs font-bold">
                {index + 1}
              </span>
              <div>
                <h4 className="text-sm font-bold text-[#1E293B]">{tip.title}</h4>
                <p className="mt-1 text-xs text-slate-500 leading-relaxed">{tip.description}</p>
              </div>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
