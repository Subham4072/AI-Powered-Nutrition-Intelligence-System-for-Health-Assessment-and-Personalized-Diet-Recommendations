import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { User, Mail, Loader2, ArrowRight, CheckCircle2 } from 'lucide-react';
import AuthLayout from '../layouts/AuthLayout';
import AuthInput from '../components/AuthInput';
import PasswordInput from '../components/PasswordInput';
import GoogleAuthButton from '../components/GoogleAuthButton';
import { useToast } from '../components/Toast';
import { useAuth } from '../context/AuthContext';

const EMAIL_REGEX = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export default function Signup() {
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [agreedTerms, setAgreedTerms] = useState(false);
  const [errors, setErrors] = useState({});
  const [isLoading, setIsLoading] = useState(false);
  const [verificationPendingEmail, setVerificationPendingEmail] = useState('');

  const navigate = useNavigate();
  const { showToast } = useToast();
  const { signup } = useAuth();

  const validateForm = () => {
    const nextErrors = {};

    if (!fullName.trim()) {
      nextErrors.fullName = 'Full name is required.';
    } else if (fullName.trim().length < 2) {
      nextErrors.fullName = 'Please enter your full name (at least 2 characters).';
    }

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

    if (!confirmPassword) {
      nextErrors.confirmPassword = 'Please confirm your password.';
    } else if (password !== confirmPassword) {
      nextErrors.confirmPassword = 'Passwords do not match.';
    }

    if (!agreedTerms) {
      nextErrors.terms = 'Please accept the Terms and Conditions to continue.';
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
      const result = await signup({
        fullName: fullName.trim(),
        email: email.trim(),
        password,
      });

      if (result?.requires_email_verification) {
        setVerificationPendingEmail(email.trim());
        showToast({
          title: 'Verification Email Sent',
          message: 'Please check your inbox and verify your email before signing in.',
          type: 'success',
        });
      } else {
        showToast({
          title: 'Account Created',
          message: `Welcome to Vitanex AI, ${fullName.trim()}! Let's set up your health profile.`,
          type: 'success',
        });
        navigate('/profile-setup', { replace: true });
      }
    } catch (err) {
      showToast({
        title: 'Registration Failed',
        message: err.message || 'Could not create your account.',
        type: 'error',
      });
    } finally {
      setIsLoading(false);
    }
  };

  const handleGoogleSignup = () => {
    showToast({
      title: 'Google Sign-Up Preview',
      message: 'Google OAuth integration will be enabled in a future release.',
      type: 'info',
    });
  };

  if (verificationPendingEmail) {
    return (
      <AuthLayout
        heading="Verify Your Email"
        subtitle="One quick step before personalizing your nutrition journey."
      >
        <div className="space-y-5">
          <div className="rounded-2xl bg-[#DCFCE7]/55 border border-[#166534]/15 p-5 flex items-start gap-3.5">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-[#166534] text-white">
              <CheckCircle2 className="h-5 w-5" aria-hidden="true" />
            </div>
            <div>
              <h2 className="text-sm font-bold text-[#1E293B]">Check your inbox</h2>
              <p className="mt-1 text-xs text-[#64748B] leading-relaxed">
                We sent a confirmation link to{' '}
                <strong className="text-[#1E293B]">{verificationPendingEmail}</strong>. After verifying
                your email, sign in to complete your Vitanex AI profile setup.
              </p>
            </div>
          </div>

          <Link
            to="/login"
            className="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-[#166534] hover:bg-[#14532D] px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition-all"
          >
            <span>Proceed to Sign In</span>
            <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </Link>
        </div>
      </AuthLayout>
    );
  }

  return (
    <AuthLayout
      heading="Create Your Account"
      subtitle="Start your personalized nutrition journey with Vitanex AI."
    >
      <form onSubmit={handleSubmit} noValidate className="space-y-2.5">
        <AuthInput
          id="signup-name"
          name="fullName"
          label="Full Name"
          type="text"
          value={fullName}
          onChange={(e) => {
            setFullName(e.target.value);
            if (errors.fullName) setErrors((prev) => ({ ...prev, fullName: '' }));
          }}
          placeholder="Your full name"
          icon={User}
          error={errors.fullName}
          autoComplete="name"
          required
          disabled={isLoading}
        />

        <AuthInput
          id="signup-email"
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

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
          <PasswordInput
            id="signup-password"
            name="password"
            label="Password"
            value={password}
            onChange={(e) => {
              setPassword(e.target.value);
              if (errors.password) setErrors((prev) => ({ ...prev, password: '' }));
            }}
            placeholder="Min. 6 characters"
            error={errors.password}
            autoComplete="new-password"
            required
            disabled={isLoading}
          />

          <PasswordInput
            id="signup-confirm-password"
            name="confirmPassword"
            label="Confirm Password"
            value={confirmPassword}
            onChange={(e) => {
              setConfirmPassword(e.target.value);
              if (errors.confirmPassword) {
                setErrors((prev) => ({ ...prev, confirmPassword: '' }));
              }
            }}
            placeholder="Re-enter password"
            error={errors.confirmPassword}
            autoComplete="new-password"
            required
            disabled={isLoading}
          />
        </div>

        {/* Terms & Conditions Checkbox */}
        <div className="pt-0.5">
          <label className="flex items-start gap-2.5 text-xs text-[#64748B] cursor-pointer select-none">
            <input
              type="checkbox"
              checked={agreedTerms}
              onChange={(e) => {
                setAgreedTerms(e.target.checked);
                if (errors.terms) setErrors((prev) => ({ ...prev, terms: '' }));
              }}
              disabled={isLoading}
              className="mt-0.5 h-4 w-4 rounded border-slate-300 text-[#166534] accent-[#166534] focus:ring-[#10B981]/30 cursor-pointer shrink-0"
            />
            <span className="leading-relaxed">
              I agree to the{' '}
              <button
                type="button"
                onClick={() =>
                  showToast({
                    title: 'Terms & Conditions',
                    message: 'Vitanex AI is an educational nutrition wellness companion.',
                    type: 'info',
                  })
                }
                className="font-semibold text-[#166534] hover:text-[#10B981] underline-offset-2 hover:underline cursor-pointer"
              >
                Terms &amp; Conditions
              </button>{' '}
              and{' '}
              <button
                type="button"
                onClick={() =>
                  showToast({
                    title: 'Privacy Policy',
                    message: 'Your wellness metrics remain private and secure.',
                    type: 'info',
                  })
                }
                className="font-semibold text-[#166534] hover:text-[#10B981] underline-offset-2 hover:underline cursor-pointer"
              >
                Privacy Policy
              </button>
              .
            </span>
          </label>
          {errors.terms && (
            <p className="mt-1.5 text-xs font-medium text-rose-600">{errors.terms}</p>
          )}
        </div>

        {/* Create Account Primary Button */}
        <button
          type="submit"
          disabled={isLoading}
          className="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-[#166534] hover:bg-[#14532D] active:scale-[0.99] px-5 py-2.5 text-sm font-semibold text-white shadow-sm hover:shadow-md focus:outline-none focus-visible:ring-4 focus-visible:ring-[#10B981]/30 transition-all duration-200 disabled:opacity-70 disabled:cursor-not-allowed cursor-pointer"
        >
          {isLoading ? (
            <>
              <Loader2 className="h-4.5 w-4.5 animate-spin" aria-hidden="true" />
              <span>Creating Account...</span>
            </>
          ) : (
            <>
              <span>Create Account</span>
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </>
          )}
        </button>

        {/* OR Divider */}
        <div className="relative py-0.5">
          <div className="absolute inset-0 flex items-center" aria-hidden="true">
            <div className="w-full border-t border-slate-200/80" />
          </div>
          <div className="relative flex justify-center">
            <span className="bg-white px-3 text-[11px] font-semibold uppercase tracking-wider text-[#64748B]">
              OR
            </span>
          </div>
        </div>

        {/* Google Sign-Up UI Button */}
        <GoogleAuthButton
          label="Continue with Google"
          onClick={handleGoogleSignup}
          disabled={isLoading}
        />

        {/* Existing Account Sign In */}
        <p className="pt-1 text-center text-xs sm:text-[13px] text-[#64748B]">
          Already have an account?{' '}
          <Link
            to="/login"
            className="font-semibold text-[#166534] hover:text-[#10B981] underline-offset-4 hover:underline transition-colors duration-200"
          >
            Sign In
          </Link>
        </p>
      </form>
    </AuthLayout>
  );
}
