import React from 'react';
import { AlertCircle, ShieldAlert } from 'lucide-react';
import type { ConfidenceAssessment, ConfidenceComponent } from '../../types/evidence';

interface Props {
  assessment?: ConfidenceAssessment | null;
}

const ComponentCard: React.FC<{ item: ConfidenceComponent }> = ({ item }) => {
  const statusTone =
    !item.available
      ? 'nv-badge-not-detected'
      : item.status === 'SUFFICIENT' || item.status === 'GOOD'
      ? 'nv-badge-pass'
      : 'nv-badge-review';

  return (
    <div className="border border-[#B9C9D9]/80 rounded-xl p-3 bg-white space-y-1.5 text-xs">
      <div className="flex items-center justify-between gap-2">
        <span className="font-bold text-[#101D35]">{item.title}</span>
        <div className="flex items-center gap-1.5">
          <span className="font-mono font-bold text-[#101D35]">
            {item.available && item.score !== null && item.score !== undefined ? `${item.score}%` : 'NOT AVAILABLE'}
          </span>
          <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${statusTone}`}>
            {item.status}
          </span>
        </div>
      </div>

      <p className="text-[#172B49]/80 text-[11px]">{item.explanation}</p>

      {item.supporting_evidence.length > 0 && (
        <div className="text-[11px] text-[#172B49]/75">
          <strong className="text-[#101D35]">Evidence:</strong> {item.supporting_evidence.join(' • ')}
        </div>
      )}
      {item.missing_evidence.length > 0 && (
        <div className="text-[11px] text-[#101D35] bg-[#EBF3FB]/60 border border-[#8DBBE8]/60 rounded-lg px-2 py-1 flex items-start gap-1">
          <AlertCircle className="w-3.5 h-3.5 shrink-0 mt-0.5 text-[#172B49]" />
          <span><strong>Missing / Gaps:</strong> {item.missing_evidence.join('; ')}</span>
        </div>
      )}
      <div className="text-[10px] text-[#172B49]/60 border-t border-[#B9C9D9]/40 pt-1">
        <strong>Limitation:</strong> {item.limitations}
      </div>
    </div>
  );
};

export const ConfidencePanel: React.FC<Props> = ({ assessment }) => {
  if (!assessment) {
    return (
      <div className="text-xs text-slate-500 p-4 border border-dashed border-slate-200 rounded-lg text-center">
        Confidence metrics will compute after OCR and rule evaluation.
      </div>
    );
  }

  return (
    <div className="space-y-2.5">
      <div className="bg-[#F2F5F8] border border-[#8DBBE8]/70 rounded-lg px-3 py-2 text-[11px] text-[#101D35] flex items-start gap-2">
        <ShieldAlert className="w-4 h-4 text-[#172B49] shrink-0 mt-0.5" />
        <span>{assessment.scoring_disclaimer}</span>
      </div>
      <div className="grid grid-cols-1 gap-2">
        <ComponentCard item={assessment.ocr_confidence} />
        <ComponentCard item={assessment.evidence_confidence} />
        <ComponentCard item={assessment.rule_assessment_confidence} />
        <ComponentCard item={assessment.complaint_evidence_confidence} />
      </div>
    </div>
  );
};
