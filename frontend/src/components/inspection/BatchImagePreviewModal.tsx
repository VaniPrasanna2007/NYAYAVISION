import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  Maximize2,
  X,
  ZoomIn,
  ZoomOut,
} from 'lucide-react';
import type { PackageSide } from '../../types/inspection';

export interface PreviewableBatchFile {
  id: string;
  side: PackageSide;
  previewUrl: string;
  filename: string;
  sourceUrl?: string;
  description?: string;
}

interface BatchImagePreviewModalProps {
  open: boolean;
  productName: string;
  brand?: string;
  isSampleBatch?: boolean;
  sourcePage?: string;
  license?: string;
  files: PreviewableBatchFile[];
  initialSide?: PackageSide;
  onClose: () => void;
}

const CANONICAL_SIDES: { side: PackageSide; label: string }[] = [
  { side: 'front', label: 'FRONT' },
  { side: 'back', label: 'BACK' },
  { side: 'side', label: 'SIDE' },
];

export const BatchImagePreviewModal: React.FC<BatchImagePreviewModalProps> = ({
  open,
  productName,
  brand,
  isSampleBatch,
  sourcePage,
  license,
  files,
  initialSide,
  onClose,
}) => {
  const [selectedSide, setSelectedSide] = useState<PackageSide>('front');
  const [zoom, setZoom] = useState<number>(1);

  useEffect(() => {
    if (!open) return;
    const preferred = initialSide && files.some((f) => f.side === initialSide)
      ? initialSide
      : files[0]?.side || 'front';
    setSelectedSide(preferred);
    setZoom(1);
  }, [open, initialSide, files]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onClose]);

  if (!open) return null;

  const activeFile = files.find((f) => f.side === selectedSide) || null;

  return (
    <div
      className="fixed inset-0 z-50 bg-[#101D35]/75 backdrop-blur-xs flex items-center justify-center p-3 sm:p-5"
      onClick={onClose}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label={`Product photographs — ${productName || 'Batch Slot'}`}
        className="bg-white border border-[#B9C9D9] rounded-2xl max-w-4xl w-full overflow-hidden shadow-2xl flex flex-col max-h-[92vh]"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="bg-[#101D35] text-[#F2F5F8] px-4 py-3 flex flex-wrap items-center justify-between gap-3">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-[11px] font-bold uppercase tracking-wider text-[#8DBBE8]">
                Surface Preview — {selectedSide.toUpperCase()}
              </span>
              {isSampleBatch && (
                <span className="px-2 py-0.5 rounded-full bg-[#8DBBE8]/20 border border-[#8DBBE8]/50 text-[10px] font-bold text-[#8DBBE8]">
                  SAMPLE BATCH — DEMONSTRATION
                </span>
              )}
            </div>
            <div className="text-sm font-bold truncate">
              {productName || 'Unnamed Batch Product'}
              {brand ? ` (${brand})` : ''}
            </div>
          </div>

          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={() => setZoom((z) => Math.max(0.5, Number((z - 0.25).toFixed(2))))}
              title="Zoom out"
              className="p-1.5 rounded-lg bg-[#172B49] hover:bg-[#1E3557] text-[#F2F5F8] cursor-pointer"
            >
              <ZoomOut className="w-4 h-4" />
            </button>
            <span className="font-mono text-[11px] text-[#8DBBE8] min-w-[44px] text-center">
              {Math.round(zoom * 100)}%
            </span>
            <button
              type="button"
              onClick={() => setZoom((z) => Math.min(2.5, Number((z + 0.25).toFixed(2))))}
              title="Zoom in"
              className="p-1.5 rounded-lg bg-[#172B49] hover:bg-[#1E3557] text-[#F2F5F8] cursor-pointer"
            >
              <ZoomIn className="w-4 h-4" />
            </button>
            <button
              type="button"
              onClick={() => setZoom(1)}
              title="Fit to screen"
              className="inline-flex items-center gap-1 px-2 py-1 rounded-lg bg-[#172B49] hover:bg-[#1E3557] text-[11px] font-semibold text-[#F2F5F8] cursor-pointer"
            >
              <Maximize2 className="w-3.5 h-3.5 text-[#8DBBE8]" /> Fit
            </button>
            <button
              type="button"
              aria-label="Close image preview"
              onClick={onClose}
              className="p-1.5 rounded-lg hover:bg-[#172B49] text-[#B9C9D9] cursor-pointer ml-1"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Surface Switcher Bar */}
        <div className="bg-[#EAF3FC] border-b border-[#B9C9D9] px-4 py-2 flex flex-wrap items-center justify-between gap-2">
          <div className="inline-flex rounded-xl bg-white border border-[#B9C9D9] p-0.5 gap-1">
            {CANONICAL_SIDES.map(({ side, label }) => {
              const hasSide = files.some((f) => f.side === side);
              const isSel = selectedSide === side;
              return (
                <button
                  key={side}
                  type="button"
                  onClick={() => {
                    setSelectedSide(side);
                    setZoom(1);
                  }}
                  className={`px-3 py-1 rounded-lg text-xs font-bold transition cursor-pointer ${
                    isSel
                      ? 'bg-[#101D35] text-[#F2F5F8]'
                      : hasSide
                      ? 'text-[#172B49] hover:bg-[#DCEBFA]'
                      : 'text-slate-400 hover:bg-slate-100'
                  }`}
                >
                  {label} {hasSide ? '✓' : '(Unavailable)'}
                </button>
              );
            })}
          </div>
          <span className="text-[11px] text-[#172B49]/80 font-mono truncate max-w-full">
            {activeFile ? activeFile.filename : 'No file attached'}
          </span>
        </div>

        {/* Zoomable Viewport */}
        <div className="flex-1 overflow-auto bg-[#F2F5F8] p-4 flex items-center justify-center min-h-[300px]">
          {activeFile ? (
            <img
              src={activeFile.previewUrl}
              alt={`${productName} — ${selectedSide.toUpperCase()}`}
              style={{
                transform: `scale(${zoom})`,
                transformOrigin: 'center center',
              }}
              className="max-h-[58vh] w-auto max-w-full object-contain rounded-lg border border-[#B9C9D9] bg-white shadow-sm transition-transform duration-150"
            />
          ) : (
            <div className="bg-white border border-dashed border-[#B9C9D9] rounded-xl p-6 text-center space-y-1.5 max-w-sm">
              <AlertTriangle className="w-7 h-7 text-amber-600 mx-auto" />
              <div className="text-xs font-bold text-[#101D35]">
                {selectedSide.toUpperCase()} Photograph Not Provided
              </div>
              <p className="text-[11px] text-slate-600">
                No matching {selectedSide.toUpperCase()} packaging photograph is available for this item. Close this preview to upload a custom image or proceed with available surfaces.
              </p>
            </div>
          )}
        </div>

        {/* Source & Licensing Metadata Footer */}
        <div className="bg-white border-t border-[#B9C9D9] px-4 py-2.5 text-[11px] text-[#172B49] flex flex-wrap items-center justify-between gap-2">
          <div className="min-w-0">
            {activeFile?.description && <span className="font-medium">{activeFile.description}</span>}
          </div>
          <div className="text-[10px] text-slate-600 font-mono flex flex-wrap items-center gap-2">
            {license && <span>License: {license}</span>}
            {sourcePage && (
              <a
                href={sourcePage}
                target="_blank"
                rel="noreferrer"
                className="underline text-[#172B49] hover:text-[#101D35]"
              >
                Source Record
              </a>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
