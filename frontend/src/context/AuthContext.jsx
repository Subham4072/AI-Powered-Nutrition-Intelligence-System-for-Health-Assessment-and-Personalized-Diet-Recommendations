import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { authAPI, profileAPI } from '../services/api';

const AuthContext = createContext(null);

// Legacy demo keys to purge cleanly on startup and logout
const LEGACY_STORAGE_KEYS = [
  'vitanex_user_profile',
  'vitanex_profile_completed',
  'vitanex_signup_draft',
];

function clearLegacyCache() {
  try {
    LEGACY_STORAGE_KEYS.forEach((k) => localStorage.removeItem(k));
  } catch {
    // Ignore storage errors
  }
}

export function normalizeProfileForUI(backendData, user) {
  if (!backendData) {
    return {
      id: user?.id || null,
      name: user?.full_name || '',
      fullName: user?.full_name || '',
      email: user?.email || '',
      age: null,
      gender: '',
      dob: '',
      heightCm: null,
      heightUnit: 'cm',
      weightKg: null,
      weightUnit: 'kg',
      dietaryPreference: '',
      healthGoal: '',
      shortGoal: '',
      activityLevel: '',
      medicalConditions: [],
      healthConcerns: [],
      foodAllergies: [],
      otherAllergy: '',
      foodRestrictions: [],
      dietaryRestrictions: [],
      otherRestriction: '',
      additionalNotes: '',
      onboardingCompleted: false,
      avatarUrl: user?.avatar_url || user?.profile_picture || '',
      bmi: null,
      bmiCategory: null,
    };
  }

  const name = backendData.full_name || backendData.name || user?.full_name || '';
  const healthGoal = backendData.health_goal || '';

  return {
    id: backendData.id || user?.id || null,
    name,
    fullName: name,
    email: backendData.email || user?.email || '',
    age: backendData.age !== null && backendData.age !== undefined ? Number(backendData.age) : null,
    gender: backendData.gender || '',
    dob: backendData.dob || '',
    heightCm:
      backendData.height !== null && backendData.height !== undefined
        ? Number(backendData.height)
        : null,
    heightUnit: backendData.height_unit || 'cm',
    weightKg:
      backendData.weight !== null && backendData.weight !== undefined
        ? Number(backendData.weight)
        : null,
    weightUnit: backendData.weight_unit || 'kg',
    dietaryPreference: backendData.dietary_preference || '',
    healthGoal,
    shortGoal: healthGoal,
    activityLevel: backendData.activity_level || '',
    medicalConditions: backendData.medical_conditions || [],
    healthConcerns: backendData.health_concerns || [],
    foodAllergies: backendData.food_allergies || backendData.allergies || [],
    otherAllergy: backendData.other_allergy || '',
    foodRestrictions:
      backendData.food_restrictions ||
      backendData.dietary_restrictions ||
      backendData.restrictions ||
      [],
    dietaryRestrictions:
      backendData.dietary_restrictions ||
      backendData.food_restrictions ||
      backendData.restrictions ||
      [],
    otherRestriction: backendData.other_restriction || '',
    additionalNotes: backendData.additional_notes || backendData.additional_information || '',
    onboardingCompleted: Boolean(
      backendData.onboarding_completed ?? backendData.profile_completed ?? false
    ),
    avatarUrl:
      backendData.avatar_url ||
      backendData.profile_picture ||
      user?.avatar_url ||
      user?.profile_picture ||
      '',
    bmi: backendData.bmi ?? null,
    bmiCategory: backendData.bmi_category ?? null,
  };
}

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [profile, setProfile] = useState(null);
  const [onboardingCompleted, setOnboardingCompleted] = useState(false);
  const [isLoadingAuth, setIsLoadingAuth] = useState(true);

  const resetAuthState = useCallback(() => {
    setUser(null);
    setProfile(null);
    setOnboardingCompleted(false);
    clearLegacyCache();
  }, []);

  const loadSessionAndProfile = useCallback(async () => {
    setIsLoadingAuth(true);
    try {
      const meRes = await authAPI.me();
      const meData = meRes?.data;
      if (!meData?.user?.id) {
        resetAuthState();
        return;
      }

      setUser(meData.user);
      let completed = Boolean(meData.onboarding_completed);

      try {
        const profRes = await profileAPI.getMe();
        const normalized = normalizeProfileForUI(profRes?.data, meData.user);
        setProfile(normalized);
        completed = normalized.onboardingCompleted || completed;
      } catch {
        setProfile(normalizeProfileForUI(null, meData.user));
      }

      setOnboardingCompleted(completed);
    } catch {
      resetAuthState();
    } finally {
      setIsLoadingAuth(false);
    }
  }, [resetAuthState]);

  useEffect(() => {
    clearLegacyCache();
    loadSessionAndProfile();
  }, [loadSessionAndProfile]);

  useEffect(() => {
    const handleUnauthorized = () => {
      resetAuthState();
    };
    window.addEventListener('vitanex:unauthorized', handleUnauthorized);
    return () => window.removeEventListener('vitanex:unauthorized', handleUnauthorized);
  }, [resetAuthState]);

  const signup = useCallback(async ({ fullName, email, password }) => {
    const res = await authAPI.signup({
      full_name: fullName,
      email,
      password,
    });
    const payload = res?.data;

    if (!payload?.requires_email_verification && payload?.user?.id) {
      setUser(payload.user);
      setProfile(normalizeProfileForUI(null, payload.user));
      setOnboardingCompleted(Boolean(payload.onboarding_completed));
    }

    return payload;
  }, []);

  const login = useCallback(async ({ email, password, rememberMe = true }) => {
    const res = await authAPI.login({
      email,
      password,
      remember_me: rememberMe,
    });
    const payload = res?.data;
    if (!payload?.user?.id) {
      throw new Error('Authentication failed.');
    }

    setUser(payload.user);
    let completed = Boolean(payload.onboarding_completed);

    try {
      const profRes = await profileAPI.getMe();
      const normalized = normalizeProfileForUI(profRes?.data, payload.user);
      setProfile(normalized);
      completed = normalized.onboardingCompleted || completed;
    } catch {
      setProfile(normalizeProfileForUI(null, payload.user));
    }

    setOnboardingCompleted(completed);
    return { user: payload.user, onboardingCompleted: completed };
  }, []);

  const logout = useCallback(async () => {
    try {
      await authAPI.logout();
    } catch {
      // Clear local auth state even if network request fails
    } finally {
      resetAuthState();
    }
  }, [resetAuthState]);

  const saveOnboardingProfile = useCallback(
    async (profilePayload) => {
      const res = await profileAPI.create(profilePayload);
      const normalized = normalizeProfileForUI(res?.data, user);
      setProfile(normalized);
      setOnboardingCompleted(Boolean(normalized.onboardingCompleted ?? true));
      if (normalized.fullName) {
        setUser((prev) => (prev ? { ...prev, full_name: normalized.fullName } : prev));
      }
      return normalized;
    },
    [user]
  );

  const updateProfile = useCallback(
    async (profilePayload) => {
      const res = await profileAPI.updateMe(profilePayload);
      const normalized = normalizeProfileForUI(res?.data, user);
      setProfile(normalized);
      if (normalized.onboardingCompleted) {
        setOnboardingCompleted(true);
      }
      if (normalized.fullName) {
        setUser((prev) => (prev ? { ...prev, full_name: normalized.fullName } : prev));
      }
      return normalized;
    },
    [user]
  );

  const refreshProfile = useCallback(async () => {
    if (!user) return null;
    const profRes = await profileAPI.getMe();
    const normalized = normalizeProfileForUI(profRes?.data, user);
    setProfile(normalized);
    setOnboardingCompleted(normalized.onboardingCompleted);
    return normalized;
  }, [user]);

  return (
    <AuthContext.Provider
      value={{
        user,
        profile,
        isAuthenticated: Boolean(user?.id),
        isLoadingAuth,
        onboardingCompleted,
        signup,
        login,
        logout,
        saveOnboardingProfile,
        updateProfile,
        refreshProfile,
        reloadAuth: loadSessionAndProfile,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return ctx;
}

