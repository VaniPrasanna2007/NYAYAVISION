import React, { useEffect, useState } from 'react';
import { Download, FileText, ImagePlus, RefreshCw, ShieldAlert } from 'lucide-react';
import { reportsApi } from '../../api/reportsApi';
import type { ReportPreliminaryStatus, ScanReportsOverviewResponse } from '../../types/report';
import type { UserPublic } from '../../types/rule';

interface Props {
  scanId: string;
  user?: UserPublic;
}

const STATUS_BADGE: Record<ReportPreliminaryStatus, string> = {
  'Preliminary Pass': 'bg-emerald-100 text-emerald-900 border-emerald-300',
  'Potential Issues Found': 'bg-red-100 text-red-900 border-red-300',
  'Manual Review Required': 'bg-amber-100 text-amber-900 border-amber-300',
  'Incomplete Inspection': 'bg-slate-200 text-slate-800 border-slate-300',
};

export const ReportsPanel: React.FC<Props> = ({ scanId, user }) => {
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
      await reportsApi.generate(scanId, reason.trim(), limitationsNote.trim() || undefined);
      setLimitationsNote('');
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Report generation failed');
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
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to attach supporting photo');
    } finally {
      setAttaching(false);
    }
  };

  if (loading) {
    return <div className="p-4 text-xs text-slate-500">Loading reports...</div>;
  }

  return (
    <div className="space-y-4 text-xs">
      <div className="bg-[#FBF5E6] border border-[#C89B3C] rounded-lg p-3 flex items-start gap-2 text-[#0F1E36]">
        <ShieldAlert className="w-4 h-4 text-[#A87E25] shrink-0 mt-0.5" />
        <span>
          Generated PDF and editable DOCX reports are preliminary technical screening dossiers—not official government certificates. Automated vs. reviewer-confirmed findings are explicitly separated.
        </span>
      </div>

      {error && <div className="bg-red-50 border border-red-200 text-red-800 rounded-lg p-2.5">{error}</div>}

      {canGenerate && (
        <div className="grid grid-cols-1 gap-3">
          <form onSubmit={handleGenerate} className="bg-slate-50 border border-slate-200 rounded-xl p-3 space-y-2">
            <div className="font-bold text-[#0F1E36]">
              {data && data.reports.length > 0 ? 'Regenerate Report (New Version)' : 'Generate PDF & Editable DOCX Report'}
            </div>
            <input
              required
              minLength={3}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="Generation / regeneration reason (e.g. Updated after manual MRP correction)"
              className="w-full px-2.5 py-1.5 border border-slate-300 rounded bg-white"
            />
            <input
              value={limitationsNote}
              onChange={(e) => setLimitationsNote(e.target.value)}
              placeholder="Optional manual verification / limitation note"
              className="w-full px-2.5 py-1.5 border border-slate-300 rounded bg-white"
            />
            <button
              type="submit"
              disabled={generating}
              className="flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-[#0F1E36] text-white font-semibold border-b-2 border-[#C89B3C] disabled:opacity-50 cursor-pointer"
            >
              <RefreshCw className="w-3.5 h-3.5 text-[#C89B3C]" />
              {generating
                ? 'Generating PDF & DOCX...'
                : data && data.reports.length > 0
                ? `Regenerate Report (v${data.reports[0].version + 1})`
                : 'Generate PDF & DOCX Report'}
            </button>
          </form>

          <form onSubmit={handleAttach} className="bg-slate-50 border border-slate-200 rounded-xl p-3 space-y-2">
            <div className="font-bold text-[#0F1E36] flex items-center gap-1.5">
              <ImagePlus className="w-4 h-4 text-[#C89B3C]" /> Attach Supporting Photograph (Included in Next Report)
            </div>
            <div className="flex flex-wrap gap-2">
              <input
                type="file"
                required
                accept=".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp"
                onChange={(e) => setAttFile(e.target.files?.[0] || null)}
                className="text-[11px] flex-1"
              />
              <input
                required
                minLength={2}
                value={attCaption}
                onChange={(e) => setAttCaption(e.target.value)}
                placeholder="Caption (e.g. Shelf tag / seal close-up)"
                className="px-2.5 py-1 border border-slate-300 rounded bg-white flex-1"
              />
              <button
                type="submit"
                disabled={attaching || !attFile}
                className="px-3 py-1 rounded bg-[#C89B3C] text-[#0A1628] font-bold disabled:opacity-50 cursor-pointer"
              >
                {attaching ? 'Uploading...' : 'Attach'}
              </button>
            </div>
            {data && data.supporting_attachments.length > 0 && (
              <div className="text-[11px] text-slate-600 pt-1">
                Attached ({data.supporting_attachments.length}):{' '}
                {data.supporting_attachments.map((a) => `${a.filename} ("${a.caption}")`).join(', ')}
              </div>
            )}
          </form>
        </div>
      )}

      {/* Previous & Current Report Versions */}
      <div className="space-y-2">
        <div className="font-bold text-[#0F1E36] flex items-center gap-1.5">
          <FileText className="w-4 h-4 text-[#C89B3C]" /> Generated Reports ({data?.reports.length || 0})
        </div>
        {!data || data.reports.length === 0 ? (
          <p className="text-slate-500 py-3 text-center border border-dashed border-slate-200 rounded-lg">
            No compliance reports generated for this inspection yet.
          </p>
        ) : (
          data.reports.map((r) => (
            <div key={r.report_id} className="border border-slate-200 rounded-xl p-3 bg-white space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="font-mono font-bold text-[#0F1E36]">
                    {r.report_id} (v{r.version})
                  </span>
                  <span className={`px-2 py-0.5 rounded border text-[11px] font-bold ${STATUS_BADGE[r.preliminary_status]}`}>
                    {r.preliminary_status}
                  </span>
                </div>
                <span className="text-[11px] text-slate-500">{new Date(r.generated_at).toLocaleString()}</span>
              </div>
              <div className="text-slate-700">{r.generation_reason}</div>
              <div className="text-[11px] text-slate-500">
                By {r.generated_by} • Automated: {r.automated_findings_count} | Reviewer-Confirmed: {r.reviewer_confirmed_count} • Highlighted Images: {r.annotated_images_count} • Supporting Photos: {r.supporting_attachments_count}
              </div>
              <div className="flex flex-wrap gap-2 pt-1">
                <button
                  type="button"
                  onClick={() => void reportsApi.download(scanId, r.report_id, r.version, 'pdf')}
                  className="flex items-center gap-1 px-3 py-1.5 rounded bg-[#0F1E36] text-white font-semibold cursor-pointer"
                >
                  <Download className="w-3.5 h-3.5 text-[#C89B3C]" /> Download PDF
                </button>
                <button
                  type="button"
                  onClick={() => void reportsApi.download(scanId, r.report_id, r.version, 'docx')}
                  className="flex items-center gap-1 px-3 py-1.5 rounded bg-[#C89B3C] text-[#0A1628] font-bold cursor-pointer"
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
