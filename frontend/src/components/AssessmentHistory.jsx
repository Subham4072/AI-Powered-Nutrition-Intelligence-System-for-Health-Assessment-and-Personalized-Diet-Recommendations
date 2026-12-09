import React, { useState } from 'react';
import {
  History,
  Calendar,
  Clock,
  Eye,
  RefreshCw,
  FileText,
  AlertCircle,
  Database,
  User,
  HeartPulse,
  Trash2,
  Loader2,
} from 'lucide-react';
import Modal from './Modal';
import { SYMPTOM_SECTIONS } from '../data/mockData';
import { symptomAssessmentAPI } from '../services/api';

const SECTION_STORAGE_KEYS = {
  fatigue: 'fatigue_responses',
  hair_loss: 'hair_loss_responses',
  skin_condition: 'skin_condition_responses',
  muscle_weakness: 'muscle_weakness_responses',
  mood: 'mood_responses',
  other_symptoms: 'other_symptoms',
};

const ELEVATED_RESPONSES = new Set([
  'Sometimes',
  'Frequently',
  'Always',
  '1–4 weeks',
  '1–3 months',
  'More than 3 months',
]);

function formatDateTime(isoString) {
  if (!isoString) return 'Unknown date';
  try {
    const date = new Date(isoString);
    return new Intl.DateTimeFormat('en-US', {
      month: 'short',
      day: 'numeric',
      year: 'numeric',
      hour: 'numeric',
      minute: '2-digit',
      hour12: true,
    }).format(date);
  } catch {
    return isoString;
  }
}

function formatAssessmentDate(dateString, fallbackIso) {
  if (dateString) {
    try {
      const parsed = new Date(`${dateString}T00:00:00`);
      if (!Number.isNaN(parsed.getTime())) {
        return new Intl.DateTimeFormat('en-US', {
          month: 'short',
          day: 'numeric',
          year: 'numeric',
        }).format(parsed);
      }
    } catch {
      return dateString;
    }
  }
  return formatDateTime(fallbackIso);
}

function getSectionEntries(assessment, section) {
  const storageKey = SECTION_STORAGE_KEYS[section.id];
  const categoryDict =
    storageKey && assessment?.[storageKey] && typeof assessment[storageKey] === 'object'
      ? assessment[storageKey]
      : {};

  const entries = [];
  const usedIds = new Set();

  section.questions.forEach((question) => {
    let rawVal = categoryDict[question.id];
    if (rawVal === undefined && section.id === 'other_symptoms') {
      if (question.id === 'other_selected') rawVal = categoryDict.selected;
      if (question.id === 'other_custom_text') rawVal = categoryDict.other_text;
    }
    if (rawVal !== undefined && rawVal !== null && rawVal !== '') {
      const displayVal = Array.isArray(rawVal) ? rawVal.join(', ') : String(rawVal);
      if (displayVal.trim()) {
        entries.push({
          id: question.id,
          title: question.title,
          question: question.question,
          response: displayVal,
          tags: question.tags || [],
        });
        usedIds.add(question.id);
      }
    }
  });

  // Fallback to flat symptoms list entries belonging to this category (legacy compatibility)
  const flatSymptoms = Array.isArray(assessment?.symptoms) ? assessment.symptoms : [];
  flatSymptoms.forEach((item) => {
    const itemCat = item?.category;
    const matchesSection =
      itemCat === section.id ||
      (!itemCat && section.questions.some((q) => q.id === item?.id || q.title === item?.title));

    if (matchesSection && !usedIds.has(item.id) && item?.response) {
      const displayVal = Array.isArray(item.response)
        ? item.response.join(', ')
        : String(item.response);
      if (displayVal.trim()) {
        entries.push({
          id: item.id || item.title,
          title: item.title || item.id,
          question: item.question || '',
          response: displayVal,
          tags: item.tags || [],
        });
        if (item.id) usedIds.add(item.id);
      }
    }
  });

  return entries;
}

function buildCategorySummaries(assessment) {
  const hasExplicitSelected = Array.isArray(assessment?.selected_categories);
  const selectedSet = hasExplicitSelected ? new Set(assessment.selected_categories) : null;

  return SYMPTOM_SECTIONS.map((section) => {
    const entries = getSectionEntries(assessment, section);
    const elevatedCount = entries.filter((entry) => ELEVATED_RESPONSES.has(entry.response)).length;
    const isSelected = selectedSet ? selectedSet.has(section.id) : entries.length > 0;
    return {
      section,
      entries,
      totalCount: entries.length,
      elevatedCount,
      isSelected,
    };
  }).filter((item) => item.isSelected || item.totalCount > 0);
}

export default function AssessmentHistory({
  assessments = [],
  isLoading = false,
  error = null,
  onRefresh,
  onDelete,
}) {
  const [selectedAssessment, setSelectedAssessment] = useState(null);
  const [isLoadingDetail, setIsLoadingDetail] = useState(false);
  const [detailError, setDetailError] = useState(null);
  const [deletingId, setDeletingId] = useState(null);

  const handleOpenDetails = async (assessment) => {
    setSelectedAssessment(assessment);
    setDetailError(null);
    if (!assessment?.id) return;

    setIsLoadingDetail(true);
    try {
      const res = await symptomAssessmentAPI.getById(assessment.id);
      if (res?.data) {
        setSelectedAssessment(res.data);
      }
    } catch (err) {
      setDetailError(err.message || 'Could not refresh assessment details from backend.');
    } finally {
      setIsLoadingDetail(false);
    }
  };

  const handleDelete = async (id, e) => {
    if (e) e.stopPropagation();
    if (!onDelete) return;

    setDeletingId(id);
    try {
      await onDelete(id);
      if (selectedAssessment?.id === id) {
        setSelectedAssessment(null);
      }
    } finally {
      setDeletingId(null);
    }
  };

  return (
    <section className="space-y-4" aria-label="Assessment History">
      {/* Header Bar */}
      <div className="card-floating rounded-3xl p-5 border border-[#176B38]/10 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl bg-[#DDF5D9] text-[#176B38] border border-[#176B38]/15">
            <History className="h-5 w-5" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h3 className="text-base font-extrabold text-[#202B25] font-display">Assessment History</h3>
              <span className="inline-flex items-center gap-1 rounded-full bg-[#EAF2DF] border border-[#176B38]/15 px-2.5 py-0.5 text-[11px] font-bold text-[#176B38]">
                <Database className="h-3 w-3 text-[#176B38]" />
                Supabase
              </span>
            </div>
            <p className="text-xs text-[#617268] mt-0.5">
              Previously submitted symptom assessment records linked to your account
            </p>
          </div>
        </div>

        <button
          type="button"
          onClick={onRefresh}
          disabled={isLoading}
          className="inline-flex items-center justify-center gap-2 rounded-2xl border border-[#176B38]/20 bg-white/80 px-4 py-2 text-xs font-bold text-[#176B38] hover:bg-[#DDF5D9]/60 disabled:opacity-50 transition-all shrink-0 shadow-xs"
          aria-label="Refresh assessment history"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${isLoading ? 'animate-spin text-[#176B38]' : ''}`} />
          <span>Refresh</span>
        </button>
      </div>

      {/* Loading State */}
      {isLoading && (
        <div className="card-floating rounded-3xl p-8 text-center border border-[#176B38]/10">
          <div className="inline-flex items-center justify-center h-12 w-12 rounded-2xl bg-[#DDF5D9] text-[#176B38] mb-3">
            <RefreshCw className="h-6 w-6 animate-spin" />
          </div>
          <p className="text-sm font-bold text-[#202B25] font-display">
            Loading your previous assessments...
          </p>
        </div>
      )}

      {/* Error State */}
      {!isLoading && error && (
        <div className="rounded-3xl bg-rose-50/80 border border-rose-200/80 p-5 text-rose-900 shadow-sm backdrop-blur-sm">
          <div className="flex items-start gap-3">
            <AlertCircle className="h-5 w-5 text-rose-600 shrink-0 mt-0.5" />
            <div className="flex-1 min-w-0">
              <h4 className="text-sm font-bold text-rose-900">
                Supabase Error: Failed to fetch assessment history
              </h4>
              <p className="text-xs text-rose-700 mt-1 leading-relaxed">
                {error.message ||
                  'An error occurred while fetching records from Supabase. Check browser console or network tab for details.'}
              </p>
              {error.code && (
                <p className="text-[11px] font-mono text-rose-600 mt-1">
                  Code: {error.code} {error.details ? `— ${error.details}` : ''}
                </p>
              )}
              <button
                type="button"
                onClick={onRefresh}
                className="mt-3 inline-flex items-center gap-1.5 rounded-xl bg-white border border-rose-300 px-3 py-1.5 text-xs font-semibold text-rose-800 hover:bg-rose-100 transition-colors"
              >
                <RefreshCw className="h-3 w-3" />
                Retry Fetch
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Empty State */}
      {!isLoading && !error && assessments.length === 0 && (
        <div className="card-floating rounded-3xl p-8 text-center border border-[#176B38]/10">
          <div className="inline-flex items-center justify-center h-14 w-14 rounded-3xl bg-[#FAF8F0] border border-[#176B38]/15 text-[#617268] mb-3">
            <FileText className="h-7 w-7 text-[#176B38]" />
          </div>
          <h4 className="text-base font-extrabold text-[#202B25] font-display">
            No assessment history available.
          </h4>
          <p className="text-xs text-[#617268] mt-1 max-w-md mx-auto leading-relaxed">
            Fill out the questionnaire above and click &ldquo;Submit Assessment&rdquo; to store your first record.
          </p>
        </div>
      )}

      {/* Assessment List */}
      {!isLoading && !error && assessments.length > 0 && (
        <div className="space-y-3.5">
          {assessments.map((assessment, index) => {
            const symptomsList = Array.isArray(assessment.symptoms) ? assessment.symptoms : [];
            const categorySummaries = buildCategorySummaries(assessment);
            const notes = assessment.additional_notes || '';
            const isDeleting = deletingId === assessment.id;
            const isLatest = index === 0;

            return (
              <div
                key={assessment.id || index}
                className="card-floating rounded-3xl p-5 border border-[#176B38]/10 group transition-all"
              >
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-3 border-b border-[#176B38]/10">
                  <div className="flex items-center gap-2.5 flex-wrap">
                    <span
                      className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-[11px] font-bold border ${
                        isLatest
                          ? 'bg-[#176B38] text-white border-[#176B38]'
                          : 'bg-[#FAF8F0] text-[#4D5E54] border-[#176B38]/15'
                      }`}
                    >
                      {isLatest ? 'Latest' : 'Previous'}
                    </span>
                    <span className="inline-flex items-center gap-1.5 rounded-full bg-[#DDF5D9]/90 border border-[#176B38]/15 px-3 py-1 text-xs font-bold text-[#176B38]">
                      <Calendar className="h-3.5 w-3.5" />
                      {formatAssessmentDate(assessment.assessment_date, assessment.created_at)}
                    </span>
                    <span className="inline-flex items-center gap-1 text-[11px] font-medium text-[#617268]">
                      <Clock className="h-3 w-3" />
                      {formatDateTime(assessment.created_at)}
                    </span>
                    <span className="rounded-full bg-[#FAF8F0] border border-[#176B38]/10 px-2.5 py-0.5 text-[11px] font-semibold text-[#4D5E54]">
                      User: {assessment.user_name || 'Member'}
                    </span>
                  </div>

                  <div className="flex items-center gap-2 shrink-0 self-start sm:self-auto">
                    <button
                      type="button"
                      onClick={() => handleOpenDetails(assessment)}
                      className="inline-flex items-center gap-1.5 rounded-2xl bg-[#FAF8F0] border border-[#176B38]/15 px-3.5 py-1.5 text-xs font-bold text-[#176B38] hover:bg-[#DDF5D9]/70 transition-all shadow-2xs"
                    >
                      <Eye className="h-3.5 w-3.5" />
                      <span>View Details</span>
                    </button>
                    <button
                      type="button"
                      onClick={(e) => handleDelete(assessment.id, e)}
                      disabled={isDeleting}
                      className="inline-flex items-center gap-1.5 rounded-2xl bg-white border border-rose-200 px-3.5 py-1.5 text-xs font-semibold text-rose-600 hover:bg-rose-50 hover:border-rose-300 disabled:opacity-50 transition-colors"
                      title="Delete assessment from dashboard and Supabase"
                      aria-label="Delete assessment record"
                    >
                      {isDeleting ? (
                        <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      ) : (
                        <Trash2 className="h-3.5 w-3.5" />
                      )}
                      <span>Delete</span>
                    </button>
                  </div>
                </div>

                {/* Categorized Summary Pills */}
                <div className="mt-3.5">
                  <p className="text-[11px] font-bold uppercase tracking-wider text-[#617268] mb-2">
                    {assessment.no_symptoms_reported
                      ? 'Check-In Status:'
                      : `Selected Categories (${categorySummaries.length}) & Responses (${symptomsList.length}):`}
                  </p>
                  {assessment.no_symptoms_reported ? (
                    <div className="inline-flex items-center gap-2 rounded-xl bg-[#DDF5D9]/70 border border-[#176B38]/15 px-3 py-1.5 text-xs font-semibold text-[#176B38]">
                      No Symptoms Reported (Confirmed healthy check-in)
                    </div>
                  ) : categorySummaries.length > 0 ? (
                    <div className="flex flex-wrap gap-2">
                      {categorySummaries.map(({ section, totalCount, elevatedCount }) => (
                        <div
                          key={section.id}
                          className="inline-flex items-center gap-1.5 rounded-xl bg-[#FAF8F0] border border-[#176B38]/10 px-3 py-1.5 text-xs"
                        >
                          <span className="font-bold text-[#176B38]">{section.code}.</span>
                          <span className="font-bold text-[#202B25]">
                            {section.title.replace(' Assessment', '')}:
                          </span>
                          <span className="text-[#4D5E54] font-semibold">
                            {totalCount === 0
                              ? 'Selected (questions unanswered)'
                              : elevatedCount > 0
                              ? `${elevatedCount} frequent/moderate`
                              : `${totalCount} answered`}
                          </span>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div className="flex flex-wrap gap-2">
                      {symptomsList.map((item) => (
                        <div
                          key={item.id || item.title}
                          className="inline-flex items-center gap-1.5 rounded-xl bg-[#FAF8F0] border border-[#176B38]/10 px-3 py-1 text-xs"
                        >
                          <span className="font-bold text-[#202B25]">{item.title}:</span>
                          <span className="font-bold text-[#176B38]">{item.response}</span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {/* Additional Notes preview */}
                {notes && (
                  <div className="mt-3 pt-2.5 border-t border-[#176B38]/10">
                    <p className="text-xs text-[#617268] line-clamp-2">
                      <strong className="text-[#202B25]">Notes:</strong> {notes}
                    </p>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}

      {/* Details Modal */}
      {selectedAssessment && (
        <Modal
          isOpen={Boolean(selectedAssessment)}
          onClose={() => setSelectedAssessment(null)}
          title="Symptom Assessment Details"
          subtitle={`Submitted on ${formatDateTime(selectedAssessment.created_at)}`}
          maxWidth="max-w-2xl"
        >
          <div className="space-y-5">
            {/* User Profile Snapshot Card */}
            <div className="rounded-2xl bg-[#FAF8F0]/80 p-4 border border-[#176B38]/15">
              <div className="flex items-center gap-2 mb-2">
                <User className="h-4 w-4 text-[#176B38]" />
                <h4 className="text-xs font-bold uppercase tracking-wider text-[#176B38]">
                  Associated Profile Snapshot
                </h4>
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 text-xs mt-2">
                <div>
                  <span className="text-[#617268]">Name</span>
                  <p className="font-bold text-[#202B25]">{selectedAssessment.user_name || 'Member'}</p>
                </div>
                <div>
                  <span className="text-[#617268]">Age / Gender</span>
                  <p className="font-bold text-[#202B25]">
                    {selectedAssessment.user_age ? `${selectedAssessment.user_age} yrs` : '—'} / {selectedAssessment.user_gender || '—'}
                  </p>
                </div>
                <div>
                  <span className="text-[#617268]">Height / Weight</span>
                  <p className="font-bold text-[#202B25]">
                    {selectedAssessment.user_height ? `${selectedAssessment.user_height} cm` : '—'} / {selectedAssessment.user_weight ? `${selectedAssessment.user_weight} kg` : '—'}
                  </p>
                </div>
              </div>

              {selectedAssessment.user_profile?.goal && (
                <div className="mt-2.5 pt-2 border-t border-[#176B38]/10 text-xs">
                  <span className="text-[#617268]">Health Goal: </span>
                  <span className="font-semibold text-[#202B25]">
                    {selectedAssessment.user_profile.goal}
                  </span>
                </div>
              )}
            </div>

            {/* Complete Categorized Symptoms Breakdown */}
            <div>
              <div className="flex items-center justify-between gap-2 mb-3">
                <div className="flex items-center gap-2">
                  <HeartPulse className="h-4 w-4 text-[#176B38]" />
                  <h4 className="text-xs font-bold uppercase tracking-wider text-[#202B25]">
                    Categorized Responses ({Array.isArray(selectedAssessment.symptoms) ? selectedAssessment.symptoms.length : 0})
                  </h4>
                </div>
                {isLoadingDetail && (
                  <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold text-[#176B38]">
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    Syncing record...
                  </span>
                )}
              </div>

              {detailError && (
                <div className="mb-3 rounded-xl bg-amber-50 border border-amber-200 px-3 py-2 text-xs text-amber-800">
                  {detailError}
                </div>
              )}

              <div className="space-y-3 max-h-80 overflow-y-auto pr-1">
                {(() => {
                  if (selectedAssessment.no_symptoms_reported) {
                    return (
                      <div className="rounded-2xl bg-[#DDF5D9]/60 border border-[#176B38]/15 p-4 text-xs text-[#176B38] font-medium">
                        No symptom categories were selected — user confirmed having no current symptoms at the time of submission.
                      </div>
                    );
                  }

                  const grouped = buildCategorySummaries(selectedAssessment);
                  const selectedIds = new Set(grouped.map((g) => g.section.id));
                  const unselected = SYMPTOM_SECTIONS.filter((sec) => !selectedIds.has(sec.id));

                  if (grouped.length > 0) {
                    return (
                      <>
                        {grouped.map(({ section, entries }) => {
                          const answeredMap = new Map(entries.map((e) => [e.id, e]));
                          return (
                            <div
                              key={section.id}
                              className="rounded-2xl bg-[#FAF8F0]/60 border border-[#176B38]/10 p-3.5 space-y-2"
                            >
                              <div className="flex items-center justify-between gap-2 pb-1.5 border-b border-[#176B38]/10">
                                <span className="text-xs font-extrabold text-[#176B38]">
                                  {section.code}. {section.title}
                                </span>
                                <span className="text-[11px] font-semibold text-[#617268]">
                                  {entries.length === 0
                                    ? 'Selected (questions left unanswered)'
                                    : `${entries.length} of ${section.questions.length} answered`}
                                </span>
                              </div>
                              <div className="space-y-2">
                                {section.questions.map((question, idx) => {
                                  const answered = answeredMap.get(question.id);
                                  return (
                                    <div
                                      key={question.id || idx}
                                      className="rounded-xl bg-white border border-[#176B38]/10 px-3 py-2 flex flex-col sm:flex-row sm:items-center justify-between gap-2"
                                    >
                                      <div className="min-w-0">
                                        <span className="text-xs font-bold text-[#202B25] block">
                                          {question.title}
                                        </span>
                                        {question.question && (
                                          <p className="text-[11px] text-[#617268] mt-0.5">
                                            {question.question}
                                          </p>
                                        )}
                                      </div>
                                      {answered ? (
                                        <span className="inline-flex items-center justify-center rounded-xl bg-[#DDF5D9] px-3 py-1 text-xs font-bold text-[#176B38] shrink-0 self-start sm:self-auto border border-[#176B38]/15">
                                          {answered.response}
                                        </span>
                                      ) : (
                                        <span className="inline-flex items-center justify-center rounded-xl bg-slate-50 px-3 py-1 text-[11px] italic text-slate-400 shrink-0 self-start sm:self-auto border border-slate-200/70">
                                          Left unanswered
                                        </span>
                                      )}
                                    </div>
                                  );
                                })}
                              </div>
                            </div>
                          );
                        })}

                        {unselected.length > 0 && (
                          <div className="rounded-2xl bg-[#FAF8F0]/50 border border-[#176B38]/10 p-3">
                            <p className="text-[11px] font-bold uppercase tracking-wider text-[#617268] mb-2">
                              Unselected Categories (Not Reported)
                            </p>
                            <div className="flex flex-wrap gap-1.5">
                              {unselected.map((sec) => (
                                <span
                                  key={sec.id}
                                  className="rounded-full bg-white border border-slate-200 px-2.5 py-0.5 text-[11px] text-slate-500"
                                >
                                  {sec.code}. {sec.title.replace(' Assessment', '')} — Not selected
                                </span>
                              ))}
                            </div>
                          </div>
                        )}
                      </>
                    );
                  }

                  return (
                    Array.isArray(selectedAssessment.symptoms) &&
                    selectedAssessment.symptoms.map((symptom, idx) => (
                      <div
                        key={symptom.id || idx}
                        className="rounded-2xl bg-white border border-[#176B38]/10 p-3 flex flex-col sm:flex-row sm:items-center justify-between gap-2 shadow-2xs"
                      >
                        <div>
                          <span className="text-xs font-bold text-[#202B25]">{symptom.title}</span>
                          {symptom.question && (
                            <p className="text-[11px] text-[#617268] mt-0.5 line-clamp-1">
                              {symptom.question}
                            </p>
                          )}
                        </div>

                        <span className="inline-flex items-center justify-center rounded-xl bg-[#DDF5D9] px-3 py-1 text-xs font-bold text-[#176B38] shrink-0 self-start sm:self-auto border border-[#176B38]/15">
                          {symptom.response}
                        </span>
                      </div>
                    ))
                  );
                })()}
              </div>
            </div>

            {/* Additional Notes */}
            <div>
              <h4 className="text-xs font-bold uppercase tracking-wider text-[#202B25] mb-1.5">
                Additional User Notes
              </h4>
              <div className="rounded-2xl bg-[#FAF8F0] border border-[#176B38]/15 p-3 text-xs text-[#4D5E54] leading-relaxed min-h-[50px]">
                {selectedAssessment.additional_notes || (
                  <span className="text-[#617268] italic">No additional notes provided.</span>
                )}
              </div>
            </div>

            {/* Modal Actions Footer */}
            <div className="flex flex-wrap items-center justify-between gap-3 pt-3 border-t border-[#176B38]/10">
              <span className="text-[11px] text-[#617268]">
                ID: {selectedAssessment.id}
              </span>
              <button
                type="button"
                onClick={() => handleDelete(selectedAssessment.id)}
                disabled={deletingId === selectedAssessment.id}
                className="inline-flex items-center gap-1.5 rounded-2xl border border-rose-200 bg-rose-50/80 px-4 py-2 text-xs font-bold text-rose-700 hover:bg-rose-100 disabled:opacity-50 transition-colors"
              >
                {deletingId === selectedAssessment.id ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <Trash2 className="h-3.5 w-3.5" />
                )}
                <span>Delete Assessment</span>
              </button>
            </div>
          </div>
        </Modal>
      )}
    </section>
  );
}
