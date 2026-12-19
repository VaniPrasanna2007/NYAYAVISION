import React from 'react';
import { AlertOctagon, AlertTriangle, CheckCircle2, ExternalLink, HelpCircle, ShieldAlert } from 'lucide-react';
import type { EvidenceFinding, VisualIndicator } from '../../types/evidence';

interface Props {
  finding: EvidenceFinding;
  canEvaluate: boolean;
  canReview: boolean;
  onFocusImage: (f: EvidenceFinding) => void;
  onStartEditStatus: (f: EvidenceFinding) => void;
  onStartComment: (f: EvidenceFinding) => void;
}

const BADGE_STYLE: Record<VisualIndicator, { label: string; cls: string; icon: React.FC<{ className?: string }> }> = {
  PASS: { label: 'PASS', cls: 'nv-badge-pass', icon: CheckCircle2 },
  VERIFIED: { label: 'PASS', cls: 'nv-badge-pass', icon: CheckCircle2 },
  POTENTIAL_ISSUE: { label: 'POTENTIAL ISSUE', cls: 'nv-badge-issue', icon: AlertOctagon },
  REVIEW_REQUIRED: { label: 'REVIEW REQUIRED', cls: 'nv-badge-review', icon: AlertTriangle },
  UNREADABLE: { label: 'REVIEW REQUIRED', cls: 'nv-badge-review', icon: AlertTriangle },
  NOT_DETECTED: { label: 'NOT DETECTED', cls: 'nv-badge-not-detected', icon: HelpCircle },
  NOT_APPLICABLE: { label: 'NOT APPLICABLE', cls: 'nv-badge-na', icon: CheckCircle2 },
};

export const RuleMatrixDetail: React.FC<Props> = ({
  finding,
  canEvaluate,
  canReview,
  onFocusImage,
  onStartEditStatus,
  onStartComment,
}) => {
  const badge = BADGE_STYLE[finding.visual_indicator];
  const BadgeIcon = badge.icon;
  const matrix = finding.verification_matrix;
  const conflict = finding.conflict_analysis;

  return (
    <div className="border border-[#8DBBE8]/60 rounded-xl bg-white p-3.5 space-y-3 text-xs">
      {/* Header */}
      <div className="flex flex-wrap items-start justify-between gap-2 border-b border-slate-200 pb-2.5">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="font-mono font-bold text-[#101D35]">{finding.finding_id}</span>
            <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded border text-[11px] font-bold ${badge.cls}`}>
              <BadgeIcon className="w-3 h-3" /> {badge.label}
            </span>
            {finding.r2_classification && (
              <span className="px-2 py-0.5 rounded bg-[#EAF3FC] border border-[#8DBBE8] text-[10px] font-bold text-[#101D35]">
                R2: {finding.r2_classification.replace(/_/g, ' ')}
              </span>
            )}
            <span className="px-1.5 py-0.5 rounded bg-slate-100 border border-slate-200 text-[10px] font-semibold text-slate-700">
              {finding.manual_updated_by ? 'Reviewer-Confirmed' : 'Automated'} • v{finding.rule_version ?? finding.source_reference.rule_version}
            </span>
          </div>
          <div className="font-bold text-[#101D35] text-xs">
            {finding.rule_number_subrule}: {finding.rule_title}
          </div>
        </div>
        <button
          type="button"
          onClick={() => onFocusImage(finding)}
          className="px-2.5 py-1 rounded bg-[#101D35] text-[#8DBBE8] text-[11px] font-semibold cursor-pointer"
        >
          Locate Evidence
        </button>
      </div>

      {/* Three-Level Verification Matrix */}
      {matrix && (
        <div className="space-y-2">
          <div className="text-[11px] font-bold uppercase tracking-wider text-[#101D35]">
            Three-Level Verification Matrix
          </div>

          <div className="grid grid-cols-1 gap-2">
            {/* Level 1 */}
            <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-2.5 space-y-1">
              <div className="flex items-center justify-between gap-2">
                <span className="font-bold text-[#101D35]">LEVEL 1 — Declaration Detection</span>
                <span className="font-mono text-[10px] font-bold px-1.5 py-0.5 rounded bg-white border border-slate-300">
                  {matrix.level_1_detection.status}
                </span>
              </div>
              <div className="text-[11px] text-slate-700">
                <strong>Expected:</strong> {matrix.level_1_detection.expected_declaration} •{' '}
                <strong>Side:</strong> <span className="uppercase">{matrix.level_1_detection.image_side || 'DATA NOT AVAILABLE'}</span>
                {matrix.level_1_detection.ocr_confidence !== null && matrix.level_1_detection.ocr_confidence !== undefined && (
                  <> • <strong>OCR Conf:</strong> {matrix.level_1_detection.ocr_confidence}%</>
                )}
              </div>
              <div className="text-[11px] font-mono text-slate-800 break-words">
                Extracted: {matrix.level_1_detection.extracted_text || 'DATA NOT AVAILABLE'}
              </div>
              <div className="text-[10px] text-slate-500">
                Location:{' '}
                {matrix.level_1_detection.evidence_bbox
                  ? `[${matrix.level_1_detection.evidence_bbox.join(', ')}]`
                  : 'No bounding-box evidence location available'}
              </div>
            </div>

            {/* Level 2 */}
            <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-2.5 space-y-1">
              <div className="flex items-center justify-between gap-2">
                <span className="font-bold text-[#101D35]">LEVEL 2 — Legal Requirement Verification</span>
                <span className="font-mono text-[10px] font-bold px-2 py-0.5 rounded-full nv-badge-review">
                  {matrix.level_2_legal.rule_verification_status}
                </span>
              </div>
              <div className="text-[11px] text-slate-700">
                <strong>Rule:</strong> {matrix.level_2_legal.rule_number_subrule} •{' '}
                <strong>Version:</strong> {matrix.level_2_legal.applicable_version} •{' '}
                <strong>Effective:</strong> {matrix.level_2_legal.effective_date}
              </div>
              <div className="text-[11px] text-slate-700 flex flex-wrap items-center justify-between gap-2">
                <span><strong>Source:</strong> {matrix.level_2_legal.official_legal_source}</span>
                <a
                  href={finding.source_reference.official_source_url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 text-[#101D35] underline font-semibold"
                >
                  Official PDF <ExternalLink className="w-3 h-3" />
                </a>
              </div>
              <div className="text-[11px] text-slate-800">{matrix.level_2_legal.validation_result}</div>
            </div>

            {/* Level 3 */}
            <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-2.5 space-y-1">
              <div className="flex items-center justify-between gap-2">
                <span className="font-bold text-[#101D35]">LEVEL 3 — Evidence &amp; Conflict Verification</span>
                <span className="font-mono text-[10px] font-bold px-1.5 py-0.5 rounded bg-white border border-slate-300">
                  {matrix.level_3_evidence.conflict_status}
                </span>
              </div>
              <div className="text-[11px] text-slate-700">
                <strong>Effective Value:</strong>{' '}
                <span className="font-mono">{matrix.level_3_evidence.effective_value || 'DATA NOT AVAILABLE'}</span> •{' '}
                <strong>Manual Review:</strong> {matrix.level_3_evidence.manual_review_required ? 'Required' : 'Optional'}
              </div>
              {matrix.level_3_evidence.missing_evidence && (
                <div className="text-[11px] text-[#172B49] bg-[#EBF3FB]/65 border border-[#8DBBE8]/55 rounded px-2 py-1 mt-1">
                  <strong>Missing / Limitation:</strong> {matrix.level_3_evidence.missing_evidence}
                </div>
              )}
              {matrix.level_3_evidence.conflicting_values.length > 0 && (
                <div className="text-[11px] text-red-800">
                  <strong>Conflicting Values:</strong> {matrix.level_3_evidence.conflicting_values.join(' vs ')}
                </div>
              )}
            </div>
          </div>

          <div className="text-[10px] text-[#172B49]/65 flex items-start gap-1">
            <ShieldAlert className="w-3 h-3 shrink-0 mt-0.5 text-[#172B49]" />
            <span>{matrix.note}</span>
          </div>
        </div>
      )}

      {/* Explicit Conflict Analysis Block */}
      {conflict && (
        <div
          className={`rounded-lg border p-2.5 text-[11px] space-y-1 ${
            conflict.conflict_status === 'Conflict detected'
              ? 'bg-red-50 border-red-200 text-red-900'
              : conflict.conflict_status === 'Evidence insufficient'
              ? 'bg-[#EBF3FB]/70 border-[#8DBBE8]/65 text-[#101D35]'
              : 'bg-[#F2F5F8] border-[#B9C9D9] text-[#172B49]'
          }`}
        >
          <div className="font-bold">Conflict Status: {conflict.conflict_status}</div>
          {conflict.conflict_type && <div><strong>Type:</strong> {conflict.conflict_type}</div>}
          {(conflict.first_value || conflict.second_value) && (
            <div className="font-mono">
              Value 1: {conflict.first_value || '—'}
              {conflict.second_value ? ` | Value 2: ${conflict.second_value}` : ''}
            </div>
          )}
          <div>{conflict.explanation}</div>
        </div>
      )}

      {finding.manual_updated_by && (
        <div className="text-[11px] bg-blue-50 border border-blue-200 rounded p-2 text-blue-900">
          Manually set to <strong>{finding.visual_indicator}</strong> by {finding.manual_updated_by}: {finding.manual_reason}
        </div>
      )}

      {canEvaluate && (
        <div className="flex flex-wrap items-center gap-2 pt-1">
          {canReview && (
            <button
              type="button"
              onClick={() => onStartEditStatus(finding)}
              className="px-2.5 py-1 rounded border border-slate-300 bg-white hover:bg-slate-50 text-[11px] font-semibold text-[#101D35] cursor-pointer"
            >
              Update Verification Status
            </button>
          )}
          <button
            type="button"
            onClick={() => onStartComment(finding)}
            className="px-2.5 py-1 rounded border border-slate-300 bg-white hover:bg-slate-50 text-[11px] font-semibold text-[#101D35] cursor-pointer"
          >
            Add Reviewer Note
          </button>
        </div>
      )}
    </div>
  );
};
