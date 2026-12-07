import React from 'react';
import { Check, User, HeartPulse, ClipboardCheck } from 'lucide-react';

const STEPS = [
  { id: 1, title: 'Personal Information', shortTitle: 'Personal', icon: User },
  { id: 2, title: 'Health & Lifestyle', shortTitle: 'Lifestyle', icon: HeartPulse },
  { id: 3, title: 'Review Profile', shortTitle: 'Review', icon: ClipboardCheck },
];

/**
 * Horizontal 3-step onboarding progress indicator.
 */
export default function StepIndicator({ currentStep = 1 }) {
  const progressPercent = ((currentStep - 1) / (STEPS.length - 1)) * 100;

  return (
    <div className="w-full mb-7" aria-label="Onboarding progress">
      <div className="relative flex items-center justify-between">
        {/* Background track */}
        <div
          className="absolute left-6 right-6 top-5 h-1 rounded-full bg-slate-200/80 -z-0"
          aria-hidden="true"
        />

        {/* Active green progress track */}
        <div
          className="absolute left-6 top-5 h-1 rounded-full bg-gradient-to-r from-[#166534] to-[#10B981] transition-all duration-500 ease-out -z-0"
          style={{ width: `calc((100% - 3rem) * ${progressPercent / 100})` }}
          aria-hidden="true"
        />

        {STEPS.map((step) => {
          const isCompleted = currentStep > step.id;
          const isActive = currentStep === step.id;
          const Icon = step.icon;

          return (
            <div
              key={step.id}
              className="relative z-10 flex flex-col items-center text-center"
            >
              <div
                className={`flex h-10 w-10 items-center justify-center rounded-2xl border-2 text-sm font-bold transition-all duration-300 ${
                  isCompleted
                    ? 'bg-[#166534] border-[#166534] text-white shadow-sm'
                    : isActive
                    ? 'bg-white border-[#166534] text-[#166534] ring-4 ring-[#DCFCE7] shadow-sm'
                    : 'bg-white border-slate-200 text-slate-400'
                }`}
              >
                {isCompleted ? (
                  <Check className="h-4.5 w-4.5 stroke-[2.5]" aria-hidden="true" />
                ) : (
                  <Icon className="h-4.5 w-4.5" aria-hidden="true" />
                )}
              </div>

              <div className="mt-2">
                <span
                  className={`hidden sm:block text-xs font-semibold tracking-tight transition-colors ${
                    isActive
                      ? 'text-[#166534]'
                      : isCompleted
                      ? 'text-[#1E293B]'
                      : 'text-slate-400'
                  }`}
                >
                  {step.id}. {step.title}
                </span>
                <span
                  className={`sm:hidden text-[11px] font-semibold transition-colors ${
                    isActive
                      ? 'text-[#166534]'
                      : isCompleted
                      ? 'text-[#1E293B]'
                      : 'text-slate-400'
                  }`}
                >
                  {step.shortTitle}
                </span>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

