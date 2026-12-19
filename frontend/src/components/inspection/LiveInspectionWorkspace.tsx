import React, { useEffect, useMemo, useState } from 'react';
import {
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  Clock,
  Layers,
  Loader2,
  RefreshCw,
  ScanLine,
} from 'lucide-react';
import type { EvidenceWorkspaceResponse } from '../../types/evidence';
import type {
  InspectionScanResponse,
  PackageSide,
  ProcessingStageItem,
  ProcessingStageStatus,
  ScanImageRecord,
} from '../../types/inspection';
import type {
  LiveActivityLogEntry,
  LiveSideStatus,
} from '../../types/livePipeline';
import type { ExtractedDeclaration, ImageOCRResult, ScanOCRResponse } from '../../types/ocr';
import { CompletedInspectionResultsView } from './CompletedInspectionResultsView';

const CANONICAL_SIDES: { side: PackageSide; label: string }[] = [
  { side: 'front', label: 'FRONT' },
  { side: 'back', label: 'BACK' },
  { side: 'side', label: 'SIDE' },
];

const SIDE_STATUS_STYLE: Record<LiveSideStatus, { label: string; cls: string }> = {
  PENDING: { label: 'Pending', cls: 'bg-[#F2F5F8] text-[#172B49] border-[#B9C9D9]' },
  RUNNING: { label: 'Scanning...', cls: 'bg-[#8DBBE8]/35 text-[#101D35] border-[#172B49]' },
  COMPLETED: { label: 'Completed', cls: 'bg-emerald-50 text-emerald-800 border-emerald-300' },
  FAILED: { label: 'Failed', cls: 'bg-red-50 text-red-800 border-red-300' },
  NOT_PROVIDED: { label: 'Not Provided', cls: 'bg-slate-100 text-slate-500 border-slate-300' },
};

const STAGE_UI: Record<ProcessingStageStatus, { label: string; pillCls: string; rowCls: string }> = {
  PENDING: {
    label: 'Pending',
    pillCls: 'bg-[#F2F5F8] text-[#172B49]/75 border-[#B9C9D9]',
    rowCls: 'bg-[#F2F5F8]/85 border-[#B9C9D9]/80',
  },
  PROCESSING: {
    label: 'Running',
    pillCls: 'bg-[#8DBBE8]/35 text-[#101D35] border-[#172B49]',
    rowCls: 'bg-[#DCEBFA] border-[#8DBBE8]',
  },
  COMPLETED: {
    label: 'Completed',
    pillCls: 'bg-emerald-50 text-emerald-800 border-emerald-300',
    rowCls: 'bg-[#F2F5F8] border-emerald-300/80',
  },
  REVIEW_REQUIRED: {
    label: 'Review Needed',
    pillCls: 'bg-amber-50 text-amber-800 border-amber-300',
    rowCls: 'bg-[#F2F5F8] border-amber-300/80',
  },
  FAILED: {
    label: 'Failed',
    pillCls: 'bg-red-50 text-red-800 border-red-300',
    rowCls: 'bg-red-50/70 border-red-300',
  },
};

export interface LiveInspectionWorkspaceProps {
  productTitle: string;
  scanId?: string | null;
  inspectionId?: string | null;
  sidesState: Record<string, LiveSideStatus>;
  processingSide?: PackageSide | null;
  selectedReviewSide?: PackageSide | null;
  activeSide: PackageSide;
  onSelectSide: (side: PackageSide) => void;
  onResumeLiveView?: () => void;
  sidePreviewUrls: Partial<Record<PackageSide, string>>;
  sidePreprocessedImages: Partial<Record<PackageSide, ScanImageRecord>>;
  sideOcrResults: Partial<Record<PackageSide, ImageOCRResult>>;
  perSideStages?: Partial<Record<PackageSide, ProcessingStageItem[]>>;
  extractedDeclarations: Record<string, ExtractedDeclaration>;
  stages: ProcessingStageItem[];
  overallPercent: number;
  pipelineStatus: 'IDLE' | 'RUNNING' | 'COMPLETED' | 'FAILED';
  phaseLabel?: 'PROCESSING' | 'INITIAL RESULTS' | 'FINAL OCR RESULTS' | 'FINAL PRELIMINARY RULE ASSESSMENT';
  stageAMs?: number | null;
  activeStageKey?: string | null;
  error?: string | null;
  activityLogs: LiveActivityLogEntry[];
  terminalScan?: InspectionScanResponse | null;
  terminalOcr?: ScanOCRResponse | null;
  terminalEvidence?: EvidenceWorkspaceResponse | null;
  onRetry?: () => void;
  onResetNewScan?: () => void;
  onBackToInspections?: () => void;
  onOpenOcr?: (scanId: string) => void;
  onOpenEvidence?: (scanId: string) => void;
  onOpenReports?: (scanId: string) => void;
  onRefreshTerminalScan?: () => Promise<void>;
  onRefreshResults?: () => Promise<void>;
  headerSlot?: React.ReactNode;
}

export const LiveInspectionWorkspace: React.FC<LiveInspectionWorkspaceProps> = ({
  productTitle,
  scanId,
  inspectionId,
  sidesState,
  processingSide,
  selectedReviewSide,
  activeSide,
  onSelectSide,
  onResumeLiveView,
  sidePreviewUrls,
  sidePreprocessedImages,
  sideOcrResults,
  perSideStages,
  extractedDeclarations,
  stages,
  overallPercent,
  pipelineStatus,
  phaseLabel = 'PROCESSING',
  stageAMs = null,
  activeStageKey,
  error,
  activityLogs,
  terminalScan,
  terminalOcr,
  terminalEvidence,
  onRetry,
  onResetNewScan,
  onBackToInspections,
  onOpenOcr,
  onOpenEvidence,
  onOpenReports,
  onRefreshTerminalScan,
  onRefreshResults,
  headerSlot,
}) => {
  const [naturalDims, setNaturalDims] = useState<Partial<Record<PackageSide, { w: number; h: number }>>>({});
  const [highlightedFieldKey, setHighlightedFieldKey] = useState<string | null>(null);
  const [highlightedLineId, setHighlightedLineId] = useState<string | null>(null);

  const activeSideStatus: LiveSideStatus = sidesState[activeSide] || 'NOT_PROVIDED';
  const activeUrl = sidePreviewUrls[activeSide];
  const activeImageRec = sidePreprocessedImages[activeSide];
  const activeOcr = sideOcrResults[activeSide];

  // Clear stale highlight boxes whenever surface changes automatically or manually
  useEffect(() => {
    setHighlightedFieldKey(null);
    setHighlightedLineId(null);
  }, [activeSide]);

  // Keep Right Panel Stages 1-4 strictly synchronized with the Left Panel's displayed surface
  const displayedStages = useMemo(() => {
    const surfaceStages = perSideStages?.[activeSide];
    if (surfaceStages && surfaceStages.length === 4 && stages.length >= 6) {
      return [...surfaceStages, stages[4], stages[5]];
    }
    return stages;
  }, [perSideStages, activeSide, stages]);

  const isPeekingWhileRunning =
    pipelineStatus === 'RUNNING' &&
    Boolean(selectedReviewSide && processingSide && selectedReviewSide !== processingSide);

  const isSideActivelyScanning =
    pipelineStatus === 'RUNNING' &&
    activeSideStatus === 'RUNNING' &&
    ['image_capture', 'preprocessing', 'ocr_extraction', 'field_identification'].includes(activeStageKey || '');

  // Coordinate viewBox locked to original image pixel dimensions when available (matching original_bbox)
  const vbDims = useMemo(() => {
    const nat = naturalDims[activeSide];
    if (activeImageRec?.quality.original_width_px && activeImageRec?.quality.original_height_px) {
      return {
        w: activeImageRec.quality.original_width_px,
        h: activeImageRec.quality.original_height_px,
        useOrigBbox: true,
      };
    }
    if (nat && nat.w > 0 && nat.h > 0) {
      return { w: nat.w, h: nat.h, useOrigBbox: true };
    }
    if (activeOcr && activeOcr.canvas_width_px > 0 && activeOcr.canvas_height_px > 0) {
      return { w: activeOcr.canvas_width_px, h: activeOcr.canvas_height_px, useOrigBbox: false };
    }
    return { w: 1000, h: 750, useOrigBbox: true };
  }, [activeSide, activeImageRec, naturalDims, activeOcr]);

  // Identified declarations mapped to this active surface
  const activeSideDeclarations = useMemo(() => {
    return Object.values(extractedDeclarations).filter(
      (d) =>
        d.extracted_value &&
        (d.primary_side === activeSide ||
          d.occurrences?.some((occ) => occ.side === activeSide)),
    );
  }, [extractedDeclarations, activeSide]);

  const highlightedDeclarationBox = useMemo(() => {
    if (!highlightedFieldKey) return null;
    const decl = extractedDeclarations[highlightedFieldKey];
    if (!decl) return null;
    if (decl.primary_side === activeSide) {
      return decl.primary_original_bbox || decl.primary_bbox || null;
    }
    const occ = decl.occurrences?.find((o) => o.side === activeSide);
    return occ ? occ.bbox : null;
  }, [highlightedFieldKey, extractedDeclarations, activeSide]);

  const allUploadedSidesDone = Object.values(sidesState).every(
    (st) => st === 'COMPLETED' || st === 'NOT_PROVIDED',
  );
  const terminalReady =
    pipelineStatus === 'COMPLETED' &&
    allUploadedSidesDone &&
    Boolean(terminalScan && terminalEvidence);

  // Clean Step 3 Transition: hide scanner, uploaded previews, pipeline, and telemetry logs once terminal completion is confirmed
  if (terminalReady && terminalScan && terminalEvidence) {
    return (
      <div className="space-y-4 nv-fade-in">
        {headerSlot}
        <CompletedInspectionResultsView
          scan={terminalScan}
          ocr={terminalOcr}
          evidence={terminalEvidence}
          sidesState={sidesState}
          sidePreviewUrls={sidePreviewUrls}
          onBackToInspections={onBackToInspections}
          onResetNewScan={onResetNewScan}
          onOpenOcr={onOpenOcr}
          onOpenEvidence={onOpenEvidence}
          onOpenReports={onOpenReports}
          onRefreshTerminalScan={onRefreshTerminalScan}
          onRefreshResults={onRefreshResults}
        />
      </div>
    );
  }

  return (
    <div className="space-y-4 nv-fade-in">
      {headerSlot}

      {/* Top Live Header Strip */}
      <div className="bg-[#EAF3FC] border border-[#B9C9D9] rounded-2xl px-4 py-3 flex flex-wrap items-center justify-between gap-3">
        <div className="space-y-0.5 min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex items-center gap-1.5 text-xs font-extrabold uppercase tracking-wider text-[#101D35]">
              <ScanLine className="w-4 h-4 text-[#172B49]" />
              Live Inspection — {productTitle}
            </span>
            {(inspectionId || scanId) && (
              <span className="px-2.5 py-0.5 rounded-full bg-[#DCEBFA] border border-[#8DBBE8] font-mono text-[11px] font-bold text-[#101D35]">
                {inspectionId || scanId}
              </span>
            )}
          </div>
          <div className="text-[11px] text-[#172B49]/80 flex flex-wrap items-center gap-2">
            <span>Sequential surface scan:</span>
            {CANONICAL_SIDES.map((s, i) => {
              const st = sidesState[s.side] || 'NOT_PROVIDED';
              const meta = SIDE_STATUS_STYLE[st];
              return (
                <React.Fragment key={s.side}>
                  {i > 0 && <span className="text-slate-400">→</span>}
                  <span className={`px-2 py-0.5 rounded-full border text-[10px] font-bold ${meta.cls}`}>
                    {s.label}: {meta.label}
                  </span>
                </React.Fragment>
              );
            })}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <span
            className={`px-3 py-1 rounded-full text-xs font-bold border ${
              pipelineStatus === 'COMPLETED'
                ? 'bg-emerald-50 text-emerald-800 border-emerald-300'
                : pipelineStatus === 'FAILED'
                ? 'bg-red-50 text-red-800 border-red-300'
                : phaseLabel === 'INITIAL RESULTS'
                ? 'bg-sky-50 text-sky-900 border-sky-300'
                : 'bg-[#DCEBFA] text-[#101D35] border-[#8DBBE8]'
            }`}
          >
            {pipelineStatus === 'RUNNING'
              ? `${phaseLabel} (${overallPercent}%)${stageAMs ? ` • Stage A ${(stageAMs / 1000).toFixed(1)}s` : ''}`
              : pipelineStatus === 'COMPLETED'
              ? 'FINAL PRELIMINARY RULE ASSESSMENT (100%)'
              : pipelineStatus === 'FAILED'
              ? 'Pipeline Interrupted'
              : 'Ready'}
          </span>
          {onResetNewScan && pipelineStatus !== 'RUNNING' && (
            <button
              type="button"
              onClick={onResetNewScan}
              className="nv-btn-secondary px-3 py-1.5 rounded-lg text-xs font-semibold cursor-pointer"
            >
              Scan Another Product
            </button>
          )}
        </div>
      </div>

      {/* SPLIT-SCREEN: LEFT PRODUCT SCANNER + RIGHT COMPLIANCE PIPELINE */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-stretch">
        {/* LEFT PANEL — LIVE PRODUCT IMAGE SCANNER */}
        <div className="lg:col-span-6 min-w-0 bg-[#EAF3FC] border border-[#B9C9D9] rounded-2xl overflow-hidden flex flex-col">
          <div className="bg-[#DCEBFA] px-4 py-3 border-b border-[#B9C9D9]/85 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-xs font-bold uppercase tracking-wider text-[#101D35]">
                Live Product Image Scanner
              </h3>
              <p className="text-[11px] text-[#172B49]/80">
                Active surface: <strong className="uppercase">{activeSide}</strong> ({SIDE_STATUS_STYLE[activeSideStatus].label})
              </p>
            </div>

            {/* Surface Selector Tabs (FRONT / BACK / SIDE — status indicators + completed review only) */}
            <div className="flex flex-wrap items-center gap-2">
              {isPeekingWhileRunning && onResumeLiveView && processingSide && (
                <button
                  type="button"
                  onClick={onResumeLiveView}
                  className="px-2.5 py-1 rounded-lg bg-[#101D35] text-[#8DBBE8] text-[10px] font-bold cursor-pointer animate-pulse"
                >
                  Resume Live: {processingSide.toUpperCase()}
                </button>
              )}
              <div className="inline-flex rounded-xl bg-[#F2F5F8] border border-[#B9C9D9] p-0.5 gap-1">
                {CANONICAL_SIDES.map((s) => {
                  const st = sidesState[s.side] || 'NOT_PROVIDED';
                  const isSel = activeSide === s.side;
                  const isNotProvided = st === 'NOT_PROVIDED';
                  const reviewDisabled =
                    pipelineStatus === 'RUNNING' && st !== 'COMPLETED' && st !== 'RUNNING';
                  return (
                    <button
                      key={s.side}
                      type="button"
                      disabled={reviewDisabled}
                      title={
                        isNotProvided
                          ? `${s.label} Not Provided`
                          : reviewDisabled
                          ? `${s.label} (${SIDE_STATUS_STYLE[st].label}) — advances automatically after prior surface completes`
                          : `View ${s.label} (${SIDE_STATUS_STYLE[st].label})`
                      }
                      onClick={() => {
                        if (reviewDisabled) return;
                        onSelectSide(s.side);
                      }}
                      className={`px-2.5 py-1 rounded-lg text-[11px] font-bold transition flex items-center gap-1 ${
                        isSel
                          ? 'bg-[#101D35] text-[#F2F5F8]'
                          : isNotProvided
                          ? 'text-slate-400 cursor-default'
                          : reviewDisabled
                          ? 'text-slate-400 cursor-not-allowed opacity-70'
                          : 'text-[#172B49] hover:bg-[#DCEBFA] cursor-pointer'
                      }`}
                    >
                      <span>{s.label}</span>
                      {st === 'RUNNING' && <Loader2 className="w-3 h-3 animate-spin text-[#8DBBE8]" />}
                      {st === 'COMPLETED' && <CheckCircle2 className="w-3 h-3 text-emerald-500" />}
                      {st === 'FAILED' && <AlertCircle className="w-3 h-3 text-red-500" />}
                    </button>
                  );
                })}
              </div>
            </div>
          </div>

          <div className="p-4 flex-1 flex flex-col justify-between gap-3">
            {activeSideStatus === 'NOT_PROVIDED' || !activeUrl ? (
              <div className="flex-1 min-h-[280px] rounded-xl border border-dashed border-[#B9C9D9] bg-[#F2F5F8]/80 flex flex-col items-center justify-center p-6 text-center space-y-1.5">
                <Layers className="w-8 h-8 text-[#172B49]/40" />
                <div className="text-xs font-bold text-[#101D35]">
                  {activeSide.toUpperCase()} Image Not Provided
                </div>
                <p className="text-[11px] text-slate-600 max-w-xs">
                  This packaging surface was not uploaded for this scan and was not synthesized or scanned.
                </p>
              </div>
            ) : (
              <div className="space-y-3">
                {/* Image Stage (Preserves aspect ratio; SVG synced to exact rendered img dimensions) */}
                <div className="rounded-xl border border-[#B9C9D9] bg-[#DCEBFA]/45 p-2 flex items-center justify-center">
                  <div key={`surface-stage-${activeSide}`} className="relative inline-block max-w-full overflow-hidden rounded-lg nv-fade-in">
                    <img
                      key={`img-${activeSide}`}
                      src={activeUrl}
                      alt={`${activeSide.toUpperCase()} package surface`}
                      onLoad={(e) => {
                        const imgEl = e.currentTarget;
                        if (imgEl.naturalWidth > 0 && imgEl.naturalHeight > 0) {
                          setNaturalDims((prev) => ({
                            ...prev,
                            [activeSide]: { w: imgEl.naturalWidth, h: imgEl.naturalHeight },
                          }));
                        }
                      }}
                      className="max-h-[420px] w-auto max-w-full h-auto block transition-opacity duration-300"
                    />

                    {/* Real OCR Bounding Box Overlay (strictly for displayed activeSide only) */}
                    {activeOcr && activeOcr.lines.length > 0 && (
                      <svg
                        key={`svg-${activeSide}-${activeOcr.image_id}`}
                        viewBox={`0 0 ${vbDims.w} ${vbDims.h}`}
                        preserveAspectRatio="none"
                        className="absolute inset-0 w-full h-full pointer-events-none"
                      >
                        {activeOcr.lines.map((line) => {
                          const box = vbDims.useOrigBbox && line.original_bbox ? line.original_bbox : line.bbox;
                          const [x1, y1, x2, y2] = box;
                          const isLineFocused = highlightedLineId === line.line_id;
                          return (
                            <rect
                              key={line.line_id}
                              x={x1}
                              y={y1}
                              width={Math.max(4, x2 - x1)}
                              height={Math.max(4, y2 - y1)}
                              rx={4}
                              fill={isLineFocused ? 'rgba(141, 187, 232, 0.32)' : 'rgba(141, 187, 232, 0.14)'}
                              stroke={isLineFocused ? '#101D35' : '#8DBBE8'}
                              strokeWidth={isLineFocused ? Math.max(3, vbDims.w * 0.005) : Math.max(2, vbDims.w * 0.003)}
                              strokeDasharray={isLineFocused ? undefined : '8 4'}
                            />
                          );
                        })}

                        {highlightedDeclarationBox && (
                          <rect
                            x={highlightedDeclarationBox[0]}
                            y={highlightedDeclarationBox[1]}
                            width={Math.max(6, highlightedDeclarationBox[2] - highlightedDeclarationBox[0])}
                            height={Math.max(6, highlightedDeclarationBox[3] - highlightedDeclarationBox[1])}
                            rx={5}
                            fill="rgba(16, 185, 129, 0.20)"
                            stroke="#059669"
                            strokeWidth={Math.max(4, vbDims.w * 0.006)}
                          />
                        )}
                      </svg>
                    )}

                    {/* Animated Ice Blue Optical Scanning Sweep ONLY while this side is actively processing (resets top-to-bottom per side) */}
                    {isSideActivelyScanning && (
                      <div key={`beam-wrap-${activeSide}`} className="pointer-events-none absolute inset-0 overflow-hidden bg-[#101D35]/10">
                        <div className="nv-optical-scan-line absolute left-0 right-0 h-1 bg-[#8DBBE8] shadow-[0_0_16px_4px_rgba(141,187,232,0.85)]">
                          <span className="absolute right-3 -top-6 px-2.5 py-0.5 rounded-full bg-[#101D35] border border-[#8DBBE8] text-[10px] font-bold tracking-wider text-[#F2F5F8] whitespace-nowrap">
                            OPTICAL OCR SCAN
                          </span>
                        </div>
                      </div>
                    )}
                  </div>
                </div>

                {/* No Bounding Box Fallback Notice */}
                {activeOcr && activeOcr.lines.length === 0 && (
                  <div className="px-3 py-2 rounded-xl bg-[#F2F5F8] border border-[#B9C9D9] text-[11px] text-[#172B49] flex items-center gap-2">
                    <AlertTriangle className="w-3.5 h-3.5 text-amber-700 shrink-0" />
                    <span>Spatial OCR bounding boxes unavailable on {activeSide.toUpperCase()} (0 text regions detected).</span>
                  </div>
                )}

                {/* Detected Declaration Regions Mapped to Active Image */}
                {activeSideDeclarations.length > 0 && (
                  <div className="bg-[#F2F5F8] border border-[#B9C9D9] rounded-xl p-2.5 space-y-1.5">
                    <div className="text-[10px] font-bold uppercase tracking-wider text-[#172B49]">
                      Declarations Detected on {activeSide.toUpperCase()} (Click to Highlight Region)
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {activeSideDeclarations.map((d) => {
                        const isSel = highlightedFieldKey === d.field_key;
                        return (
                          <button
                            key={d.field_key}
                            type="button"
                            onClick={() => {
                              setHighlightedLineId(null);
                              setHighlightedFieldKey(isSel ? null : d.field_key);
                            }}
                            className={`px-2.5 py-1 rounded-lg border text-[11px] text-left transition cursor-pointer ${
                              isSel
                                ? 'bg-[#101D35] text-[#F2F5F8] border-[#101D35]'
                                : 'bg-white hover:bg-[#DCEBFA] text-[#101D35] border-[#B9C9D9]'
                            }`}
                          >
                            <span className="font-bold">{d.label}:</span>{' '}
                            <span className="font-mono">{d.extracted_value}</span>{' '}
                            <span className={`text-[10px] ${isSel ? 'text-[#8DBBE8]' : 'text-[#172B49]/70'}`}>
                              ({d.confidence}% OCR)
                            </span>
                          </button>
                        );
                      })}
                    </div>
                  </div>
                )}

                {/* Raw OCR Detected Lines Clickable Strip (when fields not yet matched or for detail) */}
                {activeOcr && activeOcr.lines.length > 0 && (
                  <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                    <span className="font-semibold text-[#172B49]">OCR Regions ({activeOcr.lines.length}):</span>
                    {activeOcr.lines.slice(0, 6).map((ln) => (
                      <button
                        key={ln.line_id}
                        type="button"
                        onClick={() => {
                          setHighlightedFieldKey(null);
                          setHighlightedLineId(highlightedLineId === ln.line_id ? null : ln.line_id);
                        }}
                        className={`px-2 py-0.5 rounded border font-mono text-[10px] truncate max-w-[180px] cursor-pointer transition ${
                          highlightedLineId === ln.line_id
                            ? 'bg-[#101D35] text-[#F2F5F8] border-[#101D35]'
                            : 'bg-[#F2F5F8] hover:bg-[#DCEBFA] text-[#101D35] border-[#B9C9D9]'
                        }`}
                        title={`${ln.text} (${ln.confidence}%)`}
                      >
                        {ln.text}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            )}

            {/* Side Quality & OCR Telemetry Strip */}
            <div className="bg-[#F2F5F8] border border-[#B9C9D9] rounded-xl px-3 py-2 flex flex-wrap items-center justify-between gap-2 text-[11px] text-[#172B49]">
              <div className="flex flex-wrap items-center gap-3">
                <span>
                  OpenCV Quality:{' '}
                  <strong>
                    {activeImageRec
                      ? `${activeImageRec.quality.quality_score}/100 (${activeImageRec.quality.readability_status})`
                      : activeSideStatus === 'NOT_PROVIDED'
                      ? 'Not Applicable'
                      : 'Waiting...'}
                  </strong>
                </span>
                <span>
                  OCR Mean Conf:{' '}
                  <strong>
                    {activeOcr ? `${activeOcr.mean_confidence}% (${activeOcr.lines.length} boxes)` : 'Waiting...'}
                  </strong>
                </span>
              </div>
              {activeSideStatus === 'FAILED' && onRetry && (
                <button
                  type="button"
                  onClick={onRetry}
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-red-700 text-white font-semibold cursor-pointer"
                >
                  <RefreshCw className="w-3 h-3" /> Retry {activeSide.toUpperCase()}
                </button>
              )}
            </div>
          </div>
        </div>

        {/* RIGHT PANEL — LIVE COMPLIANCE VERIFICATION PIPELINE */}
        <div className="lg:col-span-6 min-w-0 bg-[#EAF3FC] border border-[#B9C9D9] rounded-2xl overflow-hidden flex flex-col">
          <div className="bg-[#DCEBFA] px-4 py-3 border-b border-[#B9C9D9]/85 space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-xs font-bold uppercase tracking-wider text-[#101D35]">
                  Compliance Verification Pipeline
                </h3>
                <p className="text-[11px] text-[#172B49]/80">
                  Synchronized with <strong className="uppercase">{activeSide}</strong> surface &amp; Legal Metrology rules engine
                </p>
              </div>
              <span className="px-2.5 py-0.5 rounded-full bg-[#F2F5F8] border border-[#8DBBE8] font-mono text-xs font-extrabold text-[#101D35]">
                {overallPercent}%
              </span>
            </div>

            <div className="w-full h-2.5 bg-[#F2F5F8] border border-[#B9C9D9] rounded-full overflow-hidden">
              <div
                className={`h-full transition-all duration-300 ${
                  pipelineStatus === 'FAILED'
                    ? 'bg-red-600'
                    : pipelineStatus === 'COMPLETED'
                    ? 'bg-emerald-600'
                    : 'bg-[#172B49]'
                }`}
                style={{ width: `${Math.max(0, Math.min(100, overallPercent))}%` }}
              />
            </div>
          </div>

          <div className="p-4 flex-1 flex flex-col justify-between gap-3">
            {error && (
              <div className="bg-red-50 border border-red-300 rounded-xl px-3.5 py-2.5 text-xs text-red-900 flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-start gap-2">
                  <AlertCircle className="w-4 h-4 shrink-0 mt-0.5 text-red-700" />
                  <span>{error}</span>
                </div>
                {onRetry && (
                  <button
                    type="button"
                    onClick={onRetry}
                    className="inline-flex items-center gap-1 px-3 py-1 rounded-lg bg-[#101D35] text-[#F2F5F8] font-semibold cursor-pointer shrink-0"
                  >
                    <RefreshCw className="w-3 h-3 text-[#8DBBE8]" /> Retry Failed Step
                  </button>
                )}
              </div>
            )}

            {/* 6 Backend-Driven Pipeline Stages (1-4 synchronized with displayed surface) */}
            <div className="space-y-2">
              {displayedStages.map((st, idx) => {
                const ui = STAGE_UI[st.status];
                return (
                  <div
                    key={st.key}
                    className={`rounded-xl border px-3.5 py-2.5 text-xs transition ${ui.rowCls}`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        {st.status === 'PROCESSING' ? (
                          <Loader2 className="w-4 h-4 text-[#172B49] animate-spin shrink-0" />
                        ) : st.status === 'COMPLETED' ? (
                          <CheckCircle2 className="w-4 h-4 text-emerald-700 shrink-0" />
                        ) : st.status === 'FAILED' ? (
                          <AlertCircle className="w-4 h-4 text-red-700 shrink-0" />
                        ) : st.status === 'REVIEW_REQUIRED' ? (
                          <AlertTriangle className="w-4 h-4 text-amber-700 shrink-0" />
                        ) : (
                          <Clock className="w-4 h-4 text-[#172B49]/45 shrink-0" />
                        )}
                        <span className="font-bold text-[#101D35]">
                          {idx + 1}. {st.label}
                        </span>
                      </div>
                      <div className="flex items-center gap-1.5">
                        {st.percent > 0 && st.status !== 'PENDING' && (
                          <span className="font-mono text-[10px] font-bold text-[#172B49]">{st.percent}%</span>
                        )}
                        <span className={`px-2 py-0.5 rounded-full border text-[10px] font-bold ${ui.pillCls}`}>
                          {ui.label}
                        </span>
                      </div>
                    </div>
                    <div className="text-[11px] text-[#172B49]/75 mt-1 pl-6">
                      {st.detail || st.description}
                    </div>
                  </div>
                );
              })}
            </div>

            {/* Stage A Live Fast Preview (never displays DATA NOT AVAILABLE while processing) */}
            {pipelineStatus === 'RUNNING' && Object.keys(extractedDeclarations).length > 0 && (
              <div className="bg-[#F2F5F8] border border-[#8DBBE8] rounded-xl p-3 space-y-2 text-xs">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-bold text-[#101D35] text-[11px] uppercase tracking-wider">
                    {phaseLabel} — Live Declaration Snapshot
                  </span>
                  <span className="px-2 py-0.5 rounded-full bg-sky-100 text-sky-900 border border-sky-300 text-[10px] font-bold">
                    {stageAMs ? `Stage A: ${(stageAMs / 1000).toFixed(1)}s` : 'Refining...'}
                  </span>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-1.5">
                  {(['product_name', 'net_quantity', 'mrp', 'manufacturer_name', 'best_before_expiry', 'consumer_care'] as const).map((fk) => {
                    const decl = extractedDeclarations[fk];
                    const val = decl?.normalized_value || decl?.extracted_value;
                    return (
                      <div key={fk} className="bg-white border border-[#B9C9D9]/80 rounded-lg px-2.5 py-1.5 text-[11px]">
                        <div className="text-[10px] font-semibold text-[#172B49]/70">{decl?.label || fk.replace(/_/g, ' ')}</div>
                        {val ? (
                          <div className="font-mono font-semibold text-[#101D35] truncate" title={val}>
                            {val}
                          </div>
                        ) : (
                          <div className="text-[10px] font-semibold text-sky-800 italic">PROCESSING...</div>
                        )}
                      </div>
                    );
                  })}
                </div>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
