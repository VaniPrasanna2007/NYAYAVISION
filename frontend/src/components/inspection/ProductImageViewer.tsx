import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  ChevronLeft,
  ChevronRight,
  Maximize2,
  Minimize2,
  Move,
  RotateCcw,
  RotateCw,
  ZoomIn,
  ZoomOut,
} from 'lucide-react';
import type { EvidenceFinding, VisualIndicator } from '../../types/evidence';
import type { PackageSide, ScanImageRecord } from '../../types/inspection';
import type { ImageOCRResult, OCRLineBlock } from '../../types/ocr';

const PRIMARY_SIDES: { side: PackageSide; label: string }[] = [
  { side: 'front', label: 'FRONT' },
  { side: 'back', label: 'BACK' },
  { side: 'side', label: 'SIDE' },
];

const LEGACY_SIDE_LABELS: Record<string, string> = {
  left: 'LEFT (Legacy)',
  right: 'RIGHT (Legacy)',
  top: 'TOP (Legacy)',
  bottom: 'BOTTOM (Legacy)',
};

const INDICATOR_STYLE: Record<VisualIndicator, { stroke: string; fill: string; dash?: string }> = {
  PASS: { stroke: '#15803D', fill: 'rgba(21, 128, 61, 0.14)' },
  VERIFIED: { stroke: '#15803D', fill: 'rgba(21, 128, 61, 0.14)' },
  POTENTIAL_ISSUE: { stroke: '#B91C1C', fill: 'rgba(185, 28, 28, 0.16)' },
  REVIEW_REQUIRED: { stroke: '#D97706', fill: 'rgba(217, 119, 6, 0.16)' },
  UNREADABLE: { stroke: '#D97706', fill: 'rgba(217, 119, 6, 0.16)' },
  NOT_DETECTED: { stroke: '#9333EA', fill: 'rgba(147, 51, 234, 0.14)', dash: '8 4' },
  NOT_APPLICABLE: { stroke: '#64748B', fill: 'rgba(100, 116, 139, 0.10)', dash: '4 4' },
};

export interface FocusRegion {
  imageId: string;
  orig?: number[] | null;
  pre?: number[] | null;
  label?: string;
}

interface Props {
  images: ScanImageRecord[];
  perImageOcr: ImageOCRResult[];
  findings: EvidenceFinding[];
  rawUrls: Record<string, string>;
  procUrls: Record<string, string>;
  activeImageId: string;
  onChangeActiveImage: (imageId: string) => void;
  selectedFindingId?: string | null;
  selectedLineId?: string | null;
  focusedRegion: FocusRegion | null;
  onClearFocus: () => void;
  onSelectFinding: (finding: EvidenceFinding) => void;
  onSelectOcrLine: (line: OCRLineBlock) => void;
}

export const ProductImageViewer: React.FC<Props> = ({
  images,
  perImageOcr,
  findings,
  rawUrls,
  procUrls,
  activeImageId,
  onChangeActiveImage,
  selectedFindingId,
  selectedLineId,
  focusedRegion,
  onClearFocus,
  onSelectFinding,
  onSelectOcrLine,
}) => {
  const [viewVariant, setViewVariant] = useState<'raw' | 'preprocessed'>('raw');
  const [showOcrBoxes, setShowOcrBoxes] = useState(true);
  const [showFindingBoxes, setShowFindingBoxes] = useState(true);
  const [zoom, setZoom] = useState(1);
  const [rotation, setRotation] = useState(0);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [fullscreen, setFullscreen] = useState(false);
  const [hoveredText, setHoveredText] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);

  const dragRef = useRef<{ startX: number; startY: number; panX: number; panY: number; moved: boolean } | null>(null);
  const wasFocusedRef = useRef(false);

  const activeIdx = useMemo(() => images.findIndex((i) => i.image_id === activeImageId), [images, activeImageId]);
  const activeImage = activeIdx >= 0 ? images[activeIdx] : images[0];
  const activeOcr = useMemo(
    () => perImageOcr.find((o) => o.image_id === activeImage?.image_id),
    [perImageOcr, activeImage],
  );
  const findingsOnImage = useMemo(
    () => findings.filter((f) => f.evidence_image_id === activeImage?.image_id),
    [findings, activeImage],
  );

  const canvasDims = useMemo(() => {
    if (!activeImage) return { w: 1000, h: 800 };
    if (viewVariant === 'raw') {
      return { w: activeImage.quality.original_width_px, h: activeImage.quality.original_height_px };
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
    if (!focusedRegion || focusedRegion.imageId !== activeImage?.image_id) return null;
    return viewVariant === 'raw'
      ? focusedRegion.orig || focusedRegion.pre || null
      : focusedRegion.pre || focusedRegion.orig || null;
  }, [focusedRegion, activeImage, viewVariant]);

  // Smooth auto-focus & zoom when right-panel field/declaration/rule selects a bounding box
  useEffect(() => {
    if (!focusedBbox || focusedBbox.length !== 4 || !canvasDims.w || !canvasDims.h) {
      if (wasFocusedRef.current) {
        wasFocusedRef.current = false;
        setZoom(1);
        setPan({ x: 0, y: 0 });
      }
      return;
    }
    wasFocusedRef.current = true;
    const z = 1.65;
    setZoom(z);
    setRotation(0);
    const cx = (focusedBbox[0] + focusedBbox[2]) / (2 * canvasDims.w) - 0.5;
    const cy = (focusedBbox[1] + focusedBbox[3]) / (2 * canvasDims.h) - 0.5;
    const vpH = 460;
    const vpW = vpH * (canvasDims.w / canvasDims.h);
    setPan({ x: Math.round(-cx * vpW * z), y: Math.round(-cy * vpH * z) });
  }, [focusedRegion]); // eslint-disable-line react-hooks/exhaustive-deps

  // Reset drag cleanly even if pointer leaves browser window
  useEffect(() => {
    const clearDrag = () => {
      setDragging(false);
      dragRef.current = null;
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && fullscreen) setFullscreen(false);
    };
    window.addEventListener('pointerup', clearDrag);
    window.addEventListener('blur', clearDrag);
    window.addEventListener('keydown', onKey);
    return () => {
      window.removeEventListener('pointerup', clearDrag);
      window.removeEventListener('blur', clearDrag);
      window.removeEventListener('keydown', onKey);
    };
  }, [fullscreen]);

  const switchToIdx = (nextIdx: number) => {
    if (nextIdx < 0 || nextIdx >= images.length) return;
    onChangeActiveImage(images[nextIdx].image_id);
    onClearFocus();
    setZoom(1);
    setPan({ x: 0, y: 0 });
    setRotation(0);
  };

  const resetView = () => {
    setZoom(1);
    setPan({ x: 0, y: 0 });
    setRotation(0);
    onClearFocus();
  };

  const displayedSides = useMemo(() => {
    const legacyPresent = images
      .filter((im) => im.side in LEGACY_SIDE_LABELS)
      .map((im) => ({ side: im.side, label: LEGACY_SIDE_LABELS[im.side] }));
    const seen = new Set<string>();
    const combined: { side: PackageSide; label: string }[] = [];
    for (const s of [...PRIMARY_SIDES, ...legacyPresent]) {
      if (!seen.has(s.side)) {
        seen.add(s.side);
        combined.push(s);
      }
    }
    return combined;
  }, [images]);

  const missingPrimarySides = PRIMARY_SIDES.filter((s) => !images.some((im) => im.side === s.side)).map((s) => s.label);
  const partialCoverageOnly = images.length < 6;

  const containerCls = fullscreen
    ? 'fixed inset-0 z-50 bg-slate-950/95 p-4 flex flex-col gap-3'
    : 'nv-card p-3.5 space-y-2.5 flex flex-col';

  return (
    <div className={containerCls}>
      {/* Top Controls Toolbar */}
      <div className={`flex flex-wrap items-center justify-between gap-2 border-b pb-2.5 ${fullscreen ? 'border-white/15 text-white' : 'border-slate-200'}`}>
        <div className="flex flex-wrap items-center gap-1.5">
          <button
            type="button"
            disabled={activeIdx <= 0}
            onClick={() => switchToIdx(activeIdx - 1)}
            className={`p-1.5 rounded border disabled:opacity-40 cursor-pointer ${fullscreen ? 'border-white/25 hover:bg-white/10' : 'border-slate-300 bg-white hover:bg-slate-50'}`}
            title="Previous uploaded side"
          >
            <ChevronLeft className="w-4 h-4" />
          </button>
          <span className={`text-xs font-bold px-1.5 uppercase ${fullscreen ? 'text-[#8DBBE8]' : 'text-[#101D35]'}`}>
            {activeImage?.side || 'NONE'} ({Math.max(1, activeIdx + 1)}/{Math.max(1, images.length)})
          </span>
          <button
            type="button"
            disabled={activeIdx >= images.length - 1}
            onClick={() => switchToIdx(activeIdx + 1)}
            className={`p-1.5 rounded border disabled:opacity-40 cursor-pointer ${fullscreen ? 'border-white/25 hover:bg-white/10' : 'border-slate-300 bg-white hover:bg-slate-50'}`}
            title="Next uploaded side"
          >
            <ChevronRight className="w-4 h-4" />
          </button>

          <div className="ml-1 flex rounded-lg border border-slate-300 overflow-hidden text-[11px]">
            <button
              type="button"
              onClick={() => setViewVariant('raw')}
              className={`px-2 py-1 font-semibold cursor-pointer ${
                viewVariant === 'raw' ? 'bg-[#101D35] text-white' : 'bg-white text-slate-700'
              }`}
            >
              Original
            </button>
            <button
              type="button"
              onClick={() => setViewVariant('preprocessed')}
              className={`px-2 py-1 font-semibold cursor-pointer ${
                viewVariant === 'preprocessed' ? 'bg-[#101D35] text-white' : 'bg-white text-slate-700'
              }`}
            >
              Preprocessed
            </button>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          <label className="flex items-center gap-1 cursor-pointer">
            <input type="checkbox" checked={showOcrBoxes} onChange={(e) => setShowOcrBoxes(e.target.checked)} />
            <span>OCR</span>
          </label>
          <label className="flex items-center gap-1 cursor-pointer">
            <input type="checkbox" checked={showFindingBoxes} onChange={(e) => setShowFindingBoxes(e.target.checked)} />
            <span>Evidence</span>
          </label>

          <div className="flex items-center gap-1 border-l border-slate-300/60 pl-2">
            <button
              type="button"
              onClick={() => setZoom((z) => Math.max(0.5, Number((z - 0.25).toFixed(2))))}
              className={`p-1 rounded border cursor-pointer ${fullscreen ? 'border-white/25' : 'border-slate-300 hover:bg-slate-50'}`}
              title="Zoom out"
              aria-label="Zoom out"
            >
              <ZoomOut className="w-3.5 h-3.5" />
            </button>
            <span className="font-mono w-10 text-center text-[11px] font-semibold">{Math.round(zoom * 100)}%</span>
            <button
              type="button"
              onClick={() => setZoom((z) => Math.min(4.5, Number((z + 0.25).toFixed(2))))}
              className={`p-1 rounded border cursor-pointer ${fullscreen ? 'border-white/25' : 'border-slate-300 hover:bg-slate-50'}`}
              title="Zoom in"
              aria-label="Zoom in"
            >
              <ZoomIn className="w-3.5 h-3.5" />
            </button>
            <button
              type="button"
              onClick={() => setRotation((r) => (r + 90) % 360)}
              className={`p-1 rounded border cursor-pointer ${fullscreen ? 'border-white/25' : 'border-slate-300 hover:bg-slate-50'}`}
              title="Rotate 90°"
              aria-label="Rotate 90 degrees"
            >
              <RotateCw className="w-3.5 h-3.5" />
            </button>
            <button
              type="button"
              onClick={resetView}
              className={`px-1.5 py-1 rounded border text-[11px] font-semibold cursor-pointer ${fullscreen ? 'border-white/25' : 'border-slate-300 hover:bg-slate-50'}`}
              title="Fit to screen / reset zoom"
            >
              Fit
            </button>
            <button
              type="button"
              onClick={() => setFullscreen((f) => !f)}
              className={`p-1 rounded border cursor-pointer ${fullscreen ? 'border-white/25' : 'border-slate-300 hover:bg-slate-50'}`}
              title={fullscreen ? 'Exit fullscreen' : 'Fullscreen viewer'}
              aria-label={fullscreen ? 'Exit fullscreen' : 'Fullscreen viewer'}
            >
              {fullscreen ? <Minimize2 className="w-3.5 h-3.5" /> : <Maximize2 className="w-3.5 h-3.5" />}
            </button>
          </div>
        </div>
      </div>

      {/* Supported Surfaces Selector Strip (FRONT / BACK / SIDE + any historical legacy surfaces) */}
      <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
        {displayedSides.map(({ side, label }) => {
          const matched = images.find((im) => im.side === side);
          const isCurrent = matched && matched.image_id === activeImage?.image_id;
          return matched ? (
            <button
              key={side}
              type="button"
              onClick={() => {
                onChangeActiveImage(matched.image_id);
                onClearFocus();
                setZoom(1);
                setPan({ x: 0, y: 0 });
                setRotation(0);
              }}
              className={`flex items-center gap-1.5 px-2 py-1 rounded-md border cursor-pointer transition ${
                isCurrent
                  ? 'border-[#8DBBE8] bg-[#F2F5F8] text-[#101D35] font-bold'
                  : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-50'
              }`}
            >
              {rawUrls[matched.image_id] && (
                <img src={rawUrls[matched.image_id]} alt={label} className="w-5 h-5 object-cover rounded" />
              )}
              <span>{label}</span>
            </button>
          ) : (
            <span
              key={side}
              className={`px-2 py-1 rounded-md border border-dashed ${
                fullscreen ? 'border-white/15 text-slate-400' : 'border-slate-200 text-slate-400 bg-slate-50'
              }`}
              title={`${label} surface not provided`}
            >
              {label}: NOT PROVIDED
            </span>
          );
        })}
      </div>

      {/* Interactive Image Canvas (Swipe sides when 100%, drag to pan when zoomed) */}
      <div
        onWheel={(e) => {
          if (e.ctrlKey) {
            e.preventDefault();
            const delta = e.deltaY < 0 ? 0.2 : -0.2;
            setZoom((z) => Math.max(0.5, Math.min(4.5, Number((z + delta).toFixed(2)))));
          }
        }}
        onPointerDown={(e) => {
          if ((e.target as HTMLElement).tagName.toLowerCase() === 'rect') return;
          setDragging(true);
          dragRef.current = { startX: e.clientX, startY: e.clientY, panX: pan.x, panY: pan.y, moved: false };
        }}
        onPointerMove={(e) => {
          if (!dragging || !dragRef.current) return;
          const dx = e.clientX - dragRef.current.startX;
          const dy = e.clientY - dragRef.current.startY;
          if (Math.abs(dx) > 4 || Math.abs(dy) > 4) dragRef.current.moved = true;
          if (zoom > 1.05) {
            setPan({ x: dragRef.current.panX + dx, y: dragRef.current.panY + dy });
          }
        }}
        onPointerUp={(e) => {
          if (dragRef.current && zoom <= 1.05 && images.length > 1) {
            const dx = e.clientX - dragRef.current.startX;
            if (dx <= -60 && activeIdx < images.length - 1) switchToIdx(activeIdx + 1);
            else if (dx >= 60 && activeIdx > 0) switchToIdx(activeIdx - 1);
          }
          setDragging(false);
          dragRef.current = null;
        }}
        className={`relative touch-none ${fullscreen ? 'flex-1' : 'h-[520px]'} rounded-xl border overflow-hidden select-none flex items-center justify-center ${
          fullscreen ? 'bg-black/60 border-white/15' : 'bg-slate-950/5 border-slate-300'
        } ${zoom > 1.05 ? 'cursor-grab active:cursor-grabbing' : 'cursor-default'}`}
      >
        <div className="absolute top-2 left-2 z-10 bg-[#101D35]/85 text-white text-[11px] px-2.5 py-1 rounded-md flex items-center gap-1.5 pointer-events-none">
          <Move className="w-3 h-3 text-[#8DBBE8]" />
          <span>
            {zoom > 1.05 ? 'Drag to pan • Use Fit to reset' : images.length > 1 ? 'Drag/swipe horizontally to switch sides' : 'Single panel uploaded'} •{' '}
            {canvasDims.w}×{canvasDims.h}px
          </span>
        </div>

        {hoveredText && (
          <div className="absolute bottom-2 left-2 right-2 z-10 bg-[#101D35] text-white text-xs px-3 py-1.5 rounded-lg pointer-events-none truncate">
            {hoveredText}
          </div>
        )}

        {activeUrl && (
          <div
            style={{
              transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom}) rotate(${rotation}deg)`,
              transformOrigin: 'center center',
            }}
            className="transition-transform duration-150 relative inline-block shadow-sm"
          >
            <img
              src={activeUrl}
              alt={activeImage?.side || 'Package surface'}
              draggable={false}
              className={`${fullscreen ? 'max-h-[75vh]' : 'max-h-[480px]'} w-auto max-w-full block select-none rounded`}
            />
            <svg
              viewBox={`0 0 ${canvasDims.w} ${canvasDims.h}`}
              preserveAspectRatio="none"
              className="absolute inset-0 w-full h-full"
            >
              {showOcrBoxes &&
                activeOcr?.lines.map((ln) => {
                  const b = viewVariant === 'raw' ? ln.original_bbox || ln.bbox : ln.bbox;
                  const lineSelected = selectedLineId === ln.line_id;
                  return (
                    <rect
                      key={ln.line_id}
                      x={b[0]}
                      y={b[1]}
                      width={Math.max(4, b[2] - b[0])}
                      height={Math.max(4, b[3] - b[1])}
                      fill={lineSelected ? 'rgba(200, 155, 60, 0.25)' : 'rgba(30, 58, 95, 0.08)'}
                      stroke={lineSelected ? '#8DBBE8' : '#172B49'}
                      strokeWidth={lineSelected ? 4 : 1.5}
                      className="cursor-pointer"
                      onClick={(e) => {
                        e.stopPropagation();
                        onSelectOcrLine(ln);
                      }}
                      onMouseEnter={() => setHoveredText(`[${activeImage?.side}] "${ln.text}" (${ln.confidence}% conf)`)}
                      onMouseLeave={() => setHoveredText(null)}
                    />
                  );
                })}

              {showFindingBoxes &&
                findingsOnImage.map((f) => {
                  const b =
                    viewVariant === 'raw'
                      ? f.evidence_bbox_original || f.evidence_bbox_preprocessed
                      : f.evidence_bbox_preprocessed || f.evidence_bbox_original;
                  if (!b) return null;
                  const st = INDICATOR_STYLE[f.visual_indicator];
                  const isSel = selectedFindingId === f.finding_id;
                  return (
                    <g
                      key={f.finding_id}
                      onClick={(e) => {
                        e.stopPropagation();
                        onSelectFinding(f);
                      }}
                      className="cursor-pointer"
                    >
                      <rect
                        x={b[0]}
                        y={b[1]}
                        width={Math.max(8, b[2] - b[0])}
                        height={Math.max(8, b[3] - b[1])}
                        fill={st.fill}
                        stroke={st.stroke}
                        strokeWidth={isSel ? 5 : 2.5}
                        strokeDasharray={st.dash}
                      />
                    </g>
                  );
                })}

              {focusedBbox && (
                <rect
                  x={Math.max(0, focusedBbox[0] - 5)}
                  y={Math.max(0, focusedBbox[1] - 5)}
                  width={Math.max(8, focusedBbox[2] - focusedBbox[0] + 10)}
                  height={Math.max(8, focusedBbox[3] - focusedBbox[1] + 10)}
                  fill="rgba(200, 155, 60, 0.16)"
                  stroke="#8DBBE8"
                  strokeWidth={5}
                />
              )}
            </svg>
          </div>
        )}
      </div>

      {(missingPrimarySides.length > 0 || partialCoverageOnly) && !fullscreen && (
        <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-500 px-0.5">
          <span className="flex items-center gap-1">
            <AlertTriangle className="w-3.5 h-3.5 text-[#172B49] shrink-0" />
            {missingPrimarySides.length > 0
              ? `Surfaces NOT PROVIDED: ${missingPrimarySides.join(', ')} (incomplete coverage)`
              : 'Partial coverage: remaining uncaptured panels NOT PROVIDED'}
          </span>
          {activeImage && (
            <button
              type="button"
              onClick={resetView}
              className="inline-flex items-center gap-1 text-[#101D35] hover:underline font-semibold cursor-pointer"
            >
              <RotateCcw className="w-3 h-3" /> Reset View
            </button>
          )}
        </div>
      )}
    </div>
  );
};
