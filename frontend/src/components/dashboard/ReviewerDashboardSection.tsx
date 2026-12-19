import React, { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  ArrowRight,
  CheckCircle2,
  Clock,
  Eye,
  FileCheck2,
  History,
  Layers,
  Package,
  RefreshCw,
  RotateCcw,
  Scale,
} from 'lucide-react';
import { analyticsApi } from '../../api/analyticsAndProductsApi';
import { inspectionsApi } from '../../api/inspectionsApi';
import { CurvedHeroSection } from './CurvedHeroSection';
import { ErrorBanner, LoadingCard, StatusBadge } from '../ui/DesignPrimitives';
import type { ReviewerOverviewResponse } from '../../types/analytics';
import type { UserPublic } from '../../types/rule';
import { formatIstDate, formatIstDateTime } from '../../utils/dateTime';

interface Props {
  user: UserPublic;
}

export const ReviewerDashboardSection: React.FC<Props> = ({ user }) => {
  const navigate = useNavigate();
  const [data, setData] = useState<ReviewerOverviewResponse | null>(null);
  const [thumbs, setThumbs] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await analyticsApi.getReviewerOverview();
      setData(res);
      const nextThumbs: Record<string, string> = {};
      await Promise.all(
        res.my_pending_reviews.slice(0, 8).map(async (it) => {
          if (it.first_image_id) {
            try {
              nextThumbs[it.scan_id] = await inspectionsApi.fetchImageBlobUrl(
                it.scan_id,
                it.first_image_id,
                'raw',
              );
            } catch {
              // skip missing thumbnail
            }
          }
        }),
      );
      setThumbs(nextThumbs);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load Reviewer Dashboard metrics.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
  }, []);

  useEffect(() => {
    return () => {
      Object.values(thumbs).forEach((u) => URL.revokeObjectURL(u));
    };
  }, [thumbs]);

  const kpis = data?.kpis;
  const actorEmail = user.email.trim().toLowerCase();

  return (
    <div className="w-full nv-fade-in">
      {/* A. Hero Section matching Inspector Hero layout & semi-circular dual-layer video mask */}
      <CurvedHeroSection
        eyebrow="Reviewer Workspace"
        subtitle="Independent Legal Metrology label verification"
        tagline="Examine. Verify. Decide."
        features={[
          { icon: Eye, line1: 'Examine', line2: 'Evidence' },
          { icon: FileCheck2, line1: 'Verify', line2: 'Declarations' },
          { icon: Scale, line1: 'Record', line2: 'Decision' },
        ]}
        primaryAction={{
          label: 'Open Review Queue',
          to: '/review-queue',
          icon: ArrowRight,
          iconAfter: true,
        }}
        secondaryAction={{
          label: 'Review History',
          to: '/review-history',
          icon: History,
        }}
        footerNote="Pending review queue, evidence audit & verification workspace"
        videoUrl="/videos/nyaya-hero-reviewer.mp4"
        fallbackImageUrl="/videos/nyaya-hero-reviewer-poster.jpg"
        mediaCaption="Independent Packaging Label & Evidence Review Workflow"
      />

      {/* Lower Compact Reviewer Content on Cool White (#F2F5F8) */}
      <div className="max-w-[1380px] mx-auto px-3 sm:px-6 pb-8 pt-4 sm:pt-5 relative z-30 space-y-5">
        {error && <ErrorBanner message={error} onRetry={() => void load()} />}

        {loading && !data ? (
          <LoadingCard message="Loading review overview and assigned queue from MongoDB..." />
        ) : (
          <>
            {/* B. Review Overview — 4 Essential Metrics Matching Inspector Overview Grid */}
            <section aria-label="Review Overview">
              <div className="flex items-center justify-between mb-2.5">
                <h2 className="text-xs font-extrabold uppercase tracking-wider text-[#101D35]">
                  Review Overview
                </h2>
                <button
                  type="button"
                  onClick={() => void load()}
                  className="inline-flex items-center gap-1.5 px-3 py-1 rounded-lg border border-[#B9C9D9] bg-[#F2F5F8] hover:bg-white text-[11px] font-semibold text-[#101D35] cursor-pointer"
                >
                  <RefreshCw className={`w-3 h-3 ${loading ? 'animate-spin' : ''}`} /> Refresh
                </button>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 items-stretch">
                {[
                  {
                    label: 'Pending Review',
                    value: kpis?.pending_review ?? 0,
                    sub: 'Awaiting independent verification',
                    icon: Clock,
                    tone: 'text-[#172B49]',
                    to: '/review-queue',
                  },
                  {
                    label: 'In Progress',
                    value: kpis?.in_progress ?? 0,
                    sub: 'Active cases assigned to me',
                    icon: Eye,
                    tone: 'text-sky-800',
                    to: '/review-queue?scope=assigned',
                  },
                  {
                    label: 'Returned for Correction',
                    value: kpis?.returned_for_correction ?? 0,
                    sub: 'Awaiting Inspector updates',
                    icon: RotateCcw,
                    tone:
                      (kpis?.returned_for_correction ?? 0) > 0
                        ? 'text-amber-800'
                        : 'text-[#172B49]',
                    to: '/review-history?decision=RETURNED',
                  },
                  {
                    label: 'Approved by Me',
                    value: kpis?.approved_by_me ?? 0,
                    sub: 'Workflow-approved decisions',
                    icon: CheckCircle2,
                    tone: 'text-emerald-700',
                    to: '/review-history?decision=APPROVED',
                  },
                ].map((card) => {
                  const Icon = card.icon;
                  return (
                    <button
                      key={card.label}
                      type="button"
                      onClick={() => navigate(card.to)}
                      className="bg-[#EAF3FC] hover:bg-[#DCEBFA]/85 border border-[#B9C9D9] rounded-2xl p-4 h-full flex flex-col justify-between gap-2 text-left transition cursor-pointer"
                    >
                      <div className="flex items-center justify-between gap-2 w-full">
                        <span className="text-xs font-bold text-[#172B49]">{card.label}</span>
                        <div className="w-9 h-9 rounded-xl bg-[#DCEBFA] border border-[#8DBBE8]/80 flex items-center justify-center shrink-0">
                          <Icon className={`w-4 h-4 ${card.tone}`} />
                        </div>
                      </div>
                      <div className={`text-2xl font-extrabold leading-tight ${card.tone}`}>
                        {card.value}
                      </div>
                      <div className="text-[11px] text-[#172B49]/75">{card.sub}</div>
                    </button>
                  );
                })}
              </div>
            </section>

            {/* C. Pending Reviews — Main Compact Working Table */}
            <section
              className="bg-[#EAF3FC] border border-[#B9C9D9] rounded-2xl overflow-hidden"
              aria-label="Pending Reviews"
            >
              <div className="bg-[#DCEBFA] px-4 py-3 border-b border-[#B9C9D9]/80 flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-sm font-bold text-[#101D35]">Pending Reviews</h2>
                  <p className="text-[11px] text-[#172B49]/75">
                    Assigned and claimable inspections awaiting verification
                  </p>
                </div>
                <Link
                  to="/review-queue"
                  className="inline-flex items-center gap-1 text-xs font-bold text-[#101D35] hover:underline whitespace-nowrap"
                >
                  <span>View Full Queue</span>
                  <ArrowRight className="w-3.5 h-3.5" />
                </Link>
              </div>

              {(data?.my_pending_reviews.length ?? 0) === 0 ? (
                <div className="p-6 text-center text-xs text-[#172B49]/70 bg-white/75">
                  No pending inspections require verification right now.
                </div>
              ) : (
                <>
                  {/* Desktop / Tablet Compact Table */}
                  <div className="hidden md:block overflow-x-auto bg-white">
                    <table className="w-full text-xs">
                      <thead>
                        <tr className="bg-[#F2F5F8] border-b border-[#B9C9D9] text-[#101D35] text-left">
                          <th className="py-2.5 px-3 font-bold">Inspection ID</th>
                          <th className="py-2.5 px-3 font-bold">Product</th>
                          <th className="py-2.5 px-3 font-bold">Inspector</th>
                          <th className="py-2.5 px-3 font-bold">Submitted</th>
                          <th className="py-2.5 px-3 font-bold">Assignment</th>
                          <th className="py-2.5 px-3 font-bold">Workflow Status</th>
                          <th className="py-2.5 px-3 font-bold text-right">Action</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#B9C9D9]/50">
                        {data?.my_pending_reviews.map((item) => {
                          const assignedMe =
                            (item.assigned_reviewer_email || '').trim().toLowerCase() === actorEmail;
                          const isSelfCreated =
                            (item.created_by || '').trim().toLowerCase() === actorEmail;
                          return (
                            <tr key={item.scan_id} className="hover:bg-[#F2F5F8]/80 transition">
                              <td className="py-2.5 px-3 font-mono font-bold text-[#101D35] whitespace-nowrap">
                                {item.inspection_id || item.scan_id}
                              </td>
                              <td className="py-2.5 px-3">
                                <div className="flex items-center gap-2.5 min-w-[170px]">
                                  <div className="w-9 h-9 rounded-lg border border-[#B9C9D9] bg-slate-50 overflow-hidden flex items-center justify-center shrink-0">
                                    {thumbs[item.scan_id] ? (
                                      <img
                                        src={thumbs[item.scan_id]}
                                        alt={item.product_name}
                                        className="w-full h-full object-cover"
                                      />
                                    ) : (
                                      <Package className="w-4 h-4 text-slate-400" />
                                    )}
                                  </div>
                                  <div className="min-w-0">
                                    <div className="font-bold text-[#101D35] truncate max-w-[210px]">
                                      {item.product_name}
                                    </div>
                                    {item.submission_mode === 'batch' && (
                                      <span className="inline-flex items-center gap-1 px-1.5 py-0.2 rounded bg-[#DCEBFA] border border-[#8DBBE8] font-mono text-[10px] font-bold text-[#101D35]">
                                        <Layers className="w-2.5 h-2.5" />
                                        Batch{item.batch_position ? ` #${item.batch_position}` : ''}
                                      </span>
                                    )}
                                  </div>
                                </div>
                              </td>
                              <td className="py-2.5 px-3 whitespace-nowrap">
                                <div className="font-semibold text-[#101D35]">
                                  {item.inspector_name || item.inspector_email || item.created_by}
                                </div>
                                <div className="text-[10px] text-[#172B49]/70 font-mono">
                                  {item.inspector_email || item.created_by}
                                </div>
                              </td>
                              <td className="py-2.5 px-3 whitespace-nowrap text-[#172B49]">
                                {formatIstDate(item.updated_at || item.created_at)}
                              </td>
                              <td className="py-2.5 px-3 whitespace-nowrap">
                                {isSelfCreated ? (
                                  <span className="px-2 py-0.5 rounded bg-red-50 border border-red-200 text-red-800 text-[10px] font-bold">
                                    Self-Created (Blocked)
                                  </span>
                                ) : assignedMe ? (
                                  <span className="px-2 py-0.5 rounded bg-[#EAF3FC] border border-[#8DBBE8] text-[#101D35] text-[10px] font-bold">
                                    Assigned to Me
                                  </span>
                                ) : (
                                  <span className="px-2 py-0.5 rounded bg-slate-100 border border-slate-300 text-slate-700 text-[10px] font-semibold">
                                    Unassigned Pool
                                  </span>
                                )}
                              </td>
                              <td className="py-2.5 px-3 whitespace-nowrap">
                                <StatusBadge status={item.inspection_status} />
                              </td>
                              <td className="py-2.5 px-3 text-right whitespace-nowrap">
                                <button
                                  type="button"
                                  onClick={() =>
                                    navigate(`/inspections/${encodeURIComponent(item.scan_id)}/evidence`)
                                  }
                                  className="nv-btn-navy inline-flex items-center gap-1 px-3 py-1.5 rounded-lg text-[11px] font-bold cursor-pointer"
                                >
                                  <Eye className="w-3.5 h-3.5 text-[#8DBBE8]" /> Open Review
                                </button>
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>

                  {/* Mobile Responsive Cards (< md) preventing horizontal overflow */}
                  <div className="md:hidden divide-y divide-[#B9C9D9]/60 bg-white">
                    {data?.my_pending_reviews.map((item) => {
                      const assignedMe =
                        (item.assigned_reviewer_email || '').trim().toLowerCase() === actorEmail;
                      const isSelfCreated =
                        (item.created_by || '').trim().toLowerCase() === actorEmail;
                      return (
                        <div key={item.scan_id} className="p-3.5 space-y-2.5 text-xs">
                          <div className="flex items-start justify-between gap-2">
                            <div className="flex items-center gap-2.5 min-w-0">
                              <div className="w-10 h-10 rounded-lg border border-[#B9C9D9] bg-slate-50 overflow-hidden flex items-center justify-center shrink-0">
                                {thumbs[item.scan_id] ? (
                                  <img
                                    src={thumbs[item.scan_id]}
                                    alt={item.product_name}
                                    className="w-full h-full object-cover"
                                  />
                                ) : (
                                  <Package className="w-4 h-4 text-slate-400" />
                                )}
                              </div>
                              <div className="min-w-0">
                                <div className="font-bold text-[#101D35] truncate">{item.product_name}</div>
                                <div className="font-mono text-[11px] text-[#172B49]/80 truncate">
                                  {item.inspection_id || item.scan_id}
                                </div>
                              </div>
                            </div>
                            <StatusBadge status={item.inspection_status} />
                          </div>
                          <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-[#172B49]/80">
                            <span>
                              {item.inspector_name || item.inspector_email || item.created_by} •{' '}
                              {formatIstDate(item.updated_at || item.created_at)}
                            </span>
                            {isSelfCreated ? (
                              <span className="px-2 py-0.5 rounded bg-red-50 border border-red-200 text-red-800 text-[10px] font-bold">
                                Self-Created
                              </span>
                            ) : assignedMe ? (
                              <span className="px-2 py-0.5 rounded bg-[#EAF3FC] border border-[#8DBBE8] text-[#101D35] text-[10px] font-bold">
                                Assigned to Me
                              </span>
                            ) : (
                              <span className="px-2 py-0.5 rounded bg-slate-100 border border-slate-300 text-slate-700 text-[10px] font-semibold">
                                Unassigned Pool
                              </span>
                            )}
                          </div>
                          <button
                            type="button"
                            onClick={() =>
                              navigate(`/inspections/${encodeURIComponent(item.scan_id)}/evidence`)
                            }
                            className="w-full nv-btn-navy inline-flex items-center justify-center gap-1.5 px-3 py-2 rounded-lg text-xs font-bold cursor-pointer"
                          >
                            <Eye className="w-3.5 h-3.5 text-[#8DBBE8]" /> Open Review
                          </button>
                        </div>
                      );
                    })}
                  </div>
                </>
              )}
            </section>

            {/* D. Recently Reviewed — Compact Persisted Decision List */}
            <section
              className="bg-[#EAF3FC] border border-[#B9C9D9] rounded-2xl overflow-hidden"
              aria-label="Recently Reviewed"
            >
              <div className="bg-[#DCEBFA] px-4 py-3 border-b border-[#B9C9D9]/80 flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-sm font-bold text-[#101D35]">Recently Reviewed</h2>
                  <p className="text-[11px] text-[#172B49]/75">
                    Latest workflow approval and return decisions recorded by {user.email}
                  </p>
                </div>
                <Link
                  to="/review-history"
                  className="inline-flex items-center gap-1 text-xs font-bold text-[#101D35] hover:underline whitespace-nowrap"
                >
                  <span>Full History</span>
                  <ArrowRight className="w-3.5 h-3.5" />
                </Link>
              </div>

              {(data?.recently_reviewed.length ?? 0) === 0 ? (
                <div className="p-5 text-center text-xs text-[#172B49]/75 bg-white">
                  No decisions recorded by your account yet. Open an inspection from Review Queue to record your first workflow decision.
                </div>
              ) : (
                <div className="divide-y divide-[#B9C9D9]/50 bg-white">
                  {data?.recently_reviewed.slice(0, 5).map((dec, idx) => (
                    <div
                      key={`${dec.scan_id}-${dec.decision_date}-${idx}`}
                      className="px-4 py-3 flex flex-col sm:flex-row sm:items-center justify-between gap-2.5 text-xs hover:bg-[#F2F5F8]/70 transition"
                    >
                      <div className="min-w-0 space-y-0.5">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className="font-bold text-[#101D35]">{dec.product_name}</span>
                          <span className="font-mono text-[11px] text-[#172B49]/80">
                            {dec.inspection_id}
                          </span>
                          {dec.batch_id && (
                            <span className="px-1.5 py-0.2 rounded bg-[#EAF3FC] border border-[#8DBBE8] font-mono text-[10px] font-bold text-[#101D35]">
                              Batch{dec.batch_position ? ` #${dec.batch_position}` : ''}
                            </span>
                          )}
                        </div>
                        <div className="text-[11px] text-[#172B49]/75">
                          Decision date: {formatIstDateTime(dec.decision_date)}
                        </div>
                      </div>
                      <div className="flex items-center gap-2.5 shrink-0">
                        <StatusBadge status={dec.decision} />
                        <button
                          type="button"
                          onClick={() =>
                            navigate(`/inspections/${encodeURIComponent(dec.scan_id)}/evidence`)
                          }
                          className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-[#F2F5F8] hover:bg-[#EAF3FC] border border-[#B9C9D9] text-[#101D35] text-[11px] font-semibold cursor-pointer transition"
                        >
                          View Details
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </section>
          </>
        )}
      </div>
    </div>
  );
};
