import React, { useCallback, useEffect, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import {
  ChevronLeft,
  ChevronRight,
  Eye,
  FileText,
  History,
  Layers,
  RefreshCw,
  Search,
} from 'lucide-react';
import { inspectionsApi } from '../api/inspectionsApi';
import { EmptyState, ErrorBanner, LoadingCard, PageHeader, StatusBadge } from '../components/ui/DesignPrimitives';
import type { InspectionListItem } from '../types/inspection';
import { ACTIVE_FOOD_CATEGORIES, getCategoryLabel } from '../utils/categories';
import { formatIstDateTime } from '../utils/dateTime';

export const ReviewHistoryPage: React.FC = () => {
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();

  const [items, setItems] = useState<InspectionListItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);

  const [search, setSearch] = useState('');
  const [decisionFilter, setDecisionFilter] = useState(() => {
    const d = (searchParams.get('decision') || '').toUpperCase();
    return d === 'APPROVED' || d === 'RETURNED' ? d : '';
  });
  const [category, setCategory] = useState('');
  const [categories, setCategories] = useState<{ value: string; label: string }[]>([...ACTIVE_FOOD_CATEGORIES]);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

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
    const d = (searchParams.get('decision') || '').toUpperCase();
    const nextDec = d === 'APPROVED' || d === 'RETURNED' ? d : '';
    if (nextDec !== decisionFilter) {
      setDecisionFilter(nextDec);
      setPage(1);
    }
  }, [searchParams]); // eslint-disable-line react-hooks/exhaustive-deps

  const hasActiveFilters = Boolean(search.trim() || decisionFilter || category);

  const handleClearFilters = () => {
    setSearch('');
    setDecisionFilter('');
    setCategory('');
    setPage(1);
    setSearchParams({}, { replace: true });
  };

  const loadHistory = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await inspectionsApi.manage({
        search: search.trim() || undefined,
        category: category || undefined,
        inspection_status: decisionFilter || undefined,
        reviewer_scope: 'history',
        sort_by: 'updated_at',
        sort_dir: 'desc',
        page,
        page_size: 10,
      });
      setItems(res.items);
      setTotal(res.total);
      setTotalPages(res.total_pages);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load Review History.');
    } finally {
      setLoading(false);
    }
  }, [search, category, decisionFilter, page]);

  useEffect(() => {
    void loadHistory();
  }, [loadHistory]);

  return (
    <div className="space-y-4 nv-fade-in">
      <PageHeader
        icon={<History className="w-5 h-5" />}
        title="Review History"
        subtitle="Immutable record of workflow Approval and Return decisions recorded by your Reviewer account."
        breadcrumbs={[{ label: 'Reviewer Dashboard', to: '/' }, { label: 'Review History' }]}
        actions={
          <button
            type="button"
            onClick={() => void loadHistory()}
            className="nv-btn-secondary inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold cursor-pointer"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} /> Refresh
          </button>
        }
      />

      {/* History Filters */}
      <div className="nv-card p-3.5 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2.5 text-xs">
        <div className="relative lg:col-span-2">
          <Search className="w-3.5 h-3.5 text-[#172B49]/50 absolute left-3 top-2.5" />
          <input
            aria-label="Search Review History"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
            placeholder="Search Product Name or Inspection ID..."
            className="nv-input w-full pl-8 pr-3 py-2 text-xs"
          />
        </div>

        <select
          aria-label="Filter by Review Decision"
          value={decisionFilter}
          onChange={(e) => {
            setDecisionFilter(e.target.value);
            setPage(1);
          }}
          className="nv-select px-3 py-2 text-xs"
        >
          <option value="">All Decisions (Approved &amp; Returned)</option>
          <option value="APPROVED">Approved</option>
          <option value="RETURNED">Returned</option>
        </select>

        <select
          aria-label="Filter history by category"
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

      {error && <ErrorBanner message={error} onRetry={() => void loadHistory()} />}

      {loading ? (
        <LoadingCard message="Loading historical review decisions..." />
      ) : items.length === 0 ? (
        <EmptyState
          icon={<History className="w-5 h-5" />}
          title="No historical review decisions found"
          description="Inspections you Approve or Return in the Review Queue appear here with immutable audit timestamps."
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
                  <th className="py-2.5 px-3 font-bold">Decision</th>
                  <th className="py-2.5 px-3 font-bold">Review Date</th>
                  <th className="py-2.5 px-3 font-bold">Review Comments</th>
                  <th className="py-2.5 px-3 font-bold text-right">View Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#B9C9D9]/55">
                {items.map((item) => {
                  const decisionStatus = item.last_decision || item.inspection_status;
                  const reviewDate = item.last_decision_at || item.updated_at || item.created_at;
                  const comments =
                    item.last_decision_comments ||
                    item.workflow_explanation?.return_reason ||
                    item.workflow_explanation?.summary ||
                    '—';

                  return (
                    <tr key={item.scan_id} className="hover:bg-[#F2F5F8]/75 transition">
                      <td className="py-2.5 px-3">
                        <div className="font-bold text-[#101D35]">{item.product_name}</div>
                        <div className="text-[11px] text-[#172B49]/70">{getCategoryLabel(item.category)}</div>
                        {item.submission_mode === 'batch' && (
                          <span className="inline-flex items-center gap-1 mt-0.5 px-1.5 py-0.2 rounded bg-[#DCEBFA] border border-[#8DBBE8] font-mono text-[10px] font-bold text-[#101D35]">
                            <Layers className="w-2.5 h-2.5" />
                            Batch{item.batch_position ? ` #${item.batch_position}` : ''}
                            {item.batch_id ? ` • ${item.batch_id}` : ''}
                          </span>
                        )}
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
                      <td className="py-2.5 px-3 whitespace-nowrap">
                        <StatusBadge status={decisionStatus} />
                      </td>
                      <td className="py-2.5 px-3 whitespace-nowrap text-[#172B49]">
                        {formatIstDateTime(reviewDate)}
                      </td>
                      <td className="py-2.5 px-3 max-w-xs">
                        <p className="text-[#172B49] line-clamp-2" title={comments}>
                          {comments}
                        </p>
                      </td>
                      <td className="py-2.5 px-3 text-right whitespace-nowrap">
                        <div className="inline-flex items-center gap-1.5">
                          <button
                            type="button"
                            onClick={() =>
                              navigate(`/reports?scan_id=${encodeURIComponent(item.scan_id)}`)
                            }
                            className="nv-btn-secondary inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-[11px] font-semibold cursor-pointer"
                          >
                            <FileText className="w-3.5 h-3.5 text-[#172B49]" /> Report
                          </button>
                          <button
                            type="button"
                            onClick={() =>
                              navigate(`/inspections/${encodeURIComponent(item.scan_id)}/evidence`)
                            }
                            className="nv-btn-secondary inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-[11px] font-bold cursor-pointer"
                          >
                            <Eye className="w-3.5 h-3.5 text-[#101D35]" /> View Details
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          <div className="flex items-center justify-between text-xs text-[#172B49]">
            <span>
              Page <strong>{page}</strong> of <strong>{totalPages}</strong> ({total} decision{total === 1 ? '' : 's'})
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
