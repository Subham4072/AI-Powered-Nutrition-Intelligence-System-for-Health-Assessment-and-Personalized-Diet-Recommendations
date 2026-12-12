import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import {
  Sparkles,
  Utensils,
  AlertTriangle,
  Info,
  Loader2,
  ShieldCheck,
  ArrowRight,
  CalendarDays,
  Lightbulb,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { recommendationsAPI } from '../services/api';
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
  const navigate = useNavigate();

  const [isLoading, setIsLoading] = useState(true);
  const [isGeneratingRecs, setIsGeneratingRecs] = useState(false);

  const [recData, setRecData] = useState(null);
  const [selectedNutrient, setSelectedNutrient] = useState('all');
  const [schemaWarning, setSchemaWarning] = useState(null);

  useEffect(() => {
    if (location.hash === '#meal-plan') {
      navigate('/diet-plan', { replace: true });
    }
  }, [location.hash, navigate]);

  const loadRecommendations = useCallback(async () => {
    setIsLoading(true);
    setSchemaWarning(null);
    try {
      const res = await recommendationsAPI.getLatest();
      setRecData(res?.data || null);
    } catch (err) {
      if (err?.status === 503) {
        setSchemaWarning(err.message);
      }
      setRecData(null);
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    loadRecommendations();
  }, [loadRecommendations]);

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

  const targetNutrients = useMemo(() => recData?.target_nutrients || [], [recData]);

  const displayedFoods = useMemo(() => {
    if (!recData) return [];
    if (selectedNutrient === 'all') {
      return recData.recommended_foods || [];
    }
    return recData.nutrient_food_map?.[selectedNutrient] || [];
  }, [recData, selectedNutrient]);

  const dietaryPrefDisplay =
    recData?.dietary_constraints?.dietary_preference ||
    profile?.dietaryPreference ||
    profile?.dietary_preference ||
    'Not configured';
  const allergiesDisplay = recData?.dietary_constraints?.allergies?.length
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
                  Personalized Food &amp; Deficiency Recommendations
                </h2>
                <span className="inline-flex items-center gap-1 rounded-full bg-[#DCFCE7] px-2.5 py-0.5 text-[11px] font-bold text-[#166534]">
                  <ShieldCheck className="h-3 w-3" />
                  Allergy &amp; Diet Enforced
                </span>
              </div>
              <p className="mt-1 text-xs sm:text-sm text-[#64748B] max-w-2xl leading-relaxed">
                Targeted ICMR-IFCT &amp; USDA whole foods matched to your saved deficiency analysis,
                dietary preference (<strong className="text-[#1E293B]">{dietaryPrefDisplay}</strong>),
                and allergies (<strong className="text-[#1E293B]">{allergiesDisplay}</strong>).
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-3 shrink-0">
            <Link
              to="/diet-plan"
              className="inline-flex items-center gap-1.5 rounded-xl bg-[#F8FAF7] hover:bg-[#DCFCE7] border border-slate-200 text-[#166534] px-3.5 py-2.5 text-xs font-bold transition-colors"
            >
              <CalendarDays className="h-4 w-4" />
              <span>Open Diet Plan</span>
            </Link>

            <button
              type="button"
              onClick={handleGenerateRecommendations}
              disabled={isGeneratingRecs}
              className="inline-flex items-center gap-2 rounded-xl bg-[#166534] hover:bg-[#14532D] disabled:opacity-60 text-white px-4 py-2.5 text-xs font-bold shadow-xs transition-colors cursor-pointer"
            >
              {isGeneratingRecs ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Utensils className="h-4 w-4" />
              )}
              <span>{recData ? 'Refresh Food Guide' : 'Generate Recommendations'}</span>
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
          <p className="text-sm font-medium text-[#64748B]">Loading your food recommendations...</p>
        </div>
      ) : (
        <>
          {/* DEFICIENCY-TO-FOOD RECOMMENDATIONS */}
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
                    No compatible whole foods remained for this nutrient after applying your strict
                    dietary &amp; allergy exclusions.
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
                          <p className="mt-2.5 text-xs text-[#334155] leading-relaxed">
                            {food.reason}
                          </p>
                        </div>

                        <div className="mt-4 pt-3 border-t border-slate-200/70 flex items-center justify-between text-[11px]">
                          <span className="font-bold text-[#166534]">
                            {food.target_nutrient_label}:{' '}
                            {formatNutrientAmount(
                              food.target_nutrient_per_serving,
                              food.target_nutrient_unit
                            )}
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
                          <p className="mt-1 text-[11px] text-amber-700 font-medium">
                            {tip.caution_note}
                          </p>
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
                  <div
                    key={food.id}
                    className="rounded-2xl bg-[#F8FAF7] border border-slate-200/70 p-4"
                  >
                    <div className="text-2xl mb-2">{food.emoji}</div>
                    <h4 className="text-sm font-bold text-[#1E293B]">{food.name}</h4>
                    <p className="text-xs font-semibold text-[#10B981] mt-0.5">{food.highlight}</p>
                    <p className="text-xs text-[#64748B] mt-1">{food.benefit}</p>
                  </div>
                ))}
              </div>
            )}
          </section>

          {/* GENERAL NUTRITION PRINCIPLES */}
          <section className="rounded-3xl bg-white p-6 border border-slate-200/70 shadow-sm space-y-4">
            <div className="flex items-center gap-2.5">
              <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#DCFCE7] text-[#166534]">
                <Lightbulb className="h-4.5 w-4.5" />
              </span>
              <div>
                <h3 className="text-base font-extrabold text-[#1E293B] font-display">
                  Everyday Nutrition Principles
                </h3>
                <p className="text-xs text-[#64748B]">
                  Practical food-pairing habits supporting steady absorption and nutrient balance
                </p>
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {NUTRITION_TIPS.slice(0, 2).map((tip, idx) => (
                <div
                  key={tip.id}
                  className="rounded-2xl bg-[#F8FAF7] border border-slate-200/60 p-3.5 flex items-start gap-3"
                >
                  <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-[#166534] text-white text-xs font-bold">
                    {idx + 1}
                  </span>
                  <div>
                    <h4 className="text-xs font-bold text-[#1E293B]">{tip.title}</h4>
                    <p className="mt-0.5 text-[11px] text-[#64748B] leading-relaxed">
                      {tip.description}
                    </p>
                  </div>
                </div>
              ))}
            </div>
          </section>
        </>
      )}
    </div>
  );
}
