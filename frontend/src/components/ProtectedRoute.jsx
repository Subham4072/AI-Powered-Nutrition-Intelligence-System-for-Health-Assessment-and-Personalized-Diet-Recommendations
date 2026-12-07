import React from 'react';
import { Navigate, Outlet } from 'react-router-dom';
import { Loader2 } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import VitanexLogo from './VitanexLogo';

export function AuthLoadingScreen({ message = 'Verifying your session...' }) {
  return (
    <div className="min-h-screen w-full bg-[#F8FAF7] flex flex-col items-center justify-center p-6 text-center">
      <VitanexLogo size="h-14 w-14" variant="badge" theme="light" className="mb-4" />
      <div className="inline-flex items-center gap-2.5 rounded-full bg-white border border-[#166534]/15 px-4 py-2 shadow-sm text-xs font-semibold text-[#166534]">
        <Loader2 className="h-4 w-4 animate-spin text-[#10B981]" />
        <span>{message}</span>
      </div>
    </div>
  );
}

/**
 * Guards all main dashboard & feature routes.
 * - Unauthenticated -> /login
 * - Authenticated with incomplete profile -> /profile-setup
 */
export function ProtectedRoute() {
  const { isAuthenticated, isLoadingAuth, onboardingCompleted } = useAuth();

  if (isLoadingAuth) {
    return <AuthLoadingScreen />;
  }

  if (!isAuthenticated) {
    return <Navigate to="/login" replace />;
  }

  if (!onboardingCompleted) {
    return <Navigate to="/profile-setup" replace />;
  }

  return <Outlet />;
}

/**
 * Guards the /profile-setup onboarding route.
 * - Unauthenticated -> /login
 * - Already completed onboarding -> /dashboard
 */
export function OnboardingRoute() {
  const { isAuthenticated, isLoadingAuth, onboardingCompleted } = useAuth();

  if (isLoadingAuth) {
    return <AuthLoadingScreen />;
  }

  if (!isAuthenticated) {
    return <Navigate to="/login" replace />;
  }

  if (onboardingCompleted) {
    return <Navigate to="/dashboard" replace />;
  }

  return <Outlet />;
}

/**
 * Guards public auth routes (/login, /signup, /forgot-password).
 * - Already authenticated -> /dashboard or /profile-setup
 */
export function PublicAuthRoute() {
  const { isAuthenticated, isLoadingAuth, onboardingCompleted } = useAuth();

  if (isLoadingAuth) {
    return <AuthLoadingScreen />;
  }

  if (isAuthenticated) {
    return (
      <Navigate
        to={onboardingCompleted ? '/dashboard' : '/profile-setup'}
        replace
      />
    );
  }

  return <Outlet />;
}

