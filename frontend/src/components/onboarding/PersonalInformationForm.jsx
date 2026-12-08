import React from 'react';
import {
  User,
  Calendar,
  Ruler,
  Weight,
  CalendarDays,
  AlertCircle,
  Check,
} from 'lucide-react';

const GENDER_OPTIONS = [
  { value: 'Male', label: 'Male' },
  { value: 'Female', label: 'Female' },
  { value: 'Other', label: 'Other' },
  { value: 'Prefer not to say', label: 'Prefer not to say' },
];

/**
 * Step 1: Personal Information Form
 */
export default function PersonalInformationForm({
  data,
  errors = {},
  onChange,
  onSelectGender,
}) {
  const heightPreviewCm =
    data.heightUnit === 'ft' && Number(data.height) > 0
      ? Math.round(Number(data.height) * 30.48)
      : null;

  const weightPreviewKg =
    data.weightUnit === 'lbs' && Number(data.weight) > 0
      ? (Number(data.weight) * 0.453592).toFixed(1)
      : null;

  const todayMax = new Date().toISOString().split('T')[0];

  return (
    <div className="space-y-6">
      <div>
        <h2 className="font-display text-xl sm:text-2xl font-bold text-[#1E293B] tracking-tight">
          Let&apos;s get to know you.
        </h2>
        <p className="mt-1 text-sm text-[#64748B]">
          Start by sharing some basic information about yourself.
        </p>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-5">
        {/* 1. Full Name */}
        <div>
          <label
            htmlFor="setup-fullName"
            className="block text-xs font-semibold text-[#1E293B] tracking-wide mb-1.5"
          >
            Full Name <span className="text-[#10B981]">*</span>
          </label>
          <div className="relative group">
            <User
              className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 h-4.5 w-4.5 text-[#64748B] group-focus-within:text-[#166534] transition-colors"
              aria-hidden="true"
            />
            <input
              id="setup-fullName"
              name="fullName"
              type="text"
              value={data.fullName}
              onChange={(e) => onChange('fullName', e.target.value)}
              placeholder="Enter your full name"
              className={`w-full rounded-xl bg-white pl-11 pr-4 py-3 text-sm text-[#1E293B] placeholder:text-slate-400 border outline-none transition-all duration-200 ${
                errors.fullName
                  ? 'border-rose-400 bg-rose-50/20 focus:border-rose-500 focus:ring-4 focus:ring-rose-500/12'
                  : 'border-slate-200 hover:border-[#10B981]/50 focus:border-[#166534] focus:ring-4 focus:ring-[#10B981]/12'
              }`}
            />
          </div>
          {errors.fullName && (
            <p className="mt-1.5 flex items-center gap-1.5 text-xs font-medium text-rose-600">
              <AlertCircle className="h-3.5 w-3.5 shrink-0" />
              <span>{errors.fullName}</span>
            </p>
          )}
        </div>

        {/* 2. Age */}
        <div>
          <label
            htmlFor="setup-age"
            className="block text-xs font-semibold text-[#1E293B] tracking-wide mb-1.5"
          >
            Age <span className="text-[#10B981]">*</span>
          </label>
          <div className="relative group">
            <Calendar
              className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 h-4.5 w-4.5 text-[#64748B] group-focus-within:text-[#166534] transition-colors"
              aria-hidden="true"
            />
            <input
              id="setup-age"
              name="age"
              type="number"
              min="10"
              max="120"
              step="1"
              value={data.age}
              onChange={(e) => onChange('age', e.target.value)}
              placeholder="e.g. 22"
              className={`w-full rounded-xl bg-white pl-11 pr-16 py-3 text-sm text-[#1E293B] placeholder:text-slate-400 border outline-none transition-all duration-200 ${
                errors.age
                  ? 'border-rose-400 bg-rose-50/20 focus:border-rose-500 focus:ring-4 focus:ring-rose-500/12'
                  : 'border-slate-200 hover:border-[#10B981]/50 focus:border-[#166534] focus:ring-4 focus:ring-[#10B981]/12'
              }`}
            />
            <span className="pointer-events-none absolute right-3.5 top-1/2 -translate-y-1/2 text-xs font-semibold text-[#64748B] bg-[#F8FAF7] px-2 py-0.5 rounded-md border border-slate-200/70">
              Years
            </span>
          </div>
          {errors.age && (
            <p className="mt-1.5 flex items-center gap-1.5 text-xs font-medium text-rose-600">
              <AlertCircle className="h-3.5 w-3.5 shrink-0" />
              <span>{errors.age}</span>
            </p>
          )}
        </div>
      </div>

      {/* 3. Gender Selection Cards */}
      <div>
        <span className="block text-xs font-semibold text-[#1E293B] tracking-wide mb-2">
          Gender <span className="text-[#10B981]">*</span>
        </span>
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          {GENDER_OPTIONS.map((option) => {
            const isSelected = data.gender === option.value;
            return (
              <button
                key={option.value}
                type="button"
                onClick={() => onSelectGender(option.value)}
                className={`relative flex items-center justify-between gap-2 rounded-xl border px-3.5 py-3 text-left text-xs sm:text-sm font-semibold transition-all duration-200 cursor-pointer ${
                  isSelected
                    ? 'border-[#166534] bg-[#DCFCE7]/50 text-[#166534] ring-2 ring-[#10B981]/20 shadow-xs'
                    : 'border-slate-200 bg-white text-[#1E293B] hover:border-[#10B981]/50 hover:bg-[#F8FAF7]'
                }`}
              >
                <span className="truncate">{option.label}</span>
                {isSelected && (
                  <span className="flex h-4.5 w-4.5 shrink-0 items-center justify-center rounded-full bg-[#166534] text-white">
                    <Check className="h-3 w-3 stroke-[2.5]" />
                  </span>
                )}
              </button>
            );
          })}
        </div>
        {errors.gender && (
          <p className="mt-1.5 flex items-center gap-1.5 text-xs font-medium text-rose-600">
            <AlertCircle className="h-3.5 w-3.5 shrink-0" />
            <span>{errors.gender}</span>
          </p>
        )}
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-5">
        {/* 4. Height + Unit Selector */}
        <div>
          <div className="flex items-center justify-between mb-1.5">
            <label
              htmlFor="setup-height"
              className="text-xs font-semibold text-[#1E293B] tracking-wide"
            >
              Height <span className="text-[#10B981]">*</span>
            </label>
            {heightPreviewCm && (
              <span className="text-[11px] font-medium text-[#166534]">
                &approx; {heightPreviewCm} cm
              </span>
            )}
          </div>
          <div className="flex items-stretch gap-2">
            <div className="relative group flex-1">
              <Ruler
                className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 h-4.5 w-4.5 text-[#64748B] group-focus-within:text-[#166534] transition-colors"
                aria-hidden="true"
              />
              <input
                id="setup-height"
                name="height"
                type="number"
                min="1"
                step="any"
                value={data.height}
                onChange={(e) => onChange('height', e.target.value)}
                placeholder={data.heightUnit === 'cm' ? 'e.g. 175' : 'e.g. 5.8'}
                className={`w-full rounded-xl bg-white pl-11 pr-3 py-3 text-sm text-[#1E293B] placeholder:text-slate-400 border outline-none transition-all duration-200 ${
                  errors.height
                    ? 'border-rose-400 bg-rose-50/20 focus:border-rose-500 focus:ring-4 focus:ring-rose-500/12'
                    : 'border-slate-200 hover:border-[#10B981]/50 focus:border-[#166534] focus:ring-4 focus:ring-[#10B981]/12'
                }`}
              />
            </div>

            <div
              className="inline-flex rounded-xl border border-slate-200 bg-[#F8FAF7] p-1 shrink-0"
              role="group"
              aria-label="Height unit"
            >
              {['cm', 'ft'].map((unit) => (
                <button
                  key={unit}
                  type="button"
                  onClick={() => onChange('heightUnit', unit)}
                  className={`px-3 py-1.5 rounded-lg text-xs font-bold transition-all cursor-pointer ${
                    data.heightUnit === unit
                      ? 'bg-[#166534] text-white shadow-2xs'
                      : 'text-[#64748B] hover:text-[#1E293B]'
                  }`}
                >
                  {unit}
                </button>
              ))}
            </div>
          </div>
          {errors.height && (
            <p className="mt-1.5 flex items-center gap-1.5 text-xs font-medium text-rose-600">
              <AlertCircle className="h-3.5 w-3.5 shrink-0" />
              <span>{errors.height}</span>
            </p>
          )}
        </div>

        {/* 5. Current Weight + Unit Selector */}
        <div>
          <div className="flex items-center justify-between mb-1.5">
            <label
              htmlFor="setup-weight"
              className="text-xs font-semibold text-[#1E293B] tracking-wide"
            >
              Current Weight <span className="text-[#10B981]">*</span>
            </label>
            {weightPreviewKg && (
              <span className="text-[11px] font-medium text-[#166534]">
                &approx; {weightPreviewKg} kg
              </span>
            )}
          </div>
          <div className="flex items-stretch gap-2">
            <div className="relative group flex-1">
              <Weight
                className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 h-4.5 w-4.5 text-[#64748B] group-focus-within:text-[#166534] transition-colors"
                aria-hidden="true"
              />
              <input
                id="setup-weight"
                name="weight"
                type="number"
                min="1"
                step="any"
                value={data.weight}
                onChange={(e) => onChange('weight', e.target.value)}
                placeholder={data.weightUnit === 'kg' ? 'e.g. 68' : 'e.g. 150'}
                className={`w-full rounded-xl bg-white pl-11 pr-3 py-3 text-sm text-[#1E293B] placeholder:text-slate-400 border outline-none transition-all duration-200 ${
                  errors.weight
                    ? 'border-rose-400 bg-rose-50/20 focus:border-rose-500 focus:ring-4 focus:ring-rose-500/12'
                    : 'border-slate-200 hover:border-[#10B981]/50 focus:border-[#166534] focus:ring-4 focus:ring-[#10B981]/12'
                }`}
              />
            </div>

            <div
              className="inline-flex rounded-xl border border-slate-200 bg-[#F8FAF7] p-1 shrink-0"
              role="group"
              aria-label="Weight unit"
            >
              {['kg', 'lbs'].map((unit) => (
                <button
                  key={unit}
                  type="button"
                  onClick={() => onChange('weightUnit', unit)}
                  className={`px-3 py-1.5 rounded-lg text-xs font-bold transition-all cursor-pointer ${
                    data.weightUnit === unit
                      ? 'bg-[#166534] text-white shadow-2xs'
                      : 'text-[#64748B] hover:text-[#1E293B]'
                  }`}
                >
                  {unit}
                </button>
              ))}
            </div>
          </div>
          {errors.weight && (
            <p className="mt-1.5 flex items-center gap-1.5 text-xs font-medium text-rose-600">
              <AlertCircle className="h-3.5 w-3.5 shrink-0" />
              <span>{errors.weight}</span>
            </p>
          )}
        </div>
      </div>

      {/* 6. Date of Birth (Optional) */}
      <div className="max-w-sm">
        <label
          htmlFor="setup-dob"
          className="block text-xs font-semibold text-[#1E293B] tracking-wide mb-1.5"
        >
          Date of Birth <span className="text-[#64748B] font-normal">(Optional)</span>
        </label>
        <div className="relative group">
          <CalendarDays
            className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 h-4.5 w-4.5 text-[#64748B] group-focus-within:text-[#166534] transition-colors"
            aria-hidden="true"
          />
          <input
            id="setup-dob"
            name="dob"
            type="date"
            max={todayMax}
            value={data.dob}
            onChange={(e) => onChange('dob', e.target.value)}
            className="w-full rounded-xl bg-white pl-11 pr-4 py-3 text-sm text-[#1E293B] border border-slate-200 hover:border-[#10B981]/50 focus:border-[#166534] focus:ring-4 focus:ring-[#10B981]/12 outline-none transition-all duration-200"
          />
        </div>
      </div>
    </div>
  );
}

