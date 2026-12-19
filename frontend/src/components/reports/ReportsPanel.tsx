import React, { useEffect, useState } from 'react';
import { Download, Eye, FileText, ImagePlus, RefreshCw, ShieldAlert, Upload } from 'lucide-react';
import { reportsApi } from '../../api/reportsApi';
import { ErrorBanner, LoadingCard, SectionNotice, StatusBadge } from '../ui/DesignPrimitives';
import { useToast } from '../../context/ToastContext';
import type { ScanReportsOverviewResponse } from '../../types/report';
import type { UserPublic } from '../../types/rule';
import { formatIstDateTime } from '../../utils/dateTime';

interface Props {
  scanId: string;
  user?: UserPublic;
}

export const ReportsPanel: React.FC<Props> = ({ scanId, user }) => {
  const toast = useToast();
  const [data, setData] = useState<ScanReportsOverviewResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [attaching, setAttaching] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [reason, setReason] = useState('Compliance screening report generated from verified scan data');
  const [limitationsNote, setLimitationsNote] = useState('');
  const [attFile, setAttFile] = useState<File | null>(null);
  const [attCaption, setAttCaption] = useState('');

  const canGenerate = !user || user.role === 'inspector' || user.role === 'reviewer' || user.role === 'admin';
  const canAttach = !user || user.role === 'inspector' || user.role === 'admin';

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      setData(await reportsApi.list(scanId));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load reports');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
  }, [scanId]);

  const handleGenerate = async (e: React.FormEvent) => {
    e.preventDefault();
    setGenerating(true);
    setError(null);
    try {
      const created = await reportsApi.generate(scanId, reason.trim(), limitationsNote.trim() || undefined);
      setLimitationsNote('');
      await load();
      toast.success(`Compliance report v${created.version} generated.`, {
        dedupKey: `report-gen-${scanId}-${created.version}`,
      });
    } catch (err) {
      const m = err instanceof Error ? err.message : 'Report generation failed';
      setError(m);
      toast.error(m);
    } finally {
      setGenerating(false);
    }
  };

  const handleAttach = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!attFile) return;
    setAttaching(true);
    setError(null);
    try {
      setData(await reportsApi.attachPhoto(scanId, attFile, attCaption.trim()));
      setAttFile(null);
      setAttCaption('');
      toast.success('Supporting photograph attached to inspection evidence.');
    } catch (err) {
      const m = err instanceof Error ? err.message : 'Failed to attach supporting photo';
      setError(m);
      toast.error(m);
    } finally {
      setAttaching(false);
    }
  };

  if (loading) {
    return <LoadingCard message="Loading reports..." />;
  }

  return (
    <div className="space-y-4 text-xs">
      <SectionNotice icon={<ShieldAlert className="w-4 h-4 text-[#172B49] shrink-0" />}>
        <strong>Inspection-Support Report Only:</strong> Not an official government certificate, legal determination, or regulatory approval. Automated OCR checks and reviewer-confirmed findings are separated with applicable Legal Metrology (Packaged Commodities) Rules, 2011 citations.
      </SectionNotice>

      {error && <ErrorBanner message={error} onRetry={() => void load()} />}

      {canGenerate && (
        <div className="divide-y divide-[#B9C9D9]/55 border border-[#B9C9D9]/80 rounded-xl bg-[#F2F5F8]/65 overflow-hidden">
          <form onSubmit={handleGenerate} className="p-4 space-y-3">
            <div className="font-bold text-[#101D35] text-xs">
              {data && data.reports.length > 0
                ? 'Regenerate Inspection-Support Report (New Version)'
                : 'Generate Inspection-Support Report (PDF & DOCX)'}
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              <input
                required
                minLength={3}
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                placeholder="Generation / regeneration reason"
                className="nv-input w-full px-3 py-2 text-xs"
              />
              <input
                value={limitationsNote}
                onChange={(e) => setLimitationsNote(e.target.value)}
                placeholder="Optional verification / limitation note"
                className="nv-input w-full px-3 py-2 text-xs"
              />
            </div>
            <button
              type="submit"
              disabled={generating}
              className="nv-btn-navy inline-flex items-center gap-1.5 px-4 py-2 rounded-lg font-semibold disabled:opacity-50 cursor-pointer"
            >
              <RefreshCw className={`w-3.5 h-3.5 text-[#8DBBE8] ${generating ? 'animate-spin' : ''}`} />
              <span>
                {generating
                  ? 'Generating PDF & DOCX...'
                  : data && data.reports.length > 0
                  ? `Regenerate Inspection-Support Report (v${data.reports[0].version + 1})`
                  : 'Generate Inspection-Support Report (PDF & DOCX)'}
              </span>
            </button>
          </form>

          {canAttach && (
            <form onSubmit={handleAttach} className="p-4 space-y-2.5">
            <div className="font-bold text-[#101D35] flex items-center gap-1.5">
              <ImagePlus className="w-4 h-4 text-[#172B49]" /> Attach Supporting Photo
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <label className="nv-btn-secondary inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold cursor-pointer">
                <Upload className="w-3.5 h-3.5 text-[#172B49]" />
                <span>{attFile ? attFile.name : 'Select Supporting Photo'}</span>
                <input
                  type="file"
                  required
                  accept=".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp"
                  onChange={(e) => setAttFile(e.target.files?.[0] || null)}
                  className="sr-only"
                />
              </label>
              <input
                required
                minLength={2}
                value={attCaption}
                onChange={(e) => setAttCaption(e.target.value)}
                placeholder="Caption (e.g. Shelf tag close-up)"
                className="nv-input px-3 py-1.5 flex-1 min-w-[180px]"
              />
              <button
                type="submit"
                disabled={attaching || !attFile}
                className="nv-btn-ice px-4 py-1.5 rounded-lg font-bold disabled:opacity-45 cursor-pointer"
              >
                {attaching ? 'Uploading...' : 'Attach Photo'}
              </button>
            </div>
            {data && data.supporting_attachments.length > 0 && (
              <div className="text-[11px] text-[#172B49]/75 pt-1">
                Attached ({data.supporting_attachments.length}):{' '}
                {data.supporting_attachments.map((a) => `${a.filename} ("${a.caption}")`).join(', ')}
              </div>
            )}
          </form>
          )}
        </div>
      )}

      {/* Previous & Current Report Versions */}
      <div className="space-y-2.5">
        <div className="font-bold text-[#101D35] flex items-center gap-1.5">
          <FileText className="w-4 h-4 text-[#172B49]" /> Generated Reports ({data?.reports.length || 0})
        </div>
        {!data || data.reports.length === 0 ? (
          <div className="border border-dashed border-[#B9C9D9] rounded-xl p-6 text-center text-[#172B49]/65 bg-[#F2F5F8]/40">
            No reports generated for this inspection yet. Use the form above to generate PDF and editable DOCX reports.
          </div>
        ) : (
          data.reports.map((r) => (
            <div key={r.report_id} className="border border-[#B9C9D9]/80 rounded-xl p-3.5 bg-white space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="font-mono font-bold text-[#101D35]">
                    {r.report_id} (v{r.version})
                  </span>
                  <StatusBadge status={r.preliminary_status} />
                </div>
                <span className="text-[11px] text-[#172B49]/65">{formatIstDateTime(r.generated_at)}</span>
              </div>
              <div className="text-[#172B49]">{r.generation_reason}</div>
              <div className="text-[11px] text-[#172B49]/70">
                By {r.generated_by} • Automated: {r.automated_findings_count} | Reviewer-Confirmed: {r.reviewer_confirmed_count} • Highlighted Images: {r.annotated_images_count} • Supporting Photos: {r.supporting_attachments_count}
              </div>
              <div className="flex flex-wrap gap-2 pt-1">
                <button
                  type="button"
                  onClick={() => void reportsApi.previewPdf(scanId, r.report_id)}
                  className="nv-btn-secondary inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg font-semibold cursor-pointer"
                >
                  <Eye className="w-3.5 h-3.5 text-[#101D35]" /> Preview PDF
                </button>
                <button
                  type="button"
                  onClick={() =>
                    void reportsApi
                      .download(scanId, r.report_id, r.version, 'pdf')
                      .then(() => toast.info(`Downloaded PDF report ${r.report_id} (v${r.version}).`))
                      .catch((e) => toast.error(e instanceof Error ? e.message : 'PDF download failed'))
                  }
                  className="nv-btn-navy inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg font-semibold cursor-pointer"
                >
                  <Download className="w-3.5 h-3.5 text-[#8DBBE8]" /> Download PDF
                </button>
                <button
                  type="button"
                  onClick={() =>
                    void reportsApi
                      .download(scanId, r.report_id, r.version, 'docx')
                      .then(() => toast.info(`Downloaded DOCX report ${r.report_id} (v${r.version}).`))
                      .catch((e) => toast.error(e instanceof Error ? e.message : 'DOCX download failed'))
                  }
                  className="nv-btn-ice inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg font-bold cursor-pointer"
                >
                  <Download className="w-3.5 h-3.5" /> Download Editable DOCX
                </button>
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
};
