import React, { useCallback, useEffect, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import {
  ChevronLeft,
  ChevronRight,
  ClipboardCheck,
  Eye,
  Layers,
  Package,
  RefreshCw,
  Search,
  UserCheck,
} from 'lucide-react';
import { inspectionsApi } from '../api/inspectionsApi';
import { EmptyState, ErrorBanner, LoadingCard, PageHeader, StatusBadge } from '../components/ui/DesignPrimitives';
import { useToast } from '../context/ToastContext';
import type { InspectionListItem } from '../types/inspection';
import type { UserPublic } from '../types/rule';
import { ACTIVE_FOOD_CATEGORIES, getCategoryLabel } from '../utils/categories';
import { formatIstDateTime } from '../utils/dateTime';

interface Props {
  user: UserPublic;
}

export const ReviewQueuePage: React.FC<Props> = ({ user }) => {
  const navigate = useNavigate();
  const toast = useToast();
  const [searchParams, setSearchParams] = useSearchParams();

  const [items, setItems] = useState<InspectionListItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);

  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState(() => {
    const st = (searchParams.get('status') || '').toUpperCase();
    if (st === 'SUBMITTED' || st === 'PENDING') return 'PENDING';
    return st === 'IN_REVIEW' ? 'IN_REVIEW' : '';
  });
  const [scope, setScope] = useState<'assigned' | 'all'>(() => {
    const s = searchParams.get('scope');
    return s === 'assigned' ? 'assigned' : 'all';
  });
  const [category, setCategory] = useState('');
  const [categories, setCategories] = useState<{ value: string; label: string }[]>([...ACTIVE_FOOD_CATEGORIES]);

  const [thumbs, setThumbs] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(true);
  const [claimingId, setClaimingId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const actorEmail = user.email.trim().toLowerCase();

  useEffect(() => {
    inspectionsApi
      .categories()
      .then((list) => {
        if (Array.isArray(list) && list.length > 0) setCategories(list);
      })
      .catch(() => {
        // fallback baseline stays
      });
  }, []);

  useEffect(() => {
    const qRaw = (searchParams.get('status') || '').toUpperCase();
    const qStatus = qRaw === 'SUBMITTED' || qRaw === 'PENDING' ? 'PENDING' : qRaw === 'IN_REVIEW' ? 'IN_REVIEW' : '';
    const qScope = searchParams.get('scope');
    if (qStatus !== statusFilter) {
      setStatusFilter(qStatus);
      setPage(1);
    }
    if (qScope === 'assigned' || qScope === 'all') {
      if (qScope !== scope) {
        setScope(qScope);
        setPage(1);
      }
    } else if (!qScope && scope !== 'all') {
      setScope('all');
      setPage(1);
    }
  }, [searchParams]); // eslint-disable-line react-hooks/exhaustive-deps

  const hasActiveFilters = Boolean(search.trim() || statusFilter || category || scope !== 'all');

  const handleClearFilters = () => {
    setSearch('');
    setStatusFilter('');
    setCategory('');
    setScope('all');
    setPage(1);
    setError(null);
    setSearchParams({}, { replace: true });
  };

  const loadQueue = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await inspectionsApi.manage({
        search: search.trim() || undefined,
        category: category || undefined,
        inspection_status: statusFilter || 'ACTIVE',
        reviewer_scope: scope,
        date_field: 'submitted_at',
        sort_by: 'submitted_at',
        sort_dir: 'desc',
        page,
        page_size: 10,
      });
      setItems(res.items);
      setTotal(res.total);
      setTotalPages(res.total_pages);

      const nextThumbs: Record<string, string> = {};
      await Promise.all(
        res.items.map(async (it) => {
          if (it.first_image_id) {
            try {
              nextThumbs[it.scan_id] = await inspectionsApi.fetchImageBlobUrl(
                it.scan_id,
                it.first_image_id,
                'raw',
              );
            } catch {
              // skip
            }
          }
        }),
      );
      setThumbs(nextThumbs);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load Reviewer Queue.');
    } finally {
      setLoading(false);
    }
  }, [search, category, statusFilter, scope, page]);

  useEffect(() => {
    void loadQueue();
  }, [loadQueue]);

  useEffect(() => {
    return () => {
      Object.values(thumbs).forEach((u) => URL.revokeObjectURL(u));
    };
  }, [thumbs]);

  const handleClaim = async (scanId: string) => {
    setClaimingId(scanId);
    setError(null);
    try {
      await inspectionsApi.claimForReview(scanId);
      toast.success('Inspection claimed and assigned to you.', { dedupKey: `claim-${scanId}` });
      await loadQueue();
    } catch (err) {
      const m = err instanceof Error ? err.message : 'Failed to claim inspection for review.';
      setError(m);
      toast.error(m);
      await loadQueue();
    } finally {
      setClaimingId(null);
    }
  };

  return (
    <div className="space-y-4 nv-fade-in">
      <PageHeader
        icon={<ClipboardCheck className="w-5 h-5" />}
        title="Review Queue"
        subtitle="Verify inspections assigned to you or claim unassigned submissions. Records assigned to other reviewers are strictly restricted."
        breadcrumbs={[{ label: 'Reviewer Dashboard', to: '/' }, { label: 'Review Queue' }]}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            {([
              { id: 'assigned', label: 'Assigned to Me' },
              { id: 'all', label: 'All Accessible' },
            ] as const).map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => {
                  setScope(tab.id);
                  setPage(1);
                  const next = new URLSearchParams(searchParams);
                  next.set('scope', tab.id);
                  setSearchParams(next, { replace: true });
                }}
                className={`px-3 py-1.5 rounded-lg text-xs font-bold cursor-pointer transition ${
                  scope === tab.id ? 'nv-tab-active' : 'nv-tab-idle'
                }`}
              >
                {tab.label}
              </button>
            ))}
            <button
              type="button"
              onClick={() => void loadQueue()}
              className="nv-btn-secondary inline-flex items-center gap-1 px-3 py-1.5 rounded-lg text-xs font-semibold cursor-pointer"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} /> Refresh
            </button>
          </div>
        }
      />

      {/* Search & Filters */}
      <div className="nv-card p-3.5 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2.5 text-xs">
        <div className="relative lg:col-span-2">
          <Search className="w-3.5 h-3.5 text-[#172B49]/50 absolute left-3 top-2.5" />
          <input
            aria-label="Search Review Queue by Inspection ID, Product Name, or Inspector"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
            placeholder="Search Inspection ID, Product Name, or Inspector..."
            className="nv-input w-full pl-8 pr-3 py-2 text-xs"
          />
        </div>

        <select
          aria-label="Filter queue by workflow status"
          value={statusFilter}
          onChange={(e) => {
            const val = e.target.value;
            setStatusFilter(val);
            setPage(1);
            const next = new URLSearchParams(searchParams);
            if (val) next.set('status', val);
            else next.delete('status');
            setSearchParams(next, { replace: true });
          }}
          className="nv-select px-3 py-2 text-xs"
        >
          <option value="">All Active Statuses</option>
          <option value="PENDING">Pending</option>
          <option value="IN_REVIEW">In Review</option>
        </select>

        <select
          aria-label="Filter queue by category"
          value={category}
          onChange={(e) => {
            setCategory(e.target.value);
            setPage(1);
          }}
          className="nv-select px-3 py-2 text-xs"
        >
          <option value="">All Categories</option>
          {categories.map((cat) => (
            <option key={cat.value} value={cat.value}>
              {cat.label}
            </option>
          ))}
        </select>

        {hasActiveFilters && (
          <div className="sm:col-span-2 lg:col-span-4 flex justify-end">
            <button
              type="button"
              onClick={handleClearFilters}
              className="nv-btn-secondary px-3 py-1.5 rounded-lg text-[11px] font-semibold whitespace-nowrap cursor-pointer"
            >
              Clear Filters
            </button>
          </div>
        )}
      </div>

      {error && <ErrorBanner message={error} onRetry={() => void loadQueue()} />}

      {loading ? (
        <LoadingCard message="Loading Reviewer Queue from MongoDB..." />
      ) : items.length === 0 ? (
        <EmptyState
          icon={<ClipboardCheck className="w-5 h-5" />}
          title="No matching inspections in Review Queue"
          description="Try clearing search filters or check Review History for completed decisions."
        />
      ) : (
        <>
          <div className="nv-card overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="nv-panel-header text-left">
                  <th className="py-2.5 px-3 font-bold">Product</th>
                  <th className="py-2.5 px-3 font-bold">Inspection ID</th>
                  <th className="py-2.5 px-3 font-bold">Inspector</th>
                  <th className="py-2.5 px-3 font-bold">Submitted</th>
                  <th className="py-2.5 px-3 font-bold">Declarations / Review Items</th>
                  <th className="py-2.5 px-3 font-bold">Assignment</th>
                  <th className="py-2.5 px-3 font-bold">Status</th>
                  <th className="py-2.5 px-3 font-bold text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#B9C9D9]/55">
                {items.map((item) => {
                  const assignedRev = (item.assigned_reviewer_email || '').trim().toLowerCase();
                  const assignedMe = assignedRev === actorEmail;
                  const isSelfCreated = (item.created_by || '').trim().toLowerCase() === actorEmail;
                  const declCount = item.total_declarations ?? 0;

                  return (
                    <tr key={item.scan_id} className="hover:bg-[#F2F5F8]/75 transition">
                      <td className="py-2.5 px-3">
                        <div className="flex items-center gap-2.5 min-w-[200px]">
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
                            <button
                              type="button"
                              onClick={() =>
                                navigate(`/inspections/${encodeURIComponent(item.scan_id)}/evidence`)
                              }
                              className="font-bold text-[#101D35] hover:underline text-left cursor-pointer block truncate max-w-[210px]"
                            >
                              {item.product_name}
                            </button>
                            <div className="text-[11px] text-[#172B49]/70">{getCategoryLabel(item.category)}</div>
                            {item.submission_mode === 'batch' && (
                              <span className="inline-flex items-center gap-1 mt-0.5 px-1.5 py-0.2 rounded bg-[#DCEBFA] border border-[#8DBBE8] font-mono text-[10px] font-bold text-[#101D35]">
                                <Layers className="w-2.5 h-2.5" />
                                Batch{item.batch_position ? ` #${item.batch_position}` : ''}
                                {item.batch_id ? ` • ${item.batch_id}` : ''}
                              </span>
                            )}
                          </div>
                        </div>
                      </td>
                      <td className="py-2.5 px-3 font-mono whitespace-nowrap">
                        <div className="font-bold text-[#101D35]">{item.inspection_id || item.scan_id}</div>
                        <div className="text-[10px] text-[#172B49]/65">{item.scan_id}</div>
                      </td>
                      <td className="py-2.5 px-3 whitespace-nowrap">
                        <div className="font-semibold text-[#101D35]">
                          {item.inspector_name || item.inspector_email || item.created_by}
                        </div>
                        <div className="text-[10px] text-[#172B49]/65 font-mono">
                          {item.inspector_email || item.created_by}
                        </div>
                      </td>
                      <td className="py-2.5 px-3 whitespace-nowrap text-[#172B49]">
                        {formatIstDateTime(item.workflow_explanation?.submitted_or_evaluated_at || item.created_at)}
                      </td>
                      <td className="py-2.5 px-3 whitespace-nowrap">
                        <div>
                          <strong>{declCount}</strong> declarations •{' '}
                          <strong className={item.review_required_count > 0 ? 'text-amber-800' : 'text-[#101D35]'}>
                            {item.review_required_count}
                          </strong>{' '}
                          review req.
                        </div>
                        <div className="text-[10px] font-mono text-[#172B49]/70">
                          {item.verified_count}P / {item.potential_issue_count}I / {item.not_detected_count ?? 0}ND
                        </div>
                      </td>
                      <td className="py-2.5 px-3 whitespace-nowrap">
                        {isSelfCreated ? (
                          <span className="px-2 py-0.5 rounded bg-red-50 border border-red-200 text-red-800 text-[10px] font-bold">
                            Self-Created
                          </span>
                        ) : ['APPROVED', 'COMPLETED'].includes(item.inspection_status) ? (
                          <span className="px-2 py-0.5 rounded bg-emerald-50 border border-emerald-200 text-emerald-800 text-[10px] font-bold">
                            Completed / Historical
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
                        <div className="inline-flex items-center gap-1.5">
                          {!assignedRev &&
                            !isSelfCreated &&
                            ['SUBMITTED', 'IN_REVIEW', 'REOPENED'].includes(item.inspection_status) && (
                              <button
                                type="button"
                                disabled={claimingId === item.scan_id}
                                onClick={() => void handleClaim(item.scan_id)}
                                className="nv-btn-secondary inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-[11px] font-semibold cursor-pointer disabled:opacity-50"
                              >
                                <UserCheck className="w-3.5 h-3.5 text-[#172B49]" />
                                {claimingId === item.scan_id ? 'Claiming...' : 'Claim'}
                              </button>
                            )}
                          <button
                            type="button"
                            onClick={() =>
                              navigate(`/inspections/${encodeURIComponent(item.scan_id)}/evidence`)
                            }
                            className="nv-btn-navy inline-flex items-center gap-1 px-3 py-1.5 rounded-lg text-[11px] font-bold cursor-pointer"
                          >
                            <Eye className="w-3.5 h-3.5 text-[#8DBBE8]" /> Open Review
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          {/* Pagination */}
          <div className="flex items-center justify-between text-xs text-[#172B49]">
            <span>
              Showing page <strong>{page}</strong> of <strong>{totalPages}</strong> ({total} record{total === 1 ? '' : 's'})
            </span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={page <= 1}
                onClick={() => setPage((p) => p - 1)}
                className="nv-btn-secondary inline-flex items-center gap-1 px-3 py-1.5 rounded-lg disabled:opacity-45 cursor-pointer"
              >
                <ChevronLeft className="w-3.5 h-3.5" /> Prev
              </button>
              <button
                type="button"
                disabled={page >= totalPages}
                onClick={() => setPage((p) => p + 1)}
                className="nv-btn-secondary inline-flex items-center gap-1 px-3 py-1.5 rounded-lg disabled:opacity-45 cursor-pointer"
              >
                Next <ChevronRight className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>
        </>
      )}
    </div>
  );
};
