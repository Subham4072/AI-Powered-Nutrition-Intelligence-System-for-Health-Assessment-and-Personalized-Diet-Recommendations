import React, { useState, useEffect, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Loader2,
  Sparkles,
  LogOut,
  AlertCircle,
} from 'lucide-react';
import VitanexLogo from '../components/VitanexLogo';
import StepIndicator from '../components/onboarding/StepIndicator';
import PersonalInformationForm from '../components/onboarding/PersonalInformationForm';
import HealthLifestyleForm from '../components/onboarding/HealthLifestyleForm';
import ProfileReview from '../components/onboarding/ProfileReview';
import { useToast } from '../components/Toast';
import { useAuth } from '../context/AuthContext';

function splitOtherTag(list = []) {
  const cleanList = [];
  let otherVal = '';
  (list || []).forEach((item) => {
    if (typeof item === 'string' && item.startsWith('Other: ')) {
      cleanList.push('Other');
      otherVal = item.slice(7).trim();
    } else {
      cleanList.push(item);
    }
  });
  return { list: cleanList, otherVal };
}

function mergeOtherTag(list = [], otherText = '') {
  const cleanOther = (otherText || '').trim();
  const filtered = (list || []).filter((item) => item !== 'Other');
  if ((list || []).includes('Other')) {
    filtered.push(cleanOther ? `Other: ${cleanOther}` : 'Other');
  }
  return filtered;
}

export default function ProfileSetup() {
  const navigate = useNavigate();
  const { showToast } = useToast();
  const { user, profile, saveOnboardingProfile, logout } = useAuth();
  const submitLockRef = useRef(false);

  const [currentStep, setCurrentStep] = useState(1);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isConfirmed, setIsConfirmed] = useState(false);
  const [confirmError, setConfirmError] = useState('');
  const [submitError, setSubmitError] = useState('');
  const [errors, setErrors] = useState({});

  const parsedMedical = splitOtherTag(profile?.medicalConditions || []);
  const parsedConcerns = splitOtherTag(profile?.healthConcerns || []);

  const [formData, setFormData] = useState({
    fullName: user?.full_name || profile?.fullName || '',
    age: profile?.age ? String(profile.age) : '',
    gender: profile?.gender || '',
    height: profile?.heightCm ? String(profile.heightCm) : '',
    heightUnit: profile?.heightUnit || 'cm',
    weight: profile?.weightKg ? String(profile.weightKg) : '',
    weightUnit: profile?.weightUnit || 'kg',
    dob: profile?.dob || '',
    medicalConditions: parsedMedical.list,
    otherMedicalCondition: parsedMedical.otherVal,
    healthConcerns: parsedConcerns.list,
    otherHealthConcern: parsedConcerns.otherVal,
    dietaryPreference: profile?.dietaryPreference || '',
    healthGoal: profile?.healthGoal || '',
    activityLevel: profile?.activityLevel || '',
    foodAllergies: profile?.foodAllergies || [],
    otherAllergy: profile?.otherAllergy || '',
    foodRestrictions: profile?.foodRestrictions || [],
    otherRestriction: profile?.otherRestriction || '',
    additionalNotes: profile?.additionalNotes || '',
  });

  useEffect(() => {
    if ((user?.full_name || profile?.fullName) && !formData.fullName) {
      setFormData((prev) => ({
        ...prev,
        fullName: user?.full_name || profile?.fullName || '',
      }));
    }
  }, [user, profile, formData.fullName]);

  const handleFieldChange = (field, value) => {
    setFormData((prev) => ({ ...prev, [field]: value }));
    if (errors[field]) {
      setErrors((prev) => ({ ...prev, [field]: '' }));
    }
  };

  const handleToggleAllergy = (allergy) => {
    setFormData((prev) => {
      if (allergy === 'No known allergies') {
        const alreadySelected = prev.foodAllergies.includes('No known allergies');
        return {
          ...prev,
          foodAllergies: alreadySelected ? [] : ['No known allergies'],
          otherAllergy: '',
        };
      }

      const withoutNone = prev.foodAllergies.filter((item) => item !== 'No known allergies');
      const exists = withoutNone.includes(allergy);
      const next = exists
        ? withoutNone.filter((item) => item !== allergy)
        : [...withoutNone, allergy];

      return {
        ...prev,
        foodAllergies: next,
        otherAllergy: next.includes('Other') ? prev.otherAllergy : '',
      };
    });
  };

  const handleToggleRestriction = (restriction) => {
    setFormData((prev) => {
      if (restriction === 'None') {
        const already = prev.foodRestrictions.includes('None');
        return {
          ...prev,
          foodRestrictions: already ? [] : ['None'],
        };
      }

      const withoutNone = prev.foodRestrictions.filter((item) => item !== 'None');
      const exists = withoutNone.includes(restriction);
      const next = exists
        ? withoutNone.filter((item) => item !== restriction)
        : [...withoutNone, restriction];

      return { ...prev, foodRestrictions: next };
    });
  };

  const handleToggleMedicalCondition = (condition) => {
    setFormData((prev) => {
      if (condition === 'None') {
        const already = prev.medicalConditions.includes('None');
        return {
          ...prev,
          medicalConditions: already ? [] : ['None'],
          otherMedicalCondition: '',
        };
      }
      const withoutNone = prev.medicalConditions.filter((item) => item !== 'None');
      const exists = withoutNone.includes(condition);
      const next = exists
        ? withoutNone.filter((item) => item !== condition)
        : [...withoutNone, condition];
      return {
        ...prev,
        medicalConditions: next,
        otherMedicalCondition: next.includes('Other') ? prev.otherMedicalCondition : '',
      };
    });
  };

  const handleToggleHealthConcern = (concern) => {
    setFormData((prev) => {
      if (concern === 'None') {
        const already = prev.healthConcerns.includes('None');
        return {
          ...prev,
          healthConcerns: already ? [] : ['None'],
          otherHealthConcern: '',
        };
      }
      const withoutNone = prev.healthConcerns.filter((item) => item !== 'None');
      const exists = withoutNone.includes(concern);
      const next = exists
        ? withoutNone.filter((item) => item !== concern)
        : [...withoutNone, concern];
      return {
        ...prev,
        healthConcerns: next,
        otherHealthConcern: next.includes('Other') ? prev.otherHealthConcern : '',
      };
    });
  };

  const validateStep1 = () => {
    const nextErrors = {};

    if (!formData.fullName.trim()) {
      nextErrors.fullName = 'Full name is required.';
    } else if (formData.fullName.trim().length < 2) {
      nextErrors.fullName = 'Please enter at least 2 characters.';
    }

    const ageNum = Number(formData.age);
    if (!formData.age || Number.isNaN(ageNum) || !Number.isInteger(ageNum)) {
      nextErrors.age = 'Please enter a valid whole-number age.';
    } else if (ageNum < 10 || ageNum > 120) {
      nextErrors.age = 'Please enter a valid age between 10 and 120.';
    }

    if (!formData.gender) {
      nextErrors.gender = 'Please select your gender.';
    }

    const heightNum = Number(formData.height);
    if (!formData.height || Number.isNaN(heightNum) || heightNum <= 0) {
      nextErrors.height = 'Height must be a valid positive number.';
    } else if (formData.heightUnit === 'cm' && (heightNum < 90 || heightNum > 250)) {
      nextErrors.height = 'Height in cm should be between 90 and 250.';
    } else if (formData.heightUnit === 'ft' && (heightNum < 3.0 || heightNum > 8.5)) {
      nextErrors.height = 'Height in ft should be between 3.0 and 8.5.';
    }

    const weightNum = Number(formData.weight);
    if (!formData.weight || Number.isNaN(weightNum) || weightNum <= 0) {
      nextErrors.weight = 'Weight must be a valid positive number.';
    } else if (formData.weightUnit === 'kg' && (weightNum < 25 || weightNum > 300)) {
      nextErrors.weight = 'Weight in kg should be between 25 and 300.';
    } else if (formData.weightUnit === 'lbs' && (weightNum < 55 || weightNum > 660)) {
      nextErrors.weight = 'Weight in lbs should be between 55 and 660.';
    }

    setErrors(nextErrors);

    if (Object.keys(nextErrors).length > 0) {
      showToast({
        title: 'Incomplete Personal Information',
        message: Object.values(nextErrors)[0],
        type: 'error',
      });
      return false;
    }

    return true;
  };

  const validateStep2 = () => {
    const nextErrors = {};

    if (!formData.dietaryPreference) {
      nextErrors.dietaryPreference = 'Please select a dietary preference.';
    }
    if (!formData.healthGoal) {
      nextErrors.healthGoal = 'Please select your primary health goal.';
    }
    if (!formData.activityLevel) {
      nextErrors.activityLevel = 'Please select your typical activity level.';
    }

    setErrors(nextErrors);

    if (Object.keys(nextErrors).length > 0) {
      showToast({
        title: 'Incomplete Lifestyle Details',
        message: Object.values(nextErrors)[0],
        type: 'error',
      });
      return false;
    }

    return true;
  };

  const handleNext = () => {
    if (currentStep === 1 && !validateStep1()) return;
    if (currentStep === 2 && !validateStep2()) return;
    setErrors({});
    setCurrentStep((prev) => Math.min(3, prev + 1));
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const handleBack = () => {
    setErrors({});
    setConfirmError('');
    setCurrentStep((prev) => Math.max(1, prev - 1));
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const handleEditStep = (stepNumber) => {
    setErrors({});
    setConfirmError('');
    setCurrentStep(stepNumber);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const handleCompleteProfile = async () => {
    if (submitLockRef.current || isSubmitting) return;

    if (!validateStep1()) {
      setCurrentStep(1);
      return;
    }
    if (!validateStep2()) {
      setCurrentStep(2);
      return;
    }
    if (!isConfirmed) {
      const msg = 'Please confirm that the information provided above is accurate.';
      setConfirmError(msg);
      showToast({
        title: 'Confirmation Required',
        message: msg,
        type: 'error',
      });
      return;
    }

    submitLockRef.current = true;
    setConfirmError('');
    setSubmitError('');
    setIsSubmitting(true);

    const medicalList = mergeOtherTag(formData.medicalConditions, formData.otherMedicalCondition);
    const concernList = mergeOtherTag(formData.healthConcerns, formData.otherHealthConcern);

    const payload = {
      name: formData.fullName.trim(),
      full_name: formData.fullName.trim(),
      age: Number(formData.age),
      gender: formData.gender,
      dob: formData.dob || null,
      height: Number(formData.height),
      height_unit: formData.heightUnit,
      weight: Number(formData.weight),
      weight_unit: formData.weightUnit,
      medical_conditions: medicalList,
      health_concerns: concernList,
      dietary_preference: formData.dietaryPreference,
      health_goal: formData.healthGoal,
      activity_level: formData.activityLevel,
      food_allergies: formData.foodAllergies,
      other_allergy: formData.otherAllergy.trim() || null,
      food_restrictions: formData.foodRestrictions,
      dietary_restrictions: formData.foodRestrictions,
      other_restriction: formData.otherRestriction.trim() || null,
      additional_notes: formData.additionalNotes.trim() || null,
      profile_completed: true,
    };

    try {
      const savedProfile = await saveOnboardingProfile(payload);
      showToast({
        title: 'Profile Setup Complete!',
        message: `Welcome to Vitanex AI, ${savedProfile.name}. Your personalized dashboard is ready.`,
        type: 'success',
      });
      navigate('/dashboard', { replace: true });
    } catch (err) {
      const errText = err.message || 'Could not save your health profile.';
      setSubmitError(errText);
      showToast({
        title: 'Profile Save Failed',
        message: errText,
        type: 'error',
      });
    } finally {
      submitLockRef.current = false;
      setIsSubmitting(false);
    }
  };

  const handleLogout = async () => {
    await logout();
    navigate('/login', { replace: true });
  };

  return (
    <div className="min-h-screen w-full bg-[#F8FAF7] text-[#1E293B] overflow-x-hidden py-7 px-4 sm:px-6 lg:px-8">
      <div className="max-w-[1040px] mx-auto">
        {/* Top Onboarding Header */}
        <header className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 mb-6">
          <div className="inline-flex items-center w-fit">
            <VitanexLogo
              size="h-11 w-11"
              withText={true}
              showSubtitle={true}
              variant="badge"
              theme="light"
            />
          </div>

          <div className="flex items-center gap-3">
            <div className="inline-flex items-center gap-1.5 rounded-full bg-[#DCFCE7] border border-[#166534]/15 px-3.5 py-1.5 text-xs font-semibold text-[#166534] w-fit">
              <Sparkles className="h-3.5 w-3.5 text-[#10B981]" aria-hidden="true" />
              <span>Step {currentStep} of 3 &middot; Onboarding</span>
            </div>

            <button
              type="button"
              onClick={handleLogout}
              className="inline-flex items-center gap-1.5 rounded-full bg-white border border-slate-200 px-3.5 py-1.5 text-xs font-semibold text-[#64748B] hover:text-rose-600 hover:border-rose-200 transition-colors cursor-pointer"
            >
              <LogOut className="h-3.5 w-3.5" />
              <span>Sign Out</span>
            </button>
          </div>
        </header>

        {/* Page Intro Banner */}
        <div className="text-center max-w-2xl mx-auto mb-7">
          <h1 className="font-display text-2xl sm:text-3xl font-bold tracking-tight text-[#1E293B]">
            Let&apos;s personalize your health journey.
          </h1>
          <p className="mt-2 text-sm text-[#64748B] leading-relaxed">
            Tell us a little about yourself so we can understand your nutritional needs better.
          </p>
        </div>

        {/* Horizontal 3-Step Indicator */}
        <div className="max-w-2xl mx-auto">
          <StepIndicator currentStep={currentStep} />
        </div>

        {/* Main White Onboarding Card */}
        <div className="rounded-3xl bg-white border border-[#166534]/10 shadow-[0_16px_45px_rgba(22,101,52,0.06)] p-5 sm:p-8 lg:p-10">
          {currentStep === 1 && (
            <PersonalInformationForm
              data={formData}
              errors={errors}
              onChange={handleFieldChange}
              onSelectGender={(val) => handleFieldChange('gender', val)}
            />
          )}

          {currentStep === 2 && (
            <HealthLifestyleForm
              data={formData}
              errors={errors}
              onChange={handleFieldChange}
              onToggleAllergy={handleToggleAllergy}
              onToggleRestriction={handleToggleRestriction}
              onToggleMedicalCondition={handleToggleMedicalCondition}
              onToggleHealthConcern={handleToggleHealthConcern}
            />
          )}

          {currentStep === 3 && (
            <ProfileReview
              data={formData}
              isConfirmed={isConfirmed}
              confirmError={confirmError}
              onToggleConfirm={(checked) => {
                setIsConfirmed(checked);
                if (confirmError) setConfirmError('');
              }}
              onEditStep={handleEditStep}
            />
          )}

          {submitError && (
            <div
              role="alert"
              className="mt-5 flex items-center gap-2.5 rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs font-medium text-rose-700"
            >
              <AlertCircle className="h-4 w-4 shrink-0" />
              <span>{submitError}</span>
            </div>
          )}

          {/* Footer Step Navigation Controls */}
          <div className="mt-8 pt-6 border-t border-slate-100 flex flex-col-reverse sm:flex-row items-stretch sm:items-center justify-between gap-3">
            <div>
              {currentStep > 1 && (
                <button
                  type="button"
                  onClick={handleBack}
                  disabled={isSubmitting}
                  className="w-full sm:w-auto inline-flex items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white hover:bg-[#F8FAF7] hover:border-[#166534]/30 px-5 py-2.5 text-sm font-semibold text-[#1E293B] transition-all duration-200 disabled:opacity-60 cursor-pointer"
                >
                  <ArrowLeft className="h-4 w-4" aria-hidden="true" />
                  <span>Back</span>
                </button>
              )}
            </div>

            <div>
              {currentStep < 3 ? (
                <button
                  type="button"
                  onClick={handleNext}
                  className="w-full sm:w-auto inline-flex items-center justify-center gap-2 rounded-xl bg-[#166534] hover:bg-[#14532D] active:scale-[0.99] px-6 py-3 text-sm font-semibold text-white shadow-sm hover:shadow-md focus:outline-none focus-visible:ring-4 focus-visible:ring-[#10B981]/30 transition-all duration-200 cursor-pointer"
                >
                  <span>Next</span>
                  <ArrowRight className="h-4 w-4" aria-hidden="true" />
                </button>
              ) : (
                <button
                  type="button"
                  onClick={handleCompleteProfile}
                  disabled={isSubmitting}
                  className="w-full sm:w-auto inline-flex items-center justify-center gap-2 rounded-xl bg-[#166534] hover:bg-[#14532D] active:scale-[0.99] px-7 py-3 text-sm font-semibold text-white shadow-sm hover:shadow-md focus:outline-none focus-visible:ring-4 focus-visible:ring-[#10B981]/30 transition-all duration-200 disabled:opacity-70 disabled:cursor-not-allowed cursor-pointer"
                >
                  {isSubmitting ? (
                    <>
                      <Loader2 className="h-4.5 w-4.5 animate-spin" aria-hidden="true" />
                      <span>Saving Profile...</span>
                    </>
                  ) : (
                    <>
                      <CheckCircle2 className="h-4.5 w-4.5" aria-hidden="true" />
                      <span>Save Profile</span>
                    </>
                  )}
                </button>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
