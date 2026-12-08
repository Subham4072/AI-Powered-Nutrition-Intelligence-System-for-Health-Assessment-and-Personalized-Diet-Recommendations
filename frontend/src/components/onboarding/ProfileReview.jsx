import React from 'react';
import {
  User,
  HeartPulse,
  Pencil,
  CheckCircle2,
  AlertCircle,
} from 'lucide-react';

/**
 * Step 3: Profile Review & Confirmation
 */
export default function ProfileReview({
  data,
  isConfirmed,
  confirmError,
  onToggleConfirm,
  onEditStep,
}) {
  const heightDisplay =
    data.heightUnit === 'ft' && Number(data.height) > 0
      ? `${data.height} ft (${Math.round(Number(data.height) * 30.48)} cm)`
      : `${data.height} cm`;

  const weightDisplay =
    data.weightUnit === 'lbs' && Number(data.weight) > 0
      ? `${data.weight} lbs (${(Number(data.weight) * 0.453592).toFixed(1)} kg)`
      : `${data.weight} kg`;

  const allergyTags = [...data.foodAllergies];
  if (data.foodAllergies.includes('Other') && data.otherAllergy?.trim()) {
    allergyTags.push(data.otherAllergy.trim());
  }

  const restrictionTags = [...data.foodRestrictions];
  if (data.otherRestriction?.trim()) {
    restrictionTags.push(data.otherRestriction.trim());
  }

  const medicalTags = (data.medicalConditions || []).filter((item) => item !== 'Other');
  if ((data.medicalConditions || []).includes('Other')) {
    medicalTags.push(
      data.otherMedicalCondition?.trim()
        ? `Other: ${data.otherMedicalCondition.trim()}`
        : 'Other'
    );
  }

  const concernTags = (data.healthConcerns || []).filter((item) => item !== 'Other');
  if ((data.healthConcerns || []).includes('Other')) {
    concernTags.push(
      data.otherHealthConcern?.trim()
        ? `Other: ${data.otherHealthConcern.trim()}`
        : 'Other'
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h2 className="font-display text-xl sm:text-2xl font-bold text-[#1E293B] tracking-tight">
          Your profile is almost ready!
        </h2>
        <p className="mt-1 text-sm text-[#64748B]">
          Review your details below before completing your personalized Vitanex AI health profile.
        </p>
      </div>

      {/* Two Summary Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
        {/* Card 1: Personal Information */}
        <div className="rounded-2xl bg-[#F8FAF7] border border-[#166534]/12 p-5 flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between gap-3 pb-3.5 border-b border-[#166534]/10">
              <div className="flex items-center gap-2.5">
                <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-[#DCFCE7] text-[#166534]">
                  <User className="h-4 w-4" aria-hidden="true" />
                </div>
                <h3 className="text-sm font-bold text-[#1E293B] font-display">
                  Personal Information
                </h3>
              </div>

              <button
                type="button"
                onClick={() => onEditStep(1)}
                className="inline-flex items-center gap-1 rounded-lg bg-white border border-slate-200 px-2.5 py-1 text-xs font-semibold text-[#166534] hover:bg-[#DCFCE7]/50 hover:border-[#166534]/30 transition-colors cursor-pointer"
              >
                <Pencil className="h-3 w-3" aria-hidden="true" />
                <span>Edit</span>
              </button>
            </div>

            <dl className="mt-4 space-y-3 text-sm">
              <div className="flex items-center justify-between gap-4">
                <dt className="text-xs font-medium text-[#64748B]">Full Name</dt>
                <dd className="font-semibold text-[#1E293B] text-right">{data.fullName}</dd>
              </div>
              <div className="flex items-center justify-between gap-4">
                <dt className="text-xs font-medium text-[#64748B]">Age</dt>
                <dd className="font-semibold text-[#1E293B] text-right">{data.age} years</dd>
              </div>
              <div className="flex items-center justify-between gap-4">
                <dt className="text-xs font-medium text-[#64748B]">Gender</dt>
                <dd className="font-semibold text-[#1E293B] text-right">{data.gender}</dd>
              </div>
              <div className="flex items-center justify-between gap-4">
                <dt className="text-xs font-medium text-[#64748B]">Height</dt>
                <dd className="font-semibold text-[#1E293B] text-right">{heightDisplay}</dd>
              </div>
              <div className="flex items-center justify-between gap-4">
                <dt className="text-xs font-medium text-[#64748B]">Weight</dt>
                <dd className="font-semibold text-[#1E293B] text-right">{weightDisplay}</dd>
              </div>
              {data.dob && (
                <div className="flex items-center justify-between gap-4">
                  <dt className="text-xs font-medium text-[#64748B]">Date of Birth</dt>
                  <dd className="font-semibold text-[#1E293B] text-right">{data.dob}</dd>
                </div>
              )}
            </dl>
          </div>
        </div>

        {/* Card 2: Health & Lifestyle */}
        <div className="rounded-2xl bg-[#F8FAF7] border border-[#166534]/12 p-5 flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between gap-3 pb-3.5 border-b border-[#166534]/10">
              <div className="flex items-center gap-2.5">
                <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-[#DCFCE7] text-[#166534]">
                  <HeartPulse className="h-4 w-4" aria-hidden="true" />
                </div>
                <h3 className="text-sm font-bold text-[#1E293B] font-display">
                  Health &amp; Lifestyle
                </h3>
              </div>

              <button
                type="button"
                onClick={() => onEditStep(2)}
                className="inline-flex items-center gap-1 rounded-lg bg-white border border-slate-200 px-2.5 py-1 text-xs font-semibold text-[#166534] hover:bg-[#DCFCE7]/50 hover:border-[#166534]/30 transition-colors cursor-pointer"
              >
                <Pencil className="h-3 w-3" aria-hidden="true" />
                <span>Edit</span>
              </button>
            </div>

            <dl className="mt-4 space-y-3 text-sm">
              <div className="flex items-center justify-between gap-4">
                <dt className="text-xs font-medium text-[#64748B]">Dietary Preference</dt>
                <dd className="font-semibold text-[#166534] bg-[#DCFCE7] px-2.5 py-0.5 rounded-full text-xs">
                  {data.dietaryPreference}
                </dd>
              </div>
              <div className="flex items-center justify-between gap-4">
                <dt className="text-xs font-medium text-[#64748B]">Health Goal</dt>
                <dd className="font-semibold text-[#1E293B] text-right">{data.healthGoal}</dd>
              </div>
              <div className="flex items-center justify-between gap-4">
                <dt className="text-xs font-medium text-[#64748B]">Activity Level</dt>
                <dd className="font-semibold text-[#1E293B] text-right">{data.activityLevel}</dd>
              </div>

              <div className="pt-1">
                <dt className="text-xs font-medium text-[#64748B] mb-1.5">Medical Conditions</dt>
                <dd className="flex flex-wrap gap-1.5">
                  {medicalTags.length > 0 ? (
                    medicalTags.map((tag) => (
                      <span
                        key={tag}
                        className="inline-flex items-center rounded-lg bg-white border border-slate-200 px-2.5 py-0.5 text-xs font-medium text-[#1E293B]"
                      >
                        {tag}
                      </span>
                    ))
                  ) : (
                    <span className="text-xs text-[#64748B]">None specified</span>
                  )}
                </dd>
              </div>

              <div>
                <dt className="text-xs font-medium text-[#64748B] mb-1.5">Existing Health Concerns</dt>
                <dd className="flex flex-wrap gap-1.5">
                  {concernTags.length > 0 ? (
                    concernTags.map((tag) => (
                      <span
                        key={tag}
                        className="inline-flex items-center rounded-lg bg-white border border-slate-200 px-2.5 py-0.5 text-xs font-medium text-[#1E293B]"
                      >
                        {tag}
                      </span>
                    ))
                  ) : (
                    <span className="text-xs text-[#64748B]">None specified</span>
                  )}
                </dd>
              </div>

              <div>
                <dt className="text-xs font-medium text-[#64748B] mb-1.5">Food Allergies</dt>
                <dd className="flex flex-wrap gap-1.5">
                  {allergyTags.length > 0 ? (
                    allergyTags.map((tag) => (
                      <span
                        key={tag}
                        className="inline-flex items-center rounded-lg bg-white border border-slate-200 px-2.5 py-0.5 text-xs font-medium text-[#1E293B]"
                      >
                        {tag}
                      </span>
                    ))
                  ) : (
                    <span className="text-xs text-[#64748B]">None specified</span>
                  )}
                </dd>
              </div>

              <div>
                <dt className="text-xs font-medium text-[#64748B] mb-1.5">Dietary Restrictions</dt>
                <dd className="flex flex-wrap gap-1.5">
                  {restrictionTags.length > 0 ? (
                    restrictionTags.map((tag) => (
                      <span
                        key={tag}
                        className="inline-flex items-center rounded-lg bg-white border border-slate-200 px-2.5 py-0.5 text-xs font-medium text-[#1E293B]"
                      >
                        {tag}
                      </span>
                    ))
                  ) : (
                    <span className="text-xs text-[#64748B]">None specified</span>
                  )}
                </dd>
              </div>

              {data.additionalNotes?.trim() && (
                <div>
                  <dt className="text-xs font-medium text-[#64748B] mb-1">Additional Notes</dt>
                  <dd className="text-xs text-[#1E293B] bg-white rounded-xl border border-slate-200/80 p-2.5 leading-relaxed">
                    {data.additionalNotes.trim()}
                  </dd>
                </div>
              )}
            </dl>
          </div>
        </div>
      </div>

      {/* Confirmation Checkbox */}
      <div
        className={`rounded-2xl border p-4 transition-colors ${
          confirmError
            ? 'border-rose-300 bg-rose-50/30'
            : isConfirmed
            ? 'border-[#166534]/30 bg-[#DCFCE7]/35'
            : 'border-slate-200 bg-[#F8FAF7]'
        }`}
      >
        <label className="flex items-start gap-3 cursor-pointer select-none">
          <input
            type="checkbox"
            checked={isConfirmed}
            onChange={(e) => onToggleConfirm(e.target.checked)}
            className="mt-0.5 h-4.5 w-4.5 rounded border-slate-300 text-[#166534] accent-[#166534] focus:ring-[#10B981]/30 cursor-pointer shrink-0"
          />
          <span className="text-xs sm:text-sm font-medium text-[#1E293B] leading-relaxed">
            I confirm that the information provided above is accurate.
          </span>
        </label>
        {confirmError && (
          <p className="mt-2 flex items-center gap-1.5 text-xs font-medium text-rose-600 pl-7">
            <AlertCircle className="h-3.5 w-3.5 shrink-0" />
            <span>{confirmError}</span>
          </p>
        )}
      </div>

      <div className="flex items-center gap-2 text-xs text-[#64748B]">
        <CheckCircle2 className="h-4 w-4 text-[#10B981] shrink-0" aria-hidden="true" />
        <span>You can update any of these settings later from your Health Profile page.</span>
      </div>
    </div>
  );
}

