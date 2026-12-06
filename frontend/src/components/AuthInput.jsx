import React from 'react';
import { AlertCircle } from 'lucide-react';

/**
 * Reusable styled authentication input field with Lucide icon support,
 * smooth focus transitions, and accessible inline validation error states.
 */
export default function AuthInput({
  id,
  name,
  label,
  type = 'text',
  value,
  onChange,
  placeholder = '',
  icon: Icon,
  error = '',
  autoComplete,
  required = false,
  disabled = false,
  rightElement = null,
}) {
  const hasError = Boolean(error);

  return (
    <div className="w-full">
      {label && (
        <label
          htmlFor={id}
          className="block text-xs font-semibold text-[#1E293B] tracking-wide mb-1"
        >
          {label}
          {required && <span className="text-[#10B981] ml-0.5">*</span>}
        </label>
      )}

      <div className="relative group">
        {Icon && (
          <div
            className={`pointer-events-none absolute inset-y-0 left-0 flex items-center pl-3.5 transition-colors duration-200 ${
              hasError
                ? 'text-rose-500'
                : 'text-[#64748B] group-focus-within:text-[#166534]'
            }`}
          >
            <Icon className="h-4 w-4" aria-hidden="true" />
          </div>
        )}

        <input
          id={id}
          name={name || id}
          type={type}
          value={value}
          onChange={onChange}
          placeholder={placeholder}
          autoComplete={autoComplete}
          disabled={disabled}
          aria-invalid={hasError}
          aria-describedby={hasError ? `${id}-error` : undefined}
          className={`w-full rounded-xl bg-white py-2.5 text-sm text-[#1E293B] placeholder:text-[#64748B]/65 border shadow-xs transition-all duration-200 outline-none disabled:opacity-60 disabled:cursor-not-allowed ${
            Icon ? 'pl-10' : 'pl-3.5'
          } ${rightElement ? 'pr-10' : 'pr-3.5'} ${
            hasError
              ? 'border-rose-400 bg-rose-50/20 focus:border-rose-500 focus:ring-4 focus:ring-rose-500/12'
              : 'border-slate-200/90 hover:border-[#10B981]/50 focus:border-[#166534] focus:ring-4 focus:ring-[#10B981]/12'
          }`}
        />

        {rightElement && (
          <div className="absolute inset-y-0 right-0 flex items-center pr-2.5">
            {rightElement}
          </div>
        )}
      </div>

      {hasError && (
        <p
          id={`${id}-error`}
          className="mt-1.5 flex items-center gap-1.5 text-xs font-medium text-rose-600"
        >
          <AlertCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span>{error}</span>
        </p>
      )}
    </div>
  );
}

