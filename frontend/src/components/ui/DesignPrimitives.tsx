import React from 'react';
import { AlertTriangle, ChevronRight, Info, RefreshCw } from 'lucide-react';
import { Link } from 'react-router-dom';

export interface BreadcrumbItem {
  label: string;
  to?: string;
}

interface PageHeaderProps {
  icon: React.ReactNode;
  title: string;
  subtitle?: string;
  breadcrumbs?: BreadcrumbItem[];
  actions?: React.ReactNode;
}

export const PageHeader: React.FC<PageHeaderProps> = ({
  icon,
  title,
  subtitle,
  breadcrumbs,
  actions,
}) => (
  <div className="flex flex-wrap items-center justify-between gap-3 pb-1">
    <div className="min-w-0">
      {breadcrumbs && breadcrumbs.length > 0 && (
        <nav aria-label="Breadcrumb" className="flex items-center gap-1 text-[11px] text-[#172B49]/65 mb-1">
          {breadcrumbs.map((bc, idx) => (
            <React.Fragment key={`${bc.label}-${idx}`}>
              {idx > 0 && <ChevronRight className="w-3 h-3 text-[#B9C9D9]" />}
              {bc.to ? (
                <Link to={bc.to} className="hover:text-[#101D35] font-medium transition">
                  {bc.label}
                </Link>
              ) : (
                <span className="text-[#101D35] font-semibold">{bc.label}</span>
              )}
            </React.Fragment>
          ))}
        </nav>
      )}
      <div className="flex items-center gap-2.5">
        <div className="w-9 h-9 rounded-xl bg-[#101D35] border border-[#8DBBE8]/55 flex items-center justify-center text-[#8DBBE8] shrink-0 shadow-xs">
          {icon}
        </div>
        <div className="min-w-0">
          <h1 className="text-lg sm:text-xl font-bold text-[#101D35] leading-tight truncate">{title}</h1>
          {subtitle && <p className="text-xs text-[#172B49]/70 mt-0.5 truncate">{subtitle}</p>}
        </div>
      </div>
    </div>
    {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
  </div>
);

export const SectionNotice: React.FC<{
  children: React.ReactNode;
  icon?: React.ReactNode;
  className?: string;
}> = ({ children, icon, className = '' }) => (
  <div className={`nv-notice-banner px-3.5 py-2.5 flex items-center gap-2.5 text-xs ${className}`}>
    {icon || <Info className="w-4 h-4 text-[#172B49] shrink-0" />}
    <div className="min-w-0 flex-1">{children}</div>
  </div>
);

export const LoadingCard: React.FC<{ message?: string }> = ({ message = 'Loading live workspace data...' }) => (
  <div className="nv-card p-10 text-center text-xs text-[#172B49]/70 flex items-center justify-center gap-2">
    <RefreshCw className="w-4 h-4 text-[#8DBBE8] animate-spin" />
    <span>{message}</span>
  </div>
);

export const ErrorBanner: React.FC<{ message: string; onRetry?: () => void }> = ({ message, onRetry }) => (
  <div className="bg-red-50 border border-red-200 text-red-900 rounded-xl px-4 py-3 text-xs flex flex-wrap items-center justify-between gap-2">
    <div className="flex items-center gap-2">
      <AlertTriangle className="w-4 h-4 text-red-700 shrink-0" />
      <span>{message}</span>
    </div>
    {onRetry && (
      <button type="button" onClick={onRetry} className="nv-btn-navy px-3 py-1.5 rounded-lg text-[11px] font-semibold cursor-pointer">
        Retry
      </button>
    )}
  </div>
);

export const EmptyState: React.FC<{
  icon?: React.ReactNode;
  title: string;
  description?: string;
  action?: React.ReactNode;
}> = ({ icon, title, description, action }) => (
  <div className="nv-card p-10 text-center space-y-2.5">
    {icon && (
      <div className="w-11 h-11 rounded-2xl bg-[#F2F5F8] border border-[#B9C9D9] flex items-center justify-center text-[#172B49] mx-auto">
        {icon}
      </div>
    )}
    <p className="text-sm font-bold text-[#101D35]">{title}</p>
    {description && <p className="text-xs text-[#172B49]/70 max-w-md mx-auto">{description}</p>}
    {action && <div className="pt-1">{action}</div>}
  </div>
);

const STATUS_CLASS_MAP: Record<string, string> = {
  PASS: 'nv-badge-pass',
  APPROVED: 'nv-badge-pass',
  ACTIVE: 'nv-badge-pass',
  VERIFIED: 'nv-badge-pass',
  'Preliminary Pass': 'nv-badge-pass',
  POTENTIAL_ISSUE: 'nv-badge-issue',
  'POTENTIAL ISSUE': 'nv-badge-issue',
  'Potential Issues Found': 'nv-badge-issue',
  RETURNED: 'nv-badge-issue',
  CONFLICT_DETECTED: 'nv-badge-issue',
  DISABLED: 'nv-badge-issue',
  IN_REVIEW: 'nv-badge-review',
  SUBMITTED: 'nv-badge-review',
  COMPLETED: 'nv-badge-pass',
  DRAFT: 'nv-badge-not-detected',
  OPEN: 'nv-badge-not-detected',
  REVIEW_REQUIRED: 'nv-badge-review',
  UNREADABLE: 'nv-badge-review',
  'REVIEW REQUIRED': 'nv-badge-review',
  PENDING_LEGAL_REVIEW: 'nv-badge-review',
  'Manual Review Required': 'nv-badge-review',
  REOPENED: 'nv-badge-review',
  NOT_DETECTED: 'nv-badge-not-detected',
  'NOT DETECTED': 'nv-badge-not-detected',
  NOT_PROVIDED: 'nv-badge-na',
  'NOT PROVIDED': 'nv-badge-na',
  CANNOT_ASSESS: 'nv-badge-review',
  'CANNOT ASSESS': 'nv-badge-review',
  DETECTED: 'bg-[#DCEBFA] text-[#101D35] border border-[#8DBBE8]',
  SUPERSEDED: 'nv-badge-not-detected',
  'Incomplete Inspection': 'nv-badge-not-detected',
  NOT_APPLICABLE: 'nv-badge-na',
  'NOT APPLICABLE': 'nv-badge-na',
  STATUTORY: 'nv-badge-navy',
  EXEMPTION_SCOPE: 'nv-badge-review',
  NOT_YET_EFFECTIVE: 'nv-badge-na',
  // R1 Quality & Declaration Statuses
  ACCEPTABLE: 'bg-[#EAF3FC] text-[#101D35] border border-[#8DBBE8]',
  BLURRED: 'nv-badge-issue',
  TOO_DARK: 'nv-badge-issue',
  OVEREXPOSED: 'nv-badge-issue',
  LOW_RESOLUTION: 'nv-badge-issue',
  ANGLED_DISTORTED: 'nv-badge-review',
  INSUFFICIENT_EVIDENCE: 'nv-badge-review',
  MANUAL_CHECK: 'nv-badge-review',
  CONFLICT: 'nv-badge-issue',
  // R2 Rule Classifications
  APPEARS_CORRECT: 'nv-badge-pass',
  EVIDENCE_INSUFFICIENT: 'nv-badge-review',
};

export const StatusBadge: React.FC<{ status: string; label?: string; className?: string }> = ({
  status,
  label,
  className = '',
}) => {
  const cls = STATUS_CLASS_MAP[status] || 'nv-badge-not-detected';
  return (
    <span
      className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-[10px] font-bold tracking-wide whitespace-nowrap ${cls} ${className}`}
    >
      {label || status.replace(/_/g, ' ')}
    </span>
  );
};
