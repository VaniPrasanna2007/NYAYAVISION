import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertOctagon,
  AlertTriangle,
  ArrowLeft,
  BookOpen,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  ExternalLink,
  Eye,
  FileText,
  HelpCircle,
  History,
  MessageSquarePlus,
  Move,
  Play,
  RotateCcw,
  ZoomIn,
  ZoomOut,
} from 'lucide-react';
import { evidenceApi } from '../api/evidenceApi';
import { inspectionsApi } from '../api/inspectionsApi';
import { ocrApi } from '../api/ocrApi';
import { ReportsPanel } from '../components/reports/ReportsPanel';
import type { EvidenceFinding, EvidenceWorkspaceResponse, VisualIndicator } from '../types/evidence';
import type { ScanImageRecord } from '../types/inspection';

import type { UserPublic } from '../types/rule';

interface Props {
  scanId: string;
  user?: UserPublic;
  onBack?: () => void;
}

type RightTab = 'findings' | 'declarations' | 'comments' | 'history' | 'reports';

const INDICATOR_META: Record<
  VisualIndicator,
  { label: string; badge: string; stroke: string; fill: string; dash?: string; icon: React.FC<{ className?: string }> }
> = {
  PASS: {
    label: 'PASS',
    badge: 'bg-emerald-100 text-emerald-900 border-emerald-300',
    stroke: '#15803D',
    fill: 'rgba(21, 128, 61, 0.14)',
    icon: CheckCircle2,
  },
  VERIFIED: {
    label: 'PASS',
    badge: 'bg-emerald-100 text-emerald-900 border-emerald-300',
    stroke: '#15803D',
    fill: 'rgba(21, 128, 61, 0.14)',
    icon: CheckCircle2,
  },
  POTENTIAL_ISSUE: {
    label: 'POTENTIAL ISSUE',
    badge: 'bg-red-100 text-red-900 border-red-300',
    stroke: '#B91C1C',
    fill: 'rgba(185, 28, 28, 0.16)',
    icon: AlertOctagon,
  },
  REVIEW_REQUIRED: {
    label: 'REVIEW REQUIRED',
    badge: 'bg-amber-100 text-amber-900 border-amber-300',
    stroke: '#D97706',
    fill: 'rgba(217, 119, 6, 0.16)',
    icon: AlertTriangle,
  },
  UNREADABLE: {
    label: 'REVIEW REQUIRED',
    badge: 'bg-amber-100 text-amber-900 border-amber-300',
    stroke: '#D97706',
    fill: 'rgba(217, 119, 6, 0.16)',
    icon: AlertTriangle,
  },
  NOT_DETECTED: {
    label: 'NOT DETECTED',
    badge: 'bg-purple-100 text-purple-900 border-purple-300',
    stroke: '#9333EA',
    fill: 'rgba(147, 51, 234, 0.16)',
    dash: '8 4',
    icon: HelpCircle,
  },
  NOT_APPLICABLE: {
    label: 'NOT APPLICABLE',
    badge: 'bg-slate-100 text-slate-700 border-slate-300',
    stroke: '#64748B',
    fill: 'rgba(100, 116, 139, 0.10)',
    dash: '4 4',
    icon: CheckCircle2,
  },
};

export const EvidenceViewerPage: React.FC<Props> = ({ scanId, user, onBack }) => {
  const canReview = !user || user.role === 'reviewer' || user.role === 'admin';
  const canEvaluate = !user || user.role === 'inspector' || user.role === 'reviewer' || user.role === 'admin';
  const [workspace, setWorkspace] = useState<EvidenceWorkspaceResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [evaluating, setEvaluating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [activeImageId, setActiveImageId] = useState<string>('');
  const [viewVariant, setViewVariant] = useState<'raw' | 'preprocessed'>('raw');
  const [rawUrls, setRawUrls] = useState<Record<string, string>>({});
  const [procUrls, setProcUrls] = useState<Record<string, string>>({});

  // Canvas overlay toggles & zoom/pan
  const [showOcrBoxes, setShowOcrBoxes] = useState(true);
  const [showFindingBoxes, setShowFindingBoxes] = useState(true);
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState<{ x: number; y: number }>({ x: 0, y: 0 });
  const [dragging, setDragging] = useState(false);
  const dragStartRef = useRef<{ x: number; y: number; panX: number; panY: number } | null>(null);
  const viewportRef = useRef<HTMLDivElement | null>(null);

  // Selection & right tabs
  const [selectedFindingId, setSelectedFindingId] = useState<string | null>(null);
  const [focusedTarget, setFocusedTarget] = useState<{
    imageId: string;
    orig?: number[] | null;
    pre?: number[] | null;
  } | null>(null);
  const [hoveredLineText, setHoveredLineText] = useState<string | null>(null);
  const [rightTab, setRightTab] = useState<RightTab>('findings');

  // Manual finding status update form
  const [editingFinding, setEditingFinding] = useState<string | null>(null);
  const [nextIndicator, setNextIndicator] = useState<VisualIndicator>('PASS');
  const [statusReason, setStatusReason] = useState('');
  const [savingStatus, setSavingStatus] = useState(false);

  // Inspector comment form
  const [commentText, setCommentText] = useState('');
  const [commentFindingId, setCommentFindingId] = useState<string>('');
  const [savingComment, setSavingComment] = useState(false);

  const loadData = async () => {
    setLoading(true);
    setError(null);
    try {
      const ws = await evidenceApi.getWorkspace(scanId);
      setWorkspace(ws);
      if (ws.images.length > 0 && !activeImageId) {
        setActiveImageId(ws.images[0].image_id);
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
      setError(err instanceof Error ? err.message : 'Failed to load Evidence Workspace');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadData();
  }, [scanId]);

  useEffect(() => {
    return () => {
      Object.values(rawUrls).forEach((u) => URL.revokeObjectURL(u));
      Object.values(procUrls).forEach((u) => URL.revokeObjectURL(u));
    };
  }, [rawUrls, procUrls]);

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
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Rule evaluation failed');
    } finally {
      setEvaluating(false);
    }
  };

  const activeImageIndex = useMemo(
    () => workspace?.images.findIndex((i) => i.image_id === activeImageId) ?? -1,
    [workspace, activeImageId],
  );
  const activeImage: ScanImageRecord | undefined =
    activeImageIndex >= 0 ? workspace?.images[activeImageIndex] : workspace?.images[0];

  const activeOcr = useMemo(
    () => workspace?.per_image_ocr.find((o) => o.image_id === activeImage?.image_id),
    [workspace, activeImage],
  );

  const canvasDims = useMemo(() => {
    if (!activeImage) return { w: 1000, h: 800 };
    if (viewVariant === 'raw') {
      return {
        w: activeImage.quality.original_width_px,
        h: activeImage.quality.original_height_px,
      };
    }
    return {
      w: activeOcr?.canvas_width_px || activeImage.quality.processed_width_px,
      h: activeOcr?.canvas_height_px || activeImage.quality.processed_height_px,
    };
  }, [activeImage, activeOcr, viewVariant]);

  const activeUrl = activeImage
    ? viewVariant === 'raw'
      ? rawUrls[activeImage.image_id]
      : procUrls[activeImage.image_id]
    : undefined;

  const focusedBbox = useMemo(() => {
    if (!focusedTarget || focusedTarget.imageId !== activeImage?.image_id) return null;
    return viewVariant === 'raw'
      ? focusedTarget.orig || focusedTarget.pre || null
      : focusedTarget.pre || focusedTarget.orig || null;
  }, [focusedTarget, activeImage, viewVariant]);

  const focusOnRegion = (imageId: string | null | undefined, bboxOrig?: number[] | null, bboxPre?: number[] | null) => {
    if (!imageId) return;
    setActiveImageId(imageId);
    setFocusedTarget({ imageId, orig: bboxOrig, pre: bboxPre });
    const targetImg = workspace?.images.find((i) => i.image_id === imageId);
    const targetOcr = workspace?.per_image_ocr.find((o) => o.image_id === imageId);
    const dimsW =
      viewVariant === 'raw'
        ? targetImg?.quality.original_width_px || 1000
        : targetOcr?.canvas_width_px || targetImg?.quality.processed_width_px || 1000;
    const dimsH =
      viewVariant === 'raw'
        ? targetImg?.quality.original_height_px || 800
        : targetOcr?.canvas_height_px || targetImg?.quality.processed_height_px || 800;
    const box = viewVariant === 'raw' ? bboxOrig || bboxPre : bboxPre || bboxOrig;

    if (box && box.length === 4) {
      const targetZoom = 1.65;
      setZoom(targetZoom);
      // Center viewport onto box midpoint relative to image center
      const boxCxNorm = (box[0] + box[2]) / (2 * dimsW) - 0.5;
      const boxCyNorm = (box[1] + box[3]) / (2 * dimsH) - 0.5;
      const vpH = 490;
      const vpW = vpH * (dimsW / dimsH);
      setPan({
        x: Math.round(-boxCxNorm * vpW * targetZoom),
        y: Math.round(-boxCyNorm * vpH * targetZoom),
      });
    }
  };

  const handleSelectFinding = (f: EvidenceFinding) => {
    setSelectedFindingId(f.finding_id);
    setCommentFindingId(f.finding_id);
    focusOnRegion(f.evidence_image_id, f.evidence_bbox_original, f.evidence_bbox_preprocessed);
  };

  const handleSaveFindingStatus = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingFinding) return;
    setSavingStatus(true);
    setError(null);
    try {
      const updated = await evidenceApi.updateFindingStatus(scanId, editingFinding, nextIndicator, statusReason);
      setWorkspace(updated);
      setEditingFinding(null);
      setStatusReason('');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update finding status');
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
      const linkedFinding = workspace?.findings.find((f) => f.finding_id === commentFindingId);
      const updated = await evidenceApi.addComment(scanId, {
        text: commentText.trim(),
        finding_id: commentFindingId || null,
        image_id: linkedFinding?.evidence_image_id || activeImage?.image_id || null,
        side: linkedFinding?.evidence_side || activeImage?.side || null,
        bbox_original: linkedFinding?.evidence_bbox_original || focusedBbox || null,
      });
      setWorkspace(updated);
      setCommentText('');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to post comment');
    } finally {
      setSavingComment(false);
    }
  };

  if (loading) {
    return <div className="bg-white rounded-xl p-10 text-center text-sm text-slate-500">Loading Evidence Viewer...</div>;
  }

  if (!workspace) {
    return <div className="bg-red-50 border border-red-200 rounded-xl p-6 text-sm text-red-800">{error || 'Inspection not found.'}</div>;
  }

  const findingsOnActiveImage = workspace.findings.filter((f) => f.evidence_image_id === activeImage?.image_id);

  return (
    <div className="space-y-4">
      {/* Header Bar */}
      <div className="bg-white rounded-xl border border-slate-200 border-l-4 border-l-[#C89B3C] p-4 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          {onBack && (
            <button onClick={onBack} className="p-2 rounded-lg border border-slate-300 hover:bg-slate-50 cursor-pointer">
              <ArrowLeft className="w-4 h-4 text-[#0F1E36]" />
            </button>
          )}
          <div>
            <div className="text-xs font-mono font-bold text-[#A87E25]">
              {workspace.scan_id} • Rule Snapshot {workspace.rule_set_snapshot_id}
            </div>
            <h2 className="text-base font-bold text-[#0F1E36]">
              {workspace.product_context.product_name} — Evidence &amp; Legal Traceability Viewer
            </h2>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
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
              <span key={ind} className={`px-2.5 py-1 rounded-lg border text-xs font-bold ${meta.badge}`}>
                {meta.label}: {count}
              </span>
            );
          })}

          {canEvaluate && (
            <button
              onClick={handleRunEvaluation}
              disabled={evaluating}
              className="flex items-center gap-1.5 px-4 py-2 rounded-lg bg-[#0F1E36] hover:bg-[#162B4D] text-white text-xs font-semibold border-b-2 border-[#C89B3C] disabled:opacity-50 cursor-pointer"
            >
              <Play className="w-3.5 h-3.5 text-[#C89B3C]" />
              {evaluating
                ? 'Evaluating...'
                : workspace.findings.length > 0
                ? 'Re-Evaluate Rules'
                : 'Run OCR & Evaluate Evidence'}
            </button>
          )}
        </div>
      </div>

      {error && <div className="bg-red-50 border border-red-200 text-red-800 rounded-xl p-3 text-sm">{error}</div>}

      {/* Data Provenance & Transparency Strip */}
      <div className="bg-white rounded-xl border border-slate-200 px-4 py-2.5 text-[11px] text-slate-700 flex flex-wrap gap-x-5 gap-y-1">
        <span>
          <strong>Source:</strong> {workspace.provenance?.image_source_type || 'DATA NOT AVAILABLE'}
        </span>
        <span>
          <strong>Owner:</strong> {workspace.provenance?.image_owner || 'DATA NOT AVAILABLE'}
        </span>
        <span>
          <strong>Collected:</strong> {workspace.provenance?.collection_date || 'DATA NOT AVAILABLE'}
        </span>
        <span>
          <strong>Origin URL:</strong> {workspace.provenance?.source_url || 'DATA NOT AVAILABLE'}
        </span>
        <span>
          <strong>Usage Permitted:</strong>{' '}
          {workspace.provenance?.usage_permitted === true
            ? 'Yes (Confirmed)'
            : workspace.provenance?.usage_permitted === false
            ? 'No / Unconfirmed'
            : 'DATA NOT AVAILABLE'}
        </span>
        <span>
          <strong>Manually Verified:</strong>{' '}
          {workspace.provenance?.manually_verified || workspace.findings.some((f) => Boolean(f.manual_updated_by))
            ? 'Yes'
            : 'No'}
        </span>
      </div>

      {/* Main Split Workspace */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5">
        {/* LEFT 7 COLS: Interactive Zoom/Pan Image Canvas + Image Navigation */}
        <div className="xl:col-span-7 bg-white rounded-xl border border-slate-200 p-4 space-y-3 flex flex-col">
          {/* Toolbar */}
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 pb-3">
            <div className="flex flex-wrap items-center gap-1.5">
              <button
                type="button"
                disabled={activeImageIndex <= 0}
                onClick={() => {
                  if (activeImageIndex > 0) {
                    setActiveImageId(workspace.images[activeImageIndex - 1].image_id);
                    setFocusedTarget(null);
                  }
                }}
                className="p-1.5 rounded border border-slate-300 disabled:opacity-40 cursor-pointer"
                title="Previous image"
              >
                <ChevronLeft className="w-4 h-4" />
              </button>
              <span className="text-xs font-bold text-[#0F1E36] px-2 uppercase">
                {activeImage?.side} ({activeImageIndex + 1}/{workspace.images.length})
              </span>
              <button
                type="button"
                disabled={activeImageIndex >= workspace.images.length - 1}
                onClick={() => {
                  if (activeImageIndex < workspace.images.length - 1) {
                    setActiveImageId(workspace.images[activeImageIndex + 1].image_id);
                    setFocusedTarget(null);
                  }
                }}
                className="p-1.5 rounded border border-slate-300 disabled:opacity-40 cursor-pointer"
                title="Next image"
              >
                <ChevronRight className="w-4 h-4" />
              </button>

              <div className="ml-2 flex rounded-lg border border-slate-300 overflow-hidden text-xs">
                <button
                  type="button"
                  onClick={() => setViewVariant('raw')}
                  className={`px-2.5 py-1 font-semibold cursor-pointer ${
                    viewVariant === 'raw' ? 'bg-[#0F1E36] text-white' : 'bg-white text-slate-700'
                  }`}
                >
                  Original (Unmodified)
                </button>
                <button
                  type="button"
                  onClick={() => setViewVariant('preprocessed')}
                  className={`px-2.5 py-1 font-semibold cursor-pointer ${
                    viewVariant === 'preprocessed' ? 'bg-[#0F1E36] text-white' : 'bg-white text-slate-700'
                  }`}
                >
                  Preprocessed
                </button>
              </div>
            </div>

            <div className="flex items-center gap-2 text-xs">
              <label className="flex items-center gap-1 text-slate-700">
                <input type="checkbox" checked={showOcrBoxes} onChange={(e) => setShowOcrBoxes(e.target.checked)} />
                OCR Text
              </label>
              <label className="flex items-center gap-1 text-slate-700">
                <input
                  type="checkbox"
                  checked={showFindingBoxes}
                  onChange={(e) => setShowFindingBoxes(e.target.checked)}
                />
                Rule Evidence
              </label>

              <div className="flex items-center gap-1 border-l border-slate-200 pl-2">
                <button
                  type="button"
                  onClick={() => setZoom((z) => Math.max(0.5, Number((z - 0.25).toFixed(2))))}
                  className="p-1 rounded border border-slate-300 hover:bg-slate-50 cursor-pointer"
                  title="Zoom out"
                >
                  <ZoomOut className="w-3.5 h-3.5" />
                </button>
                <span className="font-mono w-11 text-center font-semibold">{Math.round(zoom * 100)}%</span>
                <button
                  type="button"
                  onClick={() => setZoom((z) => Math.min(4.5, Number((z + 0.25).toFixed(2))))}
                  className="p-1 rounded border border-slate-300 hover:bg-slate-50 cursor-pointer"
                  title="Zoom in"
                >
                  <ZoomIn className="w-3.5 h-3.5" />
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setZoom(1);
                    setPan({ x: 0, y: 0 });
                    setFocusedTarget(null);
                  }}
                  className="p-1 rounded border border-slate-300 hover:bg-slate-50 cursor-pointer"
                  title="Reset zoom & pan"
                >
                  <RotateCcw className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
          </div>

          {/* All Uploaded Images Strip */}
          <div className="flex gap-2 overflow-x-auto pb-1">
            {workspace.images.map((im) => {
              const isSelected = im.image_id === activeImage?.image_id;
              return (
                <button
                  key={im.image_id}
                  type="button"
                  onClick={() => {
                    setActiveImageId(im.image_id);
                    setFocusedTarget(null);
                  }}
                  className={`flex items-center gap-2 px-2.5 py-1.5 rounded-lg border text-xs shrink-0 cursor-pointer ${
                    isSelected
                      ? 'border-[#C89B3C] bg-[#FBF5E6] text-[#0F1E36] font-bold'
                      : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-50'
                  }`}
                >
                  {rawUrls[im.image_id] && (
                    <img src={rawUrls[im.image_id]} alt={im.side} className="w-7 h-7 object-cover rounded" />
                  )}
                  <span className="uppercase">{im.side}</span>
                </button>
              );
            })}
          </div>

          {/* Interactive Zoom/Pan Canvas Viewport */}
          <div
            ref={viewportRef}
            onWheel={(e) => {
              e.preventDefault();
              const delta = e.deltaY < 0 ? 0.15 : -0.15;
              setZoom((z) => Math.max(0.5, Math.min(4.5, Number((z + delta).toFixed(2)))));
            }}
            onMouseDown={(e) => {
              setDragging(true);
              dragStartRef.current = { x: e.clientX, y: e.clientY, panX: pan.x, panY: pan.y };
            }}
            onMouseMove={(e) => {
              if (!dragging || !dragStartRef.current) return;
              setPan({
                x: dragStartRef.current.panX + (e.clientX - dragStartRef.current.x),
                y: dragStartRef.current.panY + (e.clientY - dragStartRef.current.y),
              });
            }}
            onMouseUp={() => setDragging(false)}
            onMouseLeave={() => setDragging(false)}
            className="relative h-[520px] bg-slate-950/5 border border-slate-300 rounded-xl overflow-hidden select-none cursor-grab active:cursor-grabbing flex items-center justify-center"
          >
            <div className="absolute top-2 left-2 z-10 bg-[#0F1E36]/85 text-white text-[11px] px-2.5 py-1 rounded-md flex items-center gap-1.5 pointer-events-none">
              <Move className="w-3 h-3 text-[#C89B3C]" />
              Drag to pan • Scroll to zoom • {viewVariant === 'raw' ? 'Unmodified Original' : 'OpenCV Preprocessed'} ({canvasDims.w}×{canvasDims.h}px)
            </div>

            {hoveredLineText && (
              <div className="absolute bottom-2 left-2 right-2 z-10 bg-[#0F1E36] text-white text-xs px-3 py-1.5 rounded-lg pointer-events-none truncate">
                {hoveredLineText}
              </div>
            )}

            {activeUrl && (
              <div
                style={{
                  transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom})`,
                  transformOrigin: 'center center',
                }}
                className="transition-transform duration-75 relative inline-block shadow-sm"
              >
                <img
                  src={activeUrl}
                  alt={activeImage?.side || 'Package panel'}
                  draggable={false}
                  className="max-h-[480px] w-auto max-w-full block select-none rounded"
                />
                <svg
                  viewBox={`0 0 ${canvasDims.w} ${canvasDims.h}`}
                  preserveAspectRatio="none"
                  className="absolute inset-0 w-full h-full"
                >

                  {/* Detected OCR Text Bounding Boxes */}
                  {showOcrBoxes &&
                    activeOcr?.lines.map((ln) => {
                      const b = viewVariant === 'raw' ? ln.original_bbox || ln.bbox : ln.bbox;
                      return (
                        <rect
                          key={ln.line_id}
                          x={b[0]}
                          y={b[1]}
                          width={Math.max(4, b[2] - b[0])}
                          height={Math.max(4, b[3] - b[1])}
                          fill="rgba(30, 58, 95, 0.08)"
                          stroke="#1E3A5F"
                          strokeWidth={1.5}
                          onMouseEnter={() =>
                            setHoveredLineText(`[${activeImage?.side}] "${ln.text}" (${ln.confidence}% conf)`)
                          }
                          onMouseLeave={() => setHoveredLineText(null)}
                        />
                      );
                    })}

                  {/* Rule Finding Evidence Bounding Boxes */}
                  {showFindingBoxes &&
                    findingsOnActiveImage.map((f) => {
                      const b =
                        viewVariant === 'raw'
                          ? f.evidence_bbox_original || f.evidence_bbox_preprocessed
                          : f.evidence_bbox_preprocessed || f.evidence_bbox_original;
                      if (!b) return null;
                      const style = INDICATOR_META[f.visual_indicator];
                      const isSelected = selectedFindingId === f.finding_id;
                      return (
                        <g key={f.finding_id} onClick={() => handleSelectFinding(f)} className="cursor-pointer">
                          <rect
                            x={b[0]}
                            y={b[1]}
                            width={Math.max(8, b[2] - b[0])}
                            height={Math.max(8, b[3] - b[1])}
                            fill={style.fill}
                            stroke={style.stroke}
                            strokeWidth={isSelected ? 5 : 3}
                            strokeDasharray={style.dash}
                          />
                          <rect x={b[0]} y={Math.max(0, b[1] - 22)} width={95} height={20} rx={3} fill={style.stroke} />
                          <text
                            x={b[0] + 5}
                            y={Math.max(14, b[1] - 7)}
                            fill="#FFFFFF"
                            fontSize={12}
                            fontWeight="bold"
                          >
                            {f.finding_id}
                          </text>
                        </g>
                      );
                    })}

                  {/* Focused Declaration / Finding Gold Pulse Ring */}
                  {focusedBbox && (
                    <rect
                      x={Math.max(0, focusedBbox[0] - 4)}
                      y={Math.max(0, focusedBbox[1] - 4)}
                      width={focusedBbox[2] - focusedBbox[0] + 8}
                      height={focusedBbox[3] - focusedBbox[1] + 8}
                      fill="none"
                      stroke="#C89B3C"
                      strokeWidth={4}
                    />
                  )}
                </svg>
              </div>
            )}
          </div>
        </div>

        {/* RIGHT 5 COLS: Findings, Declarations, Comments & History */}
        <div className="xl:col-span-5 nv-card flex flex-col overflow-hidden">
          <div className="bg-[#0F1E36] px-2 pt-2.5 flex flex-wrap gap-1">
            {[
              { id: 'findings' as RightTab, label: `Findings (${workspace.findings.length})`, icon: BookOpen },
              { id: 'declarations' as RightTab, label: 'Declarations', icon: FileText },
              { id: 'comments' as RightTab, label: `Comments (${workspace.comments.length})`, icon: MessageSquarePlus },
              { id: 'history' as RightTab, label: `History (${workspace.review_history.length})`, icon: History },
              { id: 'reports' as RightTab, label: 'Reports', icon: FileText },
            ].map((t) => {
              const Icon = t.icon;
              const active = rightTab === t.id;
              return (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => setRightTab(t.id)}
                  className={`flex items-center gap-1 px-2.5 py-2 rounded-t-lg text-[11px] font-semibold whitespace-nowrap cursor-pointer transition ${
                    active ? 'bg-white text-[#0F1E36] border-t-2 border-t-[#C89B3C]' : 'text-white/85 hover:text-white'
                  }`}
                >
                  <Icon className="w-3.5 h-3.5 shrink-0" />
                  {t.label}
                </button>
              );
            })}
          </div>

          <div className="p-4 overflow-y-auto max-h-[610px] space-y-3 flex-1">
            {/* TAB 1: RULE FINDINGS */}
            {rightTab === 'findings' &&
              (workspace.findings.length === 0 ? (
                <div className="text-center py-10 space-y-2">
                  <p className="text-sm font-semibold text-[#0F1E36]">No compliance findings generated yet.</p>
                  <p className="text-xs text-slate-500">
                    Click <strong>Run OCR &amp; Evaluate Evidence</strong> above to trace rules to uploaded images.
                  </p>
                </div>
              ) : (
                workspace.findings.map((f) => {
                  const meta = INDICATOR_META[f.visual_indicator];
                  const Icon = meta.icon;
                  const selected = selectedFindingId === f.finding_id;
                  return (
                    <div
                      key={f.finding_id}
                      onClick={() => handleSelectFinding(f)}
                      className={`border rounded-xl p-3.5 space-y-2 cursor-pointer transition ${
                        selected ? 'border-[#C89B3C] bg-[#FBF5E6]/40 shadow-sm' : 'border-slate-200 hover:bg-slate-50'
                      }`}
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="font-mono text-xs font-bold text-[#0F1E36]">{f.finding_id}</span>
                          <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded border text-[11px] font-bold ${meta.badge}`}>
                            <Icon className="w-3 h-3" /> {meta.label}
                          </span>
                          <span
                            className={`inline-flex items-center px-2 py-0.5 rounded text-[10px] font-semibold ${
                              f.manual_updated_by
                                ? 'bg-blue-100 text-blue-900 border border-blue-300'
                                : 'bg-slate-100 text-slate-700 border border-slate-300'
                            }`}
                          >
                            {f.manual_updated_by ? 'Reviewer-Confirmed Finding' : 'Automated Finding'}
                          </span>
                        </div>
                        <span className="text-[11px] font-mono text-slate-500">
                          {f.rule_id} v{f.source_reference.rule_version}
                        </span>
                      </div>

                      <div className="text-xs font-bold text-[#0F1E36]">
                        {f.rule_number_subrule}: {f.rule_title}
                      </div>
                      <p className="text-xs text-slate-700">{f.message}</p>

                      {/* OCR Text, Confidence & Side */}
                      <div className="bg-slate-50 border border-slate-200 rounded-lg p-2 text-[11px] space-y-1">
                        <div>
                          <span className="text-slate-500">Image Side:</span>{' '}
                          <strong className="uppercase">{f.evidence_side || 'DATA NOT AVAILABLE'}</strong>
                          {f.ocr_confidence !== null && f.ocr_confidence !== undefined && (
                            <span className="ml-3">
                              <span className="text-slate-500">OCR Conf:</span> <strong>{f.ocr_confidence}%</strong>
                            </span>
                          )}
                        </div>
                        <div>
                          <span className="text-slate-500">OCR Text:</span>{' '}
                          <span className="font-mono">{f.ocr_text || 'DATA NOT AVAILABLE'}</span>
                        </div>
                        {f.effective_value && f.effective_value !== f.ocr_text && (
                          <div>
                            <span className="text-slate-500">Effective Value:</span>{' '}
                            <strong className="font-mono">{f.effective_value}</strong>
                          </div>
                        )}
                      </div>

                      {/* Legal Rule Source Reference */}
                      <div className="text-[11px] text-slate-600 flex flex-wrap items-center justify-between gap-2">
                        <span>
                          Source: <strong>{f.source_reference.notification_number}</strong> ({f.source_reference.source_page_number}) •{' '}
                          <span className="font-semibold">{f.source_reference.verification_status}</span>
                        </span>
                        <a
                          href={f.source_reference.official_source_url}
                          target="_blank"
                          rel="noreferrer"
                          onClick={(e) => e.stopPropagation()}
                          className="inline-flex items-center gap-1 text-[#0F1E36] underline font-semibold"
                        >
                          Official PDF <ExternalLink className="w-3 h-3" />
                        </a>
                      </div>

                      {f.manual_updated_by && (
                        <div className="text-[11px] bg-blue-50 border border-blue-200 rounded p-1.5 text-blue-900">
                          Manually set to <strong>{f.visual_indicator}</strong> by {f.manual_updated_by}: {f.manual_reason}
                        </div>
                      )}

                      {canEvaluate && (
                        <div className="flex items-center gap-2 pt-1" onClick={(e) => e.stopPropagation()}>
                          {canReview && (
                            <button
                              type="button"
                              onClick={() => {
                                setEditingFinding(f.finding_id);
                                setNextIndicator(f.visual_indicator);
                                setStatusReason('');
                              }}
                              className="px-2.5 py-1 rounded border border-slate-300 text-[11px] font-semibold hover:bg-slate-100 cursor-pointer"
                            >
                              Update Verification Status
                            </button>
                          )}
                          <button
                            type="button"
                            onClick={() => {
                              setCommentFindingId(f.finding_id);
                              setRightTab('comments');
                            }}
                            className="px-2.5 py-1 rounded border border-slate-300 text-[11px] font-semibold hover:bg-slate-100 cursor-pointer"
                          >
                            Add Comment
                          </button>
                        </div>
                      )}

                      {editingFinding === f.finding_id && (
                        <form
                          onSubmit={handleSaveFindingStatus}
                          onClick={(e) => e.stopPropagation()}
                          className="bg-slate-50 border border-[#C89B3C] rounded-lg p-2.5 space-y-2"
                        >
                          <select
                            value={nextIndicator}
                            onChange={(e) => setNextIndicator(e.target.value as VisualIndicator)}
                            className="w-full px-2 py-1 border border-slate-300 rounded text-xs bg-white"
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
                            placeholder="Mandatory verification reason"
                            className="w-full px-2 py-1 border border-slate-300 rounded text-xs bg-white"
                          />
                          <div className="flex gap-2">
                            <button
                              type="submit"
                              disabled={savingStatus}
                              className="px-2.5 py-1 rounded bg-[#0F1E36] text-white text-xs font-semibold cursor-pointer"
                            >
                              {savingStatus ? 'Saving...' : 'Save Status'}
                            </button>
                            <button
                              type="button"
                              onClick={() => setEditingFinding(null)}
                              className="px-2.5 py-1 rounded border border-slate-300 text-xs cursor-pointer"
                            >
                              Cancel
                            </button>
                          </div>
                        </form>
                      )}
                    </div>
                  );
                })
              ))}

            {/* TAB 2: EXTRACTED DECLARATIONS BESIDE IMAGE */}
            {rightTab === 'declarations' &&
              Object.values(workspace.extracted_declarations).map((d) => {
                const corr = workspace.corrected_declarations[d.field_key];
                return (
                  <div key={d.field_key} className="border border-slate-200 rounded-lg p-3 text-xs space-y-1">
                    <div className="flex items-center justify-between gap-2">
                      <strong className="text-[#0F1E36]">{d.label}</strong>
                      {d.primary_image_id && (
                        <button
                          type="button"
                          onClick={() =>
                            focusOnRegion(d.primary_image_id, d.primary_original_bbox, d.primary_bbox)
                          }
                          className="inline-flex items-center gap-1 text-[#0F1E36] underline cursor-pointer"
                        >
                          <Eye className="w-3 h-3 text-[#C89B3C]" />
                          Locate ({d.primary_side})
                        </button>
                      )}
                    </div>
                    <div className="font-mono text-slate-700">{d.extracted_value || '—'}</div>
                    {corr && (
                      <div className="text-emerald-800 bg-emerald-50 rounded px-2 py-1">
                        Corrected: <strong className="font-mono">{corr.corrected_value}</strong>
                      </div>
                    )}
                    <div className="text-[11px] text-slate-500">
                      Status: {d.status} • Confidence: {d.confidence}%
                    </div>
                  </div>
                );
              })}

            {/* TAB 3: INSPECTOR COMMENTS */}
            {rightTab === 'comments' && (
              <div className="space-y-4">
                {canEvaluate && (
                  <form onSubmit={handleAddComment} className="bg-slate-50 border border-slate-200 rounded-xl p-3 space-y-2">
                  <label className="block text-xs font-bold text-[#0F1E36]">Add Inspector Comment</label>
                  <select
                    value={commentFindingId}
                    onChange={(e) => setCommentFindingId(e.target.value)}
                    className="w-full px-2.5 py-1.5 border border-slate-300 rounded text-xs bg-white"
                  >
                    <option value="">General Inspection Comment ({activeImage?.side} view)</option>
                    {workspace.findings.map((f) => (
                      <option key={f.finding_id} value={f.finding_id}>
                        {f.finding_id} — {f.rule_number_subrule} ({f.rule_title})
                      </option>
                    ))}
                  </select>
                  <textarea
                    required
                    minLength={2}
                    rows={3}
                    value={commentText}
                    onChange={(e) => setCommentText(e.target.value)}
                    placeholder="Record physical observation, sticker condition, or legal review note..."
                    className="w-full px-2.5 py-1.5 border border-slate-300 rounded text-xs bg-white"
                  />
                  <button
                    type="submit"
                    disabled={savingComment}
                    className="px-3.5 py-1.5 rounded-lg bg-[#0F1E36] text-white text-xs font-semibold border-b-2 border-[#C89B3C] cursor-pointer"
                  >
                    {savingComment ? 'Posting...' : 'Post Inspector Comment'}
                  </button>
                </form>
                )}

                <div className="space-y-2">
                  {workspace.comments.length === 0 ? (
                    <p className="text-xs text-slate-500 text-center py-4">No inspector comments yet.</p>
                  ) : (
                    workspace.comments.map((c) => (
                      <div key={c.comment_id} className="border border-slate-200 rounded-lg p-3 text-xs space-y-1">
                        <div className="flex justify-between font-semibold text-[#0F1E36]">
                          <span>
                            {c.author_email} ({c.author_role})
                          </span>
                          <span className="text-[11px] text-slate-500">
                            {new Date(c.created_at).toLocaleString()}
                          </span>
                        </div>
                        {c.finding_id && (
                          <div className="text-[11px] font-mono text-[#A87E25]">Linked to {c.finding_id}</div>
                        )}
                        <p className="text-slate-700">{c.text}</p>
                      </div>
                    ))
                  )}
                </div>
              </div>
            )}

            {/* TAB 4: INSPECTION REVIEW HISTORY */}
            {rightTab === 'history' &&
              (workspace.review_history.length === 0 ? (
                <p className="text-xs text-slate-500 text-center py-6">No reviewer actions recorded yet.</p>
              ) : (
                <div className="space-y-2">
                  {workspace.review_history.map((h) => (
                    <div key={h.action_id} className="border border-slate-200 rounded-lg p-3 text-xs space-y-1 bg-slate-50">
                      <div className="flex justify-between font-bold text-[#0F1E36]">
                        <span>{h.action_type}</span>
                        <span className="text-[11px] font-normal text-slate-500">
                          {new Date(h.timestamp).toLocaleString()}
                        </span>
                      </div>
                      <p className="text-slate-700">{h.summary}</p>
                      <div className="text-[11px] text-slate-500">
                        Actor: {h.actor_email} ({h.actor_role})
                      </div>
                    </div>
                  ))}
                </div>
              ))}

            {rightTab === 'reports' && <ReportsPanel scanId={scanId} user={user} />}
          </div>
        </div>
      </div>
    </div>
  );
};
