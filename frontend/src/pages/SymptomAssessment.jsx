import React, { useState, useEffect, useCallback, useMemo, useRef } from 'react';
import {
  ClipboardCheck,
  CheckCircle2,
  Info,
  RotateCcw,
  Loader2,
  Database,
  ArrowLeft,
  ArrowRight,
  Pencil,
  Check,
  BookOpen,
  SlidersHorizontal,
  ShieldCheck,
} from 'lucide-react';
import { SYMPTOM_SECTIONS } from '../data/mockData';
import { useToast } from '../components/Toast';
import { useAuth } from '../context/AuthContext';
import { symptomAssessmentAPI } from '../services/api';
import { getLocalDateIso } from '../utils/dateUtils';
import AssessmentHistory from '../components/AssessmentHistory';

const NOTABLE_FREQUENCIES = new Set([
  'Sometimes',
  'Frequently',
  'Always',
  'Moderate',
  'Significant',
  'Slower growth',
  'Increased breakage',
  'Patchy thinning',
  '1–4 weeks',
  '1–3 months',
  'More than 3 months',
]);

function isNotableAnswer(val) {
  if (Array.isArray(val)) return val.length > 0;
  if (typeof val === 'string') return NOTABLE_FREQUENCIES.has(val.trim());
  return false;
}

function isQuestionAnswered(question, val) {
  if (question.type === 'multiselect') {
    return Array.isArray(val) && val.length > 0;
  }
  return typeof val === 'string' && val.trim().length > 0;
}

export default function SymptomAssessment() {
  const { user, profile } = useAuth();
  const { showToast } = useToast();
  const submitLockRef = useRef(false);

  // Condition-based flow: 'select' -> <selected category ids> -> 'review'
  const [activeStepId, setActiveStepId] = useState('select');
  const [selectedCategories, setSelectedCategories] = useState([]);
  const [noSymptomsMode, setNoSymptomsMode] = useState(false);
  const [noSymptomsConfirmed, setNoSymptomsConfirmed] = useState(false);

  const [answers, setAnswers] = useState({}); // questionId -> string | string[]
  const [notes, setNotes] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [submittedData, setSubmittedData] = useState(null);

  const [assessments, setAssessments] = useState([]);
  const [isLoadingHistory, setIsLoadingHistory] = useState(true);
  const [historyError, setHistoryError] = useState(null);

  const displayName = profile?.fullName || user?.full_name || user?.email || 'Member';

  // Sections filtered strictly by currently selected categories in canonical order
  const selectedSections = useMemo(
    () => SYMPTOM_SECTIONS.filter((sec) => selectedCategories.includes(sec.id)),
    [selectedCategories]
  );

  const unselectedSections = useMemo(
    () => SYMPTOM_SECTIONS.filter((sec) => !selectedCategories.includes(sec.id)),
    [selectedCategories]
  );

  // Ordered sequence of active wizard step IDs
  const stepOrder = useMemo(
    () => ['select', ...selectedSections.map((sec) => sec.id), 'review'],
    [selectedSections]
  );

  // Ensure activeStepId stays valid if a category is deselected
  useEffect(() => {
    if (!stepOrder.includes(activeStepId)) {
      setActiveStepId('select');
    }
  }, [stepOrder, activeStepId]);

  // Dynamic metrics computed strictly over displayed questions in selected categories
  const displayedQuestions = useMemo(
    () => selectedSections.flatMap((sec) => sec.questions),
    [selectedSections]
  );

  const answeredDisplayedCount = useMemo(
    () =>
      displayedQuestions.filter((q) => isQuestionAnswered(q, answers[q.id])).length,
    [displayedQuestions, answers]
  );

  const remainingOptionalCount = Math.max(
    0,
    displayedQuestions.length - answeredDisplayedCount
  );

  const loadHistory = useCallback(async () => {
    setIsLoadingHistory(true);
    setHistoryError(null);
    try {
      const response = await symptomAssessmentAPI.list();
      setAssessments(response.data || []);
    } catch (err) {
      setHistoryError(err);
    } finally {
      setIsLoadingHistory(false);
    }
  }, []);

  useEffect(() => {
    loadHistory();
  }, [loadHistory]);

  const handleToggleCategory = (categoryId) => {
    setSelectedCategories((prev) => {
      const exists = prev.includes(categoryId);
      const next = exists
        ? prev.filter((id) => id !== categoryId)
        : SYMPTOM_SECTIONS.map((s) => s.id).filter(
            (id) => id === categoryId || prev.includes(id)
          );
      if (next.length > 0) {
        setNoSymptomsMode(false);
        setNoSymptomsConfirmed(false);
      }
      return next;
    });
    if (submittedData) setSubmittedData(null);
  };

  const handleSelectNoSymptoms = () => {
    const nextVal = !noSymptomsMode;
    setNoSymptomsMode(nextVal);
    if (nextVal) {
      setSelectedCategories([]);
      setNoSymptomsConfirmed(false);
    } else {
      setNoSymptomsConfirmed(false);
    }
    if (submittedData) setSubmittedData(null);
  };

  // Clicking an already-selected single-choice option deselects it (all questions optional)
  const handleToggleSingleOption = (questionId, option) => {
    setAnswers((prev) => {
      const next = { ...prev };
      if (next[questionId] === option) {
        delete next[questionId];
      } else {
        next[questionId] = option;
      }
      return next;
    });
    if (submittedData) setSubmittedData(null);
  };

  const handleToggleMultiOption = (questionId, option) => {
    setAnswers((prev) => {
      const current = Array.isArray(prev[questionId]) ? prev[questionId] : [];
      const exists = current.includes(option);
      const updated = exists
        ? current.filter((item) => item !== option)
        : [...current, option];
      const next = { ...prev };
      if (updated.length > 0) {
        next[questionId] = updated;
      } else {
        delete next[questionId];
      }
      return next;
    });
    if (submittedData) setSubmittedData(null);
  };

  const handleTextChange = (questionId, value) => {
    setAnswers((prev) => {
      const next = { ...prev };
      if (value && value.length > 0) {
        next[questionId] = value;
      } else {
        delete next[questionId];
      }
      return next;
    });
    if (submittedData) setSubmittedData(null);
  };

  const handleNextStep = () => {
    if (activeStepId === 'select' && selectedCategories.length === 0) {
      // Allow proceeding directly to Review so user can confirm no-symptoms assessment
      setNoSymptomsMode(true);
      setActiveStepId('review');
      window.scrollTo({ top: 0, behavior: 'smooth' });
      return;
    }

    const currentIndex = stepOrder.indexOf(activeStepId);
    if (currentIndex !== -1 && currentIndex < stepOrder.length - 1) {
      setActiveStepId(stepOrder[currentIndex + 1]);
      window.scrollTo({ top: 0, behavior: 'smooth' });
    }
  };

  const handlePrevStep = () => {
    const currentIndex = stepOrder.indexOf(activeStepId);
    if (currentIndex > 0) {
      setActiveStepId(stepOrder[currentIndex - 1]);
      window.scrollTo({ top: 0, behavior: 'smooth' });
    }
  };

  const buildStructuredPayload = () => {
    const isNoSymptoms = selectedCategories.length === 0;
    const categoryBuckets = {
      fatigue_responses: {},
      hair_loss_responses: {},
      skin_condition_responses: {},
      muscle_weakness_responses: {},
      mood_responses: {},
      other_symptoms: {},
    };

    const flattenedSymptoms = [];

    // Process ONLY explicitly selected categories; never fabricate answers for unselected or skipped items
    selectedSections.forEach((sec) => {
      sec.questions.forEach((q) => {
        const rawVal = answers[q.id];

        if (q.type === 'multiselect') {
          const items = Array.isArray(rawVal) ? rawVal.filter(Boolean) : [];
          if (items.length > 0) {
            if (sec.id === 'other_symptoms') {
              categoryBuckets.other_symptoms.selected = items;
            }
            flattenedSymptoms.push({
              id: q.id,
              category: sec.id,
              title: q.title,
              question: q.question,
              response: items.join(', '),
              tags: q.tags || [],
            });
          }
        } else if (q.type === 'text') {
          const textVal = typeof rawVal === 'string' ? rawVal.trim() : '';
          if (textVal) {
            if (sec.id === 'skin_condition') {
              categoryBuckets.skin_condition_responses[q.id] = textVal;
            } else if (sec.id === 'other_symptoms') {
              categoryBuckets.other_symptoms.other_text = textVal;
            }
            flattenedSymptoms.push({
              id: q.id,
              category: sec.id,
              title: q.title,
              question: q.question,
              response: textVal,
              tags: q.tags || [],
            });
          }
        } else if (typeof rawVal === 'string' && rawVal.trim()) {
          const cleanVal = rawVal.trim();
          if (sec.id === 'fatigue') {
            categoryBuckets.fatigue_responses[q.id] = cleanVal;
          } else if (sec.id === 'hair_loss') {
            categoryBuckets.hair_loss_responses[q.id] = cleanVal;
          } else if (sec.id === 'skin_condition') {
            categoryBuckets.skin_condition_responses[q.id] = cleanVal;
          } else if (sec.id === 'muscle_weakness') {
            categoryBuckets.muscle_weakness_responses[q.id] = cleanVal;
          } else if (sec.id === 'mood') {
            categoryBuckets.mood_responses[q.id] = cleanVal;
          }
          flattenedSymptoms.push({
            id: q.id,
            category: sec.id,
            title: q.title,
            question: q.question,
            response: cleanVal,
            tags: q.tags || [],
          });
        }
      });
    });

    return {
      assessment_date: getLocalDateIso(),
      selected_categories: isNoSymptoms ? [] : selectedCategories,
      no_symptoms_reported: isNoSymptoms,
      user_name: displayName,
      user_age: profile?.age ? Number(profile.age) : null,
      user_gender: profile?.gender || null,
      user_height: profile?.heightCm ? Number(profile.heightCm) : null,
      user_weight: profile?.weightKg ? Number(profile.weightKg) : null,
      user_profile: {
        name: displayName,
        age: profile?.age || null,
        gender: profile?.gender || null,
        heightCm: profile?.heightCm || null,
        weightKg: profile?.weightKg || null,
        goal: profile?.healthGoal || null,
        dietaryPreference: profile?.dietaryPreference || null,
        activityLevel: profile?.activityLevel || null,
      },
      ...categoryBuckets,
      symptoms: flattenedSymptoms,
      additional_notes: (notes || '').trim(),
    };
  };

  const handleSubmit = async (e) => {
    if (e) e.preventDefault();
    if (submitLockRef.current || isSubmitting) return;

    if (selectedCategories.length === 0 && !noSymptomsConfirmed) {
      setActiveStepId('review');
      showToast({
        title: 'Confirmation Required',
        message: 'Please select at least one symptom category or confirm that you have no symptoms to report.',
        type: 'warning',
      });
      return;
    }

    submitLockRef.current = true;
    setIsSubmitting(true);

    const payload = buildStructuredPayload();

    try {
      const response = await symptomAssessmentAPI.submit(payload);
      const savedRecord = response.data || payload;
      setSubmittedData(savedRecord);
      setSelectedCategories([]);
      setNoSymptomsMode(false);
      setNoSymptomsConfirmed(false);
      setAnswers({});
      setNotes('');
      setActiveStepId('select');
      showToast({
        title: 'Assessment Saved',
        message: savedRecord.no_symptoms_reported
          ? 'Your no-symptoms check-in was securely saved to Supabase.'
          : 'Your symptom assessment was securely saved to Supabase.',
        type: 'success',
      });
      await loadHistory();
    } catch (err) {
      showToast({
        title: 'Submission Error',
        message: err.message || 'Failed to save symptom assessment to backend.',
        type: 'error',
      });
    } finally {
      submitLockRef.current = false;
      setIsSubmitting(false);
    }
  };

  const handleDeleteAssessment = async (id) => {
    try {
      await symptomAssessmentAPI.delete(id);
      setAssessments((prev) => prev.filter((item) => item.id !== id));
      if (submittedData?.id === id) {
        setSubmittedData(null);
      }
      showToast({
        title: 'Assessment Deleted',
        message: 'Assessment was successfully removed.',
        type: 'success',
      });
    } catch (err) {
      showToast({
        title: 'Delete Failed',
        message: err.message || 'Could not delete assessment via backend.',
        type: 'error',
      });
    }
  };

  const handleReset = () => {
    setSelectedCategories([]);
    setNoSymptomsMode(false);
    setNoSymptomsConfirmed(false);
    setAnswers({});
    setNotes('');
    setSubmittedData(null);
    setActiveStepId('select');
    showToast({
      title: 'Questionnaire Cleared',
      message: 'All category selections and responses have been reset.',
      type: 'info',
    });
  };

  // Educational summary covers ONLY categories submitted in that record
  const submittedEducationalSections = useMemo(() => {
    if (!submittedData || submittedData.no_symptoms_reported) return [];

    const selectedIds = Array.isArray(submittedData.selected_categories)
      ? submittedData.selected_categories
      : [];

    const categoryBuckets = {
      fatigue: submittedData.fatigue_responses || {},
      hair_loss: submittedData.hair_loss_responses || {},
      skin_condition: submittedData.skin_condition_responses || {},
      muscle_weakness: submittedData.muscle_weakness_responses || {},
      mood: submittedData.mood_responses || {},
      other_symptoms: submittedData.other_symptoms || {},
    };

    return SYMPTOM_SECTIONS.filter((sec) => selectedIds.includes(sec.id)).map((sec) => {
      const bucket = categoryBuckets[sec.id] || {};
      const values =
        sec.id === 'other_symptoms'
          ? [...(bucket.selected || []), bucket.other_text].filter(Boolean)
          : Object.values(bucket).filter(Boolean);
      const hasNotable = values.some((v) => isNotableAnswer(v));
      return {
        ...sec,
        responsesCount: values.length,
        hasNotable,
      };
    });
  }, [submittedData]);

  const currentSection = useMemo(
    () => selectedSections.find((sec) => sec.id === activeStepId) || null,
    [selectedSections, activeStepId]
  );

  const currentStepPos = stepOrder.indexOf(activeStepId);

  return (
    <div className="space-y-6">
      {/* Header Banner + Dynamic Condition-Based Progress */}
      <section className="rounded-2xl bg-white p-6 border border-slate-200/70 shadow-sm">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
          <div className="flex items-start gap-3.5">
            <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-[#DCFCE7] text-[#166534]">
              <ClipboardCheck className="h-5 w-5" />
            </div>
            <div>
              <div className="flex items-center gap-2 flex-wrap">
                <h2 className="text-lg font-bold text-[#1E293B]">
                  Wellness &amp; Symptom Questionnaire
                </h2>
                <span className="inline-flex items-center gap-1 rounded-full bg-[#DCFCE7] px-2.5 py-0.5 text-[11px] font-semibold text-[#166534]">
                  <Database className="h-3 w-3" />
                  Supabase Live
                </span>
              </div>
              <p className="mt-1 text-xs text-slate-500 leading-relaxed max-w-2xl">
                Select only the symptom areas you are currently experiencing for{' '}
                <strong className="text-[#1E293B]">{displayName}&apos;s</strong> check-in, or submit a
                no-symptoms record if you feel well. All follow-up questions are optional.
              </p>
            </div>
          </div>

          {/* Dynamic Progress Summary */}
          <div className="flex flex-wrap items-center gap-2.5 shrink-0">
            <div className="rounded-xl bg-[#F8FAF7] border border-slate-200/70 px-3.5 py-2 text-center">
              <p className="text-[11px] font-medium text-slate-500">Selected Categories</p>
              <p className="text-sm font-bold text-[#166534]">
                {selectedCategories.length > 0
                  ? `${selectedCategories.length} of ${SYMPTOM_SECTIONS.length}`
                  : noSymptomsMode
                  ? 'No symptoms'
                  : '0 selected'}
              </p>
            </div>

            <div className="rounded-xl bg-[#F8FAF7] border border-slate-200/70 px-3.5 py-2 text-center">
              <p className="text-[11px] font-medium text-slate-500">Questions Answered</p>
              <p className="text-sm font-bold text-[#1E293B]">
                {displayedQuestions.length > 0
                  ? `${answeredDisplayedCount} / ${displayedQuestions.length}`
                  : '0 displayed'}
              </p>
            </div>

            <div className="rounded-xl bg-[#F8FAF7] border border-slate-200/70 px-3.5 py-2 text-center">
              <p className="text-[11px] font-medium text-slate-500">Remaining Optional</p>
              <p className="text-sm font-bold text-slate-600">
                {displayedQuestions.length > 0
                  ? `${remainingOptionalCount} optional`
                  : noSymptomsMode
                  ? 'Confirm to save'
                  : 'Pick categories'}
              </p>
            </div>
          </div>
        </div>

        {/* Condition-Based Step Tabs */}
        <div className="mt-5 pt-4 border-t border-slate-100 flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => setActiveStepId('select')}
            className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-1.5 text-xs font-semibold transition-all cursor-pointer ${
              activeStepId === 'select'
                ? 'border-[#166534] bg-[#166534] text-white shadow-xs'
                : 'border-slate-200 bg-[#F8FAF7] text-slate-700 hover:border-emerald-300'
            }`}
          >
            <SlidersHorizontal className="h-3.5 w-3.5" />
            <span>
              1. Select Categories ({selectedCategories.length})
            </span>
          </button>

          {selectedSections.map((sec) => {
            const answeredInSec = sec.questions.filter((q) =>
              isQuestionAnswered(q, answers[q.id])
            ).length;
            const isCurrent = activeStepId === sec.id;

            return (
              <button
                key={sec.id}
                type="button"
                onClick={() => setActiveStepId(sec.id)}
                className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-1.5 text-xs font-semibold transition-all cursor-pointer ${
                  isCurrent
                    ? 'border-[#166534] bg-[#166534] text-white shadow-xs'
                    : answeredInSec > 0
                    ? 'border-[#166534]/30 bg-[#DCFCE7]/60 text-[#166534]'
                    : 'border-slate-200 bg-[#F8FAF7] text-slate-600 hover:border-emerald-300'
                }`}
              >
                <span>
                  {sec.code}. {sec.title.replace(' Assessment', '')}
                </span>
                <span
                  className={`rounded-full px-1.5 py-0.5 text-[10px] ${
                    isCurrent ? 'bg-white/20 text-white' : 'bg-white text-slate-600'
                  }`}
                >
                  {answeredInSec}/{sec.questions.length}
                </span>
              </button>
            );
          })}

          <button
            type="button"
            onClick={() => {
              if (selectedCategories.length === 0) setNoSymptomsMode(true);
              setActiveStepId('review');
            }}
            className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-1.5 text-xs font-semibold transition-all cursor-pointer ${
              activeStepId === 'review'
                ? 'border-[#166534] bg-[#166534] text-white shadow-xs'
                : 'border-slate-200 bg-[#F8FAF7] text-slate-600 hover:border-emerald-300'
            }`}
          >
            <span>Review &amp; Submit</span>
          </button>
        </div>
      </section>

      {/* Post-Submission Confirmation & Educational Summary (Non-Diagnostic) */}
      {submittedData && (
        <section
          className="rounded-2xl bg-[#DCFCE7]/75 border border-emerald-300 p-6 space-y-4 shadow-sm"
          role="status"
        >
          <div className="flex items-start gap-3">
            <CheckCircle2 className="h-5 w-5 text-[#166534] shrink-0 mt-0.5" />
            <div className="flex-1">
              <h3 className="text-sm font-bold text-[#166534]">
                {submittedData.no_symptoms_reported
                  ? `No-Symptoms Check-In Stored in Supabase (${submittedData.assessment_date || 'Saved'})`
                  : `Assessment Stored in Supabase (${submittedData.assessment_date || 'Saved'})`}
              </h3>
              <p className="mt-1 text-xs text-[#166534]/90 leading-relaxed">
                {submittedData.no_symptoms_reported
                  ? 'You confirmed no symptoms at the time of check-in. No unselected symptom answers were fabricated.'
                  : `Saved ${submittedEducationalSections.length} selected symptom ${
                      submittedEducationalSections.length === 1 ? 'category' : 'categories'
                    } securely under your account`}
                {submittedData.id ? (
                  <>
                    {' '}
                    with record ID <span className="font-mono font-semibold">{submittedData.id}</span>
                  </>
                ) : null}
                .
              </p>
            </div>
          </div>

          <div className="rounded-xl bg-white/95 border border-[#166534]/15 p-4 space-y-3">
            {submittedEducationalSections.length > 0 ? (
              <>
                <div className="flex items-center gap-2 text-xs font-bold text-[#166534]">
                  <BookOpen className="h-4 w-4" />
                  <span>General Educational Context for Selected Categories</span>
                </div>

                <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
                  {submittedEducationalSections.map((sec) => (
                    <div
                      key={sec.id}
                      className="rounded-xl bg-[#F8FAF7] border border-slate-200/70 p-3"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <p className="font-bold text-[#1E293B]">
                          {sec.code}. {sec.title}
                        </p>
                        <span className="text-[11px] font-semibold text-[#166534]">
                          {sec.responsesCount > 0
                            ? `${sec.responsesCount} answered`
                            : 'Questions left unanswered'}
                        </span>
                      </div>
                      <p className="mt-1 text-[11px] text-slate-600 leading-relaxed">
                        {sec.educationalNote}
                      </p>
                    </div>
                  ))}
                </div>
              </>
            ) : (
              <p className="text-xs text-[#1E293B] font-medium">
                Balanced hydration, sleep regularity, and whole-food nutrition support everyday wellness even when no symptoms are present.
              </p>
            )}

            <div className="rounded-xl bg-amber-50/80 border border-amber-200 p-3 flex items-start gap-2 text-[11px] text-amber-900 leading-relaxed">
              <Info className="h-4 w-4 text-amber-700 shrink-0 mt-0.5" />
              <span>
                <strong>Educational Disclaimer:</strong> Symptoms can have many medical, lifestyle, sleep, stress, or
                nutritional causes. Questionnaire responses do not confirm nutrient deficiencies or medical conditions,
                and Vitanex AI does not diagnose or recommend supplements/treatments. Please consult a qualified
                healthcare professional for persistent or concerning symptoms.
              </span>
            </div>
          </div>
        </section>
      )}

      {/* Questionnaire Body */}
      <form onSubmit={handleSubmit} className="space-y-5">
        {activeStepId === 'select' ? (
          /* Step 1: Select Experienced Symptom Categories */
          <div className="space-y-4">
            <div className="rounded-2xl bg-white p-5 border border-slate-200/70 shadow-sm flex flex-col sm:flex-row sm:items-center justify-between gap-2">
              <div>
                <h3 className="text-base font-bold text-[#1E293B]">
                  Which symptom areas are you currently experiencing?
                </h3>
                <p className="text-xs text-slate-500 mt-0.5">
                  Select one or multiple categories below. Follow-up questions appear only for selected categories.
                </p>
              </div>
              <span className="text-xs font-semibold text-[#166534] bg-[#DCFCE7] px-3 py-1 rounded-full self-start sm:self-auto">
                Step 1: Choose Categories
              </span>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
              {SYMPTOM_SECTIONS.map((sec) => {
                const isSelected = selectedCategories.includes(sec.id);
                const answeredInSec = sec.questions.filter((q) =>
                  isQuestionAnswered(q, answers[q.id])
                ).length;

                return (
                  <button
                    key={sec.id}
                    type="button"
                    aria-pressed={isSelected}
                    onClick={() => handleToggleCategory(sec.id)}
                    className={`text-left rounded-2xl border p-5 transition-all cursor-pointer flex flex-col justify-between gap-3 ${
                      isSelected
                        ? 'border-[#166534] bg-[#DCFCE7]/45 shadow-sm ring-1 ring-[#166534]/20'
                        : 'border-slate-200/80 bg-white hover:border-emerald-300 hover:bg-[#F8FAF7]/70 shadow-sm'
                    }`}
                  >
                    <div className="space-y-2">
                      <div className="flex items-center justify-between gap-2">
                        <span
                          className={`inline-flex items-center rounded-lg px-2.5 py-1 text-[11px] font-bold ${
                            isSelected
                              ? 'bg-[#166534] text-white'
                              : 'bg-[#F8FAF7] text-slate-600'
                          }`}
                        >
                          Category {sec.code}
                        </span>
                        <span
                          className={`flex h-5 w-5 items-center justify-center rounded-full border ${
                            isSelected
                              ? 'border-[#166534] bg-[#166534] text-white'
                              : 'border-slate-300 bg-white'
                          }`}
                        >
                          {isSelected && <Check className="h-3 w-3" />}
                        </span>
                      </div>

                      <h4 className="text-base font-bold text-[#1E293B]">
                        {sec.title.replace(' Assessment', '')}
                      </h4>
                      <p className="text-xs text-slate-500 leading-relaxed">{sec.subtitle}</p>
                    </div>

                    <div className="pt-2 border-t border-slate-100 flex items-center justify-between text-[11px] font-semibold">
                      <span className="text-slate-500">
                        {sec.questions.length} optional questions
                      </span>
                      {isSelected && (
                        <span className="text-[#166534]">
                          {answeredInSec > 0
                            ? `${answeredInSec} answered`
                            : 'Selected'}
                        </span>
                      )}
                    </div>
                  </button>
                );
              })}
            </div>

            {/* Optional No-Symptoms Check-in Option */}
            <button
              type="button"
              aria-pressed={noSymptomsMode && selectedCategories.length === 0}
              onClick={handleSelectNoSymptoms}
              className={`w-full text-left rounded-2xl border p-4 transition-all cursor-pointer flex flex-col sm:flex-row sm:items-center justify-between gap-3 ${
                noSymptomsMode && selectedCategories.length === 0
                  ? 'border-[#166534] bg-[#DCFCE7]/50 ring-1 ring-[#166534]/20'
                  : 'border-slate-200 bg-white hover:border-emerald-300'
              }`}
            >
              <div className="flex items-start gap-3">
                <div
                  className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-xl ${
                    noSymptomsMode && selectedCategories.length === 0
                      ? 'bg-[#166534] text-white'
                      : 'bg-[#F8FAF7] text-[#166534]'
                  }`}
                >
                  <ShieldCheck className="h-4 w-4" />
                </div>
                <div>
                  <p className="text-sm font-bold text-[#1E293B]">
                    I am not experiencing any of these symptoms right now
                  </p>
                  <p className="text-xs text-slate-500 mt-0.5">
                    Select this option to proceed directly to confirming and recording a no-symptoms check-in.
                  </p>
                </div>
              </div>
              <span
                className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-semibold shrink-0 self-start sm:self-auto ${
                  noSymptomsMode && selectedCategories.length === 0
                    ? 'bg-[#166534] text-white'
                    : 'bg-[#F8FAF7] text-slate-600 border border-slate-200'
                }`}
              >
                {noSymptomsMode && selectedCategories.length === 0 ? (
                  <>
                    <Check className="h-3.5 w-3.5" />
                    <span>Selected</span>
                  </>
                ) : (
                  <span>No Symptoms Mode</span>
                )}
              </span>
            </button>
          </div>
        ) : currentSection ? (
          /* Conditional Section Questions (Displayed ONLY for Selected Categories) */
          <div className="space-y-4">
            <div className="rounded-2xl bg-white p-5 border border-slate-200/70 shadow-sm flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div>
                <h3 className="text-base font-bold text-[#1E293B]">
                  {currentSection.code}. {currentSection.title}
                </h3>
                <p className="text-xs text-slate-500 mt-0.5">
                  {currentSection.subtitle} &mdash; All questions below are optional; skip any that do not apply.
                </p>
              </div>
              <div className="flex items-center gap-2 shrink-0 self-start sm:self-auto">
                <button
                  type="button"
                  onClick={() => setActiveStepId('select')}
                  className="inline-flex items-center gap-1 rounded-xl border border-slate-200 bg-[#F8FAF7] px-3 py-1.5 text-xs font-semibold text-[#166534] hover:bg-[#DCFCE7] cursor-pointer"
                >
                  <SlidersHorizontal className="h-3 w-3" />
                  <span>Edit Categories</span>
                </button>
                <span className="text-xs font-semibold text-[#166534] bg-[#DCFCE7] px-3 py-1.5 rounded-full">
                  Selected {selectedSections.findIndex((s) => s.id === currentSection.id) + 1} of{' '}
                  {selectedSections.length}
                </span>
              </div>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
              {currentSection.questions.map((item, idx) => {
                const selected = answers[item.id];

                return (
                  <div
                    key={item.id}
                    className="rounded-2xl bg-white p-5 border border-slate-200/70 hover:border-emerald-200 shadow-sm transition-colors flex flex-col justify-between"
                  >
                    <div>
                      <div className="flex items-center justify-between gap-2">
                        <span className="inline-flex items-center rounded-lg bg-[#F8FAF7] px-2.5 py-1 text-[11px] font-semibold text-slate-500">
                          Question {idx + 1} (Optional)
                        </span>
                        <div className="flex flex-wrap gap-1.5">
                          {(item.tags || []).map((tag) => (
                            <span
                              key={tag}
                              className="rounded-full bg-[#DCFCE7]/70 px-2 py-0.5 text-[10px] font-medium text-[#166534]"
                            >
                              {tag}
                            </span>
                          ))}
                        </div>
                      </div>

                      <h4 className="mt-3 text-base font-bold text-[#1E293B]">{item.title}</h4>
                      <p className="mt-1 text-xs text-slate-500 leading-relaxed">{item.question}</p>
                    </div>

                    {item.type === 'text' ? (
                      <div className="mt-4">
                        <textarea
                          rows={3}
                          value={typeof selected === 'string' ? selected : ''}
                          onChange={(e) => handleTextChange(item.id, e.target.value)}
                          placeholder={item.placeholder || 'Optional details...'}
                          className="w-full rounded-xl border border-slate-200 bg-[#F8FAF7] px-3.5 py-2.5 text-xs text-[#1E293B] focus:border-[#166534] focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#DCFCE7]"
                        />
                      </div>
                    ) : item.type === 'multiselect' ? (
                      <div className="mt-4 flex flex-wrap gap-2">
                        {item.options.map((option) => {
                          const list = Array.isArray(selected) ? selected : [];
                          const isChecked = list.includes(option);
                          return (
                            <button
                              key={option}
                              type="button"
                              aria-pressed={isChecked}
                              onClick={() => handleToggleMultiOption(item.id, option)}
                              className={`inline-flex items-center gap-2 rounded-xl border px-3.5 py-2 text-xs font-medium transition-all cursor-pointer ${
                                isChecked
                                  ? 'border-[#166534] bg-[#166534] text-white font-semibold'
                                  : 'border-slate-200 bg-[#F8FAF7] text-slate-600 hover:border-emerald-300 hover:bg-white'
                              }`}
                            >
                              {isChecked && <Check className="h-3.5 w-3.5" />}
                              <span>{option}</span>
                            </button>
                          );
                        })}
                      </div>
                    ) : (
                      <div className="mt-4 grid grid-cols-2 sm:grid-cols-3 gap-2">
                        {item.options.map((option) => {
                          const isSelected = selected === option;
                          return (
                            <button
                              key={option}
                              type="button"
                              aria-pressed={isSelected}
                              onClick={() => handleToggleSingleOption(item.id, option)}
                              className={`cursor-pointer flex items-center gap-2 rounded-xl border px-3 py-2.5 text-left text-xs font-medium transition-all ${
                                isSelected
                                  ? 'border-[#166534] bg-[#DCFCE7]/70 text-[#166534] font-semibold shadow-2xs'
                                  : 'border-slate-200 bg-[#F8FAF7] text-slate-600 hover:border-emerald-300 hover:bg-white'
                              }`}
                            >
                              <span
                                className={`flex h-4 w-4 shrink-0 items-center justify-center rounded-full border ${
                                  isSelected
                                    ? 'border-[#166534] bg-[#166534]'
                                    : 'border-slate-300 bg-white'
                                }`}
                              >
                                {isSelected && <span className="h-1.5 w-1.5 rounded-full bg-white" />}
                              </span>
                              <span className="leading-tight">{option}</span>
                            </button>
                          );
                        })}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          </div>
        ) : (
          /* Review Before Submission */
          <div className="space-y-4">
            <div className="rounded-2xl bg-white p-5 border border-slate-200/70 shadow-sm flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div>
                <h3 className="text-base font-bold text-[#1E293B]">
                  Review Your Assessment Selections
                </h3>
                <p className="text-xs text-slate-500 mt-0.5">
                  Only your selected categories and actual answers will be saved. Unselected categories remain unmarked.
                </p>
              </div>
              <button
                type="button"
                onClick={() => setActiveStepId('select')}
                className="inline-flex items-center gap-1.5 rounded-xl border border-[#166534]/25 bg-[#DCFCE7]/60 px-3.5 py-2 text-xs font-semibold text-[#166534] hover:bg-[#DCFCE7] cursor-pointer self-start sm:self-auto"
              >
                <SlidersHorizontal className="h-3.5 w-3.5" />
                <span>Modify Selected Categories</span>
              </button>
            </div>

            {selectedSections.length > 0 ? (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {selectedSections.map((sec) => {
                  const answeredInSec = sec.questions.filter((q) =>
                    isQuestionAnswered(q, answers[q.id])
                  ).length;

                  return (
                    <div
                      key={sec.id}
                      className="rounded-2xl bg-white p-5 border border-slate-200/70 shadow-sm space-y-3"
                    >
                      <div className="flex items-center justify-between gap-2 pb-2.5 border-b border-slate-100">
                        <div>
                          <h4 className="text-sm font-bold text-[#1E293B]">
                            {sec.code}. {sec.title}
                          </h4>
                          <p className="text-[11px] text-slate-500">
                            {answeredInSec === 0
                              ? 'Selected — all optional questions left unanswered'
                              : `${answeredInSec} of ${sec.questions.length} optional questions answered`}
                          </p>
                        </div>
                        <button
                          type="button"
                          onClick={() => setActiveStepId(sec.id)}
                          className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-[#F8FAF7] px-2.5 py-1 text-xs font-semibold text-[#166534] hover:bg-[#DCFCE7] cursor-pointer"
                        >
                          <Pencil className="h-3 w-3" />
                          <span>Edit</span>
                        </button>
                      </div>

                      <dl className="space-y-2 text-xs">
                        {sec.questions.map((q) => {
                          const val = answers[q.id];
                          const isAnswered = isQuestionAnswered(q, val);
                          const displayVal = Array.isArray(val)
                            ? val.join(', ')
                            : typeof val === 'string' && val.trim()
                            ? val.trim()
                            : 'Left unanswered';

                          return (
                            <div key={q.id} className="flex items-start justify-between gap-3">
                              <dt className="text-slate-500">{q.title}</dt>
                              <dd
                                className={`text-right ${
                                  isAnswered
                                    ? 'font-semibold text-[#1E293B]'
                                    : 'italic text-slate-400'
                                }`}
                              >
                                {displayVal}
                              </dd>
                            </div>
                          );
                        })}
                      </dl>
                    </div>
                  );
                })}
              </div>
            ) : (
              /* No-Symptoms Confirmation Card */
              <div className="rounded-2xl bg-white p-5 border border-emerald-200 shadow-sm space-y-3">
                <div className="flex items-start gap-3">
                  <ShieldCheck className="h-5 w-5 text-[#166534] shrink-0 mt-0.5" />
                  <div>
                    <h4 className="text-sm font-bold text-[#1E293B]">
                      No Symptom Categories Selected
                    </h4>
                    <p className="text-xs text-slate-500 mt-1">
                      You have not selected any symptom categories. Confirm below if you want to save a
                      &ldquo;No Symptoms Reported&rdquo; record, or click &ldquo;Modify Selected Categories&rdquo; above to pick symptoms.
                    </p>
                  </div>
                </div>

                <label className="flex items-center gap-3 rounded-xl bg-[#F8FAF7] border border-slate-200 px-4 py-3 text-xs font-semibold text-[#1E293B] cursor-pointer hover:border-emerald-300">
                  <input
                    type="checkbox"
                    checked={noSymptomsConfirmed}
                    onChange={(e) => setNoSymptomsConfirmed(e.target.checked)}
                    className="h-4 w-4 rounded accent-[#166534]"
                  />
                  <span>
                    I confirm that I am not currently experiencing any of the listed symptoms and wish to save a no-symptoms assessment.
                  </span>
                </label>
              </div>
            )}

            {/* Explicitly Show Unselected Categories (Zero Fabricated Answers) */}
            {unselectedSections.length > 0 && selectedSections.length > 0 && (
              <div className="rounded-2xl bg-[#F8FAF7] p-4 border border-slate-200/80">
                <p className="text-[11px] font-bold uppercase tracking-wider text-slate-500 mb-2">
                  Unselected Categories (Not Saved as Symptoms)
                </p>
                <div className="flex flex-wrap gap-2">
                  {unselectedSections.map((sec) => (
                    <span
                      key={sec.id}
                      className="rounded-full bg-white border border-slate-200 px-3 py-1 text-xs text-slate-500"
                    >
                      {sec.code}. {sec.title.replace(' Assessment', '')} — Not selected
                    </span>
                  ))}
                </div>
              </div>
            )}

            {/* Optional Additional Notes */}
            <div className="rounded-2xl bg-white p-5 border border-slate-200/70 shadow-sm">
              <label htmlFor="wellness-notes" className="block text-sm font-bold text-[#1E293B]">
                Additional Context (Optional)
              </label>
              <p className="text-xs text-slate-500 mt-0.5 mb-3">
                Add any sleep schedule, hydration, workout intensity, or lifestyle notes.
              </p>
              <textarea
                id="wellness-notes"
                rows={3}
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                placeholder="Example: Started morning workouts 4 days a week..."
                className="w-full rounded-xl border border-slate-200 bg-[#F8FAF7] px-3.5 py-2.5 text-sm text-[#1E293B] focus:border-[#166534] focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#DCFCE7]"
              />
            </div>
          </div>
        )}

        {/* Footer Navigation & Submit Controls */}
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pt-1">
          <p className="inline-flex items-center gap-1.5 text-xs text-slate-500">
            <Info className="h-3.5 w-3.5 text-[#10B981] shrink-0" />
            Condition-based wellness check-in saved to your account — not a medical diagnosis.
          </p>

          <div className="flex flex-wrap items-center justify-end gap-2.5">
            <button
              type="button"
              onClick={handleReset}
              disabled={isSubmitting}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-xs font-semibold text-slate-600 hover:bg-slate-50 disabled:opacity-50 transition-colors cursor-pointer"
            >
              <RotateCcw className="h-4 w-4" />
              Clear Form
            </button>

            {currentStepPos > 0 && (
              <button
                type="button"
                onClick={handlePrevStep}
                disabled={isSubmitting}
                className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-xs font-semibold text-[#1E293B] hover:bg-[#F8FAF7] cursor-pointer"
              >
                <ArrowLeft className="h-4 w-4" />
                Back
              </button>
            )}

            {activeStepId !== 'review' ? (
              <button
                type="button"
                onClick={handleNextStep}
                className="inline-flex items-center gap-2 rounded-xl bg-[#166534] px-5 py-2.5 text-xs font-semibold text-white shadow-sm hover:bg-[#14532D] transition-colors cursor-pointer"
              >
                <span>
                  {activeStepId === 'select' && selectedCategories.length === 0
                    ? 'Review & Confirm No Symptoms'
                    : currentStepPos === stepOrder.length - 2
                    ? 'Review Answers'
                    : 'Continue'}
                </span>
                <ArrowRight className="h-4 w-4" />
              </button>
            ) : (
              <button
                type="submit"
                disabled={
                  isSubmitting ||
                  (selectedCategories.length === 0 && !noSymptomsConfirmed)
                }
                className="inline-flex items-center gap-2 rounded-xl bg-[#166534] px-6 py-2.5 text-xs font-semibold text-white shadow-sm hover:bg-[#14532D] disabled:opacity-60 transition-colors cursor-pointer"
              >
                {isSubmitting ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    <span>Saving Assessment...</span>
                  </>
                ) : (
                  <>
                    <CheckCircle2 className="h-4 w-4" />
                    <span>
                      {selectedCategories.length === 0
                        ? 'Submit No-Symptoms Assessment'
                        : 'Submit Assessment'}
                    </span>
                  </>
                )}
              </button>
            )}
          </div>
        </div>
      </form>

      {/* Assessment History Section */}
      <AssessmentHistory
        assessments={assessments}
        isLoading={isLoadingHistory}
        error={historyError}
        onRefresh={loadHistory}
        onDelete={handleDeleteAssessment}
      />
    </div>
  );
}
