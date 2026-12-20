import React, { Suspense, lazy, useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowRight,
  Camera,
  Clock,
  FileSearch,
  Image as ImageIcon,
  Layers,
  Package,
  RefreshCw,
  Scale,
  ScanText,
  ShieldCheck,
} from 'lucide-react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { analyticsApi } from '../api/analyticsAndProductsApi';
import { getStoredToken } from '../api/client';
import { getCategoryLabel } from '../utils/categories';
import { formatIstDate } from '../utils/dateTime';
import { CurvedHeroSection } from '../components/dashboard/CurvedHeroSection';
import { ReviewerDashboardSection } from '../components/dashboard/ReviewerDashboardSection';
import { StatusBadge } from '../components/ui/DesignPrimitives';
import type { DashboardOverviewResponse, WeeklyInspectionActivityResponse } from '../types/analytics';
import type { UserPublic, UserRole } from '../types/rule';

const WeeklyInspection3DChart = lazy(() =>
  import('../components/analytics/WeeklyInspection3DChart').then((m) => ({
    default: m.WeeklyInspection3DChart,
  })),
);

interface Props {
  user?: UserPublic;
  onNewScan: () => void;
  onOpenInspections?: () => void;
  onOpenEvidence: (scanId: string) => void;
}

interface RoleMediaConfig {
  videoUrl: string | null;
  fallbackImageUrl: string;
  caption: string;
}

const ROLE_MEDIA: Record<UserRole, RoleMediaConfig> = {
  inspector: {
    videoUrl: '/videos/nyaya-hero-inspector.mp4',
    fallbackImageUrl: '/videos/nyaya-hero-inspector-poster.jpg',
    caption: 'Field Inspector Live Scanning Workflow',
  },
  admin: {
    videoUrl: '/videos/nyaya-hero-inspector.mp4',
    fallbackImageUrl: '/videos/nyaya-hero-inspector-poster.jpg',
    caption: 'System Operations & Field Capture Overview',
  },
  reviewer: {
    videoUrl: '/videos/nyaya-hero-reviewer.mp4',
    fallbackImageUrl: '/videos/nyaya-hero-reviewer-poster.jpg',
    caption: 'Independent Label Verification & Evidence Review Workflow',
  },
  viewer: {
    videoUrl: null,
    fallbackImageUrl: '/videos/nyaya-hero-reviewer-poster.jpg',
    caption: 'Packaged Commodity Compliance & Read-Only Insights',
  },
  consumer: {
    videoUrl: null,
    fallbackImageUrl: '/videos/nyaya-hero-reviewer-poster.jpg',
    caption: 'Consumer Compliance Assistant & Suspicious Product Reporting',
  },
};

const ROLE_SUBTITLE: Record<UserRole, string> = {
  inspector: 'Field inspection capture, local OCR & rule screening workspace',
  reviewer: 'Pending review queue, evidence audit & verification workspace',
  admin: 'Platform administration, legal rules governance & oversight',
  viewer: 'Authorized inspection records & compliance screening overview',
  consumer: 'Consumer label guidance & suspicious product reporting',
};

const STATUS_PILL_TEXT: Record<string, string> = {
  DRAFT: 'Draft',
  SUBMITTED: 'Submitted',
  IN_REVIEW: 'In Review',
  APPROVED: 'Approved',
  RETURNED: 'Returned',
  COMPLETED: 'Completed',
  REOPENED: 'Reopened',
  OPEN: 'Open',
};

export const DashboardPage: React.FC<Props> = ({ user, onNewScan, onOpenInspections, onOpenEvidence }) => {
  const navigate = useNavigate();
  const role: UserRole = user?.role || 'inspector';
  const canScan = role === 'inspector' || role === 'admin';
  const mediaCfg = ROLE_MEDIA[role];

  const [data, setData] = useState<DashboardOverviewResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [thumbs, setThumbs] = useState<Record<string, string>>({});
  const [showAllMissing, setShowAllMissing] = useState(false);
  const [weeklyWindow, setWeeklyWindow] = useState<4 | 8>(4);
  const [weeklyActivity, setWeeklyActivity] = useState<WeeklyInspectionActivityResponse | null>(null);
  const [switchingWeekly, setSwitchingWeekly] = useState(false);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await analyticsApi.getOverview();
      setData(res);
      if (weeklyWindow === 4) {
        setWeeklyActivity(res.weekly_activity || null);
      } else {
        const wRes = await analyticsApi.getWeeklyActivity(weeklyWindow);
        setWeeklyActivity(wRes);
      }

      // Load genuine thumbnails for recent inspections
      const token = getStoredToken();
      const nextThumbs: Record<string, string> = {};
      await Promise.all(
        res.recent_inspections.slice(0, 6).map(async (item) => {
          if (!item.first_image_id) return;
          try {
            const imgRes = await fetch(
              `/api/v1/inspections/${encodeURIComponent(item.scan_id)}/images/${encodeURIComponent(item.first_image_id)}/raw`,
              { headers: token ? { Authorization: `Bearer ${token}` } : {} },
            );
            if (imgRes.ok) {
              nextThumbs[item.scan_id] = URL.createObjectURL(await imgRes.blob());
            }
          } catch {
            // Keep placeholder on error
          }
        }),
      );
      setThumbs((prev) => {
        Object.values(prev).forEach((u) => URL.revokeObjectURL(u));
        return nextThumbs;
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load live dashboard analytics');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (role === 'reviewer') return;
    void load();
  }, [role]);

  useEffect(() => {
    return () => {
      Object.values(thumbs).forEach((u) => URL.revokeObjectURL(u));
    };
  }, [thumbs]);

  if (role === 'reviewer' && user) {
    return <ReviewerDashboardSection user={user} />;
  }

  const handleChangeWeeklyWindow = async (weeks: 4 | 8) => {
    setWeeklyWindow(weeks);
    setSwitchingWeekly(true);
    try {
      const res = await analyticsApi.getWeeklyActivity(weeks);
      setWeeklyActivity(res);
    } catch {
      // keep existing weekly snapshot on transient failure
    } finally {
      setSwitchingWeekly(false);
    }
  };

  const kpis = data?.kpis;
  const totalInsp = kpis?.total_inspections;
  const inReview = kpis?.in_review_inspections;
  const approved = kpis?.approved_inspections;
  const potentialIssues = kpis?.potential_issues;

  return (
    <div className="w-full nv-fade-in">
      {/* HERO SECTION: Shared Royal Navy Left + Dual-Layer Curved Semi-Circular Video Right */}
      <CurvedHeroSection
        subtitle="AI-powered packaged commodity inspection"
        tagline="Capture. Extract. Verify."
        features={[
          { icon: Camera, line1: 'Scan', line2: 'Package' },
          { icon: ScanText, line1: 'Extract', line2: 'Information' },
          { icon: Scale, line1: 'Verify', line2: 'Legal Rules' },
        ]}
        primaryAction={
          canScan
            ? { label: 'Start Inspection', onClick: onNewScan, icon: ArrowRight, iconAfter: true }
            : { label: 'Accessible Reports', to: '/reports', icon: ArrowRight, iconAfter: true }
        }
        secondaryAction={{
          label: 'View Inspections',
          onClick: () => (onOpenInspections ? onOpenInspections() : onNewScan()),
          icon: Layers,
        }}
        footerNote={ROLE_SUBTITLE[role]}
        videoUrl={mediaCfg.videoUrl}
        fallbackImageUrl={mediaCfg.fallbackImageUrl}
        mediaCaption={mediaCfg.caption}
      />

      {/* LOWER DASHBOARD WORKSPACE ON COOL WHITE (#F2F5F8) */}
      <div className="max-w-[1380px] mx-auto px-3 sm:px-6 pb-8 pt-4 sm:pt-5 relative z-30 space-y-5">
        {error && (
          <div className="bg-red-50 border border-red-200 text-red-800 rounded-xl px-4 py-3 flex items-center justify-between text-xs">
            <span>{error}</span>
            <button
              type="button"
              onClick={() => void load()}
              className="px-3 py-1 rounded bg-[#101D35] text-[#F2F5F8] font-semibold cursor-pointer"
            >
              Retry
            </button>
          </div>
        )}

        {/* SECTION 1 — INSPECTION OVERVIEW (4 Unique Cards, Equal Widths & Heights) */}
        {role === 'inspector' ? (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 items-stretch">
            {[
              {
                label: 'Total Inspections',
                value: loading ? '—' : totalInsp ?? 0,
                sub: 'All assigned commodity scans',
                icon: Package,
                accent: 'text-[#101D35]',
                to: '/inspections',
              },
              {
                label: 'In Review',
                value: loading ? '—' : inReview ?? 0,
                sub: 'Submitted & awaiting review',
                icon: FileSearch,
                accent: 'text-[#172B49]',
                to: '/inspections?status=IN_REVIEW',
              },
              {
                label: 'Approved',
                value: loading ? '—' : approved ?? 0,
                sub: 'Reviewer-confirmed inspections',
                icon: ShieldCheck,
                accent: 'text-emerald-700',
                to: '/inspections?status=APPROVED',
              },
              {
                label: 'Potential Issues',
                value: loading ? '—' : potentialIssues ?? 0,
                sub: 'Unique inspections with issue checks',
                icon: AlertTriangle,
                accent: (potentialIssues ?? 0) > 0 ? 'text-red-700' : 'text-[#172B49]',
                to: '/inspections?issue_type=POTENTIAL_ISSUE',
              },
            ].map((metric) => {
              const Icon = metric.icon;
              return (
                <button
                  key={metric.label}
                  type="button"
                  onClick={() => navigate(metric.to)}
                  className="bg-[#EAF3FC] hover:bg-[#DCEBFA]/80 border border-[#B9C9D9] rounded-2xl p-4 h-full flex flex-col justify-between gap-2 text-left transition cursor-pointer"
                >
                  <div className="flex items-center justify-between gap-2 w-full">
                    <span className="text-xs font-bold text-[#172B49]">{metric.label}</span>
                    <div className="w-9 h-9 rounded-xl bg-[#DCEBFA] border border-[#8DBBE8]/80 flex items-center justify-center shrink-0">
                      <Icon className={`w-4 h-4 ${metric.accent}`} />
                    </div>
                  </div>
                  <div className={`text-2xl font-extrabold leading-tight ${metric.accent}`}>{metric.value}</div>
                  <div className="text-[11px] text-[#172B49]/75">{metric.sub}</div>
                </button>
              );
            })}
          </div>
        ) : (
          <div className="bg-white/95 backdrop-blur rounded-2xl border border-[#B9C9D9]/85 shadow-md grid grid-cols-2 lg:grid-cols-4 divide-y lg:divide-y-0 lg:divide-x divide-[#B9C9D9]/60 overflow-hidden">
            {[
              {
                label: 'Total Inspections',
                value: loading ? '—' : totalInsp ?? 0,
                icon: Package,
                accent: 'text-[#172B49]',
                ring: 'border-[#8DBBE8]/60 bg-[#F2F5F8]',
                to: '/inspections',
              },
              {
                label: 'In Review',
                value: loading ? '—' : inReview ?? 0,
                icon: FileSearch,
                accent: 'text-[#172B49]',
                ring: 'border-[#8DBBE8]/60 bg-[#F2F5F8]',
                to: '/inspections?status=IN_REVIEW',
              },
              {
                label: 'Approved',
                value: loading ? '—' : approved ?? 0,
                icon: ShieldCheck,
                accent: 'text-[#172B49]',
                ring: 'border-[#8DBBE8]/60 bg-[#F2F5F8]',
                to: '/inspections?status=APPROVED',
              },
              {
                label: 'Potential Issues',
                value: loading ? '—' : potentialIssues ?? 0,
                icon: AlertTriangle,
                accent: (potentialIssues ?? 0) > 0 ? 'text-red-700' : 'text-[#172B49]',
                ring: 'border-[#8DBBE8]/60 bg-[#F2F5F8]',
                to: '/inspections?issue_type=POTENTIAL_ISSUE',
              },
            ].map((metric) => {
              const Icon = metric.icon;
              return (
                <button
                  key={metric.label}
                  type="button"
                  onClick={() => navigate(metric.to)}
                  className="px-4 sm:px-6 py-4 flex items-center gap-3.5 text-left hover:bg-[#EAF3FC]/75 transition cursor-pointer"
                >
                  <div className={`w-10 h-10 rounded-xl border flex items-center justify-center shrink-0 ${metric.ring}`}>
                    <Icon className={`w-5 h-5 ${metric.accent}`} />
                  </div>
                  <div>
                    <div className="text-xs font-semibold text-[#172B49]/80">{metric.label}</div>
                    <div className={`text-2xl font-extrabold leading-tight ${metric.accent}`}>{metric.value}</div>
                  </div>
                </button>
              );
            })}
          </div>
        )}

        {/* SECTION 2 — RECENT INSPECTIONS */}
        <div
          className={
            role === 'inspector'
              ? 'bg-[#EAF3FC] border border-[#B9C9D9] rounded-2xl overflow-hidden'
              : 'nv-card p-4 sm:p-5 space-y-3'
          }
        >
          <div
            className={
              role === 'inspector'
                ? 'bg-[#DCEBFA] px-4 py-3 border-b border-[#B9C9D9]/80 flex flex-wrap items-center justify-between gap-2'
                : 'flex flex-wrap items-center justify-between gap-2'
            }
          >
            <div className="flex items-center gap-2.5">
              <div className="w-8 h-8 rounded-lg bg-[#F2F5F8] border border-[#B9C9D9] flex items-center justify-center">
                <Clock className="w-4 h-4 text-[#172B49]" />
              </div>
              <div>
                <h2 className="text-sm font-bold text-[#101D35]">Recent Inspections</h2>
                <p className="text-[11px] text-[#172B49]/75">Latest commodity scans and current inspection status</p>
              </div>
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => void load()}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg border border-[#B9C9D9] bg-[#F2F5F8] hover:bg-white text-[11px] font-semibold text-[#101D35] cursor-pointer"
              >
                <RefreshCw className="w-3 h-3 text-[#172B49]" /> Refresh
              </button>
              <Link
                to="/inspections"
                className="inline-flex items-center gap-1 text-xs font-bold text-[#101D35] hover:text-[#172B49] hover:underline"
              >
                <span>View All</span>
                <ArrowRight className="w-3.5 h-3.5" />
              </Link>
            </div>
          </div>

          <div className={role === 'inspector' ? 'p-4 space-y-2.5' : 'space-y-2.5'}>
            {loading ? (
              <div className="h-20 rounded-xl bg-[#F2F5F8] animate-pulse border border-[#B9C9D9]/50" />
            ) : !data || data.recent_inspections.length === 0 ? (
              <div className="p-6 text-center text-xs text-slate-500 border border-dashed border-[#B9C9D9] rounded-xl bg-[#F2F5F8]/60">
                No inspections recorded yet.
              </div>
            ) : (
              data.recent_inspections.slice(0, 5).map((item) => {
                const thumbUrl = thumbs[item.scan_id];
                const statusLabel = STATUS_PILL_TEXT[item.inspection_status] || item.inspection_status;
                return (
                  <div
                    key={item.scan_id}
                    className="bg-[#F2F5F8]/85 hover:bg-white border border-[#B9C9D9]/85 rounded-xl px-3.5 sm:px-4 py-2.5 flex flex-wrap items-center justify-between gap-3 transition"
                  >
                    <div className="flex items-center gap-3 min-w-[200px]">
                      <button
                        type="button"
                        onClick={() => onOpenEvidence(item.scan_id)}
                        className="w-11 h-11 rounded-lg border border-[#B9C9D9] bg-white overflow-hidden shrink-0 flex items-center justify-center cursor-pointer"
                      >
                        {thumbUrl ? (
                          <img src={thumbUrl} alt={item.product_name} className="w-full h-full object-cover" />
                        ) : (
                          <Package className="w-4 h-4 text-slate-400" />
                        )}
                      </button>
                      <div>
                        <button
                          type="button"
                          onClick={() => onOpenEvidence(item.scan_id)}
                          className="text-sm font-bold text-[#101D35] hover:underline text-left cursor-pointer"
                        >
                          {item.product_name}
                        </button>
                        <div className="text-[11px] text-[#172B49]/70">{getCategoryLabel(item.category)}</div>
                      </div>
                    </div>

                    <div className="flex items-center gap-2 text-xs">
                      <span className="px-2.5 py-0.5 rounded-full bg-white border border-[#B9C9D9] font-mono font-semibold text-[#101D35] text-[11px]">
                        {item.inspection_id || item.scan_id}
                      </span>
                      {item.created_at && (
                        <span className="text-[11px] text-[#172B49]/75 font-medium">
                          {formatIstDate(item.created_at)}
                        </span>
                      )}
                    </div>

                    <div className="flex items-center gap-2 text-xs">
                      <span className="px-2.5 py-0.5 rounded-full bg-[#DCEBFA] border border-[#8DBBE8] font-bold text-[#101D35] text-[11px]">
                        {statusLabel}
                      </span>
                      {role !== 'inspector' && (
                        <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full bg-white border border-[#B9C9D9] text-[#101D35] font-semibold text-[11px]">
                          <ImageIcon className="w-3 h-3 text-[#172B49]" />
                          {item.image_count} Image{item.image_count === 1 ? '' : 's'}
                        </span>
                      )}
                    </div>

                    <button
                      type="button"
                      onClick={() => onOpenEvidence(item.scan_id)}
                      className="inline-flex items-center gap-1.5 px-4 py-1.5 rounded-full bg-[#101D35] hover:bg-[#172B49] text-[#F2F5F8] text-xs font-semibold cursor-pointer transition shrink-0"
                    >
                      <span>View Evidence</span>
                      <ArrowRight className="w-3.5 h-3.5 text-[#8DBBE8]" />
                    </button>
                  </div>
                );
              })
            )}
          </div>
        </div>

        {/* INSPECTOR SECTIONS 3, 4 & 5: Two-Column Action Area + Compact Compliance Trends */}
        {data && role === 'inspector' && (
          <div className="space-y-5">
            {/* Row C: Manual Review Queue (Left) + Declaration Issues (Right) */}
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-stretch">
              {/* SECTION 3 — MANUAL REVIEW QUEUE */}
              <div className="lg:col-span-6 min-w-0 bg-[#EAF3FC] border border-[#B9C9D9] rounded-2xl overflow-hidden flex flex-col">
                <div className="bg-[#DCEBFA] px-4 py-3 border-b border-[#B9C9D9]/80 flex items-center justify-between gap-2">
                  <div>
                    <h3 className="text-xs font-bold uppercase tracking-wider text-[#101D35]">
                      Manual Review Queue
                    </h3>
                    <p className="text-[11px] text-[#172B49]/80">Pending inspections awaiting action or review</p>
                  </div>
                  <span className="px-2.5 py-0.5 rounded-full bg-[#F2F5F8] border border-[#8DBBE8] text-[11px] font-bold text-[#101D35] shrink-0">
                    {(data.manual_review_queue || []).length} pending
                  </span>
                </div>
                <div className="divide-y divide-[#B9C9D9]/70 flex-1 text-xs">
                  {(data.manual_review_queue || []).length === 0 ? (
                    <div className="p-6 text-center text-[#172B49]/75">
                      No pending inspections currently in queue.
                    </div>
                  ) : (
                    (data.manual_review_queue || []).slice(0, 5).map((item) => (
                      <div
                        key={item.scan_id}
                        className="p-4 flex flex-wrap items-center justify-between gap-3 hover:bg-[#F2F5F8]/80 transition"
                      >
                        <div className="min-w-0 flex-1 space-y-1">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="font-bold text-[#101D35] truncate">{item.product_name}</span>
                            <span className="font-mono text-[11px] px-2 py-0.5 rounded-full bg-white border border-[#B9C9D9] text-[#172B49] font-semibold">
                              {item.inspection_id || item.scan_id}
                            </span>
                            <StatusBadge status={item.inspection_status} />
                          </div>
                          <div className="text-[11px] text-[#172B49]/80 flex flex-wrap items-center gap-x-2 gap-y-0.5">
                            <span>Reviewer: {item.reviewer_email || 'Not Assigned'}</span>
                            {item.workflow_explanation?.pending_action && (
                              <span>• {item.workflow_explanation.pending_action}</span>
                            )}
                          </div>
                        </div>
                        <button
                          type="button"
                          onClick={() => onOpenEvidence(item.scan_id)}
                          className="px-3.5 py-1.5 rounded-lg bg-[#101D35] hover:bg-[#172B49] text-[#F2F5F8] text-[11px] font-semibold shrink-0 cursor-pointer border-b-2 border-[#8DBBE8] transition"
                        >
                          Open
                        </button>
                      </div>
                    ))
                  )}
                </div>
              </div>

              {/* SECTION 4 — DECLARATION ISSUES */}
              <div className="lg:col-span-6 min-w-0 bg-[#EAF3FC] border border-[#B9C9D9] rounded-2xl overflow-hidden flex flex-col">
                <div className="bg-[#DCEBFA] px-4 py-3 border-b border-[#B9C9D9]/80 flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h3 className="text-xs font-bold uppercase tracking-wider text-[#101D35]">
                      Declaration Issues
                    </h3>
                    <p className="text-[11px] text-[#172B49]/80">
                      Missing, unreadable &amp; potential declaration issues
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="px-2.5 py-0.5 rounded-full bg-[#F2F5F8] border border-[#8DBBE8] text-[11px] font-bold text-[#101D35]">
                      {(data.missing_declaration_items || []).length} item
                      {(data.missing_declaration_items || []).length === 1 ? '' : 's'}
                    </span>
                    {(data.missing_declaration_items || []).length > 5 && (
                      <button
                        type="button"
                        onClick={() => setShowAllMissing((v) => !v)}
                        className="px-2.5 py-1 rounded-lg bg-[#F2F5F8] border border-[#B9C9D9] text-[11px] font-semibold text-[#101D35] hover:bg-white cursor-pointer"
                      >
                        {showAllMissing
                          ? 'Show Top 5'
                          : `View All (${(data.missing_declaration_items || []).length})`}
                      </button>
                    )}
                  </div>
                </div>

                <div className="divide-y divide-[#B9C9D9]/70 flex-1 text-xs">
                  {(data.missing_declaration_items || []).length === 0 ? (
                    <div className="p-6 text-center text-[#172B49]/75">
                      No missing, unreadable, or potential declaration issues flagged.
                    </div>
                  ) : (
                    (showAllMissing
                      ? data.missing_declaration_items || []
                      : (data.missing_declaration_items || []).slice(0, 5)
                    ).map((item, idx) => (
                      <div
                        key={`${item.scan_id}_${item.field_key}_${idx}`}
                        className="p-4 flex flex-wrap items-center justify-between gap-3 hover:bg-[#F2F5F8]/80 transition"
                      >
                        <div className="min-w-0 flex-1 space-y-1">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="font-bold text-[#101D35]">{item.declaration_name}</span>
                            <StatusBadge status={item.evidence_status} />
                          </div>
                          <div className="text-[11px] text-[#172B49]/85 flex flex-wrap items-center gap-x-2 gap-y-0.5">
                            <span className="font-medium">{item.product_name}</span>
                            <span>•</span>
                            <span className="font-mono">{item.inspection_id || item.scan_id}</span>
                          </div>
                          <div className="text-[11px] text-[#172B49]/70">{item.applicability_note}</div>
                        </div>
                        <button
                          type="button"
                          onClick={() => onOpenEvidence(item.scan_id)}
                          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#F2F5F8] hover:bg-white border border-[#8DBBE8] text-[#101D35] text-[11px] font-semibold shrink-0 cursor-pointer transition"
                        >
                          <span>View Evidence</span>
                          <ArrowRight className="w-3.5 h-3.5 text-[#172B49]" />
                        </button>
                      </div>
                    ))
                  )}
                </div>
              </div>
            </div>

            {/* SECTION 5 — 3D WEEKLY INSPECTION ACTIVITY (Replaces Compliance Trends for Field Inspector) */}
            <Suspense
              fallback={
                <div className="bg-[#101D35] border border-[#B9C9D9] rounded-2xl h-[410px] flex items-center justify-center text-xs text-[#8DBBE8]">
                  Initializing 3D Weekly Inspection Activity Visualization...
                </div>
              }
            >
              <WeeklyInspection3DChart
                activity={weeklyActivity || data.weekly_activity}
                loading={loading}
                windowWeeks={weeklyWindow}
                onChangeWindowWeeks={(w) => void handleChangeWeeklyWindow(w)}
                switchingWindow={switchingWeekly}
              />
            </Suspense>
          </div>
        )}

        {data && role !== 'inspector' && (
          <div className="space-y-4">
            {/* 5-Status Compliance Screening Breakdown */}
            <div className="nv-card grid grid-cols-2 sm:grid-cols-6 divide-y sm:divide-y-0 sm:divide-x divide-[#B9C9D9]/50 overflow-hidden">
              <div className="p-3.5">
                <div className="text-[10px] font-bold uppercase tracking-wider text-slate-500">Products Scanned</div>
                <div className="text-xl font-bold text-[#101D35] mt-0.5">{data.kpis.total_products_scanned}</div>
              </div>
              <div className="p-3.5">
                <div className="text-[10px] font-bold uppercase tracking-wider text-slate-500">Passed (PASS)</div>
                <div className="text-xl font-bold text-emerald-700 mt-0.5">{data.kpis.passed_checks}</div>
              </div>
              <div className="p-3.5">
                <div className="text-[10px] font-bold uppercase tracking-wider text-slate-500">Potential Issues</div>
                <div className="text-xl font-bold text-red-700 mt-0.5">{data.kpis.potential_issues}</div>
              </div>
              <div className="p-3.5">
                <div className="text-[10px] font-bold uppercase tracking-wider text-slate-500">Review Required</div>
                <div className="text-xl font-bold text-[#172B49] mt-0.5">{data.kpis.review_required}</div>
              </div>
              <div className="p-3.5">
                <div className="text-[10px] font-bold uppercase tracking-wider text-slate-500">Not Detected</div>
                <div className="text-xl font-bold text-[#101D35] mt-0.5">{data.kpis.not_detected_checks}</div>
              </div>
              <div className="p-3.5">
                <div className="text-[10px] font-bold uppercase tracking-wider text-slate-500">Not Applicable</div>
                <div className="text-xl font-bold text-slate-700 mt-0.5">{data.kpis.not_applicable_checks}</div>
              </div>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
              {/* Compliance Trends Chart */}
              <div className="lg:col-span-7 min-w-0 nv-card p-4 space-y-2.5">
                <h3 className="text-sm font-bold text-[#101D35]">Compliance Trends Over Time</h3>
                {data.compliance_trends.length === 0 ? (
                  <div className="h-52 flex items-center justify-center text-xs text-slate-500 border border-dashed border-[#B9C9D9] rounded-lg">
                    No trend records yet.
                  </div>
                ) : (
                  <div className="h-52">
                    <ResponsiveContainer width="100%" height="100%">
                      <AreaChart data={data.compliance_trends}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                        <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                        <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                        <Tooltip />
                        <Legend wrapperStyle={{ fontSize: 11 }} />
                        <Area type="monotone" dataKey="passed_checks" name="Passed" stroke="#15803D" fill="#15803D" fillOpacity={0.16} />
                        <Area type="monotone" dataKey="potential_issues" name="Potential Issues" stroke="#B91C1C" fill="#B91C1C" fillOpacity={0.16} />
                        <Area type="monotone" dataKey="review_required" name="Review Required" stroke="#172B49" fill="#8DBBE8" fillOpacity={0.32} />
                        <Area type="monotone" dataKey="not_detected_checks" name="Not Detected" stroke="#64748B" fill="#B9C9D9" fillOpacity={0.28} />
                      </AreaChart>
                    </ResponsiveContainer>
                  </div>
                )}
              </div>

              {/* Manual Review Queue + Role Quick Panel */}
              <div className="lg:col-span-5 min-w-0 space-y-4">
                <div className="nv-card overflow-hidden">
                  <div className="bg-[#101D35] text-[#F2F5F8] px-4 py-2.5 flex items-center justify-between">
                    <h3 className="text-xs font-bold uppercase tracking-wider">
                      {role === 'reviewer' ? 'Assigned & Pending Reviewer Queue' : 'Manual Review Queue'}
                    </h3>
                    <span className="text-xs text-[#8DBBE8] font-semibold">
                      {(data.manual_review_queue || []).length} pending
                    </span>
                  </div>
                  <div className="divide-y divide-[#B9C9D9]/50 text-xs">
                    {(data.manual_review_queue || []).length === 0 ? (
                      <div className="p-4 text-center text-slate-500">No items awaiting manual verification.</div>
                    ) : (
                      (data.manual_review_queue || []).slice(0, 4).map((item) => (
                        <div key={item.scan_id} className="px-4 py-2.5 flex items-center justify-between gap-2 hover:bg-[#F2F5F8]">
                          <div className="min-w-0">
                            <div className="font-mono font-bold text-[#101D35] truncate">
                              {item.inspection_id || item.scan_id} • <span className="font-sans">{item.product_name}</span>
                            </div>
                            <div className="text-[11px] text-slate-500">
                              {item.inspection_status} • {item.reviewer_email || 'REVIEWER NOT ASSIGNED'}
                            </div>
                          </div>
                          <button
                            type="button"
                            onClick={() => onOpenEvidence(item.scan_id)}
                            className="px-2.5 py-1 rounded-lg bg-[#101D35] text-[#F2F5F8] text-[11px] font-semibold shrink-0 cursor-pointer border-b-2 border-[#8DBBE8]"
                          >
                            Open
                          </button>
                        </div>
                      ))
                    )}
                  </div>
                </div>

                {/* Role-specific quick access / Missing Declarations */}
                <div className="nv-card p-4 space-y-2">
                  <div className="flex items-center justify-between">
                    <h3 className="text-xs font-bold text-[#101D35] uppercase tracking-wider">
                      {role === 'admin'
                        ? 'Admin System & Rules Access'
                        : role === 'viewer'
                        ? 'Authorized Read-Only Access'
                        : 'Missing / Unreadable Declarations'}
                    </h3>
                    {role === 'admin' && (
                      <Link to="/admin" className="text-[11px] font-bold text-[#172B49] underline">
                        Open Admin →
                      </Link>
                    )}
                  </div>
                  {data.most_common_missing_declarations.length === 0 ? (
                    <div className="text-xs text-slate-500 py-4 text-center border border-dashed border-[#B9C9D9] rounded-lg">
                      No missing declarations recorded.
                    </div>
                  ) : (
                    <div className="h-36">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={data.most_common_missing_declarations.slice(0, 5)} layout="vertical" margin={{ left: 6 }}>
                          <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                          <XAxis type="number" allowDecimals={false} tick={{ fontSize: 10 }} />
                          <YAxis dataKey="label" type="category" width={125} tick={{ fontSize: 10 }} />
                          <Tooltip />
                          <Bar dataKey="count" name="Count" fill="#101D35" radius={[0, 4, 4, 0]} />
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  )}
                </div>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
