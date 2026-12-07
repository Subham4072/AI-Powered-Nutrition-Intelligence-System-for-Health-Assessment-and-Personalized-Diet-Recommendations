import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { Mail, ArrowLeft, Loader2, CheckCircle2 } from 'lucide-react';
import AuthLayout from '../layouts/AuthLayout';
import AuthInput from '../components/AuthInput';
import { useToast } from '../components/Toast';
import { authAPI } from '../services/api';

const EMAIL_REGEX = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export default function ForgotPassword() {
  const [email, setEmail] = useState('');
  const [error, setError] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [isSubmitted, setIsSubmitted] = useState(false);

  const { showToast } = useToast();

  const validateForm = () => {
    if (!email.trim()) {
      const msg = 'Email address is required.';
      setError(msg);
      showToast({
        title: 'Validation Error',
        message: msg,
        type: 'error',
      });
      return false;
    }

    if (!EMAIL_REGEX.test(email.trim())) {
      const msg = 'Please enter a valid email address.';
      setError(msg);
      showToast({
        title: 'Validation Error',
        message: msg,
        type: 'error',
      });
      return false;
    }

    setError('');
    return true;
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!validateForm()) return;

    setIsLoading(true);
    try {
      await authAPI.forgotPassword(email.trim());
      setIsSubmitted(true);
      showToast({
        title: 'Reset Request Sent',
        message: `If an account matches ${email.trim()}, reset instructions have been sent.`,
        type: 'success',
      });
    } catch (err) {
      showToast({
        title: 'Request Failed',
        message: err.message || 'Could not process password reset request.',
        type: 'error',
      });
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <AuthLayout
      heading="Forgot Your Password?"
      subtitle="Enter your registered email address and we will send you instructions to reset your password."
    >
      {isSubmitted ? (
        <div className="space-y-5">
          <div className="rounded-2xl bg-[#DCFCE7]/60 border border-[#166534]/15 p-5 flex items-start gap-3.5">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-[#166534] text-white">
              <CheckCircle2 className="h-5 w-5" aria-hidden="true" />
            </div>
            <div>
              <h2 className="text-sm font-bold text-[#1E293B]">Check your inbox</h2>
              <p className="mt-1 text-xs text-[#64748B] leading-relaxed">
                If an account exists for <strong className="text-[#1E293B]">{email.trim()}</strong>,
                you will receive password reset instructions shortly.
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={() => {
              setIsSubmitted(false);
              setEmail('');
            }}
            className="w-full rounded-xl bg-white hover:bg-[#F8FAF7] text-[#166534] border border-[#166534]/25 px-4 py-2.5 text-xs font-semibold transition-colors duration-200 cursor-pointer"
          >
            Try a different email address
          </button>

          <div className="pt-2 text-center">
            <Link
              to="/login"
              className="inline-flex items-center justify-center gap-2 text-xs sm:text-sm font-semibold text-[#166534] hover:text-[#10B981] transition-colors duration-200"
            >
              <ArrowLeft className="h-4 w-4" aria-hidden="true" />
              <span>Back to Login</span>
            </Link>
          </div>
        </div>
      ) : (
        <form onSubmit={handleSubmit} noValidate className="space-y-5">
          <AuthInput
            id="forgot-email"
            name="email"
            label="Email Address"
            type="email"
            value={email}
            onChange={(e) => {
              setEmail(e.target.value);
              if (error) setError('');
            }}
            placeholder="you@example.com"
            icon={Mail}
            error={error}
            autoComplete="email"
            required
            disabled={isLoading}
          />

          <button
            type="submit"
            disabled={isLoading}
            className="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-[#166534] hover:bg-[#14532D] active:scale-[0.99] px-5 py-2.5 text-sm font-semibold text-white shadow-sm hover:shadow-md focus:outline-none focus-visible:ring-4 focus-visible:ring-[#10B981]/30 transition-all duration-200 disabled:opacity-70 disabled:cursor-not-allowed cursor-pointer"
          >
            {isLoading ? (
              <>
                <Loader2 className="h-4.5 w-4.5 animate-spin" aria-hidden="true" />
                <span>Sending Instructions...</span>
              </>
            ) : (
              <span>Reset Password</span>
            )}
          </button>

          <div className="pt-2 text-center">
            <Link
              to="/login"
              className="inline-flex items-center justify-center gap-2 text-xs sm:text-sm font-semibold text-[#166534] hover:text-[#10B981] transition-colors duration-200"
            >
              <ArrowLeft className="h-4 w-4" aria-hidden="true" />
              <span>Back to Login</span>
            </Link>
          </div>
        </form>
      )}
    </AuthLayout>
  );
}

