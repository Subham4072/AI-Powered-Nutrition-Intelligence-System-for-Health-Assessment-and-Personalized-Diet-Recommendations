import React from 'react';
import {
  Leaf,
  Utensils,
  Sprout,
  Egg,
  Fish,
  Target,
  Dumbbell,
  TrendingDown,
  TrendingUp,
  HeartHandshake,
  Armchair,
  Footprints,
  Activity,
  Flame,
  ShieldAlert,
  Ban,
  Stethoscope,
  HeartPulse,
  Check,
  AlertCircle,
} from 'lucide-react';

const DIETARY_PREFERENCES = [
  {
    value: 'Vegetarian',
    description: 'Plant foods, dairy & grains without meat or fish',
    icon: Leaf,
  },
  {
    value: 'Non-Vegetarian',
    description: 'Balanced mix of plants, poultry, fish & dairy',
    icon: Utensils,
  },
  {
    value: 'Vegan',
    description: '100% plant-derived whole foods, no animal products',
    icon: Sprout,
  },
  {
    value: 'Eggetarian',
    description: 'Plant-based diet inclusive of eggs for protein',
    icon: Egg,
  },
  {
    value: 'Pescatarian',
    description: 'Plant-forward meals paired with fish & seafood',
    icon: Fish,
  },
];

const HEALTH_GOALS = [
  {
    value: 'Maintain Muscle',
    description: 'Preserve lean strength with steady protein balance',
    icon: Target,
  },
  {
    value: 'Muscle Gain',
    description: 'Optimize protein & caloric support for muscle growth',
    icon: Dumbbell,
  },
  {
    value: 'Weight Loss',
    description: 'Sustainable calorie deficit with satiating nutrients',
    icon: TrendingDown,
  },
  {
    value: 'Weight Gain',
    description: 'Nutrient-dense caloric surplus for healthy weight',
    icon: TrendingUp,
  },
  {
    value: 'Overall Health Improvement',
    description: 'Everyday energy, gut harmony & micronutrient balance',
    icon: HeartHandshake,
  },
];

const ACTIVITY_LEVELS = [
  {
    value: 'Sedentary',
    description: 'Desk-oriented routine with minimal structured exercise',
    icon: Armchair,
  },
  {
    value: 'Lightly Active',
    description: 'Casual walking or light movement 1–3 days per week',
    icon: Footprints,
  },
  {
    value: 'Moderately Active',
    description: 'Consistent exercise or sports 3–5 days per week',
    icon: Activity,
  },
  {
    value: 'Very Active',
    description: 'High-intensity training or physical work 6–7 days/week',
    icon: Flame,
  },
];

const ALLERGY_OPTIONS = [
  'Peanuts',
  'Milk / Dairy',
  'Eggs',
  'Soy',
  'Gluten',
  'Tree Nuts',
  'Seafood',
  'Other',
  'No known allergies',
];

const RESTRICTION_OPTIONS = [
  'No Red Meat',
  'No Pork',
  'Low Sodium',
  'Low Sugar',
  'Lactose-Free',
  'Halal',
  'Jain',
  'No Caffeine',
  'None',
];

const MEDICAL_CONDITION_OPTIONS = [
  'None',
  'Diabetes',
  'Hypertension',
  'Thyroid Disorder',
  'PCOS / PCOD',
  'Anemia',
  'High Cholesterol',
  'Asthma',
  'Heart Condition',
  'Other',
];

const HEALTH_CONCERN_OPTIONS = [
  'None',
  'Low Energy / Fatigue',
  'Digestive Issues',
  'Poor Sleep',
  'Hair Fall / Skin Issues',
  'Joint Pain',
  'Weight Fluctuations',
  'Immunity Support',
  'Other',
];

/**
 * Step 2: Health & Lifestyle Information Form
 */
export default function HealthLifestyleForm({
  data,
  errors = {},
  onChange,
  onToggleAllergy,
  onToggleRestriction,
  onToggleMedicalCondition,
  onToggleHealthConcern,
}) {
  const hasOtherAllergy = data.foodAllergies.includes('Other');
  const hasOtherMedical = (data.medicalConditions || []).includes('Other');
  const hasOtherConcern = (data.healthConcerns || []).includes('Other');

  return (
    <div className="space-y-8">
      <div>
        <h2 className="font-display text-xl sm:text-2xl font-bold text-[#1E293B] tracking-tight">
          Tell us about your lifestyle.
        </h2>
        <p className="mt-1 text-sm text-[#64748B]">
          Help us understand your dietary habits and health goals.
        </p>
      </div>

      {/* A. Dietary Preference */}
      <div>
        <div className="flex items-center justify-between mb-2.5">
          <span className="text-xs font-bold uppercase tracking-wider text-[#166534]">
            A. Dietary Preference <span className="text-[#10B981]">*</span>
          </span>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
          {DIETARY_PREFERENCES.map((item) => {
            const Icon = item.icon;
            const isSelected = data.dietaryPreference === item.value;
            return (
              <button
                key={item.value}
                type="button"
                onClick={() => onChange('dietaryPreference', item.value)}
                className={`group flex items-start gap-3 rounded-2xl border p-4 text-left transition-all duration-200 cursor-pointer ${
                  isSelected
                    ? 'border-[#166534] bg-[#DCFCE7]/45 ring-2 ring-[#10B981]/20 shadow-xs'
                    : 'border-slate-200 bg-white hover:border-[#10B981]/50 hover:bg-[#F8FAF7]'
                }`}
              >
                <div
                  className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-xl transition-colors ${
                    isSelected
                      ? 'bg-[#166534] text-white'
                      : 'bg-[#DCFCE7]/70 text-[#166534] group-hover:bg-[#DCFCE7]'
                  }`}
                >
                  <Icon className="h-4.5 w-4.5" aria-hidden="true" />
                </div>
                <div className="min-w-0 flex-1">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-bold text-[#1E293B]">{item.value}</span>
                    {isSelected && (
                      <Check className="h-4 w-4 text-[#166534] shrink-0" aria-hidden="true" />
                    )}
                  </div>
                  <p className="mt-0.5 text-xs text-[#64748B] leading-relaxed">
                    {item.description}
                  </p>
                </div>
              </button>
            );
          })}
        </div>
        {errors.dietaryPreference && (
          <p className="mt-1.5 flex items-center gap-1.5 text-xs font-medium text-rose-600">
            <AlertCircle className="h-3.5 w-3.5 shrink-0" />
            <span>{errors.dietaryPreference}</span>
          </p>
        )}
      </div>

      {/* B. Health Goal */}
      <div>
        <span className="block text-xs font-bold uppercase tracking-wider text-[#166534] mb-2.5">
          B. Health Goal <span className="text-[#10B981]">*</span>
        </span>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
          {HEALTH_GOALS.map((item) => {
            const Icon = item.icon;
            const isSelected = data.healthGoal === item.value;
            return (
              <button
                key={item.value}
                type="button"
                onClick={() => onChange('healthGoal', item.value)}
                className={`group flex items-start gap-3 rounded-2xl border p-4 text-left transition-all duration-200 cursor-pointer ${
                  isSelected
                    ? 'border-[#166534] bg-[#DCFCE7]/45 ring-2 ring-[#10B981]/20 shadow-xs'
                    : 'border-slate-200 bg-white hover:border-[#10B981]/50 hover:bg-[#F8FAF7]'
                }`}
              >
                <div
                  className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-xl transition-colors ${
                    isSelected
                      ? 'bg-[#166534] text-white'
                      : 'bg-[#DCFCE7]/70 text-[#166534] group-hover:bg-[#DCFCE7]'
                  }`}
                >
                  <Icon className="h-4.5 w-4.5" aria-hidden="true" />
                </div>
                <div className="min-w-0 flex-1">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-bold text-[#1E293B]">{item.value}</span>
                    {isSelected && (
                      <Check className="h-4 w-4 text-[#166534] shrink-0" aria-hidden="true" />
                    )}
                  </div>
                  <p className="mt-0.5 text-xs text-[#64748B] leading-relaxed">
                    {item.description}
                  </p>
                </div>
              </button>
            );
          })}
        </div>
        {errors.healthGoal && (
          <p className="mt-1.5 flex items-center gap-1.5 text-xs font-medium text-rose-600">
            <AlertCircle className="h-3.5 w-3.5 shrink-0" />
            <span>{errors.healthGoal}</span>
          </p>
        )}
      </div>

      {/* C. Activity Level */}
      <div>
        <span className="block text-xs font-bold uppercase tracking-wider text-[#166534] mb-2.5">
          C. Activity Level <span className="text-[#10B981]">*</span>
        </span>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          {ACTIVITY_LEVELS.map((item) => {
            const Icon = item.icon;
            const isSelected = data.activityLevel === item.value;
            return (
              <button
                key={item.value}
                type="button"
                onClick={() => onChange('activityLevel', item.value)}
                className={`group flex items-start gap-3 rounded-2xl border p-4 text-left transition-all duration-200 cursor-pointer ${
                  isSelected
                    ? 'border-[#166534] bg-[#DCFCE7]/45 ring-2 ring-[#10B981]/20 shadow-xs'
                    : 'border-slate-200 bg-white hover:border-[#10B981]/50 hover:bg-[#F8FAF7]'
                }`}
              >
                <div
                  className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-xl transition-colors ${
                    isSelected
                      ? 'bg-[#166534] text-white'
                      : 'bg-[#DCFCE7]/70 text-[#166534] group-hover:bg-[#DCFCE7]'
                  }`}
                >
                  <Icon className="h-4.5 w-4.5" aria-hidden="true" />
                </div>
                <div className="min-w-0 flex-1">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-bold text-[#1E293B]">{item.value}</span>
                    {isSelected && (
                      <Check className="h-4 w-4 text-[#166534] shrink-0" aria-hidden="true" />
                    )}
                  </div>
                  <p className="mt-0.5 text-xs text-[#64748B] leading-relaxed">
                    {item.description}
                  </p>
                </div>
              </button>
            );
          })}
        </div>
        {errors.activityLevel && (
          <p className="mt-1.5 flex items-center gap-1.5 text-xs font-medium text-rose-600">
            <AlertCircle className="h-3.5 w-3.5 shrink-0" />
            <span>{errors.activityLevel}</span>
          </p>
        )}
      </div>

      {/* D. Medical Conditions (Optional) */}
      <div className="rounded-2xl bg-[#F8FAF7] border border-[#166534]/10 p-5">
        <div className="flex items-center gap-2 mb-3">
          <Stethoscope className="h-4 w-4 text-[#166534]" aria-hidden="true" />
          <span className="text-xs font-bold uppercase tracking-wider text-[#166534]">
            D. Medical Conditions
          </span>
          <span className="text-[11px] text-[#64748B] font-normal">(Optional)</span>
        </div>

        <div className="flex flex-wrap gap-2.5">
          {MEDICAL_CONDITION_OPTIONS.map((condition) => {
            const isSelected = (data.medicalConditions || []).includes(condition);
            return (
              <button
                key={condition}
                type="button"
                onClick={() => onToggleMedicalCondition?.(condition)}
                className={`inline-flex items-center gap-1.5 rounded-xl border px-3.5 py-2 text-xs font-semibold transition-all duration-200 cursor-pointer ${
                  isSelected
                    ? 'border-[#166534] bg-[#166534] text-white shadow-xs'
                    : 'border-slate-200 bg-white text-[#1E293B] hover:border-[#10B981]/60 hover:bg-[#DCFCE7]/30'
                }`}
              >
                {isSelected && <Check className="h-3.5 w-3.5" aria-hidden="true" />}
                <span>{condition}</span>
              </button>
            );
          })}
        </div>

        {hasOtherMedical && (
          <div className="mt-3.5">
            <label
              htmlFor="setup-other-medical"
              className="block text-xs font-semibold text-[#1E293B] mb-1.5"
            >
              Specify other medical condition <span className="text-[#64748B] font-normal">(Optional)</span>
            </label>
            <input
              id="setup-other-medical"
              type="text"
              value={data.otherMedicalCondition || ''}
              onChange={(e) => onChange('otherMedicalCondition', e.target.value)}
              placeholder="e.g., Fatty liver, Hypoglycemia, GERD"
              className="w-full rounded-xl bg-white px-4 py-2.5 text-sm text-[#1E293B] placeholder:text-slate-400 border border-slate-200 hover:border-[#10B981]/50 focus:border-[#166534] focus:ring-4 focus:ring-[#10B981]/12 outline-none transition-all"
            />
          </div>
        )}
      </div>

      {/* E. Existing Health Concerns (Optional) */}
      <div className="rounded-2xl bg-[#F8FAF7] border border-[#166534]/10 p-5">
        <div className="flex items-center gap-2 mb-3">
          <HeartPulse className="h-4 w-4 text-[#166534]" aria-hidden="true" />
          <span className="text-xs font-bold uppercase tracking-wider text-[#166534]">
            E. Existing Health Concerns
          </span>
          <span className="text-[11px] text-[#64748B] font-normal">(Optional)</span>
        </div>

        <div className="flex flex-wrap gap-2.5">
          {HEALTH_CONCERN_OPTIONS.map((concern) => {
            const isSelected = (data.healthConcerns || []).includes(concern);
            return (
              <button
                key={concern}
                type="button"
                onClick={() => onToggleHealthConcern?.(concern)}
                className={`inline-flex items-center gap-1.5 rounded-xl border px-3.5 py-2 text-xs font-semibold transition-all duration-200 cursor-pointer ${
                  isSelected
                    ? 'border-[#166534] bg-[#DCFCE7] text-[#166534] ring-1 ring-[#166534]/30'
                    : 'border-slate-200 bg-white text-[#1E293B] hover:border-[#10B981]/60 hover:bg-[#DCFCE7]/25'
                }`}
              >
                {isSelected && <Check className="h-3.5 w-3.5" aria-hidden="true" />}
                <span>{concern}</span>
              </button>
            );
          })}
        </div>

        {hasOtherConcern && (
          <div className="mt-3.5">
            <label
              htmlFor="setup-other-concern"
              className="block text-xs font-semibold text-[#1E293B] mb-1.5"
            >
              Specify other health concern <span className="text-[#64748B] font-normal">(Optional)</span>
            </label>
            <input
              id="setup-other-concern"
              type="text"
              value={data.otherHealthConcern || ''}
              onChange={(e) => onChange('otherHealthConcern', e.target.value)}
              placeholder="e.g., Frequent headaches, Muscle cramps"
              className="w-full rounded-xl bg-white px-4 py-2.5 text-sm text-[#1E293B] placeholder:text-slate-400 border border-slate-200 hover:border-[#10B981]/50 focus:border-[#166534] focus:ring-4 focus:ring-[#10B981]/12 outline-none transition-all"
            />
          </div>
        )}
      </div>

      {/* F. Food Allergies */}
      <div className="rounded-2xl bg-[#F8FAF7] border border-[#166534]/10 p-5">
        <div className="flex items-center gap-2 mb-3">
          <ShieldAlert className="h-4 w-4 text-[#166534]" aria-hidden="true" />
          <span className="text-xs font-bold uppercase tracking-wider text-[#166534]">
            F. Food Allergies
          </span>
          <span className="text-[11px] text-[#64748B] font-normal">(Optional &middot; Select all that apply)</span>
        </div>

        <div className="flex flex-wrap gap-2.5">
          {ALLERGY_OPTIONS.map((allergy) => {
            const isSelected = data.foodAllergies.includes(allergy);
            return (
              <button
                key={allergy}
                type="button"
                onClick={() => onToggleAllergy(allergy)}
                className={`inline-flex items-center gap-1.5 rounded-xl border px-3.5 py-2 text-xs font-semibold transition-all duration-200 cursor-pointer ${
                  isSelected
                    ? 'border-[#166534] bg-[#166534] text-white shadow-xs'
                    : 'border-slate-200 bg-white text-[#1E293B] hover:border-[#10B981]/60 hover:bg-[#DCFCE7]/30'
                }`}
              >
                {isSelected && <Check className="h-3.5 w-3.5" aria-hidden="true" />}
                <span>{allergy}</span>
              </button>
            );
          })}
        </div>

        {hasOtherAllergy && (
          <div className="mt-3.5">
            <label
              htmlFor="setup-other-allergy"
              className="block text-xs font-semibold text-[#1E293B] mb-1.5"
            >
              Specify other allergies
            </label>
            <input
              id="setup-other-allergy"
              type="text"
              value={data.otherAllergy}
              onChange={(e) => onChange('otherAllergy', e.target.value)}
              placeholder="e.g., Sesame, Mustard, Sulfites"
              className="w-full rounded-xl bg-white px-4 py-2.5 text-sm text-[#1E293B] placeholder:text-slate-400 border border-slate-200 hover:border-[#10B981]/50 focus:border-[#166534] focus:ring-4 focus:ring-[#10B981]/12 outline-none transition-all"
            />
          </div>
        )}
      </div>

      {/* G. Dietary Restrictions */}
      <div className="rounded-2xl bg-[#F8FAF7] border border-[#166534]/10 p-5">
        <div className="flex items-center gap-2 mb-3">
          <Ban className="h-4 w-4 text-[#166534]" aria-hidden="true" />
          <span className="text-xs font-bold uppercase tracking-wider text-[#166534]">
            G. Dietary Restrictions
          </span>
          <span className="text-[11px] text-[#64748B] font-normal">(Optional &middot; Foods you avoid)</span>
        </div>

        <div className="flex flex-wrap gap-2.5">
          {RESTRICTION_OPTIONS.map((restriction) => {
            const isSelected = data.foodRestrictions.includes(restriction);
            return (
              <button
                key={restriction}
                type="button"
                onClick={() => onToggleRestriction(restriction)}
                className={`inline-flex items-center gap-1.5 rounded-xl border px-3.5 py-2 text-xs font-semibold transition-all duration-200 cursor-pointer ${
                  isSelected
                    ? 'border-[#166534] bg-[#DCFCE7] text-[#166534] ring-1 ring-[#166534]/30'
                    : 'border-slate-200 bg-white text-[#1E293B] hover:border-[#10B981]/60 hover:bg-[#DCFCE7]/25'
                }`}
              >
                {isSelected && <Check className="h-3.5 w-3.5" aria-hidden="true" />}
                <span>{restriction}</span>
              </button>
            );
          })}
        </div>

        <div className="mt-3.5">
          <label
            htmlFor="setup-other-restriction"
            className="block text-xs font-semibold text-[#1E293B] mb-1.5"
          >
            Other foods you avoid <span className="text-[#64748B] font-normal">(Optional)</span>
          </label>
          <input
            id="setup-other-restriction"
            type="text"
            value={data.otherRestriction}
            onChange={(e) => onChange('otherRestriction', e.target.value)}
            placeholder="e.g., Mushrooms, Spicy foods, Deep-fried snacks"
            className="w-full rounded-xl bg-white px-4 py-2.5 text-sm text-[#1E293B] placeholder:text-slate-400 border border-slate-200 hover:border-[#10B981]/50 focus:border-[#166534] focus:ring-4 focus:ring-[#10B981]/12 outline-none transition-all"
          />
        </div>
      </div>

      {/* F. Additional Information */}
      <div>
        <label
          htmlFor="setup-notes"
          className="block text-xs font-semibold text-[#1E293B] tracking-wide mb-1.5"
        >
          Additional Information <span className="text-[#64748B] font-normal">(Optional)</span>
        </label>
        <textarea
          id="setup-notes"
          rows={3}
          value={data.additionalNotes}
          onChange={(e) => onChange('additionalNotes', e.target.value)}
          placeholder="Anything else we should know about your dietary habits?"
          className="w-full rounded-xl bg-white px-4 py-3 text-sm text-[#1E293B] placeholder:text-slate-400 border border-slate-200 hover:border-[#10B981]/50 focus:border-[#166534] focus:ring-4 focus:ring-[#10B981]/12 outline-none transition-all resize-none"
        />
      </div>
    </div>
  );
}

