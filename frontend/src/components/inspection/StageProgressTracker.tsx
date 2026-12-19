import React from 'react';
import { AlertCircle, AlertTriangle, CheckCircle2, Clock, Loader2, RefreshCw } from 'lucide-react';
import type { ProcessingStageItem, ProcessingStageStatus } from '../../types/inspection';

interface Props {
  stages: ProcessingStageItem[];
  overallPercent: number;
  running: boolean;
  error?: string | null;
  onRetry?: () => void;
}

const STATUS_META: Record<
  ProcessingStageStatus,
  { label: string; pill: string; icon: React.FC<{ className?: string }> }
> = {
  PENDING: {
    label: 'Pending',
    pill: 'nv-badge-not-detected',
    icon: Clock,
  },
  PROCESSING: {
    label: 'Processing',
    pill: 'nv-badge-review',
    icon: Loader2,
  },
  COMPLETED: {
    label: 'Completed',
    pill: 'nv-badge-pass',
    icon: CheckCircle2,
  },
  REVIEW_REQUIRED: {
    label: 'Review Required',
    pill: 'nv-badge-review',
    icon: AlertTriangle,
  },
  FAILED: {
    label: 'Failed',
    pill: 'nv-badge-issue',
    icon: AlertCircle,
  },
};

export const StageProgressTracker: React.FC<Props> = ({
  stages,
  overallPercent,
  running,
  error,
  onRetry,
}) => {
  return (
    <div className="nv-card p-4 space-y-3 border-l-4 border-l-[#8DBBE8]">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-sm font-bold text-[#101D35]">AI Inspection Pipeline Progress</h3>
          <p className="text-[11px] text-slate-500">
            Reported directly from live backend pipeline stages.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <span className="font-mono text-xs font-bold text-[#101D35]">
            {overallPercent}% {running ? 'Running' : overallPercent === 100 ? 'Finished' : ''}
          </span>
          {error && onRetry && (
            <button
              type="button"
              onClick={onRetry}
              className="flex items-center gap-1 px-2.5 py-1 rounded bg-[#101D35] text-white text-xs font-semibold cursor-pointer"
            >
              <RefreshCw className="w-3 h-3 text-[#8DBBE8]" /> Retry Failed Step
            </button>
          )}
        </div>
      </div>

      <div className="w-full h-2 bg-slate-200 rounded-full overflow-hidden">
        <div
          className={`h-full transition-all duration-200 ${error ? 'bg-red-600' : 'bg-[#8DBBE8]'}`}
          style={{ width: `${Math.max(0, Math.min(100, overallPercent))}%` }}
        />
      </div>

      {error && (
        <div className="bg-red-50 border border-red-200 text-red-800 rounded-lg px-3 py-2 text-xs flex items-center gap-2">
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
        {stages.map((st, idx) => {
          const meta = STATUS_META[st.status];
          const Icon = meta.icon;
          return (
            <div
              key={st.key}
              className={`rounded-lg border p-3 text-xs space-y-1 ${
                st.status === 'PROCESSING'
                  ? 'border-[#8DBBE8] bg-[#F2F5F8]/50'
                  : 'border-slate-200 bg-white'
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="font-bold text-[#101D35]">
                  {idx + 1}. {st.label}
                </span>
                <span className={`inline-flex items-center gap-1 px-1.5 py-0.5 rounded border text-[10px] font-bold ${meta.pill}`}>
                  <Icon className={`w-3 h-3 ${st.status === 'PROCESSING' ? 'animate-spin' : ''}`} />
                  {meta.label}
                </span>
              </div>
              <div className="text-[11px] text-slate-600 leading-snug">
                {st.detail || st.description}
              </div>
              <div className="text-[10px] font-mono text-slate-400">
                Stage Progress: {st.percent}%
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};
