import type { EvidenceWorkspaceResponse } from '../types/evidence';
import type {
  InspectionScanResponse,
  PackageSide,
  ProcessingStageItem,
  ScanImageRecord,
} from '../types/inspection';
import type {
  LiveActivityLogEntry,
  LivePipelineEvent,
  LiveSideStatus,
} from '../types/livePipeline';
import type { ExtractedDeclaration, ImageOCRResult, ScanOCRResponse } from '../types/ocr';
import { formatIstTime } from './dateTime';

export const DEFAULT_LIVE_STAGES: ProcessingStageItem[] = [
  {
    key: 'image_capture',
    label: 'Image Validation',
    description: 'Validate uploaded package formats, headers & dimensions.',
    status: 'PENDING',
    percent: 0,
  },
  {
    key: 'preprocessing',
    label: 'Image Preprocessing',
    description: 'Normalize orientation, crop, denoise & compute OpenCV quality score.',
    status: 'PENDING',
    percent: 0,
  },
  {
    key: 'ocr_extraction',
    label: 'OCR Extraction',
    description: 'Run offline OCR engine sequentially across package surfaces.',
    status: 'PENDING',
    percent: 0,
  },
  {
    key: 'field_identification',
    label: 'Declaration / Field Identification',
    description: 'Map extracted regions to statutory Legal Metrology declarations.',
    status: 'PENDING',
    percent: 0,
  },
  {
    key: 'rule_engine',
    label: 'Preliminary Legal Rule Evaluation',
    description: 'Evaluate consolidated fields against Legal Metrology Rules, 2011.',
    status: 'PENDING',
    percent: 0,
  },
  {
    key: 'result_synthesis',
    label: 'Result Synthesis & Report Preparation',
    description: 'Compile evidence links, separate confidence scores & summary.',
    status: 'PENDING',
    percent: 0,
  },
];

export interface LiveInspectionProductState {
  scanId: string | null;
  inspectionId: string | null;
  productTitle: string;
  sidesState: Record<string, LiveSideStatus>;
  processingSide: PackageSide | null;
  selectedReviewSide: PackageSide | null;
  activeSide: PackageSide;
  sidePreviewUrls: Partial<Record<PackageSide, string>>;
  sidePreprocessedImages: Partial<Record<PackageSide, ScanImageRecord>>;
  sideOcrResults: Partial<Record<PackageSide, ImageOCRResult>>;
  perSideStages: Partial<Record<PackageSide, ProcessingStageItem[]>>;
  extractedDeclarations: Record<string, ExtractedDeclaration>;
  stages: ProcessingStageItem[];
  overallPercent: number;
  pipelineStatus: 'IDLE' | 'RUNNING' | 'COMPLETED' | 'FAILED';
  phaseLabel?: 'PROCESSING' | 'INITIAL RESULTS' | 'FINAL OCR RESULTS' | 'FINAL PRELIMINARY RULE ASSESSMENT';
  stageAMs?: number | null;
  activeStageKey: string | null;
  error: string | null;
  activityLogs: LiveActivityLogEntry[];
  seenEventKeys: Record<string, true>;
  terminalScan: InspectionScanResponse | null;
  terminalOcr: ScanOCRResponse | null;
  terminalEvidence: EvidenceWorkspaceResponse | null;
}

const CANONICAL_ORDER: PackageSide[] = ['front', 'back', 'side'];

export function createInitialLiveState(
  productTitle: string,
  sidePreviewUrls: Partial<Record<PackageSide, string>>,
  uploadedSides: PackageSide[],
): LiveInspectionProductState {
  const ordered = CANONICAL_ORDER.filter((s) => uploadedSides.includes(s));
  const sidesState: Record<string, LiveSideStatus> = {};
  for (const s of CANONICAL_ORDER) {
    sidesState[s] = uploadedSides.includes(s) ? 'PENDING' : 'NOT_PROVIDED';
  }
  const firstSide = ordered[0] || 'front';
  return {
    scanId: null,
    inspectionId: null,
    productTitle: productTitle.trim() || 'Packaged Commodity Inspection',
    sidesState,
    processingSide: firstSide,
    selectedReviewSide: null,
    activeSide: firstSide,
    sidePreviewUrls,
    sidePreprocessedImages: {},
    sideOcrResults: {},
    perSideStages: {},
    extractedDeclarations: {},
    stages: DEFAULT_LIVE_STAGES.map((s) => ({ ...s })),
    overallPercent: 0,
    pipelineStatus: 'RUNNING',
    phaseLabel: 'PROCESSING',
    stageAMs: null,
    activeStageKey: 'image_capture',
    error: null,
    activityLogs: [],
    seenEventKeys: {},
    terminalScan: null,
    terminalOcr: null,
    terminalEvidence: null,
  };
}

function appendLog(
  logs: LiveActivityLogEntry[],
  ev: LivePipelineEvent,
): LiveActivityLogEntry[] {
  const text = ev.log || ev.message;
  if (!text) return logs;
  const ts = formatIstTime(ev.timestamp || new Date(), { includeSeconds: true, includeZone: false });
  const level: LiveActivityLogEntry['level'] =
    ev.type === 'pipeline_failed'
      ? 'error'
      : ev.type === 'pipeline_completed' || ev.type === 'side_completed'
      ? 'success'
      : 'info';
  return [
    ...logs,
    {
      id: `${ev.run_id || 'ev'}-${ev.seq ?? logs.length}`,
      timestamp: ts,
      level,
      message: text,
    },
  ];
}

export function selectSideForReview(
  prev: LiveInspectionProductState,
  side: PackageSide,
): LiveInspectionProductState {
  // Never interrupt running backend sequence; allow reviewing completed/failed/terminal surfaces only
  const st = prev.sidesState[side] || 'NOT_PROVIDED';
  if (prev.pipelineStatus === 'RUNNING' && st !== 'COMPLETED' && st !== 'RUNNING') {
    return prev;
  }
  const isResumingLive = prev.pipelineStatus === 'RUNNING' && prev.processingSide === side;
  return {
    ...prev,
    selectedReviewSide: isResumingLive ? null : side,
    activeSide: side,
  };
}

export function resumeLiveFollowing(prev: LiveInspectionProductState): LiveInspectionProductState {
  return {
    ...prev,
    selectedReviewSide: null,
    activeSide: prev.processingSide || prev.activeSide,
  };
}

export function applyLivePipelineEvent(
  prev: LiveInspectionProductState,
  ev: LivePipelineEvent,
): LiveInspectionProductState {
  // Deterministic deduplication against replayed SSE frames or strict-mode duplicate listeners
  const dedupKey = ev.run_id && ev.seq ? `${ev.run_id}:${ev.seq}` : '';
  if (dedupKey && prev.seenEventKeys[dedupKey]) {
    return prev;
  }

  const nextSeen = dedupKey ? { ...prev.seenEventKeys, [dedupKey]: true as const } : prev.seenEventKeys;
  const nextLogs = appendLog(prev.activityLogs, ev);

  const next: LiveInspectionProductState = {
    ...prev,
    seenEventKeys: nextSeen,
    activityLogs: nextLogs,
    scanId: ev.scan_id || prev.scanId,
    inspectionId: ev.inspection_id || prev.inspectionId,
    sidesState: ev.sides_state ? { ...ev.sides_state } : prev.sidesState,
    perSideStages: ev.per_side_stages ? { ...prev.perSideStages, ...ev.per_side_stages } : prev.perSideStages,
    stages: ev.stages ? ev.stages : prev.stages,
    overallPercent: ev.overall_percent !== undefined ? ev.overall_percent : prev.overallPercent,
    activeStageKey: ev.stage_key || prev.activeStageKey,
  };

  if (ev.type === 'pipeline_started') {
    next.pipelineStatus = 'RUNNING';
    next.error = null;
    next.selectedReviewSide = null;
    const firstOrdered = ev.ordered_sides?.[0];
    if (firstOrdered) {
      next.processingSide = firstOrdered;
      next.activeSide = firstOrdered;
    }
  } else if (ev.type === 'side_restored') {
    if (ev.side && ev.image) {
      next.sidePreprocessedImages = { ...prev.sidePreprocessedImages, [ev.side]: ev.image };
    }
    if (ev.side && ev.ocr_result) {
      next.sideOcrResults = { ...prev.sideOcrResults, [ev.side]: ev.ocr_result };
    }
  } else if (ev.type === 'side_active') {
    if (ev.side) {
      next.processingSide = ev.side;
      // Automatically transition Left & Right panels to the newly active surface unless inspector locked a completed review tab
      if (prev.selectedReviewSide === null) {
        next.activeSide = ev.side;
      }
    }
  } else if (ev.type === 'stage_update') {
    if (ev.side) {
      next.processingSide = ev.side;
      if (prev.selectedReviewSide === null) {
        next.activeSide = ev.side;
      }
    }
  } else if (ev.type === 'side_preprocessed') {
    if (ev.side) {
      next.processingSide = ev.side;
      if (prev.selectedReviewSide === null) {
        next.activeSide = ev.side;
      }
      if (ev.image) {
        next.sidePreprocessedImages = { ...prev.sidePreprocessedImages, [ev.side]: ev.image };
      }
    }
  } else if (ev.type === 'stage_a_initial_results') {
    next.phaseLabel = 'INITIAL RESULTS';
    if (ev.stage_a_ms !== undefined) {
      next.stageAMs = ev.stage_a_ms;
    }
    if (ev.extracted_declarations) {
      next.extractedDeclarations = ev.extracted_declarations;
    }
    if (ev.per_image_ocr) {
      const ocrBySide: Partial<Record<PackageSide, ImageOCRResult>> = { ...prev.sideOcrResults };
      ev.per_image_ocr.forEach((o) => {
        ocrBySide[o.side] = o;
      });
      next.sideOcrResults = ocrBySide;
    }
  } else if (ev.type === 'side_ocr_completed') {
    if (ev.side) {
      next.processingSide = ev.side;
      if (prev.selectedReviewSide === null) {
        next.activeSide = ev.side;
      }
      if (ev.ocr_result) {
        next.sideOcrResults = { ...prev.sideOcrResults, [ev.side]: ev.ocr_result };
      }
    }
  } else if (ev.type === 'side_completed') {
    next.phaseLabel = 'FINAL OCR RESULTS';
    if (ev.side) {
      next.processingSide = ev.side;
      if (prev.selectedReviewSide === null) {
        next.activeSide = ev.side;
      }
    }
    if (ev.extracted_declarations) {
      next.extractedDeclarations = ev.extracted_declarations;
    }
  } else if (ev.type === 'pipeline_completed') {
    next.pipelineStatus = 'COMPLETED';
    next.phaseLabel = 'FINAL PRELIMINARY RULE ASSESSMENT';
    next.overallPercent = 100;
    next.activeStageKey = null;
    next.processingSide = null;
    next.error = null;
    if (ev.scan) {
      next.terminalScan = ev.scan;
      next.productTitle = ev.scan.product_context.product_name || next.productTitle;
      const bySide: Partial<Record<PackageSide, ScanImageRecord>> = {};
      ev.scan.images.forEach((im) => {
        bySide[im.side] = im;
      });
      next.sidePreprocessedImages = bySide;
    }
    if (ev.ocr) {
      next.terminalOcr = ev.ocr;
      next.extractedDeclarations = ev.ocr.extracted_declarations;
      const ocrBySide: Partial<Record<PackageSide, ImageOCRResult>> = {};
      ev.ocr.per_image_ocr.forEach((o) => {
        ocrBySide[o.side] = o;
      });
      next.sideOcrResults = ocrBySide;
    }
    if (ev.evidence) {
      next.terminalEvidence = ev.evidence;
    }
  } else if (ev.type === 'pipeline_failed') {
    next.pipelineStatus = 'FAILED';
    next.error = ev.message || 'Live inspection failed.';
    if (ev.failed_side) {
      next.processingSide = ev.failed_side;
      next.selectedReviewSide = null;
      next.activeSide = ev.failed_side;
    }
  } else if (ev.type === 'pipeline_busy') {
    next.error = ev.message || 'Pipeline already executing.';
  }

  return next;
}
