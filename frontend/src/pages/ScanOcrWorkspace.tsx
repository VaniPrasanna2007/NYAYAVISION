import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  Edit3,
  Eye,
  FileText,
  History,
  Play,
  ShieldAlert,
} from 'lucide-react';
import { inspectionsApi } from '../api/inspectionsApi';
import { ocrApi } from '../api/ocrApi';
import type { InspectionScanResponse } from '../types/inspection';
import type { FieldExtractionStatus, ImageOCRResult, ScanOCRResponse } from '../types/ocr';

interface Props {
  scanId: string;
  onBack?: () => void;
  onOpenEvidence?: (scanId: string) => void;
}

const DECL_GROUPS: { title: string; keys: string[] }[] = [
  {
    title: 'Product & Supply Chain Parties',
    keys: ['product_name', 'manufacturer_name', 'manufacturer_address', 'packer_details', 'importer_details'],
  },
  {
    title: 'Quantity, Pricing & Manufacturing Dates',
    keys: ['net_quantity', 'mrp', 'unit_sale_price', 'mfg_pack_date', 'best_before_expiry'],
  },
  {
    title: 'Consumer Care, Origin & Statutory Declarations',
    keys: ['consumer_care', 'country_of_origin', 'import_details', 'other_declarations'],
  },
];

const STATUS_STYLE: Record<FieldExtractionStatus, string> = {
  EXTRACTED: 'bg-emerald-100 text-emerald-900 border-emerald-300',
  CONFLICT_DETECTED: 'bg-red-100 text-red-900 border-red-300',
  NEEDS_MANUAL_REVIEW: 'bg-amber-100 text-amber-900 border-amber-300',
  UNREADABLE: 'bg-red-100 text-red-900 border-red-300',
  NOT_FOUND: 'bg-slate-100 text-slate-600 border-slate-300',
};

export const ScanOcrWorkspace: React.FC<Props> = ({ scanId, onBack, onOpenEvidence }) => {
  const [scan, setScan] = useState<InspectionScanResponse | null>(null);
  const [ocr, setOcr] = useState<ScanOCRResponse | null>(null);
  const [running, setRunning] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [activeImageId, setActiveImageId] = useState<string>('');
  const [imageUrls, setImageUrls] = useState<Record<string, string>>({});
  const [highlightBbox, setHighlightBbox] = useState<number[] | null>(null);
  const [showOcrBoxes, setShowOcrBoxes] = useState(true);

  // Manual correction state (saved separately from original OCR!)
  const [editingField, setEditingField] = useState<string | null>(null);
  const [corrValue, setCorrValue] = useState('');
  const [corrReason, setCorrReason] = useState('');
  const [savingCorr, setSavingCorr] = useState(false);

  const loadWorkspace = async () => {
    setLoading(true);
    setError(null);
    try {
      const scanDoc = await inspectionsApi.get(scanId);
      setScan(scanDoc);
      if (scanDoc.images.length > 0 && !activeImageId) {
        setActiveImageId(scanDoc.images[0].image_id);
      }

      const urls: Record<string, string> = {};
      for (const img of scanDoc.images) {
        urls[img.image_id] = await inspectionsApi.fetchImageBlobUrl(scanId, img.image_id, 'preprocessed');
      }
      setImageUrls(urls);

      try {
        const ocrDoc = await ocrApi.getExtraction(scanId);
        setOcr(ocrDoc);
      } catch {
        setOcr(null);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load inspection');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadWorkspace();
  }, [scanId]);

  const handleRunOcr = async () => {
    setRunning(true);
    setError(null);
    try {
      const res = await ocrApi.runExtraction(scanId);
      setOcr(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'OCR extraction failed');
    } finally {
      setRunning(false);
    }
  };

  const handleSaveCorrection = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingField) return;
    setSavingCorr(true);
    setError(null);
    try {
      const res = await ocrApi.saveCorrections(scanId, [
        {
          field_key: editingField,
          corrected_value: corrValue,
          correction_reason: corrReason,
        },
      ]);
      setOcr(res);
      setEditingField(null);
      setCorrValue('');
      setCorrReason('');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save correction');
    } finally {
      setSavingCorr(false);
    }
  };

  if (loading) {
    return <div className="bg-white rounded-xl p-8 text-center text-sm text-slate-500">Loading OCR Workspace...</div>;
  }

  const activeOcrImage: ImageOCRResult | undefined = ocr?.per_image_ocr.find((i) => i.image_id === activeImageId);

  return (
    <div className="space-y-5">
      {/* Top Bar */}
      <div className="bg-white rounded-xl border border-slate-200 border-l-4 border-l-[#C89B3C] p-4 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          {onBack && (
            <button
              onClick={onBack}
              className="p-2 rounded-lg border border-slate-300 hover:bg-slate-50 text-[#0F1E36] cursor-pointer"
            >
              <ArrowLeft className="w-4 h-4" />
            </button>
          )}
          <div>
            <div className="text-xs font-mono font-bold text-[#A87E25]">{scanId}</div>
            <h2 className="text-base font-bold text-[#0F1E36]">
              {scan?.product_context.product_name} — OCR &amp; Declaration Extraction
            </h2>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={handleRunOcr}
            disabled={running}
            className="flex items-center gap-2 px-4 py-2 rounded-lg bg-[#0F1E36] hover:bg-[#162B4D] text-white text-xs font-semibold border-b-2 border-[#C89B3C] disabled:opacity-50 cursor-pointer"
          >
            <Play className="w-4 h-4 text-[#C89B3C]" />
            {running ? 'Running Local OCR...' : ocr ? 'Re-Run Local OCR' : 'Run Local OCR & Extract'}
          </button>
          {onOpenEvidence && (
            <button
              onClick={() => onOpenEvidence(scanId)}
              className="px-4 py-2 rounded-lg bg-[#C89B3C] hover:bg-[#A87E25] text-[#0A1628] text-xs font-bold cursor-pointer"
            >
              Open Evidence Viewer →
            </button>
          )}
        </div>
      </div>

      {/* Explicit Legal Safety Disclaimer */}
      <div className="bg-[#FBF5E6] border border-[#C89B3C] rounded-xl p-3.5 flex items-start gap-3 text-xs text-[#0F1E36]">
        <ShieldAlert className="w-5 h-5 text-[#A87E25] shrink-0 mt-0.5" />
        <div>
          <strong>OCR Extraction ≠ Legal Compliance:</strong> Extracting or correcting declarations does{' '}
          <strong>not</strong> mark a product compliant. Original OCR text is preserved separately from manual corrections for full auditability.
        </div>
      </div>

      {error && (
        <div className="bg-red-50 border border-red-200 text-red-800 rounded-xl p-3 text-sm">{error}</div>
      )}

      {!ocr ? (
        <div className="bg-white rounded-xl border border-slate-200 p-10 text-center space-y-3">
          <FileText className="w-10 h-10 text-[#C89B3C] mx-auto" />
          <h3 className="text-base font-bold text-[#0F1E36]">OCR Not Run Yet for This Scan</h3>
          <p className="text-xs text-slate-600 max-w-md mx-auto">
            Click <strong>Run Local OCR &amp; Extract</strong> to run offline OCR across all {scan?.images.length} uploaded package sides, detect declarations, preserve raw OCR text, and check for cross-side conflicts.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          {/* LEFT: Interactive Side Viewer + Raw OCR Text */}
          <div className="lg:col-span-5 space-y-4">
            <div className="bg-white rounded-xl border border-slate-200 p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap gap-1.5">
                  {scan?.images.map((img) => (
                    <button
                      key={img.image_id}
                      onClick={() => {
                        setActiveImageId(img.image_id);
                        setHighlightBbox(null);
                      }}
                      className={`px-2.5 py-1 rounded-lg text-xs font-bold uppercase cursor-pointer ${
                        activeImageId === img.image_id
                          ? 'bg-[#0F1E36] text-white border-b-2 border-[#C89B3C]'
                          : 'bg-slate-100 text-[#0F1E36] hover:bg-slate-200'
                      }`}
                    >
                      {img.side}
                    </button>
                  ))}
                </div>
                <label className="flex items-center gap-1.5 text-xs text-slate-600">
                  <input
                    type="checkbox"
                    checked={showOcrBoxes}
                    onChange={(e) => setShowOcrBoxes(e.target.checked)}
                  />
                  OCR Boxes
                </label>
              </div>

              {activeOcrImage && imageUrls[activeImageId] && (
                <div className="relative bg-slate-900/5 rounded-lg border border-slate-200 overflow-hidden">
                  <img
                    src={imageUrls[activeImageId]}
                    alt={activeOcrImage.side}
                    className="w-full h-auto block"
                  />
                  <svg
                    viewBox={`0 0 ${activeOcrImage.canvas_width_px} ${activeOcrImage.canvas_height_px}`}
                    preserveAspectRatio="none"
                    className="absolute inset-0 w-full h-full pointer-events-none"
                  >
                    {showOcrBoxes &&
                      activeOcrImage.lines.map((line) => (
                        <rect
                          key={line.line_id}
                          x={line.bbox[0]}
                          y={line.bbox[1]}
                          width={Math.max(4, line.bbox[2] - line.bbox[0])}
                          height={Math.max(4, line.bbox[3] - line.bbox[1])}
                          fill="rgba(200, 155, 60, 0.10)"
                          stroke="#1E3A5F"
                          strokeWidth={2}
                        />
                      ))}
                    {highlightBbox && (
                      <rect
                        x={highlightBbox[0]}
                        y={highlightBbox[1]}
                        width={Math.max(6, highlightBbox[2] - highlightBbox[0])}
                        height={Math.max(6, highlightBbox[3] - highlightBbox[1])}
                        fill="rgba(200, 155, 60, 0.28)"
                        stroke="#C89B3C"
                        strokeWidth={5}
                      />
                    )}
                  </svg>
                </div>
              )}

              {activeOcrImage && (
                <div className="space-y-2 text-xs">
                  <div className="flex justify-between text-slate-600">
                    <span>Engine: <strong>{activeOcrImage.ocr_engine}</strong></span>
                    <span>Mean Conf: <strong>{activeOcrImage.mean_confidence}%</strong> ({activeOcrImage.word_count} words)</span>
                  </div>
                  {activeOcrImage.warnings.map((w, i) => (
                    <div key={i} className="bg-amber-50 border border-amber-200 text-amber-900 rounded p-2 flex gap-1.5">
                      <AlertTriangle className="w-3.5 h-3.5 shrink-0 mt-0.5" /> {w}
                    </div>
                  ))}
                  <div>
                    <div className="font-semibold text-[#0F1E36] mb-1">Preserved Original OCR Text ({activeOcrImage.side})</div>
                    <pre className="bg-slate-50 border border-slate-200 rounded-lg p-2.5 text-[11px] font-mono whitespace-pre-wrap max-h-48 overflow-y-auto">
                      {activeOcrImage.raw_full_text || '(No text extracted)'}
                    </pre>
                  </div>
                </div>
              )}
            </div>
          </div>

          {/* RIGHT: Consolidated Multi-Side Declarations & Separate Corrections */}
          <div className="lg:col-span-7 space-y-4">
            <div className="bg-white rounded-xl border border-slate-200 p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 pb-3">
                <div>
                  <h3 className="text-sm font-bold text-[#0F1E36]">Consolidated Product Declarations</h3>
                  <p className="text-[11px] text-slate-500">
                    Status: <span className="font-mono font-semibold">{ocr.extraction_status}</span> • Conflicts: {ocr.conflicts_count} • Manual Review: {ocr.manual_review_count}
                  </p>
                </div>
              </div>

              <div className="space-y-4">
                {DECL_GROUPS.map((group) => {
                  const groupFields = group.keys
                    .map((k) => ocr.extracted_declarations[k])
                    .filter((f): f is NonNullable<typeof f> => Boolean(f));
                  if (groupFields.length === 0) return null;
                  return (
                    <div key={group.title} className="space-y-1">
                      <div className="text-[11px] font-bold uppercase tracking-wider text-[#0F1E36] bg-slate-50 border border-slate-200 rounded-lg px-3 py-1.5">
                        {group.title}
                      </div>
                      <div className="divide-y divide-slate-200 px-1">
                        {groupFields.map((field) => {
                          const correction = ocr.corrected_declarations[field.field_key];
                          return (
                            <div key={field.field_key} className="py-3 space-y-1.5">
                              <div className="flex flex-wrap items-center justify-between gap-2">
                                <div className="flex items-center gap-2">
                                  <span className="text-xs font-bold text-[#0F1E36]">{field.label}</span>
                                  <span className={`text-[10px] font-bold px-2 py-0.5 rounded border ${STATUS_STYLE[field.status]}`}>
                                    {field.status}
                                  </span>
                                  {correction && (
                                    <span className="text-[10px] font-bold px-2 py-0.5 rounded bg-[#0F1E36] text-[#DDB75F]">
                                      MANUALLY CORRECTED
                                    </span>
                                  )}
                                </div>

                                <div className="flex items-center gap-2">
                                  {field.primary_image_id && field.primary_bbox && (
                                    <button
                                      type="button"
                                      onClick={() => {
                                        setActiveImageId(field.primary_image_id!);
                                        setHighlightBbox(field.primary_bbox!);
                                      }}
                                      className="flex items-center gap-1 text-[11px] text-[#0F1E36] hover:underline cursor-pointer"
                                    >
                                      <Eye className="w-3.5 h-3.5 text-[#C89B3C]" />
                                      {field.primary_side}
                                      {field.confidence !== null && field.confidence !== undefined ? ` (${field.confidence}%)` : ''}
                                    </button>
                                  )}
                                  <button
                                    type="button"
                                    onClick={() => {
                                      setEditingField(field.field_key);
                                      setCorrValue(correction?.corrected_value || field.extracted_value || '');
                                      setCorrReason('');
                                    }}
                                    className="flex items-center gap-1 px-2 py-1 rounded border border-slate-300 text-[11px] font-semibold hover:bg-slate-50 cursor-pointer"
                                  >
                                    <Edit3 className="w-3 h-3 text-[#C89B3C]" />
                                    Correct
                                  </button>
                                </div>
                              </div>

                              {/* Original OCR Value */}
                              <div className="text-xs text-slate-700">
                                <span className="text-[11px] text-slate-500">Original OCR: </span>
                                <span className="font-mono">{field.extracted_value || 'DATA NOT AVAILABLE'}</span>
                                {field.normalized_value && field.normalized_value !== field.extracted_value && (
                                  <span className="ml-2 text-[11px] text-slate-500">
                                    (Normalized: <strong>{field.normalized_value}</strong>)
                                  </span>
                                )}
                              </div>

                              {/* Separately Stored Corrected Value */}
                              {correction && (
                                <div className="bg-emerald-50 border border-emerald-200 rounded p-2 text-xs text-emerald-950">
                                  <div className="flex items-center gap-1.5 font-semibold">
                                    <CheckCircle2 className="w-3.5 h-3.5 text-emerald-700" />
                                    Corrected Value: <span className="font-mono">{correction.corrected_value}</span>
                                  </div>
                                  <div className="text-[11px] text-emerald-800 mt-0.5">
                                    Reason: {correction.correction_reason} • By {correction.corrected_by}
                                  </div>
                                </div>
                              )}

                              {field.conflict_details && (
                                <div className="bg-red-50 border border-red-200 rounded p-2 text-xs text-red-900 flex items-start gap-1.5">
                                  <AlertTriangle className="w-3.5 h-3.5 shrink-0 mt-0.5" />
                                  <span>{field.conflict_details}</span>
                                </div>
                              )}

                              {!field.conflict_details && field.review_reason && (
                                <div className="bg-amber-50 border border-amber-200 rounded p-2 text-xs text-amber-900">
                                  {field.review_reason}
                                </div>
                              )}

                              {editingField === field.field_key && (
                                <form onSubmit={handleSaveCorrection} className="bg-slate-50 border border-[#C89B3C] rounded-lg p-3 space-y-2 mt-2">
                                  <input
                                    required
                                    value={corrValue}
                                    onChange={(e) => setCorrValue(e.target.value)}
                                    placeholder="Enter corrected declaration text"
                                    className="w-full px-2.5 py-1.5 border border-slate-300 rounded text-xs bg-white"
                                  />
                                  <input
                                    required
                                    minLength={3}
                                    value={corrReason}
                                    onChange={(e) => setCorrReason(e.target.value)}
                                    placeholder="Mandatory correction reason (e.g., Smudged digit on foil pouch)"
                                    className="w-full px-2.5 py-1.5 border border-slate-300 rounded text-xs bg-white"
                                  />
                                  <div className="flex gap-2">
                                    <button
                                      type="submit"
                                      disabled={savingCorr}
                                      className="px-3 py-1.5 rounded bg-[#0F1E36] text-white text-xs font-semibold cursor-pointer"
                                    >
                                      {savingCorr ? 'Saving...' : 'Save Correction Separately'}
                                    </button>
                                    <button
                                      type="button"
                                      onClick={() => setEditingField(null)}
                                      className="px-3 py-1.5 rounded border border-slate-300 text-xs cursor-pointer"
                                    >
                                      Cancel
                                    </button>
                                  </div>
                                </form>
                              )}
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>

            {ocr.correction_history.length > 0 && (
              <div className="bg-white rounded-xl border border-slate-200 p-4 space-y-2">
                <h4 className="text-xs font-bold uppercase tracking-wider text-[#0F1E36] flex items-center gap-1.5">
                  <History className="w-4 h-4 text-[#C89B3C]" /> Correction Audit Trail
                </h4>
                <div className="space-y-1.5 text-xs">
                  {ocr.correction_history.map((h, idx) => (
                    <div key={idx} className="bg-slate-50 border border-slate-200 rounded p-2">
                      <strong className="font-mono">{h.field_key}</strong>: "{h.previous_value || '—'}" → "
                      <strong>{h.new_value}</strong>" ({h.correction_reason}) • {h.corrected_by}
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
