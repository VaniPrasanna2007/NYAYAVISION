import { R1Summary } from '../components/inspection/R1Summary';
import React, { useEffect, useMemo, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  AlertOctagon,
  AlertTriangle,
  ArrowLeft,
  BookOpen,
  CheckCircle2,
  Edit3,
  Eye,
  FileText,
  HelpCircle,
  History,
  MessageSquarePlus,
  Play,
  RotateCcw,
  ShieldAlert,
} from 'lucide-react';
import { evidenceApi } from '../api/evidenceApi';
import { inspectionsApi } from '../api/inspectionsApi';
import { ocrApi } from '../api/ocrApi';
import { ConfidencePanel } from '../components/inspection/ConfidencePanel';
import { SpeakButton } from '../components/ui/SpeakButton';
import { MetadataDetailsEditor } from '../components/inspection/MetadataDetailsEditor';
import { type FocusRegion, ProductImageViewer } from '../components/inspection/ProductImageViewer';
import { RuleMatrixDetail } from '../components/inspection/RuleMatrixDetail';
import { ReportsPanel } from '../components/reports/ReportsPanel';
import { useToast } from '../context/ToastContext';
import type { EvidenceFinding, EvidenceWorkspaceResponse, VisualIndicator } from '../types/evidence';
import type { InspectionScanResponse, PackageSide } from '../types/inspection';
import type { OCRLineBlock } from '../types/ocr';
import { getCategoryLabel } from '../utils/categories';
import type { UserPublic } from '../types/rule';
import { formatIstDateTime } from '../utils/dateTime';

interface Props {
  scanId: string;
  user?: UserPublic;
  onBack?: () => void;
}

type WorkspaceTab = 'details' | 'ocr' | 'declarations' | 'rules' | 'conflicts' | 'notes' | 'summary';
type SummarySubTab = 'confidence' | 'details' | 'comments' | 'reports';

const DECLARATION_GROUPS: {
  title: string;
  keys: { key: string; rules: string[] }[];
}[] = [
  {
    title: 'Product Identity',
    keys: [
      { key: 'product_name', rules: ['Rule 6(1)(b)'] },
      { key: 'country_of_origin', rules: ['Rule 6(1)(aa)'] },
    ],
  },
  {
    title: 'Quantity & Measurement',
    keys: [{ key: 'net_quantity', rules: ['Rule 6(1)(c)', 'Rule 11', 'Rule 26(a)'] }],
  },
  {
    title: 'Price Declarations',
    keys: [
      { key: 'mrp', rules: ['Rule 6(1)(e)', 'Rule 7', 'Rule 9'] },
      { key: 'unit_sale_price', rules: ['Rule 6(11)'] },
    ],
  },
  {
    title: 'Manufacturer / Packer / Importer',
    keys: [
      { key: 'manufacturer_name', rules: ['Rule 6(1)(a)'] },
      { key: 'manufacturer_address', rules: ['Rule 6(1)(a)', 'Rule 10(1)'] },
      { key: 'packer_details', rules: ['Rule 6(1)(a)'] },
      { key: 'importer_details', rules: ['Rule 6(1)(a)'] },
      { key: 'import_details', rules: ['Rule 6(1)(aa)'] },
    ],
  },
  {
    title: 'Dates',
    keys: [
      { key: 'mfg_pack_date', rules: ['Rule 6(1)(d)'] },
      { key: 'best_before_expiry', rules: ['Rule 6(1)(da)'] },
    ],
  },
  {
    title: 'Consumer Care',
    keys: [{ key: 'consumer_care', rules: ['Rule 6(2)'] }],
  },
  {
    title: 'Other Applicable Declarations',
    keys: [{ key: 'other_declarations', rules: ['Rule 6(4A)', 'FSSAI'] }],
  },
];

const INDICATOR_META: Record<
  VisualIndicator,
  { label: string; badge: string; icon: React.FC<{ className?: string }> }
> = {
  PASS: { label: 'PASS', badge: 'nv-badge-pass', icon: CheckCircle2 },
  VERIFIED: { label: 'PASS', badge: 'nv-badge-pass', icon: CheckCircle2 },
  POTENTIAL_ISSUE: { label: 'POTENTIAL ISSUE', badge: 'nv-badge-issue', icon: AlertOctagon },
  REVIEW_REQUIRED: { label: 'REVIEW REQUIRED', badge: 'nv-badge-review', icon: AlertTriangle },
  UNREADABLE: { label: 'REVIEW REQUIRED', badge: 'nv-badge-review', icon: AlertTriangle },
  NOT_DETECTED: { label: 'NOT DETECTED', badge: 'nv-badge-not-detected', icon: HelpCircle },
  NOT_APPLICABLE: { label: 'NOT APPLICABLE', badge: 'nv-badge-na', icon: CheckCircle2 },
};

const OCR_STATUS_STYLE: Record<string, string> = {
  EXTRACTED: 'nv-badge-pass',
  CONFLICT_DETECTED: 'nv-badge-issue',
  NEEDS_MANUAL_REVIEW: 'nv-badge-review',
  UNREADABLE: 'nv-badge-review',
  NOT_FOUND: 'nv-badge-not-detected',
};

export const EvidenceViewerPage: React.FC<Props> = ({ scanId, user, onBack }) => {
  const toast = useToast();
  const [searchParams, setSearchParams] = useSearchParams();
  const isReviewerMode = user?.role === 'reviewer';
  const initialTab = (searchParams.get('tab') as WorkspaceTab) || (isReviewerMode ? 'details' : 'rules');

  const canReview = !user || user.role === 'reviewer' || user.role === 'admin';
  const canEvaluate = !user || user.role === 'inspector' || user.role === 'admin';
  const canPostComment = !user || user.role === 'inspector' || user.role === 'reviewer' || user.role === 'admin';

  const [workspace, setWorkspace] = useState<EvidenceWorkspaceResponse | null>(null);
  const [scanDetail, setScanDetail] = useState<InspectionScanResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [evaluating, setEvaluating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [activeImageId, setActiveImageId] = useState('');
  const [rawUrls, setRawUrls] = useState<Record<string, string>>({});
  const [procUrls, setProcUrls] = useState<Record<string, string>>({});

  // Synchronized Selection States
  const validTabs: WorkspaceTab[] = isReviewerMode
    ? ['details', 'ocr', 'rules', 'notes']
    : ['ocr', 'declarations', 'rules', 'conflicts', 'summary'];
  const [activeTab, setActiveTabState] = useState<WorkspaceTab>(
    validTabs.includes(initialTab) ? initialTab : validTabs[0],
  );
  const [summarySubTab, setSummarySubTab] = useState<SummarySubTab>('confidence');
  const [selectedFieldKey, setSelectedFieldKey] = useState<string | null>(null);
  const [selectedFindingId, setSelectedFindingId] = useState<string | null>(null);
  const [selectedLineId, setSelectedLineId] = useState<string | null>(null);
  const [focusedRegion, setFocusedRegion] = useState<FocusRegion | null>(null);

  // Manual OCR field correction inline editor (Inspector/Admin only)
  const [editingFieldKey, setEditingFieldKey] = useState<string | null>(null);
  const [corrValue, setCorrValue] = useState('');
  const [corrReason, setCorrReason] = useState('');
  const [savingCorr, setSavingCorr] = useState(false);

  // Manual finding verification override form
  const [editingFindingId, setEditingFindingId] = useState<string | null>(null);
  const [nextIndicator, setNextIndicator] = useState<VisualIndicator>('PASS');
  const [statusReason, setStatusReason] = useState('');
  const [savingStatus, setSavingStatus] = useState(false);

  // Inspector / Reviewer comment form
  const [commentText, setCommentText] = useState('');
  const [commentFindingId, setCommentFindingId] = useState<string>('');
  const [savingComment, setSavingComment] = useState(false);

  // Reviewer Claim, Approve & Return Modals
  const [claiming, setClaiming] = useState(false);
  const [approveModalOpen, setApproveModalOpen] = useState(false);
  const [approveComment, setApproveComment] = useState('');
  const [returnModalOpen, setReturnModalOpen] = useState(false);
  const [returnReason, setReturnReason] = useState('');
  const [returnTags, setReturnTags] = useState<string[]>([]);
  const [submittingDecision, setSubmittingDecision] = useState(false);
  const [modalError, setModalError] = useState<string | null>(null);
  const [lifecycleReason, setLifecycleReason] = useState('');
  const [lifecycleLoading, setLifecycleLoading] = useState(false);

  const setTab = (tab: WorkspaceTab) => {
    setActiveTabState(tab);
    setSearchParams({ tab }, { replace: true });
  };

  const loadData = async () => {
    setLoading(true);
    setError(null);
    try {
      const [ws, sd] = await Promise.all([
        evidenceApi.getWorkspace(scanId),
        inspectionsApi.get(scanId).catch(() => null),
      ]);
      setWorkspace(ws);
      setScanDetail(sd);
      if (ws.images.length > 0 && !activeImageId) {
        setActiveImageId(ws.images[0].image_id);
      }
      if (ws.findings.length > 0 && !selectedFindingId) {
        setSelectedFindingId(ws.findings[0].finding_id);
      }

      const rMap: Record<string, string> = {};
      const pMap: Record<string, string> = {};
      for (const img of ws.images) {
        rMap[img.image_id] = await inspectionsApi.fetchImageBlobUrl(scanId, img.image_id, 'raw');
        pMap[img.image_id] = await inspectionsApi.fetchImageBlobUrl(scanId, img.image_id, 'preprocessed');
      }
      setRawUrls(rMap);
      setProcUrls(pMap);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load inspection workspace');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadData();
  }, [scanId]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    return () => {
      Object.values(rawUrls).forEach((u) => URL.revokeObjectURL(u));
      Object.values(procUrls).forEach((u) => URL.revokeObjectURL(u));
    };
  }, [rawUrls, procUrls]);

  useEffect(() => {
    if (isReviewerMode && workspace?.scan_id) {
      toast.info(
        `Opened review workspace for ${workspace.inspection_id || workspace.scan_id}.`,
        { dedupKey: `review-opened-${workspace.scan_id}` },
      );
    }
  }, [isReviewerMode, workspace?.scan_id, workspace?.inspection_id, toast]);

  const handleRunEvaluation = async () => {
    if (!workspace) return;
    setEvaluating(true);
    setError(null);
    try {
      if (workspace.per_image_ocr.length === 0) {
        await ocrApi.runExtraction(scanId);
      }
      const updated = await evidenceApi.evaluate(scanId);
      setWorkspace(updated);
      if (updated.findings.length > 0) {
        setSelectedFindingId(updated.findings[0].finding_id);
      }
      toast.success('OCR & rule re-evaluation completed.', { dedupKey: `eval-${scanId}` });
    } catch (err) {
      const m = err instanceof Error ? err.message : 'Rule evaluation failed';
      setError(m);
      toast.error(m);
    } finally {
      setEvaluating(false);
    }
  };

  const handleSelectField = (fieldKey: string) => {
    if (!workspace) return;
    setSelectedFieldKey(fieldKey);
    const decl = workspace.extracted_declarations[fieldKey];
    if (decl?.primary_image_id) {
      setActiveImageId(decl.primary_image_id);
      const boxOrig = decl.primary_original_bbox || decl.primary_bbox || null;
      const boxPre = decl.primary_bbox || decl.primary_original_bbox || null;
      setFocusedRegion({
        imageId: decl.primary_image_id,
        orig: boxOrig,
        pre: boxPre,
        label: decl.label,
      });
    } else {
      setFocusedRegion(null);
    }
  };

  const handleSelectFinding = (f: EvidenceFinding) => {
    setSelectedFindingId(f.finding_id);
    setCommentFindingId(f.finding_id);
    if (f.declaration_key) setSelectedFieldKey(f.declaration_key);
    if (f.evidence_image_id) {
      setActiveImageId(f.evidence_image_id);
      setFocusedRegion({
        imageId: f.evidence_image_id,
        orig: f.evidence_bbox_original,
        pre: f.evidence_bbox_preprocessed,
        label: f.finding_id,
      });
    } else {
      setFocusedRegion(null);
    }
  };

  const handleSelectOcrLineOnImage = (line: OCRLineBlock) => {
    if (!workspace) return;
    setSelectedLineId(line.line_id);
    setFocusedRegion({
      imageId: line.image_id,
      orig: line.original_bbox || line.bbox,
      pre: line.bbox,
      label: line.text,
    });

    // Reverse lookup: locate matching declaration field or rule
    const matchedField = Object.values(workspace.extracted_declarations).find((decl) =>
      decl.occurrences.some((o) => o.line_ids.includes(line.line_id)) ||
      (decl.extracted_value && line.text && decl.extracted_value.toLowerCase().includes(line.text.toLowerCase())),
    );
    if (matchedField) {
      setSelectedFieldKey(matchedField.field_key);
      if (activeTab !== 'ocr' && activeTab !== 'declarations') {
        setTab('ocr');
      }
      return;
    }
    const matchedFinding = workspace.findings.find(
      (f) => f.ocr_text && line.text && f.ocr_text.toLowerCase().includes(line.text.toLowerCase()),
    );
    if (matchedFinding) {
      setSelectedFindingId(matchedFinding.finding_id);
    }
  };

  const handleSaveCorrection = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingFieldKey) return;
    setSavingCorr(true);
    setError(null);
    try {
      await ocrApi.saveCorrections(scanId, [
        {
          field_key: editingFieldKey,
          corrected_value: corrValue,
          correction_reason: corrReason,
        },
      ]);
      const refreshed = await evidenceApi.getWorkspace(scanId);
      setWorkspace(refreshed);
      setEditingFieldKey(null);
      setCorrReason('');
      toast.success('OCR declaration corrections saved.');
    } catch (err) {
      const m = err instanceof Error ? err.message : 'Failed to save manual correction';
      setError(m);
      toast.error(m);
    } finally {
      setSavingCorr(false);
    }
  };

  const handleSaveFindingStatus = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingFindingId) return;
    setSavingStatus(true);
    setError(null);
    try {
      const updated = await evidenceApi.updateFindingStatus(scanId, editingFindingId, nextIndicator, statusReason);
      setWorkspace(updated);
      setEditingFindingId(null);
      setStatusReason('');
      toast.success('Verification status updated.');
    } catch (err) {
      const m = err instanceof Error ? err.message : 'Failed to update finding status';
      setError(m);
      toast.error(m);
    } finally {
      setSavingStatus(false);
    }
  };

  const handleAddComment = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!commentText.trim()) return;
    setSavingComment(true);
    setError(null);
    try {
      const linked = workspace?.findings.find((f) => f.finding_id === commentFindingId);
      const updated = await evidenceApi.addComment(scanId, {
        text: commentText.trim(),
        finding_id: commentFindingId || null,
        image_id: linked?.evidence_image_id || activeImageId || null,
        side: linked?.evidence_side || workspace?.images[0]?.side || null,
        bbox_original: linked?.evidence_bbox_original || null,
      });
      setWorkspace(updated);
      setCommentText('');
      toast.success('Review notes saved.');
    } catch (err) {
      const m = err instanceof Error ? err.message : 'Failed to add note';
      setError(m);
      toast.error(m);
    } finally {
      setSavingComment(false);
    }
  };

  const selectedFinding = useMemo(() => {
    if (!workspace || workspace.findings.length === 0) return null;
    return workspace.findings.find((f) => f.finding_id === selectedFindingId) || workspace.findings[0];
  }, [workspace, selectedFindingId]);

  const conflictItems = useMemo(() => {
    if (!workspace) return [];
    return workspace.findings.filter(
      (f) => f.conflict_analysis?.conflict_status === 'Conflict detected',
    );
  }, [workspace]);

  const evidenceGapItems = useMemo(() => {
    if (!workspace) return [];
    return workspace.findings.filter((f) => {
      const cs = f.conflict_analysis?.conflict_status;
      return cs === 'Evidence insufficient' || cs === 'Required declaration not detected';
    });
  }, [workspace]);

  const handleClaimReview = async () => {
    setClaiming(true);
    setError(null);
    try {
      const updated = await inspectionsApi.claimForReview(scanId);
      setScanDetail(updated);
      await loadData();
      toast.info(`Inspection assigned to ${user?.email}.`, { dedupKey: `claim-${scanId}` });
    } catch (err) {
      const m = err instanceof Error ? err.message : 'Failed to claim inspection for review.';
      setError(m);
      toast.error(m);
    } finally {
      setClaiming(false);
    }
  };

  const handleConfirmApprove = async (e: React.FormEvent) => {
    e.preventDefault();
    const reason = approveComment.trim();
    if (reason.length < 5) {
      setModalError('Please provide an approval verification comment (minimum 5 characters).');
      return;
    }
    setSubmittingDecision(true);
    setModalError(null);
    setError(null);
    try {
      const updated = await inspectionsApi.approve(scanId, reason);
      setScanDetail(updated);
      setApproveModalOpen(false);
      setApproveComment('');
      await loadData();
      toast.success('Inspection approved and recorded in Review History.', {
        dedupKey: `approve-${scanId}`,
      });
    } catch (err) {
      const m = err instanceof Error ? err.message : 'Failed to approve inspection.';
      setModalError(m);
      toast.error(m);
    } finally {
      setSubmittingDecision(false);
    }
  };

  const handleConfirmReturn = async (e: React.FormEvent) => {
    e.preventDefault();
    const cleanReason = returnReason.trim();
    const combined =
      returnTags.length > 0
        ? `[${returnTags.join(', ')}] ${cleanReason}`
        : cleanReason;
    if (cleanReason.length < 5) {
      setModalError('Please provide a clear Return Reason (minimum 5 characters).');
      return;
    }
    setSubmittingDecision(true);
    setModalError(null);
    setError(null);
    try {
      const updated = await inspectionsApi.returnInspection(scanId, combined);
      setScanDetail(updated);
      setReturnModalOpen(false);
      setReturnReason('');
      setReturnTags([]);
      await loadData();
      toast.warning('Inspection returned to Inspector for correction.', {
        dedupKey: `return-${scanId}`,
      });
    } catch (err) {
      const m = err instanceof Error ? err.message : 'Failed to return inspection for correction.';
      setModalError(m);
      toast.error(m);
    } finally {
      setSubmittingDecision(false);
    }
  };

  const handleInspectorReopen = async () => {
    const cleanReason = lifecycleReason.trim() || 'Reopening returned inspection for declaration verification and resubmission';
    setLifecycleLoading(true);
    setError(null);
    try {
      const updated = await inspectionsApi.reopen(scanId, cleanReason);
      setScanDetail(updated);
      setLifecycleReason('');
      await loadData();
      toast.info('Inspection reopened. Update declarations, then resubmit for review.', {
        dedupKey: `reopen-${scanId}`,
      });
    } catch (err) {
      const m = err instanceof Error ? err.message : 'Failed to reopen returned inspection.';
      setError(m);
      toast.error(m);
    } finally {
      setLifecycleLoading(false);
    }
  };

  const handleInspectorResubmit = async () => {
    const cleanReason = lifecycleReason.trim() || 'Corrections verified and resubmitted for Reviewer verification';
    setLifecycleLoading(true);
    setError(null);
    try {
      const updated = await inspectionsApi.resubmit(scanId, cleanReason);
      setScanDetail(updated);
      setLifecycleReason('');
      await loadData();
      toast.success('Inspection resubmitted to Reviewer Review Queue.', {
        dedupKey: `resubmit-${scanId}`,
      });
    } catch (err) {
      const m = err instanceof Error ? err.message : 'Failed to resubmit inspection.';
      setError(m);
      toast.error(m);
    } finally {
      setLifecycleLoading(false);
    }
  };

  if (loading) {
    return <div className="nv-card p-10 text-center text-sm text-slate-500">Loading Inspection Workspace...</div>;
  }

  if (!workspace) {
    return <div className="bg-red-50 border border-red-200 rounded-xl p-6 text-sm text-red-800">{error || 'Inspection not found.'}</div>;
  }

  const ocrFieldEntries = Object.values(workspace.extracted_declarations || {});
  const automatedCount = workspace.findings.filter((f) => !f.manual_updated_by).length;
  const reviewerConfirmedCount = workspace.findings.filter((f) => Boolean(f.manual_updated_by)).length;
  const conf = workspace.confidence_assessment;
  const wf = workspace.workflow_explanation;
  const actorEmail = (user?.email || '').trim().toLowerCase();
  const assignedReviewerEmail = (scanDetail?.assigned_reviewer_email || '').trim().toLowerCase();
  const isSelfCreated = Boolean(
    scanDetail?.created_by && actorEmail && scanDetail.created_by.trim().toLowerCase() === actorEmail,
  );
  const assignedToMe = Boolean(assignedReviewerEmail && assignedReviewerEmail === actorEmail);
  const currentInspStatus = String(
    scanDetail?.inspection_status || workspace.inspection_status || 'OPEN',
  ).toUpperCase();
  const canClickApprove =
    canReview &&
    !isSelfCreated &&
    (user?.role === 'admin' || assignedToMe) &&
    currentInspStatus !== 'APPROVED' &&
    currentInspStatus !== 'RETURNED';
  const canClickReturn = canReview && currentInspStatus !== 'APPROVED' && currentInspStatus !== 'RETURNED';

  return (
    <div className="space-y-3 nv-fade-in">
      {error && <div role="alert" className="bg-red-50 border border-red-200 text-red-800 rounded-xl p-3 text-xs">{error}</div>}

      {/* Balanced Top-Aligned Two-Panel Workspace */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
        {/* LEFT PANEL: Large Product Evidence Viewer */}
        <div className="lg:col-span-6 min-w-0 space-y-2">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 min-w-0">
              {onBack && (
                <button
                  type="button"
                  onClick={onBack}
                  className="p-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 cursor-pointer shrink-0"
                  aria-label="Back to inspections"
                >
                  <ArrowLeft className="w-4 h-4 text-[#101D35]" />
                </button>
              )}
              <div className="min-w-0">
                <div className="text-[11px] font-mono font-bold text-[#172B49] truncate">
                  {workspace.inspection_id || workspace.scan_id} • {workspace.scan_id} • {workspace.rule_set_snapshot_id}
                </div>
                <h2 className="text-base font-bold text-[#101D35] truncate">
                  {workspace.product_context.product_name}
                </h2>
              </div>
            </div>

            {canEvaluate && (
              <button
                type="button"
                onClick={handleRunEvaluation}
                disabled={evaluating}
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#101D35] hover:bg-[#172B49] text-white text-xs font-semibold border-b-2 border-[#8DBBE8] disabled:opacity-50 cursor-pointer shrink-0"
              >
                <Play className="w-3.5 h-3.5 text-[#8DBBE8]" />
                {evaluating ? 'Evaluating...' : workspace.findings.length > 0 ? 'Re-Evaluate Rules' : 'Run OCR & Evaluate'}
              </button>
            )}
            <SpeakButton
              text={`${workspace.product_context.product_name}. ${workspace.findings.filter((f) => f.visual_indicator === 'POTENTIAL_ISSUE').length} potential issues and ${workspace.findings.filter((f) => f.visual_indicator === 'REVIEW_REQUIRED').length} checks requiring manual review.`}
              variant={workspace.findings.some((f) => f.visual_indicator === 'POTENTIAL_ISSUE') ? 'alert' : 'result'}
              compact
            />
          </div>

          <ProductImageViewer
            images={workspace.images}
            perImageOcr={workspace.per_image_ocr}
            findings={workspace.findings}
            rawUrls={rawUrls}
            procUrls={procUrls}
            activeImageId={activeImageId}
            onChangeActiveImage={setActiveImageId}
            selectedFindingId={selectedFindingId}
            selectedLineId={selectedLineId}
            focusedRegion={focusedRegion}
            onClearFocus={() => setFocusedRegion(null)}
            onSelectFinding={(f) => {
              handleSelectFinding(f);
              setTab('rules');
            }}
            onSelectOcrLine={handleSelectOcrLineOnImage}
          />

          {/* Explicit Surface Availability Strip (shows NOT PROVIDED when surface omitted) */}
          <div className="bg-white border border-slate-200 rounded-lg px-3 py-2 flex flex-wrap items-center justify-between gap-2 text-[11px]">
            <span className="font-bold text-[#101D35]">Package Surfaces:</span>
            <div className="flex flex-wrap items-center gap-1.5">
              {(['front', 'back', 'side'] as PackageSide[]).map((sd) => {
                const img = workspace.images.find((im) => im.side === sd);
                return img ? (
                  <button
                    key={sd}
                    type="button"
                    onClick={() => setActiveImageId(img.image_id)}
                    className={`px-2 py-0.5 rounded border text-[10px] font-bold uppercase cursor-pointer transition ${
                      activeImageId === img.image_id
                        ? 'bg-[#101D35] text-white border-[#101D35]'
                        : 'bg-[#EAF3FC] text-[#101D35] border-[#8DBBE8]'
                    }`}
                  >
                    {sd}: Uploaded
                  </button>
                ) : (
                  <span
                    key={sd}
                    className="px-2 py-0.5 rounded border border-slate-200 bg-slate-100 text-slate-500 text-[10px] font-semibold uppercase"
                  >
                    {sd}: NOT PROVIDED
                  </span>
                );
              })}
            </div>
          </div>

          {/* Compact Provenance Metadata Strip */}
          <div className="bg-white border border-slate-200 rounded-lg px-3 py-2 text-[11px] text-slate-600 flex flex-wrap gap-x-3 gap-y-1">
            <span><strong>Source:</strong> {workspace.provenance?.image_source_type || 'DATA NOT AVAILABLE'}</span>
            <span><strong>Owner:</strong> {workspace.provenance?.image_owner || 'DATA NOT AVAILABLE'}</span>
            <span><strong>Collected:</strong> {workspace.provenance?.collection_date || 'DATA NOT AVAILABLE'}</span>
            <span>
              <strong>Usage Permitted:</strong>{' '}
              {workspace.provenance?.usage_permitted === true
                ? 'Yes (Confirmed)'
                : workspace.provenance?.usage_permitted === false
                ? 'No / Unconfirmed'
                : 'DATA NOT AVAILABLE'}
            </span>
          </div>
        </div>

        {/* RIGHT PANEL: Summary, Visible Independent Confidence Scores & Single-Scroll Workspace Tabs */}
        <div className="lg:col-span-6 min-w-0 nv-card flex flex-col overflow-hidden">
          {/* Compact Top Inspection & Confidence Summary */}
          <div className="p-3 bg-slate-50 border-b border-slate-200 space-y-2.5 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="px-2.5 py-0.5 rounded-full nv-badge-navy font-bold text-[10px]">
                  {(workspace.inspection_status || 'OPEN').replace(/_/g, ' ')}
                </span>
                <span className="text-[11px] font-semibold text-[#172B49]">
                  Reviewer:{' '}
                  <span className={workspace.reviewer_email ? 'text-[#101D35]' : 'nv-badge-review px-2 py-0.5 rounded-full text-[10px] font-bold'}>
                    {workspace.reviewer_email || 'REVIEWER NOT ASSIGNED'}
                  </span>
                </span>
              </div>
              <div className="flex flex-wrap items-center gap-1">
                {(['PASS', 'POTENTIAL_ISSUE', 'REVIEW_REQUIRED', 'NOT_DETECTED', 'NOT_APPLICABLE'] as VisualIndicator[]).map((ind) => {
                  const meta = INDICATOR_META[ind];
                  const count =
                    ind === 'PASS'
                      ? workspace.summary.verified_count
                      : ind === 'POTENTIAL_ISSUE'
                      ? workspace.summary.potential_issue_count
                      : ind === 'REVIEW_REQUIRED'
                      ? workspace.summary.review_required_count
                      : ind === 'NOT_DETECTED'
                      ? (workspace.summary.not_detected_count ?? 0)
                      : (workspace.summary.not_applicable_count ?? 0);
                  return (
                    <span key={ind} className={`px-1.5 py-0.5 rounded border text-[10px] font-bold ${meta.badge}`}>
                      {meta.label}: {count}
                    </span>
                  );
                })}
              </div>
            </div>

            {wf && (
              <div className="text-[11px] text-slate-600 bg-white border border-slate-200 rounded px-2.5 py-1">
                <strong className="text-[#101D35]">{wf.status}:</strong> {wf.pending_action}
                {wf.return_reason && (
                  <div className="text-red-800 mt-0.5">
                    <strong>Return Reason:</strong> {wf.return_reason}
                  </div>
                )}
              </div>
            )}

            {/* Inline Inspector Reopen & Resubmit Bar for RETURNED / REOPENED Inspections */}
            {canEvaluate && !canReview && (currentInspStatus === 'RETURNED' || currentInspStatus === 'REOPENED') && (
              <div className="rounded-lg border border-amber-300 bg-amber-50/90 px-2.5 py-2 space-y-1.5 text-[11px]">
                <div className="font-bold text-amber-950">
                  {currentInspStatus === 'RETURNED'
                    ? 'Returned by Reviewer — Reopen this inspection to update OCR/declarations and resubmit.'
                    : 'Reopened for Correction — Update declarations or Re-Evaluate Rules, then Resubmit for Review.'}
                </div>
                <div className="flex flex-wrap items-center gap-1.5">
                  <input
                    value={lifecycleReason}
                    onChange={(e) => setLifecycleReason(e.target.value)}
                    placeholder={
                      currentInspStatus === 'RETURNED'
                        ? 'Reason for reopening (optional)...'
                        : 'Correction summary for Reviewer (optional)...'
                    }
                    className="nv-input flex-1 min-w-[180px] px-2.5 py-1 text-[11px] bg-white"
                  />
                  {currentInspStatus === 'RETURNED' ? (
                    <button
                      type="button"
                      disabled={lifecycleLoading}
                      onClick={() => void handleInspectorReopen()}
                      className="nv-btn-navy inline-flex items-center gap-1 px-3 py-1 rounded text-[11px] font-bold cursor-pointer disabled:opacity-50"
                    >
                      <RotateCcw className="w-3 h-3 text-[#8DBBE8]" />
                      {lifecycleLoading ? 'Reopening...' : 'Reopen Inspection'}
                    </button>
                  ) : (
                    <button
                      type="button"
                      disabled={lifecycleLoading}
                      onClick={() => void handleInspectorResubmit()}
                      className="inline-flex items-center gap-1 px-3 py-1 rounded bg-emerald-700 hover:bg-emerald-800 text-white text-[11px] font-bold cursor-pointer disabled:opacity-50"
                    >
                      <CheckCircle2 className="w-3 h-3" />
                      {lifecycleLoading ? 'Resubmitting...' : 'Resubmit for Review'}
                    </button>
                  )}
                </div>
              </div>
            )}

            <R1Summary />
            {/* Dedicated Independent A-D Confidence Assessment Strip */}
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-1.5 text-[11px]">
              <div className="bg-white border border-slate-200 rounded-md px-2 py-1.5" title={conf?.ocr_confidence.explanation}>
                <div className="text-[10px] text-slate-500 font-semibold">A. OCR Confidence</div>
                <div className="font-mono font-bold text-[#101D35]">
                  {conf?.ocr_confidence.available && conf.ocr_confidence.score !== null ? `${conf.ocr_confidence.score}%` : 'NOT RUN'}
                </div>
              </div>
              <div className="bg-white border border-slate-200 rounded-md px-2 py-1.5" title={conf?.evidence_confidence.explanation}>
                <div className="text-[10px] text-slate-500 font-semibold">B. Evidence Conf</div>
                <div className="font-mono font-bold text-[#101D35]">
                  {conf?.evidence_confidence.available && conf.evidence_confidence.score !== null ? `${conf.evidence_confidence.score}%` : 'N/A'}
                </div>
              </div>
              <div className="bg-white border border-slate-200 rounded-md px-2 py-1.5" title={conf?.rule_assessment_confidence.explanation}>
                <div className="text-[10px] text-slate-500 font-semibold">C. Rule Assessment</div>
                <div className="font-mono font-bold text-[#101D35]">
                  {conf?.rule_assessment_confidence.available && conf.rule_assessment_confidence.score !== null ? `${conf.rule_assessment_confidence.score}%` : 'NOT RUN'}
                </div>
              </div>
              <div className="bg-white border border-slate-200 rounded-md px-2 py-1.5" title="NOT AVAILABLE – VALIDATED COMPLAINT SCORING NOT IMPLEMENTED">
                <div className="text-[10px] text-slate-500 font-semibold">D. Complaint Conf</div>
                <div className="font-mono font-bold text-slate-600 text-[10px] leading-tight">
                  NOT AVAILABLE
                </div>
              </div>
            </div>
          </div>

          {/* Workspace Tabs (Reviewer 4-Tab Verification View vs Inspector 5-Tab View) */}
          <div className="bg-[#101D35] px-2 pt-2 flex flex-wrap items-center gap-1">
            {(isReviewerMode
              ? [
                  { id: 'details' as WorkspaceTab, label: 'Product Details' },
                  {
                    id: 'ocr' as WorkspaceTab,
                    label: `OCR & Declarations (${ocrFieldEntries.filter((f) => Boolean(f.extracted_value)).length})`,
                  },
                  { id: 'rules' as WorkspaceTab, label: `Legal Assessment (${workspace.findings.length})` },
                  { id: 'notes' as WorkspaceTab, label: `Review Notes (${workspace.comments.length})` },
                ]
              : [
                  { id: 'ocr' as WorkspaceTab, label: `All OCR (${ocrFieldEntries.filter((f) => Boolean(f.extracted_value)).length})` },
                  { id: 'declarations' as WorkspaceTab, label: 'Declarations' },
                  { id: 'rules' as WorkspaceTab, label: `Rules (${workspace.findings.length})` },
                  { id: 'conflicts' as WorkspaceTab, label: `Conflicts (${conflictItems.length})` },
                  { id: 'summary' as WorkspaceTab, label: 'Summary' },
                ]
            ).map((t) => {
              const active = activeTab === t.id;
              return (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => setTab(t.id)}
                  className={`px-3 py-2 rounded-t-md text-xs font-semibold whitespace-nowrap cursor-pointer transition ${
                    active ? 'bg-white text-[#101D35] border-t-2 border-t-[#8DBBE8]' : 'text-white/80 hover:text-white'
                  }`}
                >
                  {t.label}
                </button>
              );
            })}
          </div>

          <div className="p-3.5 space-y-2.5 overflow-y-auto lg:max-h-[540px]">
            {/* REVIEWER TAB 1: PRODUCT DETAILS */}
            {activeTab === 'details' && (
              <div className="space-y-3 text-xs">
                <div className="border border-slate-200 rounded-lg p-3 bg-slate-50/70 space-y-2">
                  <div className="font-bold text-[#101D35] text-sm">{workspace.product_context.product_name}</div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-[11px]">
                    <div><span className="text-slate-500">Brand:</span> <strong>{workspace.product_context.brand || 'Not specified'}</strong></div>
                    <div><span className="text-slate-500">Category:</span> <strong>{getCategoryLabel(workspace.product_context.category)}</strong></div>
                    <div><span className="text-slate-500">Inspection ID:</span> <strong className="font-mono">{workspace.inspection_id || workspace.scan_id}</strong></div>
                    <div><span className="text-slate-500">Snapshot ID:</span> <strong className="font-mono">{workspace.rule_set_snapshot_id}</strong></div>
                    <div><span className="text-slate-500">Inspector:</span> <strong>{scanDetail?.inspector?.full_name || scanDetail?.created_by || 'Field Inspector'}</strong></div>
                    <div><span className="text-slate-500">Created:</span> <strong>{scanDetail?.created_at ? formatIstDateTime(scanDetail.created_at) : 'N/A'}</strong></div>
                    <div><span className="text-slate-500">Submitted:</span> <strong>{formatIstDateTime(scanDetail?.submitted_at || workspace.workflow_explanation?.submitted_or_evaluated_at || scanDetail?.created_at, { fallback: 'N/A' })}</strong></div>
                    {scanDetail?.reviewer_assigned_at && (
                      <div><span className="text-slate-500">Reviewer Assigned:</span> <strong>{formatIstDateTime(scanDetail.reviewer_assigned_at)}</strong></div>
                    )}
                    {scanDetail?.review_started_at && (
                      <div><span className="text-slate-500">Review Started:</span> <strong>{formatIstDateTime(scanDetail.review_started_at)}</strong></div>
                    )}
                    {scanDetail?.resubmitted_at && (
                      <div><span className="text-slate-500">Resubmitted:</span> <strong>{formatIstDateTime(scanDetail.resubmitted_at)}</strong></div>
                    )}
                    {scanDetail?.last_decision_at && (
                      <div><span className="text-slate-500">{scanDetail.last_decision === 'APPROVED' ? 'Approved' : scanDetail.last_decision === 'RETURNED' ? 'Returned' : 'Decision'}:</span> <strong>{formatIstDateTime(scanDetail.last_decision_at)}</strong></div>
                    )}
                    {scanDetail?.batch_id && (
                      <div className="sm:col-span-2 bg-[#EAF3FC] border border-[#8DBBE8] rounded px-2.5 py-1.5 text-[#101D35]">
                        <strong>Batch Grouping:</strong> <span className="font-mono">{scanDetail.batch_id}</span>
                        {scanDetail.batch_position ? ` • Product #${scanDetail.batch_position}` : ''} (reviewed independently)
                      </div>
                    )}
                  </div>
                </div>
                <ConfidencePanel assessment={workspace.confidence_assessment} />
                {user && <ReportsPanel scanId={scanId} user={user} />}
              </div>
            )}
            {/* TAB 1: ALL OCR */}
            {activeTab === 'ocr' && (
              <div className="space-y-2.5 text-xs">
                {ocrFieldEntries.length === 0 ? (
                  <div className="text-center py-8 text-slate-500">
                    No OCR extraction data available yet. Click <strong>Run OCR &amp; Evaluate</strong> above.
                  </div>
                ) : (
                  ocrFieldEntries.map((field) => {
                    const correction = workspace.corrected_declarations[field.field_key];
                    const isSel = selectedFieldKey === field.field_key;
                    const bbox = field.primary_original_bbox || field.primary_bbox;
                    return (
                      <div
                        key={field.field_key}
                        onClick={() => handleSelectField(field.field_key)}
                        className={`rounded-lg border p-3 space-y-1.5 cursor-pointer transition ${
                          isSel ? 'border-[#8DBBE8] bg-[#F2F5F8]/50' : 'border-slate-200 hover:bg-slate-50'
                        }`}
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span className="font-bold text-[#101D35]">{field.label}</span>
                            <span className={`px-1.5 py-0.5 rounded border text-[10px] font-bold ${OCR_STATUS_STYLE[field.status] || 'bg-slate-100'}`}>
                              {field.status}
                            </span>
                            {correction && (
                              <span className="px-1.5 py-0.5 rounded bg-[#101D35] text-[#8DBBE8] text-[10px] font-bold">
                                CORRECTED
                              </span>
                            )}
                          </div>
                          <div className="flex items-center gap-2" onClick={(e) => e.stopPropagation()}>
                            {field.primary_side && (
                              <span className="text-[11px] text-slate-500 uppercase">
                                {field.primary_side} ({field.confidence !== null && field.confidence !== undefined ? `${field.confidence}%` : 'DATA NOT AVAILABLE'})
                              </span>
                            )}
                            {canEvaluate && (
                              <button
                                type="button"
                                onClick={() => {
                                  setEditingFieldKey(field.field_key);
                                  setCorrValue(correction?.corrected_value || field.extracted_value || '');
                                  setCorrReason('');
                                }}
                                className="inline-flex items-center gap-1 px-2 py-0.5 rounded border border-slate-300 bg-white text-[11px] font-semibold cursor-pointer"
                              >
                                <Edit3 className="w-3 h-3 text-[#8DBBE8]" /> Correct
                              </button>
                            )}
                          </div>
                        </div>

                        <div className="font-mono text-slate-800 break-words">
                          <span className="text-[10px] font-sans font-bold uppercase text-slate-500 mr-1">
                            Original OCR:
                          </span>
                          {field.extracted_value || 'DATA NOT AVAILABLE'}
                        </div>
                        {correction && (
                          <div className="bg-emerald-50 border border-emerald-200 rounded px-2.5 py-1.5 text-[11px] text-emerald-950 space-y-0.5">
                            <div>
                              <strong>Inspector Corrected:</strong>{' '}
                              <span className="font-mono font-bold">{correction.corrected_value}</span>
                            </div>
                            <div className="text-[10px] text-emerald-900">
                              Reason: {correction.correction_reason} • By {correction.corrected_by}{' '}
                              {correction.corrected_at ? `• ${formatIstDateTime(correction.corrected_at)}` : ''}
                            </div>
                          </div>
                        )}
                        <div className="text-[10px] text-slate-500">
                          {bbox
                            ? `Evidence Box [${field.primary_side}]: [${bbox.join(', ')}]`
                            : 'No bounding-box evidence location available for this field.'}
                        </div>

                        {editingFieldKey === field.field_key && (
                          <form
                            onSubmit={handleSaveCorrection}
                            onClick={(e) => e.stopPropagation()}
                            className="bg-slate-50 border border-[#8DBBE8] rounded-lg p-2.5 space-y-2 mt-1"
                          >
                            <input
                              required
                              value={corrValue}
                              onChange={(e) => setCorrValue(e.target.value)}
                              placeholder="Corrected declaration text"
                              className="w-full px-2.5 py-1.5 border border-slate-300 rounded bg-white text-xs"
                            />
                            <input
                              required
                              minLength={3}
                              value={corrReason}
                              onChange={(e) => setCorrReason(e.target.value)}
                              placeholder="Reason for manual correction"
                              className="w-full px-2.5 py-1.5 border border-slate-300 rounded bg-white text-xs"
                            />
                            <div className="flex gap-2">
                              <button
                                type="submit"
                                disabled={savingCorr}
                                className="px-3 py-1 rounded bg-[#101D35] text-white text-[11px] font-semibold cursor-pointer"
                              >
                                {savingCorr ? 'Saving...' : 'Save Correction'}
                              </button>
                              <button
                                type="button"
                                onClick={() => setEditingFieldKey(null)}
                                className="px-3 py-1 rounded border border-slate-300 bg-white text-[11px] cursor-pointer"
                              >
                                Cancel
                              </button>
                            </div>
                          </form>
                        )}
                      </div>
                    );
                  })
                )}
              </div>
            )}

            {/* TAB 2: DECLARATIONS (Logical Groups Synchronized With OCR Data) */}
            {activeTab === 'declarations' && (
              <div className="space-y-3 text-xs">
                {DECLARATION_GROUPS.map((grp) => (
                  <div key={grp.title} className="border border-slate-200 rounded-lg overflow-hidden">
                    <div className="bg-slate-50 border-b border-slate-200 px-3 py-1.5 font-bold uppercase tracking-wider text-[11px] text-[#101D35]">
                      {grp.title}
                    </div>
                    <div className="divide-y divide-slate-200">
                      {grp.keys.map(({ key, rules }) => {
                        const decl = workspace.extracted_declarations[key];
                        const corr = workspace.corrected_declarations[key];
                        const displayVal = corr?.corrected_value || decl?.normalized_value || decl?.extracted_value;
                        const isSel = selectedFieldKey === key;
                        return (
                          <button
                            key={key}
                            type="button"
                            onClick={() => handleSelectField(key)}
                            className={`w-full text-left p-2.5 space-y-1 transition cursor-pointer ${
                              isSel ? 'bg-[#F2F5F8]' : 'hover:bg-slate-50'
                            }`}
                          >
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-semibold text-[#101D35]">{decl?.label || key}</span>
                              <div className="flex items-center gap-1.5">
                                {decl?.primary_side && (
                                  <span className="inline-flex items-center gap-1 text-[10px] text-slate-600 uppercase">
                                    <Eye className="w-3 h-3 text-[#8DBBE8]" /> {decl.primary_side} ({decl.confidence}%)
                                  </span>
                                )}
                                {rules.map((r) => (
                                  <span key={r} className="px-1.5 py-0.5 rounded bg-slate-100 border border-slate-200 text-[10px] font-mono text-slate-700">
                                    {r}
                                  </span>
                                ))}
                              </div>
                            </div>
                            <div className="font-mono text-[11px] text-slate-800 break-words">
                              {displayVal || 'DATA NOT AVAILABLE'}
                            </div>
                          </button>
                        );
                      })}
                    </div>
                  </div>
                ))}
              </div>
            )}

            {/* TAB 3: RULE-BY-RULE LEGAL VERIFICATION MATRIX */}
            {activeTab === 'rules' && (
              <div className="space-y-3 text-xs">
                {workspace.findings.length === 0 ? (
                  <div className="text-center py-8 space-y-2 text-slate-500">
                    <p>No compliance findings evaluated yet.</p>
                    {canEvaluate && (
                      <button
                        type="button"
                        onClick={handleRunEvaluation}
                        className="px-3.5 py-1.5 rounded-lg bg-[#101D35] text-white font-semibold cursor-pointer"
                      >
                        Run OCR &amp; Evaluate Rules
                      </button>
                    )}
                  </div>
                ) : (
                  <>
                    {/* Accordion Expandable Rule Rows + Inline 3-Level Matrix (single clean scroll container) */}
                    <div className="border border-slate-200 rounded-lg divide-y divide-slate-200">
                      {workspace.findings.map((f) => {
                        const meta = INDICATOR_META[f.visual_indicator];
                        const Icon = meta.icon;
                        const active = selectedFinding?.finding_id === f.finding_id;
                        const hasConf = f.conflict_analysis?.conflict_status === 'Conflict detected';
                        const hasInsufficient = f.conflict_analysis?.conflict_status === 'Evidence insufficient';
                        const hasBox = Boolean(f.evidence_bbox_original || f.evidence_bbox_preprocessed);
                        return (
                          <div key={f.finding_id} className={active ? 'bg-[#F2F5F8]/40' : ''}>
                            <button
                              type="button"
                              onClick={() => handleSelectFinding(f)}
                              className={`w-full text-left px-3 py-2 flex items-center justify-between gap-2 cursor-pointer transition ${
                                active ? 'bg-[#F2F5F8] border-l-4 border-l-[#8DBBE8]' : 'hover:bg-slate-50'
                              }`}
                            >
                              <div className="min-w-0">
                                <div className="flex items-center gap-1.5 flex-wrap">
                                  <span className="font-mono font-bold text-[#101D35]">{f.finding_id}</span>
                                  <span className="font-semibold text-[#101D35] truncate">{f.rule_number_subrule}</span>
                                  {hasConf && (
                                    <span className="px-1.5 py-0.5 rounded bg-red-100 text-red-900 text-[10px] font-bold">
                                      CONFLICT
                                    </span>
                                  )}
                                  {hasInsufficient && (
                                    <span className="px-2 py-0.5 rounded-full nv-badge-review text-[10px] font-bold">
                                      EVIDENCE GAP
                                    </span>
                                  )}
                                </div>
                                <div className="text-[11px] text-slate-600 truncate">{f.rule_title}</div>
                              </div>

                              <div className="flex items-center gap-1.5 shrink-0">
                                <span className="text-[10px] text-slate-500">{hasBox ? 'Located' : 'No Box'}</span>
                                <span className={`inline-flex items-center gap-1 px-1.5 py-0.5 rounded border text-[10px] font-bold ${meta.badge}`}>
                                  <Icon className="w-3 h-3" /> {meta.label}
                                </span>
                              </div>
                            </button>

                            {active && (
                              <div className="p-2.5 border-t border-[#8DBBE8]/30 bg-white">
                                <RuleMatrixDetail
                                  finding={f}
                                  canEvaluate={canEvaluate}
                                  canReview={canReview}
                                  onFocusImage={handleSelectFinding}
                                  onStartEditStatus={(tgt) => {
                                    setEditingFindingId(tgt.finding_id);
                                    setNextIndicator(tgt.visual_indicator);
                                    setStatusReason('');
                                  }}
                                  onStartComment={(tgt) => {
                                    setCommentFindingId(tgt.finding_id);
                                    if (isReviewerMode) {
                                      setTab('notes');
                                    } else {
                                      setTab('summary');
                                      setSummarySubTab('comments');
                                    }
                                  }}
                                />
                              </div>
                            )}
                          </div>
                        );
                      })}
                    </div>

                    {/* Manual Reviewer Override Form */}
                    {editingFindingId && (
                      <form onSubmit={handleSaveFindingStatus} className="bg-slate-50 border border-[#8DBBE8] rounded-lg p-3 space-y-2">
                        <div className="font-bold text-[#101D35]">Override Verification Status ({editingFindingId})</div>
                        <select
                          value={nextIndicator}
                          onChange={(e) => setNextIndicator(e.target.value as VisualIndicator)}
                          className="w-full px-2.5 py-1.5 border border-slate-300 rounded bg-white text-xs"
                        >
                          <option value="PASS">PASS</option>
                          <option value="POTENTIAL_ISSUE">POTENTIAL ISSUE</option>
                          <option value="REVIEW_REQUIRED">REVIEW REQUIRED</option>
                          <option value="NOT_DETECTED">NOT DETECTED</option>
                          <option value="NOT_APPLICABLE">NOT APPLICABLE</option>
                        </select>
                        <input
                          required
                          minLength={3}
                          value={statusReason}
                          onChange={(e) => setStatusReason(e.target.value)}
                          placeholder="Reviewer rationale (required for audit trail)"
                          className="w-full px-2.5 py-1.5 border border-slate-300 rounded bg-white text-xs"
                        />
                        <div className="flex gap-2">
                          <button
                            type="submit"
                            disabled={savingStatus}
                            className="px-3 py-1 rounded bg-[#101D35] text-white text-xs font-semibold cursor-pointer"
                          >
                            {savingStatus ? 'Saving...' : 'Confirm Status'}
                          </button>
                          <button
                            type="button"
                            onClick={() => setEditingFindingId(null)}
                            className="px-3 py-1 rounded border border-slate-300 bg-white text-xs cursor-pointer"
                          >
                            Cancel
                          </button>
                        </div>
                      </form>
                    )}
                  </>
                )}
              </div>
            )}

            {/* TAB 4: GENUINE CONFLICTS & EVIDENCE COVERAGE GAPS (kept strictly separate!) */}
            {activeTab === 'conflicts' && (
              <div className="space-y-3 text-xs">
                <div className="space-y-2">
                  <div className="text-[11px] font-bold uppercase tracking-wider text-[#101D35]">
                    Contradictory / Cross-Side Conflicts ({conflictItems.length})
                  </div>
                  {conflictItems.length === 0 ? (
                    <div className="border border-emerald-200 bg-emerald-50 rounded-lg p-3 text-emerald-900">
                      No cross-side declaration conflicts or contradictory values detected.
                    </div>
                  ) : (
                    conflictItems.map((f) => {
                      const ca = f.conflict_analysis!;
                      return (
                        <div
                          key={f.finding_id}
                          onClick={() => handleSelectFinding(f)}
                          className="border border-red-200 bg-red-50/70 text-red-950 rounded-lg p-3 space-y-1 cursor-pointer"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-bold">{ca.conflict_status} — {f.rule_number_subrule}</span>
                            <span className="font-mono text-[10px] font-bold">{f.rule_id}</span>
                          </div>
                          {ca.conflict_type && <div className="text-[11px]"><strong>Type:</strong> {ca.conflict_type}</div>}
                          {(ca.first_value || ca.second_value) && (
                            <div className="font-mono text-[11px]">
                              Value 1: {ca.first_value || '—'}{ca.second_value ? ` | Value 2: ${ca.second_value}` : ''}
                            </div>
                          )}
                          <div className="text-[11px]">
                            <strong>Sides:</strong> {ca.relevant_sides.join(', ') || 'None'}
                            {ca.ocr_confidence !== null && ca.ocr_confidence !== undefined && ` • OCR Conf: ${ca.ocr_confidence}%`}
                          </div>
                          <div className="text-[11px]">{ca.explanation}</div>
                        </div>
                      );
                    })
                  )}
                </div>

                {evidenceGapItems.length > 0 && (
                  <div className="space-y-2 pt-2 border-t border-slate-200">
                    <div className="text-[11px] font-bold uppercase tracking-wider text-[#172B49]">
                      Evidence Coverage &amp; Manual Verification Gaps ({evidenceGapItems.length})
                    </div>
                    {evidenceGapItems.map((f) => {
                      const ca = f.conflict_analysis!;
                      const tone =
                        ca.conflict_status === 'Evidence insufficient'
                          ? 'border-[#8DBBE8]/65 bg-[#EBF3FB]/60 text-[#101D35]'
                          : 'border-[#B9C9D9] bg-[#F2F5F8] text-[#172B49]';
                      return (
                        <div
                          key={f.finding_id}
                          onClick={() => handleSelectFinding(f)}
                          className={`border rounded-lg p-3 space-y-1 cursor-pointer ${tone}`}
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-bold">{ca.conflict_status} — {f.rule_number_subrule}</span>
                            <span className="font-mono text-[10px] font-bold">{f.rule_id}</span>
                          </div>
                          {ca.conflict_type && <div className="text-[11px]"><strong>Note:</strong> {ca.conflict_type}</div>}
                          <div className="text-[11px]">
                            <strong>Sides:</strong> {ca.relevant_sides.join(', ') || 'None'}
                            {ca.ocr_confidence !== null && ca.ocr_confidence !== undefined && ` • OCR Conf: ${ca.ocr_confidence}%`}
                          </div>
                          <div className="text-[11px]">{ca.explanation}</div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            )}

            {/* TAB 5: SUMMARY, CONFIDENCE, SCOPE, COMMENTS & REPORTS */}
            {activeTab === 'summary' && (
              <div className="space-y-3 text-xs">
                {/* Concise Result Synthesis */}
                <div className="border border-slate-200 rounded-lg p-3 bg-slate-50/70 space-y-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-bold text-[#101D35]">Preliminary Inspection Synthesis</span>
                    <span className="px-2 py-0.5 rounded bg-[#101D35] text-[#8DBBE8] font-bold text-[10px]">
                      {workspace.status}
                    </span>
                  </div>
                  <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 text-[11px]">
                    <div><span className="text-slate-500">Product:</span> <strong className="text-[#101D35]">{workspace.product_context.product_name}</strong></div>
                    <div><span className="text-slate-500">Category:</span> <strong>{getCategoryLabel(workspace.product_context.category)}</strong></div>
                    <div><span className="text-slate-500">Applicable Rules:</span> <strong>{workspace.summary.total_findings}</strong></div>
                    <div><span className="text-slate-500">OCR Conf:</span> <strong>{workspace.confidence_assessment?.ocr_confidence.score ?? 'N/A'}%</strong></div>
                    <div><span className="text-slate-500">Evidence Conf:</span> <strong>{workspace.confidence_assessment?.evidence_confidence.score ?? 'N/A'}%</strong></div>
                    <div><span className="text-slate-500">Automated / Confirmed:</span> <strong>{automatedCount} / {reviewerConfirmedCount}</strong></div>
                  </div>
                  <div className="text-[10px] text-slate-500 flex items-center gap-1 pt-1 border-t border-slate-200">
                    <ShieldAlert className="w-3.5 h-3.5 text-[#172B49] shrink-0" />
                    <span>Preliminary screening summary only — not an official government compliance certification.</span>
                  </div>
                </div>

                {/* Summary Section Switcher */}
                <div className="flex flex-wrap gap-1.5 border-b border-slate-200 pb-2">
                  {[
                    { id: 'confidence' as SummarySubTab, label: 'Confidence Scores', icon: BookOpen },
                    { id: 'details' as SummarySubTab, label: 'Scope & Provenance', icon: Edit3 },
                    { id: 'comments' as SummarySubTab, label: `Notes & History (${workspace.comments.length})`, icon: History },
                    { id: 'reports' as SummarySubTab, label: 'PDF / DOCX Reports', icon: FileText },
                  ].map((st) => {
                    const Icon = st.icon;
                    return (
                      <button
                        key={st.id}
                        type="button"
                        onClick={() => setSummarySubTab(st.id)}
                        className={`flex items-center gap-1 px-2.5 py-1 rounded-md text-[11px] font-semibold cursor-pointer ${
                          summarySubTab === st.id
                            ? 'bg-[#101D35] text-white'
                            : 'bg-slate-100 text-[#101D35] hover:bg-slate-200'
                        }`}
                      >
                        <Icon className="w-3 h-3 text-[#8DBBE8]" /> {st.label}
                      </button>
                    );
                  })}
                </div>

                {summarySubTab === 'confidence' && <ConfidencePanel assessment={workspace.confidence_assessment} />}

                {summarySubTab === 'details' && (
                  <MetadataDetailsEditor
                    scanId={scanId}
                    productContext={workspace.product_context}
                    calibration={workspace.calibration}
                    provenance={workspace.provenance}
                    canEdit={canEvaluate}
                    onUpdated={loadData}
                  />
                )}

                {summarySubTab === 'comments' && (
                  <div className="space-y-3">
                    {canPostComment && (
                      <form onSubmit={handleAddComment} className="space-y-2 border border-slate-200 rounded-lg p-3 bg-slate-50">
                        <div className="flex items-center gap-2 font-bold text-[#101D35]">
                          <MessageSquarePlus className="w-4 h-4 text-[#8DBBE8]" /> Add Inspector / Reviewer Note
                        </div>
                        <select
                          value={commentFindingId}
                          onChange={(e) => setCommentFindingId(e.target.value)}
                          className="w-full px-2.5 py-1.5 border border-slate-300 rounded bg-white text-xs"
                        >
                          <option value="">General Inspection Comment</option>
                          {workspace.findings.map((f) => (
                            <option key={f.finding_id} value={f.finding_id}>
                              {f.finding_id}: {f.rule_number_subrule}
                            </option>
                          ))}
                        </select>
                        <textarea
                          required
                          rows={2}
                          value={commentText}
                          onChange={(e) => setCommentText(e.target.value)}
                          placeholder="Record visual observation or justification..."
                          className="w-full px-2.5 py-1.5 border border-slate-300 rounded bg-white text-xs"
                        />
                        <button
                          type="submit"
                          disabled={savingComment}
                          className="px-3 py-1.5 rounded bg-[#101D35] text-white text-xs font-semibold cursor-pointer"
                        >
                          {savingComment ? 'Posting...' : 'Post Note'}
                        </button>
                      </form>
                    )}

                    <div className="space-y-1.5">
                      <div className="font-bold text-[#101D35]">Review History ({workspace.review_history.length})</div>
                      {workspace.review_history.map((h) => (
                        <div key={h.action_id} className="border border-slate-200 rounded p-2 text-[11px] bg-white">
                          <div className="flex justify-between font-semibold text-[#101D35]">
                            <span>{h.action_type}</span>
                            <span className="text-slate-400">{formatIstDateTime(h.timestamp)}</span>
                          </div>
                          <div className="text-slate-700">{h.summary}</div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {summarySubTab === 'reports' && user && <ReportsPanel scanId={scanId} user={user} />}
              </div>
            )}

            {/* REVIEWER TAB 4: REVIEW NOTES & PRESERVED HISTORY */}
            {activeTab === 'notes' && (
              <div className="space-y-3 text-xs">
                {canPostComment && (
                  <form onSubmit={handleAddComment} className="space-y-2 border border-slate-200 rounded-lg p-3 bg-slate-50">
                    <div className="flex items-center gap-2 font-bold text-[#101D35]">
                      <MessageSquarePlus className="w-4 h-4 text-[#8DBBE8]" /> Add Reviewer Observation / Discrepancy Note
                    </div>
                    <select
                      value={commentFindingId}
                      onChange={(e) => setCommentFindingId(e.target.value)}
                      className="w-full px-2.5 py-1.5 border border-slate-300 rounded bg-white text-xs"
                    >
                      <option value="">General Review Note</option>
                      {workspace.findings.map((f) => (
                        <option key={f.finding_id} value={f.finding_id}>
                          {f.finding_id}: {f.rule_number_subrule}
                        </option>
                      ))}
                    </select>
                    <textarea
                      required
                      rows={3}
                      value={commentText}
                      onChange={(e) => setCommentText(e.target.value)}
                      placeholder="Document evidence observations, missing declarations, or required Inspector corrections..."
                      className="w-full px-2.5 py-1.5 border border-slate-300 rounded bg-white text-xs"
                    />
                    <button
                      type="submit"
                      disabled={savingComment}
                      className="px-3 py-1.5 rounded bg-[#101D35] text-white text-xs font-semibold cursor-pointer"
                    >
                      {savingComment ? 'Saving Note...' : 'Save Review Note'}
                    </button>
                  </form>
                )}

                <div className="space-y-1.5">
                  <div className="font-bold text-[#101D35]">Saved Review Comments ({workspace.comments.length})</div>
                  {workspace.comments.length === 0 ? (
                    <div className="border border-slate-200 rounded p-3 text-slate-500">No comments recorded yet.</div>
                  ) : (
                    workspace.comments.map((c) => (
                      <div key={c.comment_id} className="border border-slate-200 rounded p-2.5 bg-white space-y-0.5">
                        <div className="flex justify-between text-[11px] font-semibold text-[#101D35]">
                          <span>{c.author_email} ({c.author_role})</span>
                          <span className="text-slate-400">{formatIstDateTime(c.created_at)}</span>
                        </div>
                        <div className="text-slate-700">{c.text}</div>
                      </div>
                    ))
                  )}
                </div>

                <div className="space-y-1.5">
                  <div className="font-bold text-[#101D35]">Decision &amp; Review History ({workspace.review_history.length})</div>
                  {workspace.review_history.map((h) => (
                    <div key={h.action_id} className="border border-slate-200 rounded p-2 text-[11px] bg-white">
                      <div className="flex justify-between font-semibold text-[#101D35]">
                        <span>{h.action_type}</span>
                        <span className="text-slate-400">{formatIstDateTime(h.timestamp)}</span>
                      </div>
                      <div className="text-slate-700">{h.summary}</div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>

          {/* Primary Reviewer Decision Action Bar */}
          {canReview && (
            <div className="border-t border-[#B9C9D9] bg-[#EAF3FC]/80 p-3.5 space-y-2.5 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <div className="font-extrabold text-[#101D35]">Workflow Review Decision</div>
                  <div className="text-[11px] text-[#172B49]/80">
                    {isSelfCreated
                      ? 'Self-approval blocked: creators cannot approve their own inspection.'
                      : assignedToMe
                      ? `Assigned to ${user?.email} • Ready for verification decision.`
                      : assignedReviewerEmail
                      ? `Assigned to ${assignedReviewerEmail}.`
                      : 'Unassigned inspection — assign to yourself before Approval.'}
                  </div>
                </div>
                {!assignedReviewerEmail && !isSelfCreated && user?.role === 'reviewer' && (
                  <button
                    type="button"
                    disabled={claiming}
                    onClick={() => void handleClaimReview()}
                    className="nv-btn-ice px-3 py-1.5 rounded-lg text-[11px] font-bold cursor-pointer disabled:opacity-50"
                  >
                    {claiming ? 'Assigning...' : 'Assign to Me & Start Review'}
                  </button>
                )}
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  disabled={!canClickApprove}
                  onClick={() => {
                    setModalError(null);
                    setApproveModalOpen(true);
                  }}
                  title={
                    currentInspStatus === 'APPROVED'
                      ? 'Already APPROVED'
                      : isSelfCreated
                      ? 'Creators cannot approve their own inspection'
                      : !assignedToMe && user?.role === 'reviewer'
                      ? 'Assign inspection to yourself before Approval'
                      : 'Approve Inspection'
                  }
                  className="flex-1 min-w-[160px] py-2 px-3.5 rounded-lg bg-emerald-700 hover:bg-emerald-800 text-white font-bold text-xs inline-flex items-center justify-center gap-1.5 cursor-pointer disabled:opacity-45 disabled:cursor-not-allowed transition"
                >
                  <CheckCircle2 className="w-4 h-4" />
                  APPROVE INSPECTION
                </button>

                <button
                  type="button"
                  disabled={!canClickReturn}
                  onClick={() => {
                    setModalError(null);
                    setReturnModalOpen(true);
                  }}
                  className="flex-1 min-w-[170px] py-2 px-3.5 rounded-lg bg-red-700 hover:bg-red-800 text-white font-bold text-xs inline-flex items-center justify-center gap-1.5 cursor-pointer disabled:opacity-45 disabled:cursor-not-allowed transition"
                >
                  <AlertTriangle className="w-4 h-4" />
                  RETURN FOR CORRECTION
                </button>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Approve Confirmation Dialog */}
      {approveModalOpen && (
        <div role="dialog" aria-modal="true" aria-label="Confirm Inspection Approval" className="fixed inset-0 z-50 bg-black/55 flex items-center justify-center p-4">
          <form noValidate onSubmit={handleConfirmApprove} className="bg-white rounded-2xl border border-[#B9C9D9] max-w-md w-full p-5 space-y-3 text-xs shadow-2xl">
            <h3 className="text-sm font-extrabold text-[#101D35]">Confirm Workflow Approval</h3>
            {modalError && (
              <div role="alert" className="bg-red-50 border border-red-200 text-red-800 rounded-lg p-2.5 text-[11px] font-semibold">
                {modalError}
              </div>
            )}
            <p className="text-[#172B49]">
              Approve <strong>{workspace.product_context.product_name}</strong> ({workspace.inspection_id || workspace.scan_id}) as{' '}
              <strong>{user?.email}</strong>.
            </p>
            <div className="rounded-lg bg-[#EAF3FC] border border-[#8DBBE8] p-2.5 text-[11px] text-[#101D35]">
              Note: Workflow approval records reviewer verification only. It does not issue an official government certificate or final legal determination.
            </div>
            <div>
              <label className="block font-bold text-[#101D35] mb-1">
                Mandatory Review Approval Comment <span className="text-red-700">*</span>
              </label>
              <textarea
                required
                minLength={5}
                rows={3}
                value={approveComment}
                onChange={(e) => {
                  setApproveComment(e.target.value);
                  if (modalError) setModalError(null);
                }}
                placeholder="Summarize evidence and rule checks verified before approval (min 5 characters)..."
                className="nv-input w-full p-2.5 text-xs"
              />
            </div>
            <div className="flex justify-end gap-2 pt-1">
              <button
                type="button"
                onClick={() => {
                  setModalError(null);
                  setApproveModalOpen(false);
                }}
                className="nv-btn-secondary px-3.5 py-1.5 rounded-lg font-semibold cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={submittingDecision}
                className="px-4 py-1.5 rounded-lg bg-emerald-700 text-white font-bold cursor-pointer disabled:opacity-50"
              >
                {submittingDecision ? 'Approving...' : 'Confirm Workflow Approval'}
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Return for Correction Dialog */}
      {returnModalOpen && (
        <div role="dialog" aria-modal="true" aria-label="Return Inspection for Correction" className="fixed inset-0 z-50 bg-black/55 flex items-center justify-center p-4">
          <form noValidate onSubmit={handleConfirmReturn} className="bg-white rounded-2xl border border-[#B9C9D9] max-w-md w-full p-5 space-y-3 text-xs shadow-2xl">
            <h3 className="text-sm font-extrabold text-red-900">Return Inspection for Correction</h3>
            {modalError && (
              <div role="alert" className="bg-red-50 border border-red-200 text-red-800 rounded-lg p-2.5 text-[11px] font-semibold">
                {modalError}
              </div>
            )}
            <p className="text-[#172B49]">
              Send <strong>{workspace.product_context.product_name}</strong> back to Inspector <strong>{scanDetail?.created_by || 'Inspector'}</strong> for correction and resubmission.
            </p>
            <div className="space-y-1.5">
              <div className="font-bold text-[#101D35]">Select Specific Discrepancy Tags (Optional)</div>
              <div className="flex flex-wrap gap-1.5">
                {['Missing/Unclear MRP', 'Net Quantity Mismatch', 'Manufacturer Address Incomplete', 'OCR Correction Needed', 'Image Quality / Blur'].map((tag) => {
                  const checked = returnTags.includes(tag);
                  return (
                    <button
                      key={tag}
                      type="button"
                      onClick={() =>
                        setReturnTags((prev) =>
                          prev.includes(tag) ? prev.filter((x) => x !== tag) : [...prev, tag],
                        )
                      }
                      className={`px-2 py-1 rounded-md border text-[10px] font-semibold cursor-pointer ${
                        checked
                          ? 'bg-red-700 text-white border-red-700'
                          : 'bg-slate-50 text-[#172B49] border-slate-300'
                      }`}
                    >
                      {tag}
                    </button>
                  );
                })}
              </div>
            </div>
            <div>
              <label className="block font-bold text-[#101D35] mb-1">
                Mandatory Return Reason <span className="text-red-700">*</span>
              </label>
              <textarea
                required
                minLength={5}
                rows={3}
                value={returnReason}
                onChange={(e) => setReturnReason(e.target.value)}
                placeholder="Explain required evidence recapture or OCR/declaration fixes..."
                className="nv-input w-full p-2.5 text-xs"
              />
            </div>
            <div className="flex justify-end gap-2 pt-1">
              <button
                type="button"
                onClick={() => setReturnModalOpen(false)}
                className="nv-btn-secondary px-3.5 py-1.5 rounded-lg font-semibold cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={submittingDecision}
                className="px-4 py-1.5 rounded-lg bg-red-700 text-white font-bold cursor-pointer disabled:opacity-50"
              >
                {submittingDecision ? 'Returning...' : 'Confirm Return'}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
};
