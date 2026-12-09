import React, { useState, useEffect, useCallback, useRef, useMemo } from 'react';
import {
  FileUp,
  AlertCircle,
  CheckCircle2,
  FlaskConical,
  FileText,
  UploadCloud,
  Loader2,
  Trash2,
  Eye,
  ExternalLink,
  RefreshCw,
  X,
  FileCheck,
  Sparkles,
  Calendar,
  Pencil,
  Info,
  ClipboardEdit,
  RotateCcw,
} from 'lucide-react';
import Modal from '../components/Modal';
import { useToast } from '../components/Toast';
import { useAuth } from '../context/AuthContext';
import { bloodReportsAPI } from '../services/api';
import { getLocalDateIso } from '../utils/dateUtils';
import {
  BIOMARKER_CONFIG,
  evaluateAgainstLabRange,
} from '../utils/reportExtractor';

const MAX_FILE_SIZE_MB = 10;

function createEmptyBiomarkersDraft() {
  const obj = {};
  BIOMARKER_CONFIG.forEach((cfg) => {
    obj[cfg.key] = {
      value: '',
      unit: '',
      referenceRange: '',
      extractedValue: null,
      extractedUnit: '',
      status: 'unavailable',
    };
  });
  return obj;
}

function buildDraftFromRecord(record, fallbackName) {
  const rawExtracted = record?.extracted_report_data?.biomarkers || {};
  const units = record?.units || {};
  const ranges = record?.reference_ranges || {};
  const isConfirmed = record?.processing_status === 'confirmed';

  const draft = {};
  BIOMARKER_CONFIG.forEach((cfg) => {
    const extItem = rawExtracted[cfg.key] || {};
    const displayStored = record?.display_values?.[cfg.key];
    const existingVal = isConfirmed
      ? displayStored || record?.[cfg.key]
      : extItem.value !== undefined && extItem.value !== null
      ? extItem.value
      : displayStored || record?.[cfg.key];

    const existingUnit =
      units[cfg.key] ||
      extItem.unit ||
      '';

    const existingRange =
      ranges[cfg.key] ||
      extItem.reference_range ||
      '';

    draft[cfg.key] = {
      value:
        existingVal !== null && existingVal !== undefined && existingVal !== ''
          ? String(existingVal)
          : '',
      unit: existingUnit,
      referenceRange: existingRange,
      extractedValue:
        extItem.value !== null && extItem.value !== undefined ? extItem.value : null,
      extractedUnit: extItem.unit || '',
      sourcePage: extItem.source_page || null,
      status:
        extItem.extraction_status === 'extracted'
          ? 'extracted'
          : existingVal !== null && existingVal !== undefined && existingVal !== ''
          ? 'manual'
          : 'unavailable',
    };
  });

  return {
    patient_name: record?.patient_name || fallbackName || '',
    report_date: record?.report_date || getLocalDateIso(),
    laboratory_name: record?.laboratory_name || '',
    biomarkers: draft,
  };
}

export default function BloodReports() {
  const { user, profile } = useAuth();
  const displayName = profile?.fullName || user?.full_name || user?.email || 'Member';
  const { showToast } = useToast();

  // Modal & Mode state: 'upload' | 'manual' | 'edit_review'
  const [modalOpen, setModalOpen] = useState(false);
  const [modalMode, setModalMode] = useState('upload');
  const [dragActive, setDragActive] = useState(false);
  const [selectedFile, setSelectedFile] = useState(null);
  const [filePreviewUrl, setFilePreviewUrl] = useState(null);

  // Upload & Backend OCR processing state
  const [isProcessing, setIsProcessing] = useState(false);
  const [uploadPercent, setUploadPercent] = useState(0);
  const [uploadError, setUploadError] = useState('');
  const [stagedReportId, setStagedReportId] = useState(null);
  const [stagedStoragePath, setStagedStoragePath] = useState(null);
  const [extractionMethod, setExtractionMethod] = useState(null);

  // Review / Manual structured input form
  const [reviewForm, setReviewForm] = useState(null);
  const [fieldErrors, setFieldErrors] = useState({});
  const [userConfirmed, setUserConfirmed] = useState(false);
  const [isSaving, setIsSaving] = useState(false);

  // Supabase report history state
  const [savedReports, setSavedReports] = useState([]);
  const [isLoadingHistory, setIsLoadingHistory] = useState(true);
  const [historyError, setHistoryError] = useState(null);
  const [selectedHistoryReport, setSelectedHistoryReport] = useState(null);
  const [deletingReportId, setDeletingReportId] = useState(null);

  const fileInputRef = useRef(null);
  const uploadAbortRef = useRef(null);

  const loadReports = useCallback(async () => {
    setIsLoadingHistory(true);
    setHistoryError(null);
    try {
      const response = await bloodReportsAPI.list();
      setSavedReports(response.data || []);
    } catch (err) {
      setHistoryError(err);
    } finally {
      setIsLoadingHistory(false);
    }
  }, []);

  useEffect(() => {
    loadReports();
  }, [loadReports]);

  useEffect(() => {
    return () => {
      if (filePreviewUrl) URL.revokeObjectURL(filePreviewUrl);
    };
  }, [filePreviewUrl]);

  const resetModalState = () => {
    if (uploadAbortRef.current) {
      uploadAbortRef.current.abort();
      uploadAbortRef.current = null;
    }
    if (filePreviewUrl) URL.revokeObjectURL(filePreviewUrl);
    setSelectedFile(null);
    setFilePreviewUrl(null);
    setIsProcessing(false);
    setUploadPercent(0);
    setUploadError('');
    setStagedReportId(null);
    setStagedStoragePath(null);
    setExtractionMethod(null);
    setReviewForm(null);
    setFieldErrors({});
    setUserConfirmed(false);
    if (fileInputRef.current) fileInputRef.current.value = '';
  };

  const openUploadModal = () => {
    resetModalState();
    setModalMode('upload');
    setModalOpen(true);
  };

  const openManualModal = () => {
    resetModalState();
    setModalMode('manual');
    setReviewForm({
      patient_name: displayName,
      report_date: getLocalDateIso(),
      laboratory_name: '',
      biomarkers: createEmptyBiomarkersDraft(),
    });
    setModalOpen(true);
  };

  const openExistingReviewModal = (report) => {
    resetModalState();
    setModalMode('edit_review');
    setStagedReportId(report.id);
    setStagedStoragePath(report.storage_path || report.original_file_path || null);
    setExtractionMethod(report.extracted_report_data?.extraction_method || null);
    setReviewForm(buildDraftFromRecord(report, displayName));
    setUserConfirmed(false);
    setModalOpen(true);
  };

  const handleDrag = (e) => {
    e.preventDefault();
    e.stopPropagation();
    if (e.type === 'dragenter' || e.type === 'dragover') {
      setDragActive(true);
    } else if (e.type === 'dragleave') {
      setDragActive(false);
    }
  };

  const handleDrop = (e) => {
    e.preventDefault();
    e.stopPropagation();
    setDragActive(false);
    const file = e.dataTransfer.files?.[0];
    if (file) handleFileSelection(file);
  };

  const handleFileChange = (e) => {
    const file = e.target.files?.[0];
    if (file) handleFileSelection(file);
  };

  const handleFileSelection = (file) => {
    const lowerName = (file.name || '').toLowerCase();
    const hasAllowedExt = /\.(pdf|png|jpe?g)$/i.test(lowerName);
    const isPdf = file.type === 'application/pdf' || lowerName.endsWith('.pdf');
    const isImage = file.type.startsWith('image/') || /\.(png|jpe?g)$/i.test(lowerName);

    if (!hasAllowedExt || (!isPdf && !isImage)) {
      showToast({
        title: 'Unsupported File Format',
        message: 'Please select a valid .pdf, .png, .jpg, or .jpeg lab report.',
        type: 'warning',
      });
      return;
    }

    if (file.size === 0) {
      showToast({
        title: 'Empty File',
        message: 'The selected file is 0 bytes and cannot be processed.',
        type: 'warning',
      });
      return;
    }

    const sizeMb = file.size / (1024 * 1024);
    if (sizeMb > MAX_FILE_SIZE_MB) {
      showToast({
        title: 'File Too Large',
        message: `File size is ${sizeMb.toFixed(1)} MB. Maximum allowed size is ${MAX_FILE_SIZE_MB} MB.`,
        type: 'warning',
      });
      return;
    }

    if (filePreviewUrl) URL.revokeObjectURL(filePreviewUrl);
    const previewUrl = isImage ? URL.createObjectURL(file) : null;

    setSelectedFile(file);
    setFilePreviewUrl(previewUrl);
    setUploadError('');
    setReviewForm(null);
    setStagedReportId(null);
    setStagedStoragePath(null);
  };

  const handleCancelUpload = () => {
    if (uploadAbortRef.current) {
      uploadAbortRef.current.abort();
      uploadAbortRef.current = null;
    }
    setIsProcessing(false);
    setUploadPercent(0);
    setUploadError('Upload cancelled. You can retry or select another file.');
  };

  // Upload file to FastAPI backend -> backend validates PDF/image, runs text/OCR extraction & stages private file
  const handleUploadAndProcess = async () => {
    if (!selectedFile) return;

    const controller = new AbortController();
    uploadAbortRef.current = controller;
    setIsProcessing(true);
    setUploadPercent(5);
    setUploadError('');

    try {
      const response = await bloodReportsAPI.uploadFile(selectedFile, {
        signal: controller.signal,
        onProgress: (pct) => {
          // 5..75 for file transfer; remaining 25 waits for server PDF/OCR extraction
          setUploadPercent(Math.min(80, Math.max(10, Math.round(pct * 0.8))));
        },
      });

      setUploadPercent(100);
      const data = response.data || {};
      const extracted = data.extracted || {};
      const markers = extracted.biomarkers || {};
      const method = data.extraction_method || 'pdf_text';

      const draftBiomarkers = {};
      let foundCount = 0;

      BIOMARKER_CONFIG.forEach((cfg) => {
        const item = markers[cfg.key] || {};
        const hasVal = item.value !== null && item.value !== undefined && item.value !== '';
        if (hasVal) foundCount += 1;

        draftBiomarkers[cfg.key] = {
          value: hasVal ? String(item.value) : '',
          unit: item.unit || '',
          referenceRange: item.reference_range || '',
          extractedValue: hasVal ? item.value : null,
          extractedUnit: item.unit || '',
          sourcePage: item.source_page || null,
          status: item.extraction_status === 'extracted' ? 'extracted' : 'unavailable',
        };
      });

      setStagedReportId(data.report_id || null);
      setStagedStoragePath(data.storage_path || data.file_path || null);
      setExtractionMethod(method);
      setReviewForm({
        patient_name: extracted.patient_name || displayName,
        report_date: extracted.report_date || getLocalDateIso(),
        laboratory_name: extracted.laboratory_name || '',
        biomarkers: draftBiomarkers,
      });
      setUserConfirmed(false);
      setFieldErrors({});

      showToast({
        title: 'Document Processed',
        message: `Extracted ${foundCount} of 5 target biomarkers (${
          method === 'pdf_text'
            ? 'Direct PDF Text'
            : method === 'pdf_ocr'
            ? 'Scanned PDF OCR'
            : 'Image OCR'
        }). Please verify every value below before confirming.`,
        type: 'success',
      });

      await loadReports();
    } catch (err) {
      if (err?.name === 'AbortError') {
        return;
      }
      const msg = err.message || 'Failed to process uploaded report on backend.';
      setUploadError(msg);
      showToast({
        title: 'Upload / Processing Failed',
        message: msg,
        type: 'error',
      });
    } finally {
      uploadAbortRef.current = null;
      setIsProcessing(false);
    }
  };

  const handleBiomarkerFieldChange = (key, field, newValue) => {
    setReviewForm((prev) => {
      if (!prev) return prev;
      const cur = prev.biomarkers[key];
      const next = { ...cur, [field]: newValue };
      // If user starts typing a value without a unit yet, leave unit ready or preserve chosen unit
      return {
        ...prev,
        biomarkers: {
          ...prev.biomarkers,
          [key]: next,
        },
      };
    });
    if (fieldErrors[key]) {
      setFieldErrors((prev) => ({ ...prev, [key]: '' }));
    }
  };

  const validateReviewForm = () => {
    if (!reviewForm) return false;
    const errs = {};
    let enteredCount = 0;

    BIOMARKER_CONFIG.forEach((cfg) => {
      const entry = reviewForm.biomarkers[cfg.key];
      const rawVal = (entry?.value || '').trim();
      if (rawVal !== '') {
        enteredCount += 1;
        const match = rawVal.match(/^(?:[<>]=?\s*)?(\d+(?:\.\d+)?)$/);
        const num = match ? parseFloat(match[1]) : NaN;
        if (!match || Number.isNaN(num) || !Number.isFinite(num) || num <= 0) {
          errs[cfg.key] = 'Enter a valid positive number or threshold (e.g. 14.5 or <148).';
        } else if (!entry.unit) {
          errs[cfg.key] = 'Select the laboratory unit for this value.';
        }
      }
    });

    if (enteredCount === 0 && !stagedStoragePath) {
      errs._form = 'Please enter at least one biomarker value.';
    }

    if (!userConfirmed) {
      errs._confirm = 'Please confirm that you have reviewed these values against your report.';
    }

    setFieldErrors(errs);
    return Object.keys(errs).length === 0;
  };

  const handleConfirmAndSave = async () => {
    if (!validateReviewForm()) {
      showToast({
        title: 'Review Incomplete',
        message: 'Fix highlighted fields and check confirmation before saving.',
        type: 'warning',
      });
      return;
    }

    setIsSaving(true);
    try {
      const b = reviewForm.biomarkers;
      const units = {};
      const reference_ranges = {};
      const display_values = {};

      BIOMARKER_CONFIG.forEach((cfg) => {
        const entry = b[cfg.key];
        const cleanVal = (entry?.value || '').trim();
        if (cleanVal !== '') {
          display_values[cfg.key] = cleanVal;
          if (entry.unit) {
            units[cfg.key] = entry.unit;
          }
        }
        if (entry?.referenceRange && entry.referenceRange.trim()) {
          reference_ranges[cfg.key] = entry.referenceRange.trim();
        }
      });

      const payload = {
        patient_name: (reviewForm.patient_name || displayName).trim(),
        report_date: reviewForm.report_date || getLocalDateIso(),
        laboratory_name: (reviewForm.laboratory_name || '').trim() || (stagedStoragePath ? 'Medical Laboratory' : 'Manual Entry'),
        hemoglobin: b.hemoglobin?.value?.trim() || null,
        vitamin_d: b.vitamin_d?.value?.trim() || null,
        vitamin_b12: b.vitamin_b12?.value?.trim() || null,
        serum_iron: b.serum_iron?.value?.trim() || null,
        calcium: b.calcium?.value?.trim() || null,
        display_values,
        units,
        reference_ranges,
        processing_status: 'confirmed',
        extraction_status: 'Confirmed',
        user_confirmed: true,
      };

      if (stagedReportId) {
        await bloodReportsAPI.update(stagedReportId, payload);
      } else {
        await bloodReportsAPI.create(payload);
      }

      showToast({
        title: 'Confirmed Report Saved',
        message: 'Your verified laboratory biomarkers have been saved to Supabase.',
        type: 'success',
      });

      resetModalState();
      setModalOpen(false);
      await loadReports();
    } catch (err) {
      showToast({
        title: 'Save Failed',
        message: err.message || 'Could not save confirmed blood report.',
        type: 'error',
      });
    } finally {
      setIsSaving(false);
    }
  };

  const handleDiscardDraft = async () => {
    if (stagedReportId && modalMode === 'upload') {
      try {
        await bloodReportsAPI.delete(stagedReportId);
        await loadReports();
      } catch {
        // Ignore cleanup failure
      }
    }
    resetModalState();
    setModalOpen(false);
  };

  const handleDeleteReport = async (report) => {
    setDeletingReportId(report.id);
    try {
      await bloodReportsAPI.delete(report.id);
      setSavedReports((prev) => prev.filter((r) => r.id !== report.id));
      if (selectedHistoryReport?.id === report.id) {
        setSelectedHistoryReport(null);
      }
      showToast({
        title: 'Report Deleted',
        message: 'Report and its stored PDF were removed.',
        type: 'success',
      });
    } catch (err) {
      showToast({
        title: 'Delete Failed',
        message: err.message || 'Could not delete report from backend.',
        type: 'error',
      });
    } finally {
      setDeletingReportId(null);
    }
  };

  const handleViewOriginalFile = async (filePath) => {
    if (!filePath) {
      showToast({
        title: 'File Not Available',
        message: 'No uploaded PDF or image is attached to this entry.',
        type: 'info',
      });
      return;
    }
    try {
      const res = await bloodReportsAPI.getFileUrl(filePath);
      const url = res.data?.signed_url || res.data?.public_url;
      if (url) {
        window.open(url, '_blank', 'noopener,noreferrer');
      } else {
        showToast({
          title: 'Signed URL Unavailable',
          message: 'Could not generate a private link for this report.',
          type: 'warning',
        });
      }
    } catch (err) {
      showToast({
        title: 'File Access Error',
        message: err.message || 'Could not access stored document.',
        type: 'error',
      });
    }
  };

  // Overview strictly shows the latest CONFIRMED report (never unverified OCR drafts)
  const latestConfirmedReport = useMemo(
    () => savedReports.find((r) => r.processing_status === 'confirmed') || null,
    [savedReports]
  );

  const pendingReviewCount = useMemo(
    () => savedReports.filter((r) => r.processing_status === 'review_required').length,
    [savedReports]
  );

  const activeBiomarkers = useMemo(() => {
    if (!latestConfirmedReport) return [];
    const units = latestConfirmedReport.units || {};
    const ranges = latestConfirmedReport.reference_ranges || {};

    return BIOMARKER_CONFIG.map((cfg) => {
      const rawVal = latestConfirmedReport.display_values?.[cfg.key] ?? latestConfirmedReport[cfg.key];
      const hasValue = rawVal !== null && rawVal !== undefined && rawVal !== '';
      const unit = units[cfg.key] || (hasValue ? cfg.defaultUnit : '');
      const refRange = ranges[cfg.key] || '';
      return {
        id: cfg.key,
        marker: cfg.shortLabel,
        value: hasValue ? String(rawVal) : '—',
        unit,
        referenceRange: refRange || 'Not provided on report',
        status: hasValue ? evaluateAgainstLabRange(rawVal, refRange) : 'Unavailable',
        category: cfg.category,
        note: cfg.note,
      };
    });
  }, [latestConfirmedReport]);

  return (
    <div className="space-y-6">
      {/* Top Banner & Actions */}
      <section className="rounded-2xl bg-white p-6 border border-slate-200/70 shadow-sm">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div className="flex items-start gap-3.5">
            <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-[#DCFCE7] text-[#166534]">
              <FlaskConical className="h-5 w-5" />
            </div>
            <div>
              <div className="flex items-center gap-2 flex-wrap">
                <h2 className="text-lg font-bold text-[#1E293B]">Blood Report Overview</h2>
                {latestConfirmedReport ? (
                  <span className="inline-flex items-center gap-1 rounded-full bg-[#DCFCE7] px-2.5 py-0.5 text-[11px] font-semibold text-[#166534]">
                    <CheckCircle2 className="h-3 w-3" />
                    Latest Confirmed ({latestConfirmedReport.report_date || 'Recent'})
                  </span>
                ) : pendingReviewCount > 0 ? (
                  <span className="inline-flex items-center gap-1 rounded-full bg-amber-50 border border-amber-200 px-2.5 py-0.5 text-[11px] font-semibold text-amber-800">
                    {pendingReviewCount} Report Awaiting Review
                  </span>
                ) : null}
              </div>
              <p className="mt-1 text-xs text-slate-500 leading-relaxed max-w-2xl">
                {latestConfirmedReport
                  ? `Displaying confirmed laboratory biomarkers from ${latestConfirmedReport.laboratory_name || 'your latest report'} for ${latestConfirmedReport.patient_name || displayName}.`
                  : 'Upload your PDF/image blood report for backend OCR extraction or enter structured laboratory values manually.'}
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2.5 shrink-0">
            <button
              type="button"
              onClick={openManualModal}
              className="inline-flex items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-xs font-semibold text-[#166534] hover:bg-[#DCFCE7]/40 transition-colors cursor-pointer"
            >
              <ClipboardEdit className="h-4 w-4" />
              Enter Values Manually
            </button>
            <button
              type="button"
              onClick={openUploadModal}
              className="inline-flex items-center justify-center gap-2 rounded-xl bg-[#166534] px-5 py-2.5 text-xs font-semibold text-white shadow-sm hover:bg-[#14532D] transition-colors cursor-pointer"
            >
              <FileUp className="h-4 w-4" />
              Upload PDF / Report
            </button>
          </div>
        </div>

        {/* Medical Safety Disclaimer */}
        <div className="mt-4 rounded-xl bg-amber-50/75 border border-amber-200 px-4 py-2.5 flex items-start gap-2 text-[11px] text-amber-900 leading-relaxed">
          <Info className="h-4 w-4 text-amber-700 shrink-0 mt-0.5" />
          <span>
            <strong>Informational Tracking Only:</strong> Vitanex AI stores and displays your verified laboratory
            values without modifying report units or diagnosing medical conditions. Laboratory values should always
            be interpreted by a qualified healthcare professional.
          </span>
        </div>
      </section>

      {/* Pending Review Prompt (when user uploaded OCR draft but hasn't confirmed yet) */}
      {!latestConfirmedReport && pendingReviewCount > 0 && (
        <section className="rounded-2xl bg-amber-50/70 border border-amber-200 p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="flex items-start gap-3">
            <AlertCircle className="h-5 w-5 text-amber-700 shrink-0 mt-0.5" />
            <div>
              <h3 className="text-sm font-bold text-amber-950">Unconfirmed OCR Draft Pending Review</h3>
              <p className="text-xs text-amber-800 mt-0.5">
                Unverified OCR values are never displayed as confirmed results. Click &ldquo;Review &amp; Confirm&rdquo; on a draft below to verify and save.
              </p>
            </div>
          </div>
        </section>
      )}

      {/* Confirmed Biomarker Overview Grid & Breakdown */}
      {latestConfirmedReport ? (
        <>
          <section className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5 gap-4">
            {activeBiomarkers.map((item) => {
              const isNormal = item.status === 'Within Lab Range' || item.status === 'Recorded' || item.status === 'Recorded (No lab range)';
              const isOut = item.status.startsWith('Outside Range');
              return (
                <div
                  key={item.id}
                  className="rounded-2xl bg-white p-5 border border-slate-200/70 shadow-sm hover:shadow-md hover:border-emerald-200 transition-all duration-200 flex flex-col justify-between"
                >
                  <div>
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                        {item.category}
                      </span>
                      <span
                        className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                          isOut
                            ? 'bg-amber-50 text-amber-800 border border-amber-200'
                            : isNormal && item.value !== '—'
                            ? 'bg-[#DCFCE7] text-[#166534]'
                            : 'bg-slate-100 text-slate-500'
                        }`}
                      >
                        {item.status}
                      </span>
                    </div>

                    <h3 className="mt-3 text-sm font-bold text-[#1E293B]">{item.marker}</h3>
                    <div className="mt-2 flex items-baseline gap-1.5">
                      <span className="text-2xl font-bold text-[#166534]">{item.value}</span>
                      {item.unit && item.value !== '—' && (
                        <span className="text-xs font-medium text-slate-500">{item.unit}</span>
                      )}
                    </div>
                  </div>

                  <div className="mt-4 pt-3 border-t border-slate-100">
                    <p className="text-[11px] text-slate-400">
                      Lab Ref: <span className="font-medium text-slate-600">{item.referenceRange}</span>
                    </p>
                  </div>
                </div>
              );
            })}
          </section>

          {/* Detailed Laboratory Values Table */}
          <section className="rounded-2xl bg-white border border-slate-200/70 shadow-sm overflow-hidden">
            <div className="flex flex-wrap items-center justify-between gap-2 px-6 py-4 border-b border-slate-100">
              <div>
                <h3 className="text-base font-bold text-[#1E293B]">Laboratory Biomarker Breakdown</h3>
                <p className="text-xs text-slate-500 mt-0.5">
                  Confirmed values from report dated {latestConfirmedReport.report_date} ({latestConfirmedReport.laboratory_name})
                </p>
              </div>
              <button
                type="button"
                onClick={() => openExistingReviewModal(latestConfirmedReport)}
                className="inline-flex items-center gap-1.5 rounded-xl bg-[#F8FAF7] border border-slate-200 px-3 py-1.5 text-xs font-semibold text-[#166534] hover:bg-[#DCFCE7] cursor-pointer"
              >
                <Pencil className="h-3.5 w-3.5" />
                <span>Edit Confirmed Values</span>
              </button>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="bg-[#F8FAF7] border-b border-slate-100 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                    <th className="py-3.5 px-6">Test Name</th>
                    <th className="py-3.5 px-4">Confirmed Value</th>
                    <th className="py-3.5 px-4">Lab Reference Range</th>
                    <th className="py-3.5 px-4">Range Flag</th>
                    <th className="py-3.5 px-6">Notes</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 text-sm">
                  {activeBiomarkers.map((row) => (
                    <tr key={row.id} className="hover:bg-[#F8FAF7]/70 transition-colors">
                      <td className="py-4 px-6">
                        <p className="font-semibold text-[#1E293B]">{row.marker}</p>
                        <p className="text-[11px] text-slate-400">{row.category}</p>
                      </td>
                      <td className="py-4 px-4 font-bold text-[#166534]">
                        {row.value}{' '}
                        {row.unit && row.value !== '—' && (
                          <span className="text-xs font-normal text-slate-500">{row.unit}</span>
                        )}
                      </td>
                      <td className="py-4 px-4 text-xs text-slate-600">{row.referenceRange}</td>
                      <td className="py-4 px-4">
                        <span
                          className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold ${
                            row.status.startsWith('Outside')
                              ? 'bg-amber-50 text-amber-800 border border-amber-200'
                              : row.value !== '—'
                              ? 'bg-[#DCFCE7] text-[#166534]'
                              : 'bg-slate-100 text-slate-500'
                          }`}
                        >
                          {row.status}
                        </span>
                      </td>
                      <td className="py-4 px-6 text-xs text-slate-500 max-w-xs">{row.note}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      ) : null}

      {/* Blood Report History Section */}
      <section className="space-y-4" aria-label="Blood Report History">
        <div className="rounded-2xl bg-white p-5 border border-slate-200/70 shadow-sm flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-[#DCFCE7] text-[#166534]">
              <FileCheck className="h-5 w-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h3 className="text-base font-bold text-[#1E293B]">Blood Report History</h3>
                <span className="inline-flex items-center gap-1 rounded-full bg-[#F8FAF7] border border-slate-200/80 px-2.5 py-0.5 text-[11px] font-semibold text-slate-600">
                  Private Supabase Storage
                </span>
              </div>
              <p className="text-xs text-slate-500 mt-0.5">
                Saved reports, review drafts, and PDF links for{' '}
                <strong className="text-[#1E293B]">{displayName}</strong>
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={loadReports}
            disabled={isLoadingHistory}
            className="inline-flex items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-slate-600 hover:bg-[#F8FAF7] hover:text-[#166534] disabled:opacity-50 transition-colors shrink-0 cursor-pointer"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${isLoadingHistory ? 'animate-spin text-[#166534]' : ''}`} />
            <span>Refresh</span>
          </button>
        </div>

        {isLoadingHistory && (
          <div className="rounded-2xl bg-white p-8 border border-slate-200/70 shadow-sm text-center">
            <Loader2 className="h-6 w-6 animate-spin text-[#166534] mx-auto mb-2" />
            <p className="text-sm font-semibold text-[#1E293B]">Loading blood reports from Supabase...</p>
          </div>
        )}

        {!isLoadingHistory && historyError && (
          <div className="rounded-2xl bg-amber-50 border border-amber-200 p-5 text-amber-900 shadow-sm">
            <div className="flex items-start gap-3">
              <AlertCircle className="h-5 w-5 text-amber-600 shrink-0 mt-0.5" />
              <div className="flex-1">
                <h4 className="text-sm font-bold text-amber-900">Unable to load report history</h4>
                <p className="text-xs text-amber-700 mt-1 leading-relaxed">
                  {historyError.message || 'Please make sure the blood_reports table exists in Supabase.'}
                </p>
              </div>
            </div>
          </div>
        )}

        {!isLoadingHistory && !historyError && savedReports.length === 0 && (
          <div className="rounded-2xl bg-white p-8 border border-slate-200/70 shadow-sm text-center">
            <div className="inline-flex items-center justify-center h-12 w-12 rounded-2xl bg-[#F8FAF7] border border-slate-200 text-slate-400 mb-3">
              <FileUp className="h-6 w-6" />
            </div>
            <h4 className="text-sm font-bold text-[#1E293B]">No blood reports saved yet.</h4>
            <p className="text-xs text-slate-500 mt-1 max-w-md mx-auto leading-relaxed">
              Upload a lab PDF/image or click &ldquo;Enter Values Manually&rdquo; above to record your laboratory biomarkers securely.
            </p>
          </div>
        )}

        {!isLoadingHistory && !historyError && savedReports.length > 0 && (
          <div className="space-y-3.5">
            {savedReports.map((report, idx) => {
              const isDeleting = deletingReportId === report.id;
              const statusStr = report.processing_status || 'confirmed';
              const isConfirmed = statusStr === 'confirmed';
              const isReviewReq = statusStr === 'review_required';
              const filePath = report.storage_path || report.original_file_path;
              const units = report.units || {};

              return (
                <div
                  key={report.id || idx}
                  className="rounded-2xl bg-white p-5 border border-slate-200/70 shadow-sm hover:shadow-md hover:border-emerald-200/80 transition-all"
                >
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-3 border-b border-slate-100">
                    <div className="flex items-center gap-2.5 flex-wrap">
                      <span
                        className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-bold border ${
                          isConfirmed
                            ? 'bg-[#DCFCE7] text-[#166534] border-emerald-200'
                            : isReviewReq
                            ? 'bg-amber-50 text-amber-800 border-amber-200'
                            : 'bg-slate-100 text-slate-600 border-slate-200'
                        }`}
                      >
                        {isConfirmed ? 'Confirmed' : isReviewReq ? 'Review Required' : statusStr}
                      </span>

                      <span className="inline-flex items-center gap-1.5 rounded-lg bg-[#DCFCE7]/70 px-2.5 py-1 text-xs font-semibold text-[#166534]">
                        <Calendar className="h-3.5 w-3.5" />
                        {report.report_date || 'Date not set'}
                      </span>

                      {report.original_filename && (
                        <span className="rounded-full bg-[#F8FAF7] border border-slate-200 px-2.5 py-0.5 text-[11px] text-slate-600 truncate max-w-[180px]">
                          {report.original_filename}
                        </span>
                      )}

                      <span className="rounded-full bg-[#F8FAF7] border border-slate-200 px-2 py-0.5 text-[11px] text-slate-600">
                        Lab: {report.laboratory_name || 'Not specified'}
                      </span>
                    </div>

                    <div className="flex flex-wrap items-center gap-2 shrink-0 self-start sm:self-auto">
                      {isReviewReq ? (
                        <button
                          type="button"
                          onClick={() => openExistingReviewModal(report)}
                          className="inline-flex items-center gap-1.5 rounded-xl bg-[#166534] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#14532D] transition-colors cursor-pointer"
                        >
                          <Sparkles className="h-3.5 w-3.5" />
                          <span>Review &amp; Confirm</span>
                        </button>
                      ) : (
                        <>
                          <button
                            type="button"
                            onClick={() => setSelectedHistoryReport(report)}
                            className="inline-flex items-center gap-1.5 rounded-xl bg-[#F8FAF7] border border-slate-200 px-3 py-1.5 text-xs font-semibold text-[#166534] hover:bg-[#DCFCE7] transition-colors cursor-pointer"
                          >
                            <Eye className="h-3.5 w-3.5" />
                            <span>View Report</span>
                          </button>
                          <button
                            type="button"
                            onClick={() => openExistingReviewModal(report)}
                            className="inline-flex items-center gap-1.5 rounded-xl bg-white border border-slate-200 px-3 py-1.5 text-xs font-semibold text-slate-600 hover:bg-[#F8FAF7] hover:text-[#166534] transition-colors cursor-pointer"
                          >
                            <Pencil className="h-3.5 w-3.5" />
                            <span>Edit</span>
                          </button>
                        </>
                      )}

                      {filePath && (
                        <button
                          type="button"
                          onClick={() => handleViewOriginalFile(filePath)}
                          className="inline-flex items-center gap-1.5 rounded-xl bg-white border border-slate-200 px-3 py-1.5 text-xs font-semibold text-slate-600 hover:bg-[#F8FAF7] hover:text-[#166534] transition-colors cursor-pointer"
                          title="Open private report via short-lived signed URL"
                        >
                          <ExternalLink className="h-3.5 w-3.5" />
                          <span>Original PDF</span>
                        </button>
                      )}

                      <button
                        type="button"
                        onClick={() => handleDeleteReport(report)}
                        disabled={isDeleting}
                        className="inline-flex items-center gap-1.5 rounded-xl bg-white border border-slate-200 px-3 py-1.5 text-xs font-semibold text-rose-600 hover:bg-rose-50 hover:border-rose-200 disabled:opacity-50 transition-colors cursor-pointer"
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

                  {/* Confirmed Biomarker Pills (or Unverified Draft summary) */}
                  <div className="mt-3.5 flex flex-wrap gap-2">
                    {isReviewReq ? (
                      <span className="text-xs italic text-amber-700">
                        OCR extraction staged — open &ldquo;Review &amp; Confirm&rdquo; to inspect extracted markers and confirm accuracy.
                      </span>
                    ) : (
                      BIOMARKER_CONFIG.map((cfg) => {
                        const val = report.display_values?.[cfg.key] ?? report[cfg.key];
                        if (val === null || val === undefined || val === '') return null;
                        return (
                          <span
                            key={cfg.key}
                            className="rounded-lg bg-[#F8FAF7] border border-slate-200/70 px-2.5 py-1 text-xs"
                          >
                            <strong className="text-slate-600">{cfg.shortLabel}:</strong>{' '}
                            <span className="font-bold text-[#166534]">
                              {val} {units[cfg.key] || ''}
                            </span>
                          </span>
                        );
                      })
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </section>

      {/* Upload / Review / Manual Entry Modal */}
      <Modal
        isOpen={modalOpen}
        onClose={() => {
          if (!isSaving && !isProcessing) {
            resetModalState();
            setModalOpen(false);
          }
        }}
        title={
          modalMode === 'manual'
            ? 'Enter Structured Blood Report Values'
            : modalMode === 'edit_review'
            ? 'Review & Confirm Laboratory Biomarkers'
            : 'Upload & Process Blood Test Report'
        }
        subtitle={
          modalMode === 'manual'
            ? 'Enter available laboratory biomarkers with original units (partial entry allowed)'
            : 'Validated & OCR-processed securely via FastAPI Backend and private Supabase Storage'
        }
        maxWidth="max-w-3xl"
      >
        <div className="space-y-5">
          {/* File Dropzone (Shown during Upload before extraction is staged) */}
          {modalMode === 'upload' && !reviewForm && (
            <>
              {!selectedFile ? (
                <div
                  onDragEnter={handleDrag}
                  onDragLeave={handleDrag}
                  onDragOver={handleDrag}
                  onDrop={handleDrop}
                  onClick={() => fileInputRef.current?.click()}
                  className={`flex flex-col items-center justify-center rounded-2xl border-2 border-dashed p-8 text-center cursor-pointer transition-colors ${
                    dragActive
                      ? 'border-[#166534] bg-[#DCFCE7]/40'
                      : 'border-slate-300 bg-[#F8FAF7] hover:border-emerald-300 hover:bg-[#DCFCE7]/20'
                  }`}
                >
                  <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-[#DCFCE7] text-[#166534] mb-3">
                    <UploadCloud className="h-7 w-7" />
                  </div>
                  <p className="text-sm font-bold text-[#1E293B]">
                    Drag and drop your PDF report here, or <span className="text-[#166534] underline">browse</span>
                  </p>
                  <p className="text-xs text-slate-400 mt-1">
                    Supports text-based PDFs, scanned PDFs, PNG, JPG &bull; Max {MAX_FILE_SIZE_MB} MB
                  </p>
                  <input
                    ref={fileInputRef}
                    type="file"
                    accept=".pdf,.png,.jpg,.jpeg,application/pdf,image/*"
                    onChange={handleFileChange}
                    className="hidden"
                  />
                </div>
              ) : (
                <div className="rounded-xl bg-[#F8FAF7] border border-slate-200 p-4 flex items-center justify-between gap-3">
                  <div className="flex items-center gap-3 min-w-0">
                    {filePreviewUrl ? (
                      <img
                        src={filePreviewUrl}
                        alt="Report preview"
                        className="h-12 w-12 rounded-lg object-cover border border-slate-200 shrink-0"
                      />
                    ) : (
                      <div className="flex h-12 w-12 items-center justify-center rounded-lg bg-rose-50 text-rose-600 border border-rose-100 shrink-0">
                        <FileText className="h-6 w-6" />
                      </div>
                    )}
                    <div className="min-w-0">
                      <p className="text-xs font-bold text-[#1E293B] truncate">{selectedFile.name}</p>
                      <p className="text-[11px] text-slate-400 mt-0.5">
                        {(selectedFile.size / 1024).toFixed(1)} KB &bull; {selectedFile.type || 'PDF Document'}
                      </p>
                    </div>
                  </div>

                  {!isProcessing && (
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        resetModalState();
                      }}
                      className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-200 hover:text-slate-600 cursor-pointer"
                      title="Remove selected file"
                    >
                      <X className="h-4 w-4" />
                    </button>
                  )}
                </div>
              )}

              {/* Upload + Backend OCR Progress */}
              {isProcessing && (
                <div className="rounded-xl bg-[#DCFCE7]/40 border border-emerald-200 p-4 space-y-2.5">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-semibold text-[#166534] flex items-center gap-2">
                      <Loader2 className="h-4 w-4 animate-spin" />
                      {uploadPercent < 80
                        ? `Uploading PDF securely (${uploadPercent}%)...`
                        : 'Running backend PDF validation & OCR extraction...'}
                    </span>
                    <button
                      type="button"
                      onClick={handleCancelUpload}
                      className="text-xs font-bold text-rose-600 hover:underline cursor-pointer"
                    >
                      Cancel
                    </button>
                  </div>
                  <div className="w-full bg-white rounded-full h-2 overflow-hidden border border-emerald-200">
                    <div
                      className="bg-[#166534] h-2 rounded-full transition-all duration-300"
                      style={{ width: `${uploadPercent}%` }}
                    />
                  </div>
                </div>
              )}

              {/* Meaningful Error + Retry */}
              {uploadError && !isProcessing && (
                <div className="rounded-xl bg-rose-50 border border-rose-200 p-3.5 flex items-start justify-between gap-3 text-xs text-rose-800">
                  <div className="flex items-start gap-2">
                    <AlertCircle className="h-4 w-4 text-rose-600 shrink-0 mt-0.5" />
                    <span>{uploadError}</span>
                  </div>
                  {selectedFile && (
                    <button
                      type="button"
                      onClick={handleUploadAndProcess}
                      className="inline-flex items-center gap-1 rounded-lg bg-white border border-rose-200 px-2.5 py-1 font-semibold text-rose-700 hover:bg-rose-100 shrink-0 cursor-pointer"
                    >
                      <RotateCcw className="h-3 w-3" />
                      <span>Retry</span>
                    </button>
                  )}
                </div>
              )}

              {selectedFile && !isProcessing && (
                <div className="flex justify-end gap-3 pt-2">
                  <button
                    type="button"
                    onClick={() => {
                      resetModalState();
                      setModalOpen(false);
                    }}
                    className="rounded-xl border border-slate-200 bg-white px-4 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-50 cursor-pointer"
                  >
                    Cancel
                  </button>
                  <button
                    type="button"
                    onClick={handleUploadAndProcess}
                    className="inline-flex items-center gap-2 rounded-xl bg-[#166534] px-5 py-2 text-xs font-semibold text-white shadow-sm hover:bg-[#14532D] cursor-pointer"
                  >
                    <Sparkles className="h-4 w-4" />
                    Upload &amp; Extract Biomarkers
                  </button>
                </div>
              )}
            </>
          )}

          {/* Review / Structured Manual Entry Form */}
          {reviewForm && (
            <div className="space-y-4">
              {extractionMethod && (
                <div className="rounded-xl bg-[#DCFCE7]/50 border border-emerald-200 px-3.5 py-2 text-xs text-[#166534] flex items-center justify-between gap-2">
                  <span>
                    Processed via{' '}
                    <strong>
                      {extractionMethod === 'pdf_text'
                        ? 'Direct PDF Text Extraction'
                        : extractionMethod === 'pdf_ocr'
                        ? 'Scanned PDF OCR'
                        : 'Image OCR'}
                    </strong>
                    . Missing biomarkers were not fabricated — enter them manually if needed.
                  </span>
                </div>
              )}

              {/* Metadata Inputs */}
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div>
                  <label htmlFor="br_patient" className="block text-[11px] font-semibold text-slate-600 mb-1">
                    Patient Name
                  </label>
                  <input
                    id="br_patient"
                    type="text"
                    value={reviewForm.patient_name}
                    onChange={(e) =>
                      setReviewForm((p) => ({ ...p, patient_name: e.target.value }))
                    }
                    className="w-full rounded-xl border border-slate-200 bg-[#F8FAF7] px-3 py-2 text-xs text-[#1E293B] focus:border-[#166534] focus:bg-white focus:outline-none"
                  />
                </div>
                <div>
                  <label htmlFor="br_date" className="block text-[11px] font-semibold text-slate-600 mb-1">
                    Report Date
                  </label>
                  <input
                    id="br_date"
                    type="date"
                    value={reviewForm.report_date}
                    onChange={(e) =>
                      setReviewForm((p) => ({ ...p, report_date: e.target.value }))
                    }
                    className="w-full rounded-xl border border-slate-200 bg-[#F8FAF7] px-3 py-2 text-xs text-[#1E293B] focus:border-[#166534] focus:bg-white focus:outline-none"
                  />
                </div>
                <div>
                  <label htmlFor="br_lab" className="block text-[11px] font-semibold text-slate-600 mb-1">
                    Laboratory Name (Optional)
                  </label>
                  <input
                    id="br_lab"
                    type="text"
                    placeholder="e.g. Quest Diagnostics"
                    value={reviewForm.laboratory_name}
                    onChange={(e) =>
                      setReviewForm((p) => ({ ...p, laboratory_name: e.target.value }))
                    }
                    className="w-full rounded-xl border border-slate-200 bg-[#F8FAF7] px-3 py-2 text-xs text-[#1E293B] focus:border-[#166534] focus:bg-white focus:outline-none"
                  />
                </div>
              </div>

              {/* Biomarkers Grid */}
              <div className="space-y-3 max-h-80 overflow-y-auto pr-1">
                {BIOMARKER_CONFIG.map((cfg) => {
                  const item = reviewForm.biomarkers[cfg.key] || {};
                  const hasExtracted = item.extractedValue !== null && item.extractedValue !== undefined;
                  const errMsg = fieldErrors[cfg.key];

                  return (
                    <div
                      key={cfg.key}
                      className={`rounded-xl border p-3.5 bg-white space-y-2 ${
                        errMsg ? 'border-rose-300 ring-1 ring-rose-100' : 'border-slate-200'
                      }`}
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className="text-xs font-bold text-[#1E293B]">{cfg.label}</span>
                          <span
                            className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                              item.status === 'extracted'
                                ? 'bg-[#DCFCE7] text-[#166534]'
                                : item.value
                                ? 'bg-emerald-50 text-[#166534]'
                                : 'bg-slate-100 text-slate-500'
                            }`}
                          >
                            {item.status === 'extracted'
                              ? `Extracted${item.sourcePage ? ` (Page ${item.sourcePage})` : ''}`
                              : item.value
                              ? 'Manual entry'
                              : 'Not reported — enter manually if available'}
                          </span>
                        </div>

                        {hasExtracted && (
                          <span className="text-[11px] text-slate-500">
                            Original OCR: <strong>{item.extractedValue} {item.extractedUnit}</strong>
                          </span>
                        )}
                      </div>

                      <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
                        <div>
                          <label className="block text-[10px] font-medium text-slate-500 mb-0.5">
                            Value (Optional)
                          </label>
                          <input
                            type="text"
                            inputMode="decimal"
                            placeholder="Not reported"
                            value={item.value}
                            onChange={(e) => {
                              handleBiomarkerFieldChange(cfg.key, 'value', e.target.value);
                              if (e.target.value.trim() && !item.unit) {
                                handleBiomarkerFieldChange(cfg.key, 'unit', cfg.defaultUnit);
                              }
                            }}
                            className="w-full rounded-lg border border-slate-200 bg-[#F8FAF7] px-3 py-1.5 text-xs font-bold text-[#166534] focus:border-[#166534] focus:bg-white focus:outline-none"
                          />
                        </div>

                        <div>
                          <label className="block text-[10px] font-medium text-slate-500 mb-0.5">
                            Report Unit (Preserved)
                          </label>
                          <select
                            value={item.unit}
                            onChange={(e) =>
                              handleBiomarkerFieldChange(cfg.key, 'unit', e.target.value)
                            }
                            className="w-full rounded-lg border border-slate-200 bg-[#F8FAF7] px-2.5 py-1.5 text-xs font-semibold text-[#1E293B] focus:border-[#166534] focus:bg-white focus:outline-none"
                          >
                            <option value="">Select unit...</option>
                            {cfg.units.map((u) => (
                              <option key={u} value={u}>
                                {u}
                              </option>
                            ))}
                          </select>
                        </div>

                        <div>
                          <label className="block text-[10px] font-medium text-slate-500 mb-0.5">
                            Lab Reference Range (Optional)
                          </label>
                          <input
                            type="text"
                            placeholder="e.g. 13.5 - 17.5"
                            value={item.referenceRange}
                            onChange={(e) =>
                              handleBiomarkerFieldChange(cfg.key, 'referenceRange', e.target.value)
                            }
                            className="w-full rounded-lg border border-slate-200 bg-[#F8FAF7] px-3 py-1.5 text-xs text-slate-700 focus:border-[#166534] focus:bg-white focus:outline-none"
                          />
                        </div>
                      </div>

                      {errMsg && (
                        <p className="text-[11px] font-medium text-rose-600">{errMsg}</p>
                      )}
                    </div>
                  );
                })}
              </div>

              {fieldErrors._form && (
                <p className="text-xs font-medium text-rose-600">{fieldErrors._form}</p>
              )}

              {/* Explicit User Confirmation Checkbox */}
              <label
                className={`flex items-start gap-2.5 rounded-xl border px-3.5 py-3 text-xs cursor-pointer ${
                  fieldErrors._confirm
                    ? 'border-rose-300 bg-rose-50/50 text-rose-900'
                    : 'border-slate-200 bg-[#F8FAF7] text-[#1E293B]'
                }`}
              >
                <input
                  type="checkbox"
                  checked={userConfirmed}
                  onChange={(e) => {
                    setUserConfirmed(e.target.checked);
                    setFieldErrors((p) => ({ ...p, _confirm: '' }));
                  }}
                  className="mt-0.5 h-4 w-4 rounded accent-[#166534]"
                />
                <span>
                  I have reviewed these values, units, and reference ranges against my original blood report and confirm they are accurate.
                </span>
              </label>

              {/* Modal Footer */}
              <div className="flex flex-wrap items-center justify-between gap-2 pt-3 border-t border-slate-100">
                <button
                  type="button"
                  onClick={handleDiscardDraft}
                  disabled={isSaving}
                  className="rounded-xl border border-slate-200 bg-white px-4 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-50 cursor-pointer"
                >
                  {stagedReportId && modalMode === 'upload' ? 'Discard Draft' : 'Cancel'}
                </button>

                <button
                  type="button"
                  onClick={handleConfirmAndSave}
                  disabled={isSaving || !userConfirmed}
                  className="inline-flex items-center gap-2 rounded-xl bg-[#166534] px-5 py-2 text-xs font-semibold text-white shadow-sm hover:bg-[#14532D] disabled:opacity-60 transition-colors cursor-pointer"
                >
                  {isSaving ? (
                    <>
                      <Loader2 className="h-4 w-4 animate-spin" />
                      <span>Confirming &amp; Saving...</span>
                    </>
                  ) : (
                    <>
                      <CheckCircle2 className="h-4 w-4" />
                      <span>Confirm &amp; Save Report</span>
                    </>
                  )}
                </button>
              </div>
            </div>
          )}
        </div>
      </Modal>

      {/* View Confirmed Report Details Modal */}
      {selectedHistoryReport && (
        <Modal
          isOpen={Boolean(selectedHistoryReport)}
          onClose={() => setSelectedHistoryReport(null)}
          title="Confirmed Blood Report Details"
          subtitle={`Report Date: ${selectedHistoryReport.report_date || 'N/A'} • Lab: ${selectedHistoryReport.laboratory_name || 'N/A'}`}
          maxWidth="max-w-2xl"
        >
          <div className="space-y-4">
            <div className="rounded-xl bg-[#F8FAF7] p-4 border border-slate-200 grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
              <div>
                <span className="text-slate-400">Patient</span>
                <p className="font-bold text-[#1E293B]">
                  {selectedHistoryReport.patient_name || displayName}
                </p>
              </div>
              <div>
                <span className="text-slate-400">Report Date</span>
                <p className="font-bold text-[#1E293B]">{selectedHistoryReport.report_date}</p>
              </div>
              <div>
                <span className="text-slate-400">Status</span>
                <p className="font-bold text-[#166534]">
                  {selectedHistoryReport.processing_status === 'confirmed'
                    ? 'Confirmed'
                    : 'Review Required'}
                </p>
              </div>
            </div>

            <div className="rounded-xl border border-slate-200 overflow-hidden">
              <table className="w-full text-left border-collapse text-xs">
                <thead>
                  <tr className="bg-[#F8FAF7] border-b border-slate-200 text-slate-500 font-semibold">
                    <th className="py-2.5 px-4">Biomarker</th>
                    <th className="py-2.5 px-4">Confirmed</th>
                    <th className="py-2.5 px-4">Original OCR</th>
                    <th className="py-2.5 px-4">Lab Ref Range</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {BIOMARKER_CONFIG.map((cfg) => {
                    const val = selectedHistoryReport.display_values?.[cfg.key] ?? selectedHistoryReport[cfg.key];
                    const unit = selectedHistoryReport.units?.[cfg.key] || '';
                    const refRange = selectedHistoryReport.reference_ranges?.[cfg.key] || 'Not provided';
                    const ext = selectedHistoryReport.extracted_report_data?.biomarkers?.[cfg.key];
                    const extDisplay =
                      ext && ext.value !== null && ext.value !== undefined
                        ? `${ext.value} ${ext.unit || ''}`
                        : '—';

                    return (
                      <tr key={cfg.key}>
                        <td className="py-2.5 px-4 font-semibold text-[#1E293B]">
                          {cfg.shortLabel}
                        </td>
                        <td className="py-2.5 px-4 font-bold text-[#166534]">
                          {val !== null && val !== undefined ? `${val} ${unit}` : '—'}
                        </td>
                        <td className="py-2.5 px-4 text-slate-500">{extDisplay}</td>
                        <td className="py-2.5 px-4 text-slate-500">{refRange}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            <div className="flex items-center justify-between pt-3 border-t border-slate-100">
              {(selectedHistoryReport.storage_path || selectedHistoryReport.original_file_path) ? (
                <button
                  type="button"
                  onClick={() =>
                    handleViewOriginalFile(
                      selectedHistoryReport.storage_path || selectedHistoryReport.original_file_path
                    )
                  }
                  className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3.5 py-1.5 text-xs font-semibold text-[#166534] hover:bg-[#DCFCE7] cursor-pointer"
                >
                  <ExternalLink className="h-3.5 w-3.5" />
                  <span>Open Original Document (Signed URL)</span>
                </button>
              ) : (
                <span className="text-xs text-slate-400">Entered manually (no attached file)</span>
              )}

              <button
                type="button"
                onClick={() => setSelectedHistoryReport(null)}
                className="rounded-xl border border-slate-200 bg-white px-4 py-1.5 text-xs font-semibold text-slate-600 hover:bg-slate-50 cursor-pointer"
              >
                Close
              </button>
            </div>
          </div>
        </Modal>
      )}
    </div>
  );
}
