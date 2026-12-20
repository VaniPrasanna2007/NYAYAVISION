import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertCircle,
  AlertTriangle,
  ArrowLeft,
  BookOpen,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Download,
  ExternalLink,
  Eye,
  FileCheck2,
  FileText,
  History,
  Loader2,
  Maximize2,
  Minimize2,
  Plus,
  RefreshCw,
  RotateCcw,
  Settings2,
  ShieldAlert,
  X,
  ZoomIn,
  ZoomOut,
} from 'lucide-react';
import { getStoredToken } from '../../api/client';
import { evidenceApi } from '../../api/evidenceApi';
import { reportsApi } from '../../api/reportsApi';
import { useToast } from '../../context/ToastContext';
import type {
  EvidenceWorkspaceResponse,
  PrioritizedDeclarationRow,
} from '../../types/evidence';
import type { InspectionScanResponse, PackageSide } from '../../types/inspection';
import type { LiveSideStatus } from '../../types/livePipeline';
import type { ScanOCRResponse } from '../../types/ocr';
import { StatusBadge } from '../ui/DesignPrimitives';
import { SpeakButton } from '../ui/SpeakButton';
import { MetadataDetailsEditor } from './MetadataDetailsEditor';
import { getCategoryLabel, isActiveFoodCategory } from '../../utils/categories';
import { formatIstDateTime } from '../../utils/dateTime';

export interface CompletedInspectionResultsViewProps {
  scan: InspectionScanResponse;
  ocr?: ScanOCRResponse | null;
  evidence: EvidenceWorkspaceResponse;
  sidesState: Record<string, LiveSideStatus>;
  sidePreviewUrls: Partial<Record<PackageSide, string>>;
  onBackToInspections?: () => void;
  onResetNewScan?: () => void;
  onOpenOcr?: (scanId: string) => void;
  onOpenEvidence?: (scanId: string) => void;
  onOpenReports?: (scanId: string) => void;
  onRefreshTerminalScan?: () => Promise<void>;
  onRefreshResults?: () => Promise<void>;
}

type RuleFilterTab = 'all' | 'issues' | 'review' | 'not_detected' | 'passed' | 'special';

interface PersistedViewPrefs {
  showAdditionalEvals?: boolean;
  showAllRules?: boolean;
  ruleFilter?: RuleFilterTab;
  showPostMeta?: boolean;
  showAllCorrections?: boolean;
  scrollY?: number;
}

interface SourceImageModalState {
  side: PackageSide;
  imageId: string;
  fieldKey: string;
  fieldLabel: string;
  detectionStatus: string;
  originalOcrValue?: string | null;
  correctedValue?: string | null;
  confidence?: number | null;
  bbox?: [number, number, number, number] | null;
  origWidth?: number;
  origHeight?: number;
}

const CANONICAL_SIDE_ORDER: PackageSide[] = ['front', 'back', 'side'];

function readViewPrefs(scanId: string): PersistedViewPrefs {
  try {
    const raw = sessionStorage.getItem(`nv_results_view_${scanId}`);
    if (!raw) return {};
    return JSON.parse(raw) as PersistedViewPrefs;
  } catch {
    return {};
  }
}

export const CompletedInspectionResultsView: React.FC<CompletedInspectionResultsViewProps> = ({
  scan,
  ocr,
  evidence,
  sidesState,
  sidePreviewUrls,
  onBackToInspections,
  onResetNewScan,
  onOpenOcr,
  onOpenEvidence,
  onOpenReports,
  onRefreshTerminalScan,
  onRefreshResults,
}) => {
  const initialPrefs = useMemo(() => readViewPrefs(scan.scan_id), [scan.scan_id]);

  const [showAdditionalEvals, setShowAdditionalEvals] = useState<boolean>(
    initialPrefs.showAdditionalEvals ?? false,
  );
  const [showAllRules, setShowAllRules] = useState<boolean>(
    initialPrefs.showAllRules ?? false,
  );
  const [ruleFilter, setRuleFilter] = useState<RuleFilterTab>(initialPrefs.ruleFilter || 'all');
  const [showPostMeta, setShowPostMeta] = useState<boolean>(initialPrefs.showPostMeta ?? false);
  const [showAllCorrections, setShowAllCorrections] = useState<boolean>(
    initialPrefs.showAllCorrections ?? false,
  );

  const toast = useToast();
  const [downloadingPdf, setDownloadingPdf] = useState(false);
  const [reprocessing, setReprocessing] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  // Lazy On-Demand Source Image Modal with zoom, pan, fit, fullscreen
  const [sourceModal, setSourceModal] = useState<SourceImageModalState | null>(null);
  const [modalImageUrl, setModalImageUrl] = useState<string | null>(null);
  const [modalImageLoading, setModalImageLoading] = useState(false);
  const [modalImageError, setModalImageError] = useState<string | null>(null);
  const [modalNaturalDims, setModalNaturalDims] = useState<{ w: number; h: number } | null>(null);
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [fullscreen, setFullscreen] = useState(false);
  const draggingRef = useRef<{ active: boolean; startX: number; startY: number; origX: number; origY: number }>({
    active: false,
    startX: 0,
    startY: 0,
    origX: 0,
    origY: 0,
  });

  // Restore scroll position once on mount/scan change
  useEffect(() => {
    const prefs = readViewPrefs(scan.scan_id);
    if (typeof prefs.scrollY === 'number' && prefs.scrollY > 0) {
      const targetY = prefs.scrollY;
      requestAnimationFrame(() => {
        window.scrollTo({ top: targetY, behavior: 'instant' as ScrollBehavior });
      });
    }
  }, [scan.scan_id]);

  // Persist tab / section expand preferences & debounced scroll position
  useEffect(() => {
    const savePrefs = (scrollPos?: number) => {
      try {
        const cur = readViewPrefs(scan.scan_id);
        sessionStorage.setItem(
          `nv_results_view_${scan.scan_id}`,
          JSON.stringify({
            ...cur,
            showAdditionalEvals,
            showAllRules,
            ruleFilter,
            showPostMeta,
            showAllCorrections,
            scrollY: typeof scrollPos === 'number' ? scrollPos : window.scrollY,
          }),
        );
      } catch {
        // Ignore storage write errors
      }
    };
    savePrefs();

    let timer: number | undefined;
    const onScroll = () => {
      window.clearTimeout(timer);
      timer = window.setTimeout(() => savePrefs(window.scrollY), 150);
    };
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => {
      window.clearTimeout(timer);
      window.removeEventListener('scroll', onScroll);
    };
  }, [scan.scan_id, showAdditionalEvals, showAllRules, ruleFilter, showPostMeta, showAllCorrections]);

  // Reset modal pan/zoom when opening a different evidence region
  useEffect(() => {
    setZoom(1);
    setPan({ x: 0, y: 0 });
    setFullscreen(false);
    if (!sourceModal) {
      setModalImageUrl(null);
      setModalImageError(null);
      setModalNaturalDims(null);
      return;
    }

    const existingUrl = sidePreviewUrls[sourceModal.side];
    if (existingUrl) {
      setModalImageUrl(existingUrl);
      setModalImageLoading(false);
      return;
    }
    if (!sourceModal.imageId) {
      setModalImageUrl(null);
      setModalImageError(`Source image for ${sourceModal.side.toUpperCase()} panel is unavailable.`);
      setModalImageLoading(false);
      return;
    }

    let cancelled = false;
    let createdBlobUrl: string | null = null;
    setModalImageLoading(true);
    setModalImageError(null);

    const token = getStoredToken();
    fetch(
      `/api/v1/inspections/${encodeURIComponent(scan.scan_id)}/images/${encodeURIComponent(sourceModal.imageId)}/raw`,
      { headers: token ? { Authorization: `Bearer ${token}` } : {} },
    )
      .then(async (res) => {
        if (!res.ok) throw new Error(`Unable to load source image (${res.status}).`);
        const blob = await res.blob();
        createdBlobUrl = URL.createObjectURL(blob);
        if (!cancelled) setModalImageUrl(createdBlobUrl);
      })
      .catch((err) => {
        if (!cancelled) {
          setModalImageError(err instanceof Error ? err.message : 'Failed to load source image.');
        }
      })
      .finally(() => {
        if (!cancelled) setModalImageLoading(false);
      });

    return () => {
      cancelled = true;
      if (createdBlobUrl) URL.revokeObjectURL(createdBlobUrl);
    };
  }, [sourceModal, scan.scan_id, sidePreviewUrls]);

  useEffect(() => {
    if (!sourceModal) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setSourceModal(null);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [sourceModal]);

  const handleDownloadReport = async () => {
    if (downloadingPdf) return;
    setDownloadingPdf(true);
    setActionError(null);
    try {
      const existing = scan.generated_reports || [];
      let target = existing.length > 0 ? existing[existing.length - 1] : null;
      if (!target) {
        target = await reportsApi.generate(
          scan.scan_id,
          'Inspector preliminary results PDF export',
        );
        if (onRefreshTerminalScan) {
          await onRefreshTerminalScan();
        }
        toast.success(`Report ${target.report_id} (v${target.version}) generated.`);
      }
      await reportsApi.download(scan.scan_id, target.report_id, target.version, 'pdf');
      toast.info(`Downloaded PDF report ${target.report_id} (v${target.version}).`, {
        dedupKey: `pdf-${target.report_id}`,
      });
    } catch (err) {
      const m = err instanceof Error ? err.message : 'Unable to export inspection PDF report.';
      setActionError(m);
      toast.error(m);
    } finally {
      setDownloadingPdf(false);
    }
  };

  const handleAuthorizedReprocess = async () => {
    if (reprocessing) return;
    setReprocessing(true);
    setActionError(null);
    try {
      await evidenceApi.evaluate(scan.scan_id);
      if (onRefreshResults) {
        await onRefreshResults();
      } else if (onRefreshTerminalScan) {
        await onRefreshTerminalScan();
      }
      toast.success('Re-evaluated Legal Metrology rules against latest OCR data.');
    } catch (err) {
      const m = err instanceof Error ? err.message : 'Rule re-evaluation failed.';
      setActionError(m);
      toast.error(m);
    } finally {
      setReprocessing(false);
    }
  };

  const extractedMap = useMemo(
    () => ocr?.extracted_declarations || evidence.extracted_declarations || {},
    [ocr, evidence.extracted_declarations],
  );
  const correctedMap = useMemo(
    () => ocr?.corrected_declarations || evidence.corrected_declarations || {},
    [ocr, evidence.corrected_declarations],
  );
  const correctionHistory = ocr?.correction_history || [];

  const imageBySide = useMemo(() => {
    const map: Partial<Record<PackageSide, (typeof scan.images)[number]>> = {};
    scan.images.forEach((img) => {
      map[img.side] = img;
    });
    return map;
  }, [scan.images]);

  const notProvidedSides = useMemo(
    () =>
      CANONICAL_SIDE_ORDER.filter(
        (s) => (sidesState[s] || 'NOT_PROVIDED') === 'NOT_PROVIDED' && !imageBySide[s],
      ),
    [sidesState, imageBySide],
  );

  // Build prioritized declarations from backend list (or deterministic local fallback if absent)
  const prioritizedRows: PrioritizedDeclarationRow[] = useMemo(() => {
    if (evidence.prioritized_declarations && evidence.prioritized_declarations.length > 0) {
      return evidence.prioritized_declarations;
    }
    const findingByDecl: Record<string, (typeof evidence.findings)[number]> = {};
    evidence.findings.forEach((f) => {
      if (f.declaration_key && !findingByDecl[f.declaration_key]) {
        findingByDecl[f.declaration_key] = f;
      }
    });
    const isImported = Boolean(scan.product_context.is_imported);
    const catLow = (scan.product_context.category || '').toLowerCase();
    const isFood =
      Boolean(scan.product_context.is_food) ||
      isActiveFoodCategory(catLow) ||
      catLow === 'retail_food';
    const isCosmetic = catLow === 'cosmetics_toiletries';

    return Object.values(extractedMap).map((d) => {
      const corr = correctedMap[d.field_key];
      const effVal = corr?.corrected_value || d.extracted_value || null;
      const isConditionalKey =
        d.field_key === 'packer_details' ||
        d.field_key === 'unit_sale_price' ||
        d.field_key === 'other_declarations' ||
        (!isImported && ['importer_details', 'import_details', 'country_of_origin'].includes(d.field_key)) ||
        (!isFood && !isCosmetic && d.field_key === 'best_before_expiry');

      const applicable =
        d.field_key === 'packer_details' || d.field_key === 'other_declarations'
          ? Boolean(effVal)
          : ['importer_details', 'import_details', 'country_of_origin'].includes(d.field_key)
          ? isImported
          : d.field_key === 'best_before_expiry'
          ? isFood || isCosmetic
          : true;

      const linked = findingByDecl[d.field_key];
      let detectionStatus = 'NOT_DETECTED';
      if (!applicable && !effVal) detectionStatus = 'NOT_APPLICABLE';
      else if (corr) detectionStatus = 'DETECTED';
      else if (d.has_conflict || d.status === 'CONFLICT_DETECTED') detectionStatus = 'CONFLICT_DETECTED';
      else if (d.status === 'UNREADABLE') detectionStatus = 'UNREADABLE';
      else if (d.status === 'EXTRACTED') detectionStatus = 'DETECTED';
      else if (d.status === 'NEEDS_MANUAL_REVIEW') detectionStatus = effVal ? 'REVIEW_REQUIRED' : 'UNREADABLE';
      else if (scan.images.length === 0) detectionStatus = 'NOT_PROVIDED';

      const prelim =
        linked?.visual_indicator ||
        (detectionStatus === 'NOT_APPLICABLE'
          ? 'NOT_APPLICABLE'
          : detectionStatus === 'CONFLICT_DETECTED'
          ? 'POTENTIAL_ISSUE'
          : detectionStatus === 'UNREADABLE' || detectionStatus === 'REVIEW_REQUIRED'
          ? 'REVIEW_REQUIRED'
          : detectionStatus === 'DETECTED'
          ? 'PASS'
          : 'NOT_DETECTED');

      return {
        field_key: d.field_key,
        label: d.label,
        priority_group: isConditionalKey ? 'conditional' : 'important',
        applicable,
        applicability_reason: linked?.verification_matrix?.level_2_legal.expected_requirement || d.label,
        extracted_value: effVal,
        original_ocr_value: d.extracted_value || null,
        corrected_value: corr?.corrected_value || null,
        is_manually_corrected: Boolean(corr),
        detection_status: detectionStatus,
        preliminary_assessment: prelim,
        ocr_confidence: d.confidence,
        primary_side: d.primary_side || null,
        primary_image_id: d.primary_image_id || null,
        primary_bbox: d.primary_original_bbox || d.primary_bbox || null,
        conflict_details: corr ? null : d.conflict_details || null,
        review_reason: corr ? null : d.review_reason || null,
        related_rule_number: linked?.rule_number_subrule || null,
      };
    });
  }, [evidence.prioritized_declarations, evidence.findings, extractedMap, correctedMap, scan.product_context, scan.images.length]);

  const CORE_REQUIRED_KEYS = useMemo(
    () =>
      new Set([
        'product_name',
        'manufacturer_name',
        'manufacturer_address',
        'net_quantity',
        'mrp',
        'consumer_care',
      ]),
    [],
  );

  // Applicable mandatory declarations & detected category-relevant fields shown on first screen
  const requiredRows = useMemo(
    () =>
      prioritizedRows.filter((r) => {
        if (CORE_REQUIRED_KEYS.has(r.field_key)) return true;
        if (r.field_key === 'other_declarations' || r.field_key === 'packer_details') {
          return Boolean(r.extracted_value);
        }
        if (r.field_key === 'unit_sale_price') {
          return Boolean(r.extracted_value);
        }
        return r.applicable || Boolean(r.extracted_value);
      }),
    [prioritizedRows, CORE_REQUIRED_KEYS],
  );

  const secondaryRows = useMemo(() => {
    const shownKeys = new Set(requiredRows.map((r) => r.field_key));
    return prioritizedRows.filter((r) => !shownKeys.has(r.field_key));
  }, [prioritizedRows, requiredRows]);

  const technicalFindings = useMemo(
    () =>
      evidence.findings.filter(
        (f) =>
          f.applicability_group === 'special' ||
          ['LM-PCR-R7-FONT', 'LM-PCR-R9-LEGIBILITY', 'LM-PCR-R3-SCOPE', 'LM-PCR-R26-EXEMPT', 'LM-PCR-R6-4A'].includes(f.rule_id),
      ),
    [evidence.findings],
  );

  const compactApplicableFindings = useMemo(
    () =>
      evidence.findings.filter(
        (f) =>
          f.applicability_group !== 'special' &&
          f.visual_indicator !== 'NOT_APPLICABLE' &&
          !['LM-PCR-R7-FONT', 'LM-PCR-R9-LEGIBILITY', 'LM-PCR-R3-SCOPE', 'LM-PCR-R26-EXEMPT', 'LM-PCR-R6-4A'].includes(f.rule_id),
      ),
    [evidence.findings],
  );

  const filteredFindings = useMemo(() => {
    if (!showAllRules) return compactApplicableFindings;
    return evidence.findings.filter((f) => {
      const ind = String(f.visual_indicator || '').toUpperCase();
      if (ruleFilter === 'issues') return ind === 'POTENTIAL_ISSUE';
      if (ruleFilter === 'review') return ind === 'REVIEW_REQUIRED' || ind === 'UNREADABLE';
      if (ruleFilter === 'not_detected') return ind === 'NOT_DETECTED';
      if (ruleFilter === 'passed') return ind === 'PASS' || ind === 'VERIFIED';
      if (ruleFilter === 'special') {
        return f.applicability_group === 'special' || ['LM-PCR-R7-FONT', 'LM-PCR-R9-LEGIBILITY'].includes(f.rule_id);
      }
      return true;
    });
  }, [showAllRules, compactApplicableFindings, evidence.findings, ruleFilter]);

  const summaryGroups = useMemo(() => {
    const detected = prioritizedRows.filter((r) => r.detection_status === 'DETECTED');
    const potentialIssues = evidence.findings.filter((f) => f.visual_indicator === 'POTENTIAL_ISSUE');
    const notDetected = evidence.findings.filter((f) => f.visual_indicator === 'NOT_DETECTED');
    const cannotAssess = evidence.findings.filter(
      (f) => f.visual_indicator === 'REVIEW_REQUIRED' || f.visual_indicator === 'UNREADABLE',
    );
    const evidenceInsufficient = evidence.findings.filter(
      (f) =>
        f.visual_indicator !== 'NOT_APPLICABLE' &&
        f.conflict_analysis?.conflict_status === 'Evidence insufficient',
    );

    const recSet = new Set<string>();
    potentialIssues.forEach((f) => recSet.add(`Verify "${f.rule_title}" (${f.rule_number_subrule}): ${f.message}`));
    notDetected.forEach((f) =>
      recSet.add(
        `Inspect missing declaration for ${f.rule_number_subrule} (${f.rule_title}) on physical packaging or request clearer photograph.`,
      ),
    );
    evidenceInsufficient.forEach((f) => {
      const m = f.verification_matrix?.level_3_evidence.missing_evidence || f.verification_matrix?.level_3_evidence.ocr_ambiguity;
      if (m) recSet.add(`${f.rule_number_subrule}: ${m}`);
    });
    if (notProvidedSides.length > 0) {
      recSet.add(
        `Package side(s) not provided (${notProvidedSides.map((s) => s.toUpperCase()).join(', ')}): capture remaining physical surfaces if required declarations appear outside uploaded panels.`,
      );
    }

    return {
      detected,
      potentialIssues,
      notDetected,
      cannotAssess,
      evidenceInsufficient,
      recommendations: Array.from(recSet).slice(0, 6),
    };
  }, [prioritizedRows, evidence.findings, notProvidedSides]);

  const openSourceImageFor = (row: PrioritizedDeclarationRow, targetSide: PackageSide) => {
    const imgRec = imageBySide[targetSide];
    if (!imgRec && !sidePreviewUrls[targetSide]) {
      setActionError(`Source image for ${targetSide.toUpperCase()} panel is unavailable.`);
      return;
    }
    const decl = extractedMap[row.field_key];
    setSourceModal({
      side: targetSide,
      imageId: imgRec?.image_id || '',
      fieldKey: row.field_key,
      fieldLabel: row.label,
      detectionStatus: row.detection_status,
      originalOcrValue: row.original_ocr_value ?? decl?.extracted_value ?? null,
      correctedValue: row.corrected_value ?? null,
      confidence: row.ocr_confidence ?? decl?.confidence ?? null,
      bbox: row.primary_bbox || decl?.primary_original_bbox || decl?.primary_bbox || null,
      origWidth: imgRec?.quality.original_width_px,
      origHeight: imgRec?.quality.original_height_px,
    });
  };

  const renderDeclarationRows = (rows: PrioritizedDeclarationRow[]) =>
    rows.map((row) => {
      const canViewSource = Boolean(
        row.primary_side && (imageBySide[row.primary_side] || sidePreviewUrls[row.primary_side]),
      );
      const targetSide = canViewSource ? row.primary_side! : null;

      return (
        <tr key={row.field_key} className="hover:bg-[#F2F5F8]/70 transition align-top">
          <td className="py-2.5 px-3.5 min-w-[180px]">
            <div className="font-bold text-[#101D35]">{row.label}</div>
            <div className="text-[10px] text-[#172B49]/70">{row.related_rule_number || 'Statutory field'}</div>
          </td>
          <td className="py-2.5 px-3.5 max-w-md">
            {row.extracted_value ? (
              <div className="space-y-1">
                <div className="font-mono text-[#101D35] break-words">{row.extracted_value}</div>
                {row.field_key === 'best_before_expiry' && row.meta && (row.meta.declaration_type || row.meta.derived_expiry_date) && (
                  <div className="flex flex-wrap gap-1 text-[10px]">
                    {row.meta.declaration_type && (
                      <span className="px-1.5 py-0.5 rounded bg-[#EAF3FC] border border-[#8DBBE8] text-[#101D35] font-semibold">
                        {row.meta.declaration_type}
                        {row.meta.duration_value ? `: ${row.meta.duration_value} ${row.meta.duration_unit || 'months'}` : ''}
                        {row.meta.reference_event && row.meta.reference_event !== 'Not specified' ? ` from ${row.meta.reference_event}` : ''}
                      </span>
                    )}
                    {row.meta.derived_expiry_date && (
                      <span
                        title={row.meta.derived_expiry_note || 'Calculated from declared Date of Manufacture'}
                        className="px-1.5 py-0.5 rounded bg-slate-100 border border-slate-300 text-slate-700 font-medium"
                      >
                        Est. Calculated Expiry: {row.meta.derived_expiry_date} (derived)
                      </span>
                    )}
                  </div>
                )}
                {row.field_key === 'packer_details' && row.meta && (row.meta.packer_name || row.meta.packer_address) && (
                  <div className="flex flex-wrap gap-1 text-[10px]">
                    {row.meta.packer_name && (
                      <span className="px-1.5 py-0.5 rounded bg-[#EAF3FC] border border-[#B9C9D9] text-[#172B49] font-mono">
                        Packer Name: {row.meta.packer_name}
                      </span>
                    )}
                    {row.meta.packer_address && (
                      <span className="px-1.5 py-0.5 rounded bg-[#EAF3FC] border border-[#B9C9D9] text-[#172B49] font-mono">
                        Packer Address: {row.meta.packer_address}
                      </span>
                    )}
                  </div>
                )}
                {row.field_key === 'consumer_care' && row.meta && (row.meta.consumer_care_name || row.meta.consumer_care_address || row.meta.phone || row.meta.email) && (
                  <div className="flex flex-wrap gap-1 text-[10px]">
                    {row.meta.consumer_care_name && (
                      <span className="px-1.5 py-0.5 rounded bg-[#EAF3FC] border border-[#B9C9D9] text-[#172B49] font-mono">
                        Name: {row.meta.consumer_care_name}
                      </span>
                    )}
                    {row.meta.consumer_care_address && (
                      <span className="px-1.5 py-0.5 rounded bg-[#EAF3FC] border border-[#B9C9D9] text-[#172B49] font-mono">
                        Address: {row.meta.consumer_care_address}
                      </span>
                    )}
                    {row.meta.phone && (
                      <span className="px-1.5 py-0.5 rounded bg-[#EAF3FC] border border-[#B9C9D9] text-[#172B49] font-mono">
                        Phone: {row.meta.phone}
                      </span>
                    )}
                    {row.meta.email && (
                      <span className="px-1.5 py-0.5 rounded bg-[#EAF3FC] border border-[#B9C9D9] text-[#172B49] font-mono">
                        Email: {row.meta.email}
                      </span>
                    )}
                  </div>
                )}
                {row.is_manually_corrected && (
                  <div className="text-[10px] text-emerald-800 bg-emerald-50 border border-emerald-200 rounded px-1.5 py-0.5 inline-block">
                    Manual Correction • Original OCR: {row.original_ocr_value || 'NOT DETECTED'}
                  </div>
                )}
              </div>
            ) : (
              <span className="text-slate-500 italic">{row.detection_status.replace(/_/g, ' ')}</span>
            )}
            {(row.conflict_details || row.review_reason) && (
              <div className="mt-1 text-[11px] text-amber-800 flex items-start gap-1">
                <AlertTriangle className="w-3.5 h-3.5 shrink-0 mt-0.5" />
                <span>{row.conflict_details || row.review_reason}</span>
              </div>
            )}
          </td>
          <td className="py-2.5 px-3.5 whitespace-nowrap">
            <StatusBadge status={row.detection_status} />
            <div className="text-[10px] font-mono mt-0.5">
              {row.is_manually_corrected ? (
                <span className="text-emerald-700 font-semibold">Manual Correction</span>
              ) : row.extracted_value ? (
                row.ocr_confidence == null ? (
                  <span className="text-slate-500">Confidence: DATA NOT AVAILABLE</span>
                ) : row.ocr_confidence >= 85 ? (
                  <span className="text-emerald-700 font-semibold">OCR: {row.ocr_confidence}%</span>
                ) : (
                  <span className="text-amber-800 font-bold">
                    LOW CONFIDENCE ({row.ocr_confidence}% &lt; 85%)
                  </span>
                )
              ) : null}
            </div>
          </td>
          <td className="py-2.5 px-3.5 whitespace-nowrap">
            <StatusBadge status={row.preliminary_assessment} />
          </td>
          <td className="py-2.5 px-3.5 text-right whitespace-nowrap">
            {targetSide ? (
              <button
                type="button"
                onClick={() => openSourceImageFor(row, targetSide)}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-[#EAF3FC] hover:bg-[#DCEBFA] border border-[#8DBBE8] text-[11px] font-bold text-[#101D35] cursor-pointer transition"
              >
                <Eye className="w-3 h-3 text-[#172B49]" />
                View Source Image ({targetSide.toUpperCase()})
              </button>
            ) : (
              <span className="text-[10px] text-slate-400">
                {row.detection_status === 'NOT_DETECTED' || row.detection_status === 'UNREADABLE'
                  ? 'No supporting evidence'
                  : 'NOT PROVIDED'}
              </span>
            )}
          </td>
        </tr>
      );
    });

  return (
    <div className="space-y-4 nv-fade-in">
      {actionError && (
        <div className="bg-red-50 border border-red-200 text-red-900 rounded-xl px-4 py-2.5 text-xs flex items-center justify-between gap-2">
          <span className="flex items-center gap-2">
            <AlertCircle className="w-4 h-4 shrink-0 text-red-700" /> {actionError}
          </span>
          <button type="button" onClick={() => setActionError(null)} className="text-red-700 cursor-pointer">
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      {/* A. INSPECTION HEADER + NAVIGATION ACTIONS + AUTHORITATIVE RULE & DECLARATION COUNTS */}
      <div className="bg-[#EAF3FC] border border-[#B9C9D9] rounded-2xl p-4 sm:p-5 space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-4 border-b border-[#B9C9D9]/80 pb-4">
          <div className="space-y-1.5 min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-emerald-50 border border-emerald-300 text-[11px] font-bold text-emerald-800">
                <CheckCircle2 className="w-3.5 h-3.5" /> Inspection Results Saved
              </span>
              <span className="px-2.5 py-0.5 rounded-full bg-[#DCEBFA] border border-[#8DBBE8] font-mono text-[11px] font-bold text-[#101D35]">
                {scan.inspection_id || scan.scan_id}
              </span>
              <span className="px-2.5 py-0.5 rounded-full bg-white border border-[#B9C9D9] font-mono text-[10px] font-semibold text-[#172B49]">
                Snapshot: {scan.rule_set_snapshot_id}
              </span>
              {scan.inspection_status && <StatusBadge status={scan.inspection_status} />}
            </div>

            <div className="text-[10px] font-bold uppercase tracking-wider text-[#172B49]/75 pt-0.5">
              A. Inspection Header
            </div>
            <h2 className="text-lg sm:text-xl font-extrabold text-[#101D35] leading-snug">
              {scan.product_context.product_name || 'Packaged Commodity Inspection'}
            </h2>

            <div className="flex flex-wrap items-center gap-x-5 gap-y-1 text-xs text-[#172B49]">
              <span>
                Brand: <strong>{scan.product_context.brand || 'Not specified'}</strong>
              </span>
              <span>
                Category: <strong>{getCategoryLabel(scan.product_context.category)}</strong>
              </span>
              <span>
                Scan ID: <strong className="font-mono">{scan.scan_id}</strong>
              </span>
            </div>
            <div className="flex flex-wrap items-center gap-1.5 pt-1 text-[10px]">
              <span className="font-bold text-[#172B49]/75 uppercase tracking-wider mr-0.5">Surface Coverage:</span>
              {CANONICAL_SIDE_ORDER.map((sd) => {
                const img = imageBySide[sd];
                if (!img) {
                  return (
                    <span
                      key={sd}
                      className="px-2 py-0.5 rounded-full border border-slate-300 bg-slate-100 text-slate-600 font-semibold uppercase"
                    >
                      {sd}: Not Provided
                    </span>
                  );
                }
                const isPoor = img.quality.readability_status === 'POOR';
                return (
                  <span
                    key={sd}
                    className={`px-2 py-0.5 rounded-full border font-semibold uppercase ${
                      isPoor
                        ? 'border-red-300 bg-red-50 text-red-800'
                        : 'border-emerald-300 bg-emerald-50 text-emerald-800'
                    }`}
                  >
                    {sd}: {isPoor ? 'Unreadable / Poor' : 'Processed'}
                  </span>
                );
              })}
              {scan.images.length < 2 && (
                <span className="px-2 py-0.5 rounded-full border border-amber-300 bg-amber-50 text-amber-900 font-bold uppercase">
                  Insufficient Coverage (&lt;2 sides)
                </span>
              )}
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 w-full lg:w-auto min-w-0">
            <SpeakButton
              text={`${scan.product_context.product_name || 'Product'}. Status ${scan.inspection_status || 'OPEN'}. ${evidence.findings.filter((f) => f.visual_indicator === 'POTENTIAL_ISSUE').length} potential issues, ${evidence.findings.filter((f) => f.visual_indicator === 'REVIEW_REQUIRED').length} checks need manual review.`}
              variant={evidence.findings.some((f) => f.visual_indicator === 'POTENTIAL_ISSUE') ? 'alert' : 'result'}
              compact
            />
            {onBackToInspections && (
              <button
                type="button"
                onClick={onBackToInspections}
                className="nv-btn-secondary inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold cursor-pointer"
              >
                <ArrowLeft className="w-3.5 h-3.5 text-[#172B49]" />
                Back to My Inspections
              </button>
            )}

            <button
              type="button"
              disabled={downloadingPdf}
              onClick={() => void handleDownloadReport()}
              className="nv-btn-navy inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-bold cursor-pointer disabled:opacity-60"
            >
              {downloadingPdf ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin text-[#8DBBE8]" />
              ) : (
                <Download className="w-3.5 h-3.5 text-[#8DBBE8]" />
              )}
              {downloadingPdf ? 'Preparing PDF...' : 'Download Report'}
            </button>

            {onOpenOcr && (
              <button
                type="button"
                onClick={() => onOpenOcr(scan.scan_id)}
                className="nv-btn-secondary inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold cursor-pointer"
              >
                <FileText className="w-3.5 h-3.5 text-[#172B49]" /> Edit OCR Corrections
              </button>
            )}

            {onOpenEvidence && (
              <button
                type="button"
                onClick={() => onOpenEvidence(scan.scan_id)}
                className="nv-btn-secondary inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold cursor-pointer"
              >
                <ExternalLink className="w-3.5 h-3.5 text-[#172B49]" /> Open Reviewer Workspace
              </button>
            )}

            {onResetNewScan && (
              <button
                type="button"
                onClick={onResetNewScan}
                className="nv-btn-ice inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-bold cursor-pointer"
              >
                <Plus className="w-3.5 h-3.5" />
                Scan Another Product
              </button>
            )}
          </div>
        </div>

        {/* Authoritative Preliminary Summary Strip */}
        <div className="grid grid-cols-2 sm:grid-cols-5 gap-2.5 text-xs">
          <div className="nv-badge-pass rounded-xl px-3 py-2">
            <div className="font-semibold text-[11px]">DETECTED DECLARATIONS</div>
            <div className="text-lg font-extrabold">
              {evidence.summary.declarations_detected_count ?? summaryGroups.detected.length}
            </div>
          </div>
          <div className="nv-badge-issue rounded-xl px-3 py-2">
            <div className="font-semibold text-[11px]">POTENTIAL ISSUES</div>
            <div className="text-lg font-extrabold">{evidence.summary.potential_issue_count}</div>
          </div>
          <div className="nv-badge-review rounded-xl px-3 py-2">
            <div className="font-semibold text-[11px]">REVIEW REQUIRED</div>
            <div className="text-lg font-extrabold">{evidence.summary.review_required_count}</div>
          </div>
          <div className="nv-badge-not-detected rounded-xl px-3 py-2">
            <div className="font-semibold text-[11px]">EVIDENCE INSUFFICIENT</div>
            <div className="text-lg font-extrabold">
              {evidence.summary.evidence_insufficient_count ?? summaryGroups.evidenceInsufficient.length}
            </div>
          </div>
          <div className="nv-badge-na rounded-xl px-3 py-2">
            <div className="font-semibold text-[11px]">NOT APPLICABLE</div>
            <div className="text-lg font-extrabold">{evidence.summary.not_applicable_count ?? 0}</div>
          </div>
        </div>

        {/* R1 Quality Gate & Processing Timings */}
        {scan.images.some((im) => im.quality.retake_recommended) && (
          <div className="rounded-xl border border-amber-300 bg-amber-50 px-3.5 py-2.5 text-xs text-amber-950 space-y-1">
            <div className="font-bold flex items-center gap-1.5">
              <AlertTriangle className="w-4 h-4 text-amber-700 shrink-0" />
              Image Quality Warning — Retake Recommended
            </div>
            {scan.images
              .filter((im) => im.quality.retake_recommended)
              .map((im) => (
                <div key={im.image_id} className="text-[11px]">
                  <strong className="uppercase">{im.side}</strong> ({im.quality.quality_condition || im.quality.readability_status}, Score {im.quality.quality_score}/100):{' '}
                  {im.quality.retake_reason || im.quality.retake_guidance?.[0] || 'Recapture in brighter, flat focus lighting.'}
                </div>
              ))}
          </div>
        )}

        {(evidence.processing_timings || scan.processing_timings) && (
          <div className="flex flex-wrap items-center gap-2 text-[10px] font-mono text-[#172B49] bg-white/80 border border-[#B9C9D9]/70 rounded-xl px-3 py-1.5">
            {(() => {
              const tm = evidence.processing_timings || scan.processing_timings!;
              return (
                <>
                  <span className="font-bold text-[#101D35]">Stage Latency:</span>
                  <span>Upload {tm.upload_ms.toFixed(0)}ms</span>
                  <span>• Preprocess {tm.preprocess_ms.toFixed(0)}ms</span>
                  <span>• OCR {tm.ocr_ms.toFixed(0)}ms</span>
                  <span>• Rule Engine {tm.rule_engine_ms.toFixed(0)}ms</span>
                  <span className="font-bold text-[#101D35]">• Total {(tm.total_ms / 1000).toFixed(2)}s</span>
                </>
              );
            })()}
          </div>
        )}
      </div>

      {/* B. REQUIRED DECLARATIONS (APPLICABLE & PRIORITIZED) + EXPANDABLE ADDITIONAL EVALUATIONS */}
      <div className="bg-[#EAF3FC] border border-[#B9C9D9] rounded-2xl overflow-hidden">
        <div className="bg-[#DCEBFA] px-4 py-3 border-b border-[#B9C9D9]/85 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-xs font-bold uppercase tracking-wider text-[#101D35]">
              B. Required Product Declarations ({requiredRows.length} Applicable)
            </h3>
            <p className="text-[11px] text-[#172B49]/80">
              Applicable statutory declarations extracted from uploaded surfaces (target OCR confidence: ≥85%; lower confidence triggers manual review)
            </p>
          </div>
          {correctionHistory.length > 0 && (
            <button
              type="button"
              onClick={() => setShowAllCorrections((v) => !v)}
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-white border border-[#8DBBE8] text-[11px] font-semibold text-[#101D35] cursor-pointer"
            >
              <History className="w-3.5 h-3.5 text-[#172B49]" />
              {showAllCorrections ? 'Hide' : 'View'} Correction History ({correctionHistory.length})
            </button>
          )}
        </div>

        <div className="overflow-x-auto bg-white">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="bg-[#F2F5F8] border-b border-[#B9C9D9] text-[11px] uppercase text-[#172B49]">
                <th className="py-2.5 px-3.5 font-bold">Declaration</th>
                <th className="py-2.5 px-3.5 font-bold">Extracted Value</th>
                <th className="py-2.5 px-3.5 font-bold">Evidence Status</th>
                <th className="py-2.5 px-3.5 font-bold">Preliminary Assessment</th>
                <th className="py-2.5 px-3.5 font-bold text-right">Source</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#B9C9D9]/55">
              {renderDeclarationRows(requiredRows)}
            </tbody>
          </table>
        </div>

        {/* Compact Expandable Additional Evaluations (Conditional Non-Applicable Fields, Font/Legibility Technical Checks, Scope & Re-Evaluate) */}
        <div className="border-t border-[#B9C9D9] bg-[#F2F5F8]/80">
          <button
            type="button"
            onClick={() => setShowAdditionalEvals((v) => !v)}
            className="w-full px-4 py-2.5 flex items-center justify-between text-xs font-bold text-[#101D35] hover:bg-[#DCEBFA]/50 cursor-pointer transition"
          >
            <span className="flex items-center gap-2">
              {showAdditionalEvals ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
              Additional Evaluations ({secondaryRows.length} conditional/N.A. fields • {technicalFindings.length} technical checks • Scope &amp; Calibration)
            </span>
            <span className="text-[11px] font-medium text-[#172B49]/75">
              {showAdditionalEvals ? 'Collapse' : 'Expand'}
            </span>
          </button>

          {showAdditionalEvals && (
            <div className="bg-white border-t border-[#B9C9D9]/70 p-4 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-slate-200 text-xs">
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setShowPostMeta((v) => !v)}
                    className="nv-btn-secondary inline-flex items-center gap-1 px-2.5 py-1 rounded-lg font-semibold cursor-pointer"
                  >
                    <Settings2 className="w-3.5 h-3.5 text-[#172B49]" />
                    {showPostMeta ? 'Hide Scope & Provenance' : 'Edit Scope & Provenance'}
                  </button>
                  <button
                    type="button"
                    disabled={reprocessing}
                    onClick={() => void handleAuthorizedReprocess()}
                    className="nv-btn-secondary inline-flex items-center gap-1 px-2.5 py-1 rounded-lg font-semibold cursor-pointer disabled:opacity-50"
                  >
                    <RefreshCw className={`w-3.5 h-3.5 text-[#172B49] ${reprocessing ? 'animate-spin' : ''}`} />
                    {reprocessing ? 'Re-evaluating...' : 'Re-Evaluate Rules'}
                  </button>
                </div>
                {onOpenReports && (
                  <button
                    type="button"
                    onClick={() => onOpenReports(scan.scan_id)}
                    className="nv-btn-secondary inline-flex items-center gap-1 px-2.5 py-1 rounded-lg font-semibold cursor-pointer"
                  >
                    <FileCheck2 className="w-3.5 h-3.5 text-[#172B49]" /> Open Reports Archive
                  </button>
                )}
              </div>

              {showPostMeta && onRefreshTerminalScan && (
                <MetadataDetailsEditor
                  scanId={scan.scan_id}
                  productContext={scan.product_context}
                  calibration={scan.calibration}
                  provenance={scan.provenance}
                  canEdit
                  onUpdated={onRefreshTerminalScan}
                />
              )}

              {secondaryRows.length > 0 && (
                <div>
                  <div className="text-[11px] font-bold uppercase text-[#172B49] mb-1.5">
                    Conditional / Category-Dependent Declarations ({secondaryRows.length})
                  </div>
                  <div className="overflow-x-auto border border-[#B9C9D9]/70 rounded-xl">
                    <table className="w-full text-left border-collapse text-xs">
                      <tbody className="divide-y divide-[#B9C9D9]/55">
                        {renderDeclarationRows(secondaryRows)}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}

              {technicalFindings.length > 0 && (
                <div className="space-y-1.5">
                  <div className="text-[11px] font-bold uppercase text-[#172B49]">
                    Secondary Technical &amp; Exemption Checks ({technicalFindings.length})
                  </div>
                  <div className="divide-y divide-slate-200 border border-[#B9C9D9]/70 rounded-xl text-xs">
                    {technicalFindings.map((tf) => (
                      <div key={tf.finding_id} className="p-2.5 flex flex-wrap items-center justify-between gap-2">
                        <div className="min-w-0 flex-1">
                          <span className="font-bold text-[#101D35]">{tf.rule_number_subrule} — {tf.rule_title}</span>
                          <div className="text-[11px] text-slate-600">{tf.message}</div>
                        </div>
                        <StatusBadge status={tf.visual_indicator} />
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>

        {showAllCorrections && correctionHistory.length > 0 && (
          <div className="bg-[#F2F5F8] border-t border-[#B9C9D9] px-4 py-3 space-y-1.5 text-xs">
            <div className="font-bold text-[#101D35] text-[11px] uppercase tracking-wider">
              Manual OCR Correction History (Original OCR Preserved Separately)
            </div>
            {correctionHistory.map((item, idx) => (
              <div
                key={`${item.field_key}_${idx}`}
                className="bg-white border border-[#B9C9D9]/70 rounded-lg px-3 py-1.5 flex flex-wrap items-center justify-between gap-2 text-[11px]"
              >
                <span>
                  <strong>{item.field_key}</strong>: Original OCR &quot;{item.previous_value || 'empty'}&quot; →{' '}
                  <strong className="text-emerald-800">Corrected &quot;{item.new_value}&quot;</strong> ({item.correction_reason})
                </span>
                <span className="font-mono text-[10px] text-slate-500">
                  {item.corrected_by} • {formatIstDateTime(item.corrected_at)}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* C. SIMPLIFIED LEGAL RULE ASSESSMENT */}
      <div className="bg-[#EAF3FC] border border-[#B9C9D9] rounded-2xl overflow-hidden">
        <div className="bg-[#DCEBFA] px-4 py-3 border-b border-[#B9C9D9]/85 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-xs font-bold uppercase tracking-wider text-[#101D35]">
              C. Applicable Legal Rule Assessment ({filteredFindings.length} Shown)
            </h3>
            <p className="text-[11px] text-[#172B49]/80">
              Active Legal Metrology rules evaluated for this product category &amp; uploaded surfaces
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2 text-[11px] font-semibold">
            <button
              type="button"
              onClick={() => setShowAllRules((v) => !v)}
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-white border border-[#8DBBE8] text-[#101D35] hover:bg-[#F2F5F8] cursor-pointer"
            >
              {showAllRules ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
              {showAllRules
                ? 'Show Compact Applicable Rules'
                : `View All Applicable Rules (${evidence.findings.length})`}
            </button>
          </div>
        </div>

        {showAllRules && (
          <div className="px-4 py-2 bg-[#F2F5F8] border-b border-[#B9C9D9]/75 flex flex-wrap items-center gap-1 text-[11px] font-semibold">
            {(
              [
                ['all', `All (${evidence.findings.length})`],
                ['issues', `Issues (${evidence.summary.potential_issue_count})`],
                ['review', `Review (${evidence.summary.review_required_count})`],
                ['not_detected', `Not Detected (${evidence.summary.not_detected_count ?? 0})`],
                ['passed', `Passed (${evidence.summary.verified_count})`],
                ['special', 'Technical Checks'],
              ] as [RuleFilterTab, string][]
            ).map(([key, label]) => (
              <button
                key={key}
                type="button"
                onClick={() => setRuleFilter(key)}
                className={`px-2.5 py-1 rounded-lg border cursor-pointer transition ${
                  ruleFilter === key
                    ? 'bg-[#101D35] text-white border-[#101D35]'
                    : 'bg-white text-[#172B49] border-[#B9C9D9] hover:bg-slate-50'
                }`}
              >
                {label}
              </button>
            ))}
          </div>
        )}

        <div className="divide-y divide-[#B9C9D9]/70 bg-white text-xs">
          {filteredFindings.length === 0 ? (
            <div className="p-6 text-center text-xs text-slate-600">
              No rules match this filter tab.
            </div>
          ) : (
            filteredFindings.map((f) => (
              <div key={f.finding_id} className="p-3 sm:px-4 space-y-1.5 hover:bg-[#F2F5F8]/60 transition">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="font-bold text-[#101D35]">
                    {f.rule_number_subrule} — {f.rule_title}
                  </div>
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="px-2 py-0.5 rounded bg-[#EAF3FC] border border-[#B9C9D9] text-[10px] font-semibold text-[#172B49]">
                      {f.applicability_group === 'important' ? 'Mandatory' : f.applicability_group === 'conditional' ? 'Conditional' : 'Technical'}
                    </span>
                    <span className="px-2 py-0.5 rounded bg-slate-100 border border-slate-200 text-[10px] font-mono text-slate-700">
                      v{f.rule_version ?? f.source_reference.rule_version}
                    </span>
                    <span className="px-2 py-0.5 rounded bg-amber-50 border border-amber-200 text-[10px] font-bold text-amber-800">
                      {f.source_reference.verification_status}
                    </span>
                    <StatusBadge status={f.r2_classification || f.visual_indicator} />
                  </div>
                </div>

                <p className="text-[11px] text-[#172B49]">{f.message}</p>

                {f.structured_explanation && (showAllRules || f.visual_indicator !== 'PASS') && (
                  <div className="rounded-lg border border-[#B9C9D9]/70 bg-[#F2F5F8]/75 p-2.5 text-[11px] text-[#172B49] space-y-1">
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-x-4 gap-y-0.5">
                      <div>
                        <strong className="text-[#101D35]">Declaration:</strong> {f.structured_explanation.declaration_name}
                        {f.structured_explanation.detected_value ? ` — "${f.structured_explanation.detected_value}"` : ''}
                      </div>
                      <div>
                        <strong className="text-[#101D35]">Next Action:</strong> {f.structured_explanation.next_action}
                      </div>
                    </div>
                    <p><strong>{f.structured_explanation.rule_number}</strong> {f.structured_explanation.expected_requirement}</p>
                    <p>{f.structured_explanation.legal_source_ref}</p>
                    {f.structured_explanation.evidence_image_id && (
                      <p className="break-words">
                        {f.structured_explanation.evidence_image_id} {f.structured_explanation.evidence_side}
                        {f.structured_explanation.evidence_region && ` [${f.structured_explanation.evidence_region.join(', ')}]`}
                        {f.structured_explanation.confidence != null && ` | OCR ${f.structured_explanation.confidence.toFixed(1)}%`}
                        <bdi className="block whitespace-pre-wrap">{f.structured_explanation.evidence_text}</bdi>
                      </p>
                    )}
                    <p>{f.structured_explanation.manual_check_status}. {f.structured_explanation.limitations}</p>
                    <div className="text-[10px] text-amber-900 bg-amber-50/90 border border-amber-200 rounded px-2 py-0.5">
                      {f.structured_explanation.legal_review_notice}
                    </div>
                  </div>
                )}

                {showAllRules && (
                  <div className="flex flex-wrap items-center justify-between gap-2 text-[10px] text-slate-500 pt-0.5 font-mono">
                    <span>
                      Evidence: {f.conflict_analysis?.conflict_status || f.visual_indicator}
                      {f.ocr_confidence != null ? ` • Conf: ${f.ocr_confidence}%` : ''}
                    </span>
                    <span>
                      {f.source_reference.source_document_name} (p.{f.source_reference.source_page_number} • Eff:{' '}
                      {f.source_reference.effective_from_date})
                    </span>
                  </div>
                )}
              </div>
            ))
          )}
        </div>
      </div>

      {/* D. FINAL PRELIMINARY SUMMARY */}
      <div className="bg-[#EAF3FC] border border-[#B9C9D9] rounded-2xl p-4 sm:p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#B9C9D9]/80 pb-2.5">
          <div className="flex items-center gap-2">
            <BookOpen className="w-4 h-4 text-[#101D35]" />
            <h3 className="text-xs font-bold uppercase tracking-wider text-[#101D35]">
              D. Final Preliminary Summary
            </h3>
          </div>
          <span className="text-[11px] text-[#172B49]/80">
            Preliminary automated screening — Reviewer sign-off required
          </span>
        </div>

        <div className="bg-[#DCEBFA]/70 border border-[#8DBBE8] rounded-xl px-3.5 py-2 text-xs text-[#101D35] flex items-start gap-2">
          <ShieldAlert className="w-4 h-4 text-[#172B49] shrink-0 mt-0.5" />
          <span>
            OCR detection does not automatically imply legal compliance, and missing OCR is not proof of illegality. Legal provisions marked{' '}
            <code>PENDING_LEGAL_REVIEW</code> remain under review.
          </span>
        </div>

        <div className="bg-white border border-[#B9C9D9] rounded-xl p-3 text-xs space-y-1.5">
          <div className="font-bold text-[#101D35]">Next-Step Recommendations</div>
          {summaryGroups.recommendations.length > 0 ? (
            <ul className="list-disc pl-4 text-[11px] text-slate-700 space-y-0.5">
              {summaryGroups.recommendations.map((r, i) => (
                <li key={i}>{r}</li>
              ))}
            </ul>
          ) : (
            <p className="text-[11px] text-slate-700">
              All applicable preliminary checks evaluated cleanly; proceed to Reviewer workspace verification or download the preliminary PDF/DOCX report.
            </p>
          )}
        </div>
      </div>

      {/* ON-DEMAND SOURCE IMAGE EVIDENCE MODAL (Zoom, Pan, Fit, Fullscreen, BBox only when non-null) */}
      {sourceModal && (
        <div
          className="fixed inset-0 z-50 bg-[#101D35]/75 backdrop-blur-xs flex items-center justify-center p-3 sm:p-4"
          onClick={() => setSourceModal(null)}
        >
          <div
            role="dialog"
            aria-modal="true"
            aria-label={`Source Image Evidence — ${sourceModal.side.toUpperCase()}`}
            className={`bg-white border border-[#B9C9D9] rounded-2xl w-full overflow-hidden shadow-2xl flex flex-col ${
              fullscreen ? 'max-w-[96vw] h-[92vh]' : 'max-w-4xl max-h-[90vh]'
            }`}
            onClick={(e) => e.stopPropagation()}
          >
            <div className="bg-[#101D35] text-[#F2F5F8] px-4 py-3 flex flex-wrap items-center justify-between gap-2 shrink-0">
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <span className="px-2 py-0.5 rounded bg-[#8DBBE8]/20 border border-[#8DBBE8]/60 text-[10px] font-bold uppercase text-[#8DBBE8]">
                    Surface: {sourceModal.side.toUpperCase()}
                  </span>
                  <span className="text-[11px] text-[#B9C9D9] font-mono">
                    {sourceModal.detectionStatus.replace(/_/g, ' ')}
                  </span>
                </div>
                <div className="text-sm font-bold truncate mt-0.5">{sourceModal.fieldLabel}</div>
              </div>

              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  aria-label="Zoom out"
                  onClick={() => setZoom((z) => Math.max(0.75, +(z - 0.25).toFixed(2)))}
                  className="p-1.5 rounded-lg bg-[#172B49] hover:bg-[#1e385f] text-[#F2F5F8] cursor-pointer"
                >
                  <ZoomOut className="w-4 h-4" />
                </button>
                <span className="px-2 text-xs font-mono text-[#8DBBE8] min-w-[46px] text-center">
                  {Math.round(zoom * 100)}%
                </span>
                <button
                  type="button"
                  aria-label="Zoom in"
                  onClick={() => setZoom((z) => Math.min(3.5, +(z + 0.25).toFixed(2)))}
                  className="p-1.5 rounded-lg bg-[#172B49] hover:bg-[#1e385f] text-[#F2F5F8] cursor-pointer"
                >
                  <ZoomIn className="w-4 h-4" />
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setZoom(1);
                    setPan({ x: 0, y: 0 });
                  }}
                  className="inline-flex items-center gap-1 px-2 py-1 rounded-lg bg-[#172B49] hover:bg-[#1e385f] text-[11px] font-semibold text-[#F2F5F8] cursor-pointer"
                >
                  <RotateCcw className="w-3.5 h-3.5" /> Fit
                </button>
                <button
                  type="button"
                  aria-label={fullscreen ? 'Exit fullscreen' : 'Fullscreen'}
                  onClick={() => setFullscreen((v) => !v)}
                  className="p-1.5 rounded-lg bg-[#172B49] hover:bg-[#1e385f] text-[#F2F5F8] cursor-pointer"
                >
                  {fullscreen ? <Minimize2 className="w-4 h-4" /> : <Maximize2 className="w-4 h-4" />}
                </button>
                <button
                  type="button"
                  aria-label="Close source image preview"
                  onClick={() => setSourceModal(null)}
                  className="p-1.5 rounded-lg hover:bg-[#172B49] text-[#B9C9D9] cursor-pointer ml-1"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>
            </div>

            <div className="p-4 space-y-3 bg-[#F2F5F8] flex-1 overflow-auto">
              <div
                className={`bg-white border border-[#B9C9D9] rounded-xl p-2 flex items-center justify-center overflow-hidden select-none ${
                  fullscreen ? 'min-h-[55vh] max-h-[68vh]' : 'min-h-[280px] max-h-[58vh]'
                } ${zoom > 1 ? 'cursor-grab active:cursor-grabbing' : 'cursor-default'}`}
                onMouseDown={(e) => {
                  if (zoom <= 1) return;
                  draggingRef.current = {
                    active: true,
                    startX: e.clientX,
                    startY: e.clientY,
                    origX: pan.x,
                    origY: pan.y,
                  };
                }}
                onMouseMove={(e) => {
                  if (!draggingRef.current.active) return;
                  setPan({
                    x: draggingRef.current.origX + (e.clientX - draggingRef.current.startX),
                    y: draggingRef.current.origY + (e.clientY - draggingRef.current.startY),
                  });
                }}
                onMouseUp={() => {
                  draggingRef.current.active = false;
                }}
                onMouseLeave={() => {
                  draggingRef.current.active = false;
                }}
              >
                {modalImageLoading ? (
                  <div className="flex items-center gap-2 text-xs text-[#172B49]">
                    <Loader2 className="w-4 h-4 animate-spin" /> Loading source image...
                  </div>
                ) : modalImageError ? (
                  <div className="text-xs text-red-700 p-4 text-center">{modalImageError}</div>
                ) : modalImageUrl ? (
                  <div
                    className="relative inline-block max-w-full rounded-lg transition-transform duration-75"
                    style={{
                      transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom})`,
                      transformOrigin: 'center center',
                    }}
                  >
                    <img
                      src={modalImageUrl}
                      alt={`${sourceModal.side.toUpperCase()} source evidence`}
                      draggable={false}
                      onLoad={(e) => {
                        const imgEl = e.currentTarget;
                        if (imgEl.naturalWidth > 0 && imgEl.naturalHeight > 0) {
                          setModalNaturalDims({ w: imgEl.naturalWidth, h: imgEl.naturalHeight });
                        }
                      }}
                      className={`${fullscreen ? 'max-h-[65vh]' : 'max-h-[54vh]'} w-auto max-w-full h-auto block`}
                    />
                    {sourceModal.bbox && sourceModal.bbox.length === 4 && (
                      <svg
                        viewBox={`0 0 ${sourceModal.origWidth || modalNaturalDims?.w || 1000} ${sourceModal.origHeight || modalNaturalDims?.h || 750}`}
                        preserveAspectRatio="none"
                        className="absolute inset-0 w-full h-full pointer-events-none"
                      >
                        <rect
                          x={sourceModal.bbox[0]}
                          y={sourceModal.bbox[1]}
                          width={Math.max(6, sourceModal.bbox[2] - sourceModal.bbox[0])}
                          height={Math.max(6, sourceModal.bbox[3] - sourceModal.bbox[1])}
                          rx={5}
                          fill="rgba(16, 185, 129, 0.20)"
                          stroke="#059669"
                          strokeWidth={Math.max(4, (sourceModal.origWidth || modalNaturalDims?.w || 1000) * 0.006)}
                        />
                      </svg>
                    )}
                  </div>
                ) : null}
              </div>

              <div className="bg-white border border-[#B9C9D9] rounded-xl px-3.5 py-2.5 grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs text-[#101D35]">
                <div>
                  <strong>Original OCR Value:</strong>{' '}
                  <span className="font-mono break-words">{sourceModal.originalOcrValue || 'NOT DETECTED'}</span>
                </div>
                <div>
                  <strong>Manual Correction:</strong>{' '}
                  <span className="font-mono break-words text-emerald-800">
                    {sourceModal.correctedValue || 'None'}
                  </span>
                </div>
                <div>
                  <strong>OCR Confidence:</strong>{' '}
                  <span className="font-mono">
                    {sourceModal.originalOcrValue && sourceModal.confidence != null
                      ? `${sourceModal.confidence}%`
                      : 'DATA NOT AVAILABLE'}
                  </span>
                </div>
                <div>
                  <strong>Bounding Box:</strong>{' '}
                  <span className="font-mono">
                    {sourceModal.bbox && sourceModal.bbox.length === 4
                      ? `[${sourceModal.bbox.join(', ')}]`
                      : 'DATA NOT AVAILABLE'}
                  </span>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
