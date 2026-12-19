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
import { ProductImageViewer, type FocusRegion } from '../components/inspection/ProductImageViewer';
import { ErrorBanner, LoadingCard, PageHeader, SectionNotice } from '../components/ui/DesignPrimitives';
import { useToast } from '../context/ToastContext';
import type { InspectionScanResponse, ProductContextInput } from '../types/inspection';
import type { FieldExtractionStatus, ImageOCRResult, OCRLineBlock, ScanOCRResponse } from '../types/ocr';
import { getCategoryLabel, isActiveFoodCategory } from '../utils/categories';
import { formatIstDateTime } from '../utils/dateTime';

interface Props {
  scanId: string;
  embedded?: boolean;
  onBack?: () => void;
  onOpenEvidence?: (scanId: string) => void;
}

const getApplicabilityTag = (
  fieldKey: string,
  ctx?: ProductContextInput | null,
): { text: string; tone: string } => {
  if (fieldKey === 'importer_details' || fieldKey === 'import_details' || fieldKey === 'country_of_origin') {
    return ctx?.is_imported
      ? { text: 'Mandatory (Imported Scope)', tone: 'bg-[#DCEBFA] text-[#101D35] border-[#8DBBE8]' }
      : { text: 'Imported Scope Only', tone: 'bg-slate-100 text-slate-600 border-slate-200' };
  }
  if (fieldKey === 'best_before_expiry') {
    const catLow = (ctx?.category || '').toLowerCase();
    return ctx?.is_food || isActiveFoodCategory(catLow) || catLow === 'retail_food' || catLow === 'cosmetics_toiletries'
      ? { text: 'Applicable (Food / Shelf-Life)', tone: 'bg-[#DCEBFA] text-[#101D35] border-[#8DBBE8]' }
      : { text: 'Category Conditional', tone: 'bg-slate-100 text-slate-600 border-slate-200' };
  }
  if (fieldKey === 'unit_sale_price') {
    return { text: 'USP Rule Scope', tone: 'bg-[#F2F5F8] text-[#172B49] border-[#B9C9D9]' };
  }
  if (fieldKey === 'other_declarations') {
    return { text: 'Category-Specific', tone: 'bg-slate-100 text-slate-600 border-slate-200' };
  }
  if (ctx?.is_small_pack && fieldKey === 'manufacturer_address') {
    return { text: 'Small-Pack Exemption Check', tone: 'bg-amber-50 text-amber-800 border-amber-200' };
  }
  return { text: 'Core Mandatory Scope', tone: 'bg-[#EAF3FC] text-[#172B49] border-[#B9C9D9]' };
};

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
  EXTRACTED: 'nv-badge-pass',
  CONFLICT_DETECTED: 'nv-badge-issue',
  NEEDS_MANUAL_REVIEW: 'nv-badge-review',
  UNREADABLE: 'nv-badge-issue',
  NOT_FOUND: 'nv-badge-not-detected',
};

export const ScanOcrWorkspace: React.FC<Props> = ({ scanId, embedded = false, onBack, onOpenEvidence }) => {
  const toast = useToast();
  const [scan, setScan] = useState<InspectionScanResponse | null>(null);
  const [ocr, setOcr] = useState<ScanOCRResponse | null>(null);
  const [running, setRunning] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [activeImageId, setActiveImageId] = useState<string>('');
  const [rawUrls, setRawUrls] = useState<Record<string, string>>({});
  const [procUrls, setProcUrls] = useState<Record<string, string>>({});
  const [selectedLineId, setSelectedLineId] = useState<string | null>(null);
  const [focusedRegion, setFocusedRegion] = useState<FocusRegion | null>(null);
  const [textTab, setTextTab] = useState<'lines' | 'raw'>('lines');

  // Manual correction state (saved separately from original OCR!)
  const [editingField, setEditingField] = useState<string | null>(null);
  const [corrValue, setCorrValue] = useState('');
  const [corrReason, setCorrReason] = useState('');
  const [savingCorr, setSavingCorr] = useState(false);

  const loadWorkspace = async () => {
    setLoading(true);
    setError(null);
    setSelectedLineId(null);
    setFocusedRegion(null);
    try {
      const scanDoc = await inspectionsApi.get(scanId);
      setScan(scanDoc);
      if (scanDoc.images.length > 0) {
        setActiveImageId((prev) =>
          prev && scanDoc.images.some((i) => i.image_id === prev) ? prev : scanDoc.images[0].image_id,
        );
      } else {
        setActiveImageId('');
      }

      const nextRaw: Record<string, string> = {};
      const nextProc: Record<string, string> = {};
      await Promise.all(
        scanDoc.images.map(async (img) => {
          const [rawUrl, procUrl] = await Promise.all([
            inspectionsApi.fetchImageBlobUrl(scanId, img.image_id, 'raw'),
            inspectionsApi.fetchImageBlobUrl(scanId, img.image_id, 'preprocessed'),
          ]);
          nextRaw[img.image_id] = rawUrl;
          nextProc[img.image_id] = procUrl;
        }),
      );
      setRawUrls((prev) => {
        Object.values(prev).forEach((u) => URL.revokeObjectURL(u));
        return nextRaw;
      });
      setProcUrls((prev) => {
        Object.values(prev).forEach((u) => URL.revokeObjectURL(u));
        return nextProc;
      });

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
      toast.success('OCR extraction completed.');
    } catch (err) {
      const m = err instanceof Error ? err.message : 'OCR extraction failed';
      setError(m);
      toast.error(m);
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
      toast.success('OCR corrections saved.');
    } catch (err) {
      const m = err instanceof Error ? err.message : 'Failed to save correction';
      setError(m);
      toast.error(m);
    } finally {
      setSavingCorr(false);
    }
  };

  if (loading) {
    return <LoadingCard message="Loading OCR Workspace..." />;
  }

  const activeOcrImage: ImageOCRResult | undefined = ocr?.per_image_ocr.find((i) => i.image_id === activeImageId);

  const focusOcrLine = (line: OCRLineBlock) => {
    setActiveImageId(line.image_id);
    setSelectedLineId(line.line_id);
    setFocusedRegion({
      imageId: line.image_id,
      orig: line.original_bbox || line.bbox,
      pre: line.bbox,
      label: line.text,
    });
  };

  const actionButtons = (
    <div className="flex flex-wrap items-center gap-2">
      {onBack && (
        <button
          onClick={onBack}
          className="nv-btn-secondary inline-flex items-center gap-1 px-3 py-1.5 rounded-lg text-xs font-semibold cursor-pointer"
        >
          <ArrowLeft className="w-3.5 h-3.5" /> Back
        </button>
      )}
      <button
        onClick={handleRunOcr}
        disabled={running}
        className="nv-btn-navy flex items-center gap-1.5 px-3.5 py-2 rounded-lg text-xs font-semibold disabled:opacity-50 cursor-pointer"
      >
        <Play className="w-3.5 h-3.5 text-[#8DBBE8]" />
        {running ? 'Running Local OCR...' : ocr ? 'Re-Run Local OCR' : 'Run Local OCR & Extract'}
      </button>
      {onOpenEvidence && (
        <button
          onClick={() => onOpenEvidence(scanId)}
          className="nv-btn-ice px-3.5 py-2 rounded-lg text-xs font-bold cursor-pointer"
        >
          Open Evidence Viewer →
        </button>
      )}
    </div>
  );

  return (
    <div className="space-y-4 nv-fade-in">
      {!embedded ? (
        <PageHeader
          icon={<FileText className="w-5 h-5" />}
          title={`${scan?.product_context.product_name} — OCR Declarations`}
          subtitle={`Scan ID: ${scanId}`}
          breadcrumbs={[
            { label: 'Dashboard', to: '/' },
            { label: 'Inspections', to: '/inspections' },
            { label: 'OCR Declarations' },
          ]}
          actions={actionButtons}
        />
      ) : (
        <div className="bg-[#EAF3FC] border border-[#B9C9D9] rounded-2xl px-4 py-3 flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="text-sm font-bold text-[#101D35]">{scan?.product_context.product_name} — OCR &amp; Declarations</div>
            <div className="text-[11px] font-mono text-[#172B49]/80">
              Scan ID: {scanId} • Category: {getCategoryLabel(scan?.product_context.category)}
            </div>
          </div>
          {actionButtons}
        </div>
      )}

      <SectionNotice icon={<ShieldAlert className="w-4 h-4 text-[#172B49] shrink-0" />}>
        <strong>OCR ≠ Legal Compliance:</strong> Original OCR text and confidence reflect automated visual extraction only. Manual corrections are saved separately with full timestamps and audit trail.
      </SectionNotice>

      {error && <ErrorBanner message={error} onRetry={() => void loadWorkspace()} />}

      {!ocr ? (
        <div className="bg-white rounded-xl border border-slate-200 p-10 text-center space-y-3">
          <FileText className="w-10 h-10 text-[#8DBBE8] mx-auto" />
          <h3 className="text-base font-bold text-[#101D35]">OCR Not Run Yet for This Scan</h3>
          <p className="text-xs text-slate-600 max-w-md mx-auto">
            Click <strong>Run Local OCR &amp; Extract</strong> to run offline OCR across all {scan?.images.length} uploaded package sides, detect declarations, preserve raw OCR text, and check for cross-side conflicts.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          {/* LEFT: Interactive ProductImageViewer (Zoom/Pan/Fit/Fullscreen) + Clickable Lines & Raw Text */}
          <div className="lg:col-span-5 min-w-0 space-y-4">
            <ProductImageViewer
              images={scan?.images || []}
              perImageOcr={ocr.per_image_ocr}
              findings={[]}
              rawUrls={rawUrls}
              procUrls={procUrls}
              activeImageId={activeImageId}
              onChangeActiveImage={(id) => {
                setActiveImageId(id);
                setSelectedLineId(null);
                setFocusedRegion(null);
              }}
              selectedLineId={selectedLineId}
              focusedRegion={focusedRegion}
              onClearFocus={() => {
                setSelectedLineId(null);
                setFocusedRegion(null);
              }}
              onSelectFinding={() => {}}
              onSelectOcrLine={focusOcrLine}
            />

            {activeOcrImage && (
              <div className="bg-white rounded-xl border border-[#B9C9D9] p-4 space-y-3 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span>Engine: <strong className="text-[#101D35]">{activeOcrImage.ocr_engine}</strong></span>
                  <span>
                    Mean Conf: <strong className="text-[#101D35]">{activeOcrImage.mean_confidence}%</strong> ({activeOcrImage.word_count} words)
                    {activeOcrImage.ocr_duration_ms ? ` • ${activeOcrImage.ocr_duration_ms}ms` : ''}
                  </span>
                </div>

                {activeOcrImage.script_summary && (
                  <div className="rounded-lg bg-[#F2F5F8] border border-[#B9C9D9] px-2.5 py-1.5 text-[11px] text-[#172B49] space-y-0.5">
                    <div>
                      <strong>Script Detected:</strong> {activeOcrImage.script_summary.dominant_script.toUpperCase()} •{' '}
                      <strong>Model Support:</strong> {activeOcrImage.script_summary.language_support_status.replace(/_/g, ' ')}
                    </div>
                    {activeOcrImage.script_summary.limitations_note && (
                      <div className="text-[10px] text-slate-600">{activeOcrImage.script_summary.limitations_note}</div>
                    )}
                  </div>
                )}

                {activeOcrImage.warnings.map((w, i) => (
                  <div key={i} className="nv-notice-banner p-2 flex gap-1.5 text-xs">
                    <AlertTriangle className="w-3.5 h-3.5 shrink-0 mt-0.5 text-[#172B49]" /> {w}
                  </div>
                ))}

                <div className="flex items-center gap-1.5 border-b border-slate-200 pb-2">
                  <button
                    type="button"
                    onClick={() => setTextTab('lines')}
                    className={`px-2.5 py-1 rounded-lg font-semibold cursor-pointer ${
                      textTab === 'lines' ? 'bg-[#101D35] text-white' : 'bg-slate-100 text-[#172B49] hover:bg-slate-200'
                    }`}
                  >
                    Detected Lines ({activeOcrImage.lines.length})
                  </button>
                  <button
                    type="button"
                    onClick={() => setTextTab('raw')}
                    className={`px-2.5 py-1 rounded-lg font-semibold cursor-pointer ${
                      textTab === 'raw' ? 'bg-[#101D35] text-white' : 'bg-slate-100 text-[#172B49] hover:bg-slate-200'
                    }`}
                  >
                    Preserved Full OCR Text
                  </button>
                </div>

                {textTab === 'lines' ? (
                  <div className="max-h-56 overflow-y-auto space-y-1 pr-1">
                    {activeOcrImage.lines.length === 0 ? (
                      <div className="text-slate-500 py-4 text-center">No OCR lines detected on this side.</div>
                    ) : (
                      activeOcrImage.lines.map((line) => {
                        const isSel = selectedLineId === line.line_id;
                        return (
                          <button
                            key={line.line_id}
                            type="button"
                            onClick={() => focusOcrLine(line)}
                            className={`w-full text-left px-2.5 py-1.5 rounded-lg border transition flex items-center justify-between gap-2 cursor-pointer ${
                              isSel
                                ? 'bg-[#DCEBFA] border-[#172B49] text-[#101D35]'
                                : 'bg-[#F2F5F8]/60 hover:bg-[#EAF3FC] border-slate-200 text-slate-800'
                            }`}
                          >
                            <span className="font-mono text-[11px] truncate">{line.text}</span>
                            <span className="text-[10px] font-semibold text-[#172B49] shrink-0">{line.confidence}%</span>
                          </button>
                        );
                      })
                    )}
                  </div>
                ) : (
                  <pre className="bg-slate-50 border border-slate-200 rounded-lg p-2.5 text-[11px] font-mono whitespace-pre-wrap max-h-56 overflow-y-auto">
                    {activeOcrImage.raw_full_text || '(No text extracted)'}
                  </pre>
                )}
              </div>
            )}
          </div>

          {/* RIGHT: Consolidated Multi-Side Declarations & Separate Corrections */}
          <div className="lg:col-span-7 min-w-0 space-y-4">
            <div className="bg-white rounded-xl border border-slate-200 p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 pb-3">
                <div>
                  <h3 className="text-sm font-bold text-[#101D35]">Consolidated Product Declarations</h3>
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
                      <div className="text-[11px] font-bold uppercase tracking-wider text-[#101D35] bg-slate-50 border border-slate-200 rounded-lg px-3 py-1.5">
                        {group.title}
                      </div>
                      <div className="divide-y divide-slate-200 px-1">
                        {groupFields.map((field) => {
                          const correction = ocr.corrected_declarations[field.field_key];
                          const appTag = getApplicabilityTag(field.field_key, scan?.product_context);
                          return (
                            <div key={field.field_key} className="py-2.5 space-y-1.5">
                              <div className="flex flex-wrap items-center justify-between gap-2">
                                <div className="flex flex-wrap items-center gap-1.5">
                                  <span className="text-xs font-bold text-[#101D35]">{field.label}</span>
                                  <span className={`text-[10px] font-bold px-2 py-0.5 rounded border ${STATUS_STYLE[field.status]}`}>
                                    {field.status}
                                  </span>
                                  <span className={`text-[10px] font-semibold px-2 py-0.5 rounded border ${appTag.tone}`}>
                                    {appTag.text}
                                  </span>
                                  {correction && (
                                    <span className="text-[10px] font-bold px-2 py-0.5 rounded bg-[#101D35] text-[#8DBBE8]">
                                      MANUALLY CORRECTED
                                    </span>
                                  )}
                                </div>

                                <div className="flex items-center gap-2">
                                  {field.primary_image_id && field.primary_bbox ? (
                                    <button
                                      type="button"
                                      onClick={() => {
                                        setActiveImageId(field.primary_image_id!);
                                        setSelectedLineId(null);
                                        setFocusedRegion({
                                          imageId: field.primary_image_id!,
                                          orig: field.primary_original_bbox || field.primary_bbox,
                                          pre: field.primary_bbox,
                                          label: field.label,
                                        });
                                      }}
                                      className="flex items-center gap-1 px-2 py-1 rounded-lg bg-[#EAF3FC] border border-[#8DBBE8] text-[11px] font-semibold text-[#101D35] hover:bg-[#DCEBFA] cursor-pointer"
                                    >
                                      <Eye className="w-3.5 h-3.5 text-[#172B49]" />
                                      <span className="uppercase">{field.primary_side}</span>
                                      {field.confidence !== null && field.confidence !== undefined ? ` (${field.confidence}%)` : ''}
                                    </button>
                                  ) : (
                                    <span className="text-[10px] text-slate-500 italic">
                                      Source location unavailable
                                    </span>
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
                                    <Edit3 className="w-3 h-3 text-[#8DBBE8]" />
                                    Correct
                                  </button>
                                </div>
                              </div>

                              {/* Original OCR Value */}
                              <div className="text-xs text-slate-700">
                                <span className="text-[11px] text-slate-500">Original OCR: </span>
                                <span className="font-mono">{field.extracted_value || 'DATA NOT AVAILABLE'}</span>
                                {field.confidence !== null && field.confidence !== undefined && (
                                  <span className="ml-2 text-[11px] text-slate-500">
                                    (OCR Conf: <strong>{field.confidence}%</strong>)
                                  </span>
                                )}
                                {field.normalized_value && field.normalized_value !== field.extracted_value && (
                                  <span className="ml-2 text-[11px] text-slate-500">
                                    (Normalized: <strong>{field.normalized_value}</strong>)
                                  </span>
                                )}
                              </div>
                              {field.subfields && Object.keys(field.subfields).length > 0 && (
                                <div className="flex flex-wrap gap-1 text-[10px]">
                                  {Object.entries(field.subfields).map(([sk, sv]) => (
                                    <span key={sk} className="px-1.5 py-0.5 rounded bg-[#EAF3FC] border border-[#B9C9D9] text-[#172B49] font-mono">
                                      {sk.replace(/_/g, ' ')}: {sv}
                                    </span>
                                  ))}
                                </div>
                              )}

                              {/* Separately Stored Corrected Value */}
                              {correction && (
                                <div className="bg-emerald-50 border border-emerald-200 rounded p-2 text-xs text-emerald-950">
                                  <div className="flex items-center gap-1.5 font-semibold">
                                    <CheckCircle2 className="w-3.5 h-3.5 text-emerald-700" />
                                    Corrected Value: <span className="font-mono">{correction.corrected_value}</span>
                                  </div>
                                  <div className="text-[11px] text-emerald-800 mt-0.5">
                                    Reason: {correction.correction_reason} • By {correction.corrected_by}
                                    {correction.corrected_at ? ` • ${formatIstDateTime(correction.corrected_at)}` : ''}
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
                                <div className="nv-notice-banner p-2 text-xs">
                                  {field.review_reason}
                                </div>
                              )}

                              {editingField === field.field_key && (
                                <form onSubmit={handleSaveCorrection} className="bg-slate-50 border border-[#8DBBE8] rounded-lg p-3 space-y-2 mt-2">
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
                                      className="px-3 py-1.5 rounded bg-[#101D35] text-white text-xs font-semibold cursor-pointer"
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
                <h4 className="text-xs font-bold uppercase tracking-wider text-[#101D35] flex items-center gap-1.5">
                  <History className="w-4 h-4 text-[#8DBBE8]" /> Correction Audit Trail
                </h4>
                <div className="space-y-1.5 text-xs">
                  {ocr.correction_history.map((h, idx) => (
                    <div key={idx} className="bg-slate-50 border border-slate-200 rounded p-2 flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <strong className="font-mono">{h.field_key}</strong>: "{h.previous_value || '—'}" → "
                        <strong>{h.new_value}</strong>" ({h.correction_reason}) • {h.corrected_by}
                      </div>
                      {h.corrected_at && (
                        <span className="text-[10px] text-slate-500 font-mono">
                          {formatIstDateTime(h.corrected_at)}
                        </span>
                      )}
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
