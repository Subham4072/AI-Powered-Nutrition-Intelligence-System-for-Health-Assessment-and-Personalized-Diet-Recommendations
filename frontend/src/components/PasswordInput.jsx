import React, { useState } from 'react';
import { Lock, Eye, EyeOff } from 'lucide-react';
import AuthInput from './AuthInput';

/**
 * Reusable Password Input with integrated visibility toggle button.
 */
export default function PasswordInput({
  id = 'password',
  name,
  label = 'Password',
  value,
  onChange,
  placeholder = 'Enter your password',
  error = '',
  autoComplete = 'current-password',
  required = false,
  disabled = false,
}) {
  const [showPassword, setShowPassword] = useState(false);

  const toggleButton = (
    <button
      type="button"
      onClick={() => setShowPassword((prev) => !prev)}
      disabled={disabled}
      aria-label={showPassword ? 'Hide password' : 'Show password'}
      title={showPassword ? 'Hide password' : 'Show password'}
      className="flex h-8 w-8 items-center justify-center rounded-lg text-[#64748B] hover:text-[#166534] hover:bg-[#DCFCE7]/60 focus:outline-none focus-visible:ring-2 focus-visible:ring-[#166534]/40 transition-colors duration-200 cursor-pointer"
    >
      {showPassword ? (
        <EyeOff className="h-4.5 w-4.5" aria-hidden="true" />
      ) : (
        <Eye className="h-4.5 w-4.5" aria-hidden="true" />
      )}
    </button>
  );

  return (
    <AuthInput
      id={id}
      name={name || id}
      label={label}
      type={showPassword ? 'text' : 'password'}
      value={value}
      onChange={onChange}
      placeholder={placeholder}
      icon={Lock}
      error={error}
      autoComplete={autoComplete}
      required={required}
      disabled={disabled}
      rightElement={toggleButton}
    />
  );
}

