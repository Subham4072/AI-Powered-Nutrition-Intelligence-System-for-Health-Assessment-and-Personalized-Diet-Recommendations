import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Mail, Loader2, ArrowRight } from 'lucide-react';
import AuthLayout from '../layouts/AuthLayout';
import AuthInput from '../components/AuthInput';
import PasswordInput from '../components/PasswordInput';
import GoogleAuthButton from '../components/GoogleAuthButton';
import { useToast } from '../components/Toast';
import { useAuth } from '../context/AuthContext';

const EMAIL_REGEX = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export default function Login() {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [rememberMe, setRememberMe] = useState(true);
  const [errors, setErrors] = useState({});
  const [isLoading, setIsLoading] = useState(false);

  const navigate = useNavigate();
  const { showToast } = useToast();
  const { login } = useAuth();

  const validateForm = () => {
    const nextErrors = {};

    if (!email.trim()) {
      nextErrors.email = 'Email address is required.';
    } else if (!EMAIL_REGEX.test(email.trim())) {
      nextErrors.email = 'Please enter a valid email address.';
    }

    if (!password) {
      nextErrors.password = 'Password is required.';
    } else if (password.length < 6) {
      nextErrors.password = 'Password must be at least 6 characters.';
    }

    setErrors(nextErrors);

    if (Object.keys(nextErrors).length > 0) {
      const firstError = Object.values(nextErrors)[0];
      showToast({
        title: 'Validation Error',
        message: firstError,
        type: 'error',
      });
      return false;
    }

    return true;
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!validateForm()) return;

    setIsLoading(true);
    try {
      const result = await login({
        email: email.trim(),
        password,
        rememberMe,
      });

      if (!result.onboardingCompleted) {
        showToast({
          title: 'Complete Your Profile',
          message: 'Please finish setting up your health profile to personalize your dashboard.',
          type: 'info',
        });
        navigate('/profile-setup', { replace: true });
      } else {
        showToast({
          title: 'Welcome Back!',
          message: `Signed in as ${result.user.full_name || result.user.email}.`,
          type: 'success',
        });
        navigate('/dashboard', { replace: true });
      }
    } catch (err) {
      showToast({
        title: 'Sign In Failed',
        message: err.message || 'Invalid email or password.',
        type: 'error',
      });
    } finally {
      setIsLoading(false);
    }
  };

  const handleGoogleLogin = () => {
    showToast({
      title: 'Google Sign-In Preview',
      message: 'Google OAuth integration will be enabled in a future release.',
      type: 'info',
    });
  };

  return (
    <AuthLayout
      heading="Welcome Back!"
      subtitle="Your journey towards better nutrition starts here."
    >
      <form onSubmit={handleSubmit} noValidate className="space-y-3.5">
        <AuthInput
          id="login-email"
          name="email"
          label="Email Address"
          type="email"
          value={email}
          onChange={(e) => {
            setEmail(e.target.value);
            if (errors.email) setErrors((prev) => ({ ...prev, email: '' }));
          }}
          placeholder="you@example.com"
          icon={Mail}
          error={errors.email}
          autoComplete="email"
          required
          disabled={isLoading}
        />

        <PasswordInput
          id="login-password"
          name="password"
          label="Password"
          value={password}
          onChange={(e) => {
            setPassword(e.target.value);
            if (errors.password) setErrors((prev) => ({ ...prev, password: '' }));
          }}
          placeholder="Enter your password"
          error={errors.password}
          autoComplete="current-password"
          required
          disabled={isLoading}
        />

        {/* Remember Me & Forgot Password */}
        <div className="flex items-center justify-between gap-3 pt-0.5">
          <label className="inline-flex items-center gap-2 text-xs font-medium text-[#64748B] hover:text-[#1E293B] cursor-pointer select-none">
            <input
              type="checkbox"
              checked={rememberMe}
              onChange={(e) => setRememberMe(e.target.checked)}
              disabled={isLoading}
              className="h-4 w-4 rounded border-slate-300 text-[#166534] accent-[#166534] focus:ring-[#10B981]/30 cursor-pointer"
            />
            <span>Remember me</span>
          </label>

          <Link
            to="/forgot-password"
            className="text-xs font-semibold text-[#166534] hover:text-[#10B981] transition-colors duration-200"
          >
            Forgot Password?
          </Link>
        </div>

        {/* Primary Sign In Button */}
        <button
          type="submit"
          disabled={isLoading}
          className="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-[#166534] hover:bg-[#14532D] active:scale-[0.99] px-5 py-2.5 text-sm font-semibold text-white shadow-sm hover:shadow-md focus:outline-none focus-visible:ring-4 focus-visible:ring-[#10B981]/30 transition-all duration-200 disabled:opacity-70 disabled:cursor-not-allowed cursor-pointer mt-1"
        >
          {isLoading ? (
            <>
              <Loader2 className="h-4.5 w-4.5 animate-spin" aria-hidden="true" />
              <span>Signing In...</span>
            </>
          ) : (
            <>
              <span>Sign In</span>
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </>
          )}
        </button>

        {/* OR Divider */}
        <div className="relative py-1">
          <div className="absolute inset-0 flex items-center" aria-hidden="true">
            <div className="w-full border-t border-slate-200/80" />
          </div>
          <div className="relative flex justify-center">
            <span className="bg-white px-3 text-[11px] font-semibold uppercase tracking-wider text-[#64748B]">
              OR
            </span>
          </div>
        </div>

        {/* Google Sign-In UI Button */}
        <GoogleAuthButton
          label="Continue with Google"
          onClick={handleGoogleLogin}
          disabled={isLoading}
        />

        {/* Sign Up Redirect */}
        <p className="pt-1.5 text-center text-xs sm:text-[13px] text-[#64748B]">
          Don&apos;t have an account?{' '}
          <Link
            to="/signup"
            className="font-semibold text-[#166534] hover:text-[#10B981] underline-offset-4 hover:underline transition-colors duration-200"
          >
            Sign Up
          </Link>
        </p>
      </form>
    </AuthLayout>
  );
}
