import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { USER_PROFILE } from '../data/mockData';
import { healthProfileAPI } from '../services/api';

const STORAGE_PROFILE_KEY = 'vitanex_user_profile';
const STORAGE_COMPLETED_KEY = 'vitanex_profile_completed';
const STORAGE_SIGNUP_DRAFT_KEY = 'vitanex_signup_draft';

const UserProfileContext = createContext(null);

function readJsonStorage(key, fallback) {
  try {
    const raw = localStorage.getItem(key);
    return raw ? JSON.parse(raw) : fallback;
  } catch {
    return fallback;
  }
}

function writeJsonStorage(key, value) {
  try {
    if (value === null || value === undefined) {
      localStorage.removeItem(key);
    } else {
      localStorage.setItem(key, JSON.stringify(value));
    }
  } catch {
    // Ignore storage quota errors cleanly
  }
}

/**
 * Map backend snake_case profile payload into frontend profile shape
 */
export function mapBackendToFrontendProfile(backendData, previousProfile = USER_PROFILE) {
  if (!backendData) return previousProfile;

  const shortGoal = backendData.health_goal || previousProfile.shortGoal;

  return {
    ...previousProfile,
    id: backendData.id || previousProfile.id,
    name: backendData.name || previousProfile.name,
    age: backendData.age !== undefined && backendData.age !== null ? Number(backendData.age) : previousProfile.age,
    gender: backendData.gender || previousProfile.gender,
    dob: backendData.dob || previousProfile.dob || '',
    heightCm: backendData.height !== undefined && backendData.height !== null ? Number(backendData.height) : previousProfile.heightCm,
    heightUnit: backendData.height_unit || previousProfile.heightUnit || 'cm',
    weightKg: backendData.weight !== undefined && backendData.weight !== null ? Number(backendData.weight) : previousProfile.weightKg,
    weightUnit: backendData.weight_unit || previousProfile.weightUnit || 'kg',
    dietaryPreference: backendData.dietary_preference || previousProfile.dietaryPreference,
    shortGoal,
    goal: shortGoal ? `${shortGoal} and improve nutritional balance` : previousProfile.goal,
    activityLevel: backendData.activity_level || previousProfile.activityLevel,
    foodAllergies: backendData.food_allergies ?? previousProfile.foodAllergies ?? [],
    otherAllergy: backendData.other_allergy ?? previousProfile.otherAllergy ?? '',
    foodRestrictions: backendData.food_restrictions ?? previousProfile.foodRestrictions ?? [],
    otherRestriction: backendData.other_restriction ?? previousProfile.otherRestriction ?? '',
    additionalNotes: backendData.additional_notes ?? previousProfile.additionalNotes ?? '',
  };
}

export function UserProfileProvider({ children }) {
  const [userProfile, setUserProfile] = useState(() => {
    const stored = readJsonStorage(STORAGE_PROFILE_KEY, null);
    return stored ? { ...USER_PROFILE, ...stored } : USER_PROFILE;
  });

  const [signupDraft, setSignupDraftState] = useState(() =>
    readJsonStorage(STORAGE_SIGNUP_DRAFT_KEY, null)
  );

  // Returning demo users default to true unless they explicitly signed up and haven't finished onboarding
  const [isProfileComplete, setIsProfileCompleteState] = useState(() => {
    try {
      const flag = localStorage.getItem(STORAGE_COMPLETED_KEY);
      if (flag === 'false') return false;
      return true;
    } catch {
      return true;
    }
  });

  // Sync with backend profile on initial load if a completed profile was stored in backend/Supabase
  useEffect(() => {
    let cancelled = false;
    healthProfileAPI
      .get()
      .then((res) => {
        if (cancelled) return;
        const remote = res?.data;
        if (remote && remote.profile_completed) {
          setUserProfile((prev) => {
            const merged = mapBackendToFrontendProfile(remote, prev);
            writeJsonStorage(STORAGE_PROFILE_KEY, merged);
            return merged;
          });
          setIsProfileCompleteState(true);
          try {
            localStorage.setItem(STORAGE_COMPLETED_KEY, 'true');
          } catch {
            // ignore
          }
        }
      })
      .catch(() => {
        // Keep local/default profile seamlessly when backend is offline
      });

    return () => {
      cancelled = true;
    };
  }, []);

  const beginOnboarding = useCallback((draft) => {
    setSignupDraftState(draft);
    writeJsonStorage(STORAGE_SIGNUP_DRAFT_KEY, draft);
    setIsProfileCompleteState(false);
    try {
      localStorage.setItem(STORAGE_COMPLETED_KEY, 'false');
    } catch {
      // ignore
    }
  }, []);

  const completeOnboardingProfile = useCallback((savedBackendOrFrontendProfile) => {
    setUserProfile((prev) => {
      const next = savedBackendOrFrontendProfile.height !== undefined
        ? mapBackendToFrontendProfile(savedBackendOrFrontendProfile, prev)
        : { ...prev, ...savedBackendOrFrontendProfile };
      writeJsonStorage(STORAGE_PROFILE_KEY, next);
      return next;
    });
    setSignupDraftState(null);
    writeJsonStorage(STORAGE_SIGNUP_DRAFT_KEY, null);
    setIsProfileCompleteState(true);
    try {
      localStorage.setItem(STORAGE_COMPLETED_KEY, 'true');
    } catch {
      // ignore
    }
  }, []);

  const updateUserProfile = useCallback((partialOrFull) => {
    setUserProfile((prev) => {
      const next = {
        ...prev,
        ...partialOrFull,
        goal: partialOrFull.shortGoal
          ? `${partialOrFull.shortGoal} and improve nutritional balance`
          : prev.goal,
      };
      writeJsonStorage(STORAGE_PROFILE_KEY, next);
      return next;
    });
  }, []);

  return (
    <UserProfileContext.Provider
      value={{
        userProfile,
        signupDraft,
        isProfileComplete,
        beginOnboarding,
        completeOnboardingProfile,
        updateUserProfile,
      }}
    >
      {children}
    </UserProfileContext.Provider>
  );
}

export function useUserProfile() {
  const ctx = useContext(UserProfileContext);
  if (!ctx) {
    throw new Error('useUserProfile must be used within a UserProfileProvider');
  }
  return ctx;
}

