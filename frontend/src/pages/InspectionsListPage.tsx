import React, { useEffect, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  ClipboardList,
  Eye,
  FileText,
  History,
  Package,
  RotateCcw,
  Search,
  Trash2,
  X,
} from 'lucide-react';
import { inspectionsApi } from '../api/inspectionsApi';
import { getStoredToken } from '../api/client';
import { ReportsPanel } from '../components/reports/ReportsPanel';
import { ErrorBanner, PageHeader, StatusBadge } from '../components/ui/DesignPrimitives';
import { useToast } from '../context/ToastContext';
import type {
  InspectionAuditTrailResponse,
  InspectionListItem,
  InspectionScanResponse,
  InspectionStatusEnum,
  ReadabilityStatus,
} from '../types/inspection';
import type { UserPublic } from '../types/rule';
import { ACTIVE_FOOD_CATEGORIES, getCategoryLabel } from '../utils/categories';
import { formatIstDate, formatIstDateTime, formatIstTime } from '../utils/dateTime';

const QUALITY_BADGE: Record<ReadabilityStatus, string> = {
  GOOD: 'nv-badge-pass',
  FAIR: 'nv-badge-review',
  POOR: 'nv-badge-issue',
};

const INSP_BADGE: Record<InspectionStatusEnum, string> = {
  DRAFT: 'nv-badge-na',
  OPEN: 'nv-badge-review',
  SUBMITTED: 'nv-badge-review',
  IN_REVIEW: 'nv-badge-review',
  COMPLETED: 'nv-badge-pass',
  APPROVED: 'nv-badge-pass',
  RETURNED: 'nv-badge-issue',
  REOPENED: 'nv-badge-na',
};

type InspectorSortOption = 'newest' | 'oldest' | 'updated';

const SORT_OPTION_MAP: Record<InspectorSortOption, { sort_by: string; sort_dir: 'desc' | 'asc' }> = {
  newest: { sort_by: 'created_at', sort_dir: 'desc' },
  oldest: { sort_by: 'created_at', sort_dir: 'asc' },
  updated: { sort_by: 'updated_at', sort_dir: 'desc' },
};

export const InspectionsListPage: React.FC<{
  user: UserPublic;
  onOpenResults?: (scanId: string) => void;
  onOpenOcr?: (scanId: string) => void;
  onOpenEvidence?: (scanId: string) => void;
}> = ({ user, onOpenResults, onOpenOcr, onOpenEvidence }) => {
  const toast = useToast();
  const [searchParams, setSearchParams] = useSearchParams();
  const [items, setItems] = useState<InspectionListItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(() => {
    const p = Number(searchParams.get('page') || '1');
    return Number.isFinite(p) && p >= 1 ? Math.floor(p) : 1;
  });
  const [totalPages, setTotalPages] = useState(1);

  const [search, setSearch] = useState(() => searchParams.get('q') || '');
  const [debouncedSearch, setDebouncedSearch] = useState(() => searchParams.get('q') || '');
  const [category, setCategory] = useState(() => searchParams.get('category') || '');
  const [categories, setCategories] = useState<{ value: string; label: string }[]>([...ACTIVE_FOOD_CATEGORIES]);
  const [inspStatus, setInspStatus] = useState(() => searchParams.get('status') || '');
  const [issueType, setIssueType] = useState(() => searchParams.get('issue_type') || '');
  const [reviewerFilter, setReviewerFilter] = useState(() => searchParams.get('reviewer') || '');
  const [dateFrom, setDateFrom] = useState(() => searchParams.get('from') || '');
  const [dateTo, setDateTo] = useState(() => searchParams.get('to') || '');
  const [sortOption, setSortOption] = useState<InspectorSortOption>(() => {
    const s = searchParams.get('sort');
    return s === 'oldest' || s === 'updated' ? s : 'newest';
  });
  const loadAbortRef = useRef<AbortController | null>(null);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [modalError, setModalError] = useState<string | null>(null);
  const [actionLoading, setActionLoading] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<InspectionListItem | null>(null);
  const [deleting, setDeleting] = useState(false);

  const [selected, setSelected] = useState<InspectionScanResponse | null>(null);
  const [auditTrail, setAuditTrail] = useState<InspectionAuditTrailResponse | null>(null);
  const [previewUrls, setPreviewUrls] = useState<Record<string, string>>({});
  const [rowThumbs, setRowThumbs] = useState<Record<string, string>>({});
  const [noteText, setNoteText] = useState('');
  const [transitionReason, setTransitionReason] = useState('');
  const [modalTab, setModalTab] = useState<'overview' | 'audit' | 'reports'>('overview');

  const canReview = user.role === 'reviewer' || user.role === 'admin';
  const canEditOcr = user.role === 'inspector' || user.role === 'admin';
  const isCreator = selected
    ? selected.created_by.trim().toLowerCase() === user.email.trim().toLowerCase()
    : false;
  const canApproveSelected = canReview && !isCreator;
  const canReopenSelected = selected
    ? canReview
      ? ['COMPLETED', 'APPROVED', 'RETURNED'].includes(selected.inspection_status)
      : user.role === 'inspector' && selected.inspection_status === 'RETURNED'
    : false;

  const hasActiveFilters = Boolean(
    search.trim() || category || inspStatus || issueType || reviewerFilter || dateFrom || dateTo || sortOption !== 'newest',
  );

  useEffect(() => {
    inspectionsApi
      .categories()
      .then((list) => {
        if (Array.isArray(list) && list.length > 0) setCategories(list);
      })
      .catch(() => {
        // retain fallback baseline
      });
  }, []);

  const syncUrl = (overrides: Partial<{
    q: string;
    category: string;
    status: string;
    issue_type: string;
    reviewer: string;
    from: string;
    to: string;
    sort: InspectorSortOption;
    page: number;
  }>) => {
    const next = new URLSearchParams();
    const qVal = overrides.q !== undefined ? overrides.q : search;
    const catVal = overrides.category !== undefined ? overrides.category : category;
    const stVal = overrides.status !== undefined ? overrides.status : inspStatus;
    const issVal = overrides.issue_type !== undefined ? overrides.issue_type : issueType;
    const revVal = overrides.reviewer !== undefined ? overrides.reviewer : reviewerFilter;
    const fromVal = overrides.from !== undefined ? overrides.from : dateFrom;
    const toVal = overrides.to !== undefined ? overrides.to : dateTo;
    const sortVal = overrides.sort !== undefined ? overrides.sort : sortOption;
    const pageVal = overrides.page !== undefined ? overrides.page : page;

    if (qVal.trim()) next.set('q', qVal.trim());
    if (catVal) next.set('category', catVal);
    if (stVal) next.set('status', stVal);
    if (issVal) next.set('issue_type', issVal);
    if (revVal) next.set('reviewer', revVal);
    if (fromVal) next.set('from', fromVal);
    if (toVal) next.set('to', toVal);
    if (sortVal && sortVal !== 'newest') next.set('sort', sortVal);
    if (pageVal > 1) next.set('page', String(pageVal));
    setSearchParams(next, { replace: true });
  };

  const handleClearFilters = () => {
    setSearch('');
    setDebouncedSearch('');
    setCategory('');
    setInspStatus('');
    setIssueType('');
    setReviewerFilter('');
    setDateFrom('');
    setDateTo('');
    setSortOption('newest');
    setPage(1);
    setError(null);
    setSearchParams({}, { replace: true });
  };

  useEffect(() => {
    const t = window.setTimeout(() => {
      setDebouncedSearch(search);
    }, 200);
    return () => window.clearTimeout(t);
  }, [search]);

  const load = async () => {
    if (dateFrom && dateTo && dateFrom > dateTo) {
      setError('Created From date must not be later than Created To date.');
      setLoading(false);
      return;
    }
    loadAbortRef.current?.abort();
    const ctrl = new AbortController();
    loadAbortRef.current = ctrl;
    setLoading(true);
    setError(null);
    try {
      const sortCfg = SORT_OPTION_MAP[sortOption];
      const res = await inspectionsApi.manage(
        {
          search: debouncedSearch.trim() || undefined,
          category: category || undefined,
          inspection_status: inspStatus || undefined,
          issue_type: issueType || undefined,
          reviewer_assignment: reviewerFilter || undefined,
          date_from: dateFrom || undefined,
          date_to: dateTo || undefined,
          date_field: 'created_at',
          sort_by: sortCfg.sort_by,
          sort_dir: sortCfg.sort_dir,
          page,
          page_size: 10,
        },
        ctrl.signal,
      );
      if (ctrl.signal.aborted) return;
      setItems(res.items);
      setTotal(res.total);
      setTotalPages(res.total_pages);

      // Load original uploaded product image thumbnails cleanly for visible rows
      const token = getStoredToken();
      const nextThumbs: Record<string, string> = {};
      await Promise.all(
        res.items.map(async (it) => {
          if (!it.first_image_id) return;
          try {
            const imgRes = await fetch(
              `/api/v1/inspections/${encodeURIComponent(it.scan_id)}/images/${encodeURIComponent(it.first_image_id)}/raw`,
              { headers: token ? { Authorization: `Bearer ${token}` } : {}, signal: ctrl.signal },
            );
            if (imgRes.ok) {
              nextThumbs[it.scan_id] = URL.createObjectURL(await imgRes.blob());
            }
          } catch {
            // ignore missing thumbnail or abort; neutral placeholder remains
          }
        }),
      );
      if (ctrl.signal.aborted) {
        Object.values(nextThumbs).forEach((u) => URL.revokeObjectURL(u));
        return;
      }
      setRowThumbs((prev) => {
        Object.values(prev).forEach((u) => URL.revokeObjectURL(u));
        return nextThumbs;
      });
    } catch (err) {
      if ((err as { name?: string })?.name === 'AbortError') return;
      setError(err instanceof Error ? err.message : 'Failed to load inspections');
    } finally {
      if (!ctrl.signal.aborted) {
        setLoading(false);
      }
    }
  };

  useEffect(() => {
    const qVal = searchParams.get('q') || '';
    const qCat = searchParams.get('category') || '';
    const qStatus = searchParams.get('status') || '';
    const qIssue = searchParams.get('issue_type') || '';
    const qRev = searchParams.get('reviewer') || '';
    const qFrom = searchParams.get('from') || '';
    const qTo = searchParams.get('to') || '';
    const qSortRaw = searchParams.get('sort');
    const qSort: InspectorSortOption = qSortRaw === 'oldest' || qSortRaw === 'updated' ? qSortRaw : 'newest';
    const pRaw = Number(searchParams.get('page') || '1');
    const qPage = Number.isFinite(pRaw) && pRaw >= 1 ? Math.floor(pRaw) : 1;

    if (qVal !== search) {
      setSearch(qVal);
      setDebouncedSearch(qVal);
    }
    if (qCat !== category) setCategory(qCat);
    if (qStatus !== inspStatus) setInspStatus(qStatus);
    if (qIssue !== issueType) setIssueType(qIssue);
    if (qRev !== reviewerFilter) setReviewerFilter(qRev);
    if (qFrom !== dateFrom) setDateFrom(qFrom);
    if (qTo !== dateTo) setDateTo(qTo);
    if (qSort !== sortOption) setSortOption(qSort);
    if (qPage !== page) setPage(qPage);
  }, [searchParams]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    void load();
  }, [debouncedSearch, category, inspStatus, issueType, reviewerFilter, dateFrom, dateTo, sortOption, page]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    return () => {
      Object.values(rowThumbs).forEach((u) => URL.revokeObjectURL(u));
    };
  }, [rowThumbs]);

  const openDetail = async (scanId: string) => {
    setError(null);
    setModalError(null);
    const [detail, trail] = await Promise.all([
      inspectionsApi.get(scanId),
      inspectionsApi.getAuditTrail(scanId),
    ]);
    setSelected(detail);
    setAuditTrail(trail);
    setModalTab('overview');
    const token = getStoredToken();
    const urls: Record<string, string> = {};
    for (const img of detail.images) {
      const res = await fetch(
        `/api/v1/inspections/${encodeURIComponent(scanId)}/images/${encodeURIComponent(img.image_id)}/preprocessed`,
        { headers: token ? { Authorization: `Bearer ${token}` } : {} },
      );
      if (res.ok) {
        urls[img.image_id] = URL.createObjectURL(await res.blob());
      }
    }
    setPreviewUrls(urls);
  };

  const handleAddNote = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selected || !noteText.trim()) return;
    setModalError(null);
    setActionLoading(true);
    try {
      await inspectionsApi.addNote(selected.scan_id, noteText.trim());
      setNoteText('');
      await openDetail(selected.scan_id);
      await load();
      toast.success('Inspection note saved.');
    } catch (err) {
      const m = err instanceof Error ? err.message : 'Failed to add note';
      setModalError(m);
      toast.error(m);
    } finally {
      setActionLoading(false);
    }
  };

  const handleComplete = async () => {
    if (!selected || transitionReason.trim().length < 3) {
      setModalError('Please enter a completion/reopen reason (at least 3 characters).');
      return;
    }
    setModalError(null);
    setActionLoading(true);
    try {
      await inspectionsApi.complete(selected.scan_id, transitionReason.trim());
      setTransitionReason('');
      await openDetail(selected.scan_id);
      await load();
      toast.success('Inspection submitted successfully.');
    } catch (err) {
      const m = err instanceof Error ? err.message : 'Failed to complete inspection';
      setModalError(m);
      toast.error(m);
    } finally {
      setActionLoading(false);
    }
  };

  const handleReopen = async () => {
    if (!selected || transitionReason.trim().length < 3) {
      setModalError('Please enter a mandatory reopen reason (at least 3 characters).');
      return;
    }
    setModalError(null);
    setActionLoading(true);
    try {
      await inspectionsApi.reopen(selected.scan_id, transitionReason.trim());
      setTransitionReason('');
      await openDetail(selected.scan_id);
      await load();
      toast.info('Inspection reopened for correction.');
    } catch (err) {
      const m = err instanceof Error ? err.message : 'Failed to reopen inspection';
      setModalError(m);
      toast.error(m);
    } finally {
      setActionLoading(false);
    }
  };

  const handleApproveOrReturn = async (mode: 'approve' | 'return') => {
    if (!selected || transitionReason.trim().length < 3) {
      setModalError('Please enter a review reason (at least 3 characters).');
      return;
    }
    setModalError(null);
    setActionLoading(true);
    try {
      if (mode === 'approve') {
        await inspectionsApi.approve(selected.scan_id, transitionReason.trim());
        toast.success('Inspection approved and recorded in Review History.');
      } else {
        await inspectionsApi.returnInspection(selected.scan_id, transitionReason.trim());
        toast.warning('Inspection returned for correction.');
      }
      setTransitionReason('');
      await openDetail(selected.scan_id);
      await load();
    } catch (err) {
      const m = err instanceof Error ? err.message : 'Review action failed';
      setModalError(m);
      toast.error(m);
    } finally {
      setActionLoading(false);
    }
  };

  const canWriteNotesOrComplete = user.role === 'inspector' || user.role === 'reviewer' || user.role === 'admin';

  const handleDelete = async (scanId: string) => {
    setDeleting(true);
    setError(null);
    try {
      await inspectionsApi.remove(scanId);
      setDeleteTarget(null);
      if (selected?.scan_id === scanId) setSelected(null);
      await load();
      toast.info(`Inspection ${scanId} removed.`);
    } catch (err) {
      const m = err instanceof Error ? err.message : 'Failed to delete inspection';
      setError(m);
      toast.error(m);
    } finally {
      setDeleting(false);
    }
  };

  return (
    <div className="space-y-4 nv-fade-in">
      <PageHeader
        icon={<ClipboardList className="w-5 h-5" />}
        title={user.role === 'inspector' ? `My Inspections (${total})` : `Inspections (${total})`}
        subtitle="Search, filter, track lifecycle status, reopen returned inspections, and view audit history."
        breadcrumbs={[{ label: 'Dashboard', to: '/' }, { label: user.role === 'inspector' ? 'My Inspections' : 'Inspections' }]}
      />

      {error && <ErrorBanner message={error} onRetry={() => void load()} />}

      {/* Compact Quick Status Filter Pills */}
      <div className="flex flex-wrap items-center gap-1.5 text-xs">
        {[
          { value: '', label: 'All' },
          { value: 'DRAFT', label: 'Draft' },
          { value: 'SUBMITTED', label: 'Submitted' },
          { value: 'IN_REVIEW', label: 'In Review' },
          { value: 'RETURNED', label: 'Returned' },
          { value: 'APPROVED', label: 'Approved' },
          { value: 'REOPENED', label: 'Reopened' },
        ].map((pill) => {
          const active = inspStatus === pill.value;
          return (
            <button
              key={pill.value || 'ALL'}
              type="button"
              onClick={() => {
                setPage(1);
                setInspStatus(pill.value);
                syncUrl({ status: pill.value, page: 1 });
              }}
              className={`px-3 py-1 rounded-full font-semibold border cursor-pointer transition ${
                active
                  ? 'bg-[#101D35] text-[#F2F5F8] border-[#101D35]'
                  : 'bg-[#EAF3FC] hover:bg-[#DCEBFA] text-[#101D35] border-[#B9C9D9]'
              }`}
            >
              {pill.label}
            </button>
          );
        })}
      </div>

      {/* Compact Search & Filter Bar */}
      <div className="nv-card p-3.5 space-y-2.5 text-xs">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-2.5">
        <div className="relative lg:col-span-2">
          <Search className="w-4 h-4 text-[#172B49]/45 absolute left-3 top-2.5" />
          <input
            aria-label="Search Product Name, Scan ID, or Inspection ID"
            value={search}
            onChange={(e) => {
              const val = e.target.value;
              setPage(1);
              setSearch(val);
              syncUrl({ q: val, page: 1 });
            }}
            placeholder="Search Product Name, Scan ID, or Inspection ID..."
            className="nv-input w-full pl-9 pr-3 py-2 text-xs"
          />
        </div>
        <select
          aria-label="Filter by product category"
          value={category}
          onChange={(e) => {
            const val = e.target.value;
            setPage(1);
            setCategory(val);
            syncUrl({ category: val, page: 1 });
          }}
          className="nv-select px-2.5 py-2"
        >
          <option value="">All Categories</option>
          {categories.map((cat) => (
            <option key={cat.value} value={cat.value}>
              {cat.label}
            </option>
          ))}
        </select>
        <select
          aria-label="Filter by workflow status"
          value={inspStatus}
          onChange={(e) => {
            setPage(1);
            const val = e.target.value;
            setInspStatus(val);
            syncUrl({ status: val, page: 1 });
          }}
          className="nv-select px-2.5 py-2"
        >
          <option value="">All Workflow Statuses</option>
          <option value="DRAFT">Draft</option>
          <option value="SUBMITTED">Submitted</option>
          <option value="IN_REVIEW">In Review</option>
          <option value="RETURNED">Returned</option>
          <option value="APPROVED">Approved</option>
          <option value="REOPENED">Reopened</option>
        </select>
        <select
          aria-label="Filter by issue type"
          value={issueType}
          onChange={(e) => {
            const val = e.target.value;
            setPage(1);
            setIssueType(val);
            syncUrl({ issue_type: val, page: 1 });
          }}
          className="nv-select px-2.5 py-2"
        >
          <option value="">All Issue Types</option>
          <option value="POTENTIAL_ISSUE">POTENTIAL ISSUE</option>
          <option value="CONFLICT_DETECTED">CONFLICT DETECTED</option>
          <option value="REVIEW_REQUIRED">REVIEW REQUIRED</option>
          <option value="NOT_DETECTED">NOT DETECTED</option>
          <option value="PASS">PASS</option>
          <option value="NOT_APPLICABLE">NOT APPLICABLE</option>
        </select>
        <div className="flex gap-1.5">
          <input
            type="date"
            aria-label="Created From date"
            title="Created From"
            max={dateTo || undefined}
            value={dateFrom}
            onChange={(e) => {
              const val = e.target.value;
              setPage(1);
              setDateFrom(val);
              syncUrl({ from: val, page: 1 });
            }}
            className="nv-input w-1/2 px-2 py-1.5"
          />
          <input
            type="date"
            aria-label="Created To date"
            title="Created To"
            min={dateFrom || undefined}
            value={dateTo}
            onChange={(e) => {
              const val = e.target.value;
              setPage(1);
              setDateTo(val);
              syncUrl({ to: val, page: 1 });
            }}
            className="nv-input w-1/2 px-2 py-1.5"
          />
        </div>
        </div>
        <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-[#B9C9D9]/45">
          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label="Filter by reviewer assignment"
              value={reviewerFilter}
              onChange={(e) => {
                const val = e.target.value;
                setPage(1);
                setReviewerFilter(val);
                syncUrl({ reviewer: val, page: 1 });
              }}
              className="nv-select px-2.5 py-1.5"
            >
              <option value="">All Reviewer States</option>
              <option value="unassigned">Unassigned Pool</option>
              <option value="assigned">Assigned to Reviewer</option>
            </select>
            {hasActiveFilters && (
              <button
                type="button"
                onClick={handleClearFilters}
                className="nv-btn-secondary inline-flex items-center gap-1 px-3 py-1 rounded-lg text-[11px] font-semibold cursor-pointer"
              >
                <RotateCcw className="w-3 h-3" /> Clear Filters
              </button>
            )}
          </div>
          <div className="flex items-center gap-2">
            <span className="text-[#172B49]/65">Sort by:</span>
            <select
              aria-label="Sort inspections"
              value={sortOption}
              onChange={(e) => {
                const val = e.target.value as InspectorSortOption;
                setPage(1);
                setSortOption(val);
                syncUrl({ sort: val, page: 1 });
              }}
              className="nv-select px-2.5 py-1.5"
            >
              <option value="newest">Newest First</option>
              <option value="oldest">Oldest First</option>
              <option value="updated">Last Updated</option>
            </select>
          </div>
        </div>
      </div>

      {/* Desktop Table */}
      <div className="hidden lg:block nv-card overflow-x-auto">
        <table className="w-full text-left border-collapse">
          <thead>
            <tr className="nv-panel-header text-[11px] uppercase tracking-wider">
              <th className="py-2.5 px-3">Product</th>
              <th className="py-2.5 px-3">Inspection details</th>
              <th className="py-2.5 px-3">Inspector</th>
              <th className="py-2.5 px-3">Reviewer</th>
              <th className="py-2.5 px-3">Status</th>
              <th className="py-2.5 px-3">Quality &amp; Confidence</th>
              <th className="py-2.5 px-3">Date &amp; Last Updated</th>
              <th className="py-2.5 px-3">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200 text-xs">
            {loading ? (
              <tr><td colSpan={8} className="py-8 text-center text-slate-500">Loading inspections from MongoDB...</td></tr>
            ) : items.length === 0 ? (
              <tr><td colSpan={8} className="py-8 text-center text-slate-500">No matching inspections found.</td></tr>
            ) : (
              items.map((item) => {
                const thumbUrl = rowThumbs[item.scan_id];
                const wf = item.workflow_explanation;
                return (
                  <tr key={item.scan_id} className="hover:bg-slate-50 align-top">
                    <td className="py-2.5 px-3">
                      <div className="flex items-center gap-2.5 min-w-[200px]">
                        <button
                          type="button"
                          onClick={() => onOpenEvidence?.(item.scan_id)}
                          className="w-11 h-11 rounded-lg border border-slate-200 bg-slate-50 shrink-0 overflow-hidden flex items-center justify-center cursor-pointer hover:border-[#8DBBE8]"
                          title={`Open ${item.product_name} workspace`}
                        >
                          {thumbUrl ? (
                            <img src={thumbUrl} alt={item.product_name} className="w-full h-full object-cover" />
                          ) : (
                            <Package className="w-4 h-4 text-slate-400" />
                          )}
                        </button>
                        <div className="min-w-0">
                          <button
                            type="button"
                            onClick={() => (onOpenResults ? onOpenResults(item.scan_id) : onOpenEvidence?.(item.scan_id))}
                            className="font-semibold text-[#101D35] hover:underline text-left cursor-pointer block truncate max-w-[180px]"
                          >
                            {item.product_name}
                          </button>
                          <div className="text-[11px] text-slate-500 truncate">{item.brand || '—'} • {getCategoryLabel(item.category)}</div>
                          <div className="flex flex-wrap items-center gap-1 mt-0.5">
                            <span className="text-[10px] font-mono text-slate-400">{item.scan_id}</span>
                            {item.submission_mode === 'batch' && (
                              <span
                                className="inline-block px-1.5 py-0.2 rounded bg-[#DCEBFA] border border-[#8DBBE8] font-mono text-[10px] font-bold text-[#101D35]"
                                title={item.batch_id ? `Batch ${item.batch_id}` : 'Batch Screening'}
                              >
                                Batch{item.batch_position ? ` #${item.batch_position}` : ''}
                              </span>
                            )}
                          </div>
                        </div>
                      </div>
                    </td>
                    <td className="py-2.5 px-3 font-mono whitespace-nowrap">
                      <div className="font-bold text-[#101D35]">{item.inspection_id || item.scan_id}</div>
                      <div className="text-[11px] text-slate-500">{item.scan_id}</div>
                      <div className="text-[10px] text-slate-400 mt-0.5">{item.image_count} side(s)</div>
                    </td>
                    <td className="py-2.5 px-3">
                      <div className="font-semibold text-[#101D35]">{item.inspector_name || item.created_by}</div>
                      <div className="text-[11px] text-slate-500">{item.inspector_email || item.created_by}</div>
                    </td>
                    <td className="py-2.5 px-3">
                      {item.reviewer_email ? (
                        <span className="font-mono text-[11px] text-[#101D35]">{item.reviewer_email}</span>
                      ) : (
                        <StatusBadge status="REVIEW_REQUIRED" label="REVIEWER NOT ASSIGNED" />
                      )}
                    </td>
                    <td className="py-2.5 px-3 max-w-[220px]">
                      <StatusBadge status={item.inspection_status} className={INSP_BADGE[item.inspection_status]} />
                      {item.inspection_status === 'RETURNED' && wf?.return_reason && (
                        <div className="mt-1 px-2 py-1 rounded bg-red-50 border border-red-200 text-[11px] text-red-900">
                          <strong>Return reason:</strong> {wf.return_reason}
                        </div>
                      )}
                      {wf && (
                        <div className="text-[11px] text-[#172B49]/75 mt-1 leading-snug" title={wf.summary}>
                          {wf.pending_action}
                        </div>
                      )}
                      {item.reopen_count > 0 && (
                        <div className="text-[10px] text-[#172B49] font-semibold mt-0.5">Reopened ×{item.reopen_count}</div>
                      )}
                    </td>
                    <td className="py-2.5 px-3 space-y-1 whitespace-nowrap">
                      <div className="flex items-center gap-1.5">
                        <span
                          className={`inline-block px-2 py-0.5 rounded-full font-bold text-[10px] ${QUALITY_BADGE[item.overall_readability_status]}`}
                          title="OpenCV image clarity, sharpness, brightness, glare & contrast score"
                        >
                          Img Q: {item.overall_image_quality_score}/100
                        </span>
                      </div>
                      <div className="text-[10px] text-[#172B49]/75 font-mono">
                        OCR: <strong>{item.ocr_confidence_score ?? 'N/A'}%</strong> • Evid: <strong>{item.evidence_confidence_score ?? 'N/A'}%</strong>
                      </div>
                      <div className="font-mono text-[11px]">
                        <span className="text-emerald-700 font-bold" title="Passed">{item.verified_count}P</span> /{' '}
                        <span className="text-red-700 font-bold" title="Potential Issues">{item.potential_issue_count}I</span> /{' '}
                        <span className="text-[#172B49] font-bold" title="Review Required">{item.review_required_count}R</span> /{' '}
                        <span className="text-[#172B49]/65 font-bold" title="Not Detected">{item.not_detected_count ?? 0}ND</span> /{' '}
                        <span className="text-[#101D35]/75 font-bold" title="Not Applicable">{item.not_applicable_count ?? 0}NA</span>
                      </div>
                    </td>
                    <td className="py-2.5 px-3 text-[#172B49]/75 whitespace-nowrap">
                      <div className="font-medium text-[#101D35]">
                        Upd: {formatIstDate(item.updated_at || item.created_at)}
                      </div>
                      <div className="text-[10px] text-[#172B49]/60">
                        Cr: {formatIstDate(item.created_at)} {formatIstTime(item.updated_at || item.created_at)}
                      </div>
                    </td>
                    <td className="py-2.5 px-3 whitespace-nowrap">
                      <div className="flex items-center gap-1.5">
                        {onOpenResults && (
                          <button
                            type="button"
                            onClick={() => onOpenResults(item.scan_id)}
                            className="nv-btn-secondary px-2.5 py-1 rounded-lg text-[11px] font-bold cursor-pointer"
                          >
                            Results
                          </button>
                        )}
                        {onOpenEvidence && (
                          <button
                            onClick={() => onOpenEvidence(item.scan_id)}
                            className="nv-btn-navy px-2.5 py-1 rounded-lg text-[11px] font-bold cursor-pointer"
                          >
                            Evidence
                          </button>
                        )}
                        {onOpenOcr && canEditOcr && (
                          <button
                            onClick={() => onOpenOcr(item.scan_id)}
                            className="nv-btn-ice px-2.5 py-1 rounded-lg text-[11px] font-bold cursor-pointer"
                          >
                            OCR
                          </button>
                        )}
                        <button
                          onClick={() => void openDetail(item.scan_id)}
                          className="nv-btn-secondary flex items-center gap-1 px-2.5 py-1 rounded-lg text-[11px] font-semibold cursor-pointer"
                        >
                          <Eye className="w-3 h-3" /> {item.inspection_status === 'RETURNED' ? 'Reopen / Fix' : 'Manage'}
                        </button>
                        {user.role === 'admin' && (
                          <button
                            type="button"
                            onClick={() => setDeleteTarget(item)}
                            className="p-1 rounded border border-red-200 text-red-700 hover:bg-red-50 cursor-pointer"
                            title="Delete scan"
                            aria-label={`Delete scan ${item.scan_id}`}
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>

      {/* Tablet & Mobile Card List */}
      <div className="lg:hidden space-y-3">
        {loading ? (
          <div className="nv-card p-6 text-center text-sm text-slate-500">Loading inspections from MongoDB...</div>
        ) : items.length === 0 ? (
          <div className="nv-card p-6 text-center text-sm text-slate-500">No matching inspections found.</div>
        ) : (
          items.map((item) => {
            const thumbUrl = rowThumbs[item.scan_id];
            return (
              <div key={item.scan_id} className="nv-card p-3.5 space-y-2 text-xs">
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2.5 min-w-0">
                    <button
                      type="button"
                      onClick={() => onOpenEvidence?.(item.scan_id)}
                      className="w-11 h-11 rounded-lg border border-slate-200 bg-slate-50 shrink-0 overflow-hidden flex items-center justify-center cursor-pointer"
                    >
                      {thumbUrl ? (
                        <img src={thumbUrl} alt={item.product_name} className="w-full h-full object-cover" />
                      ) : (
                        <Package className="w-4 h-4 text-slate-400" />
                      )}
                    </button>
                    <div className="min-w-0">
                      <button
                        type="button"
                        onClick={() => (onOpenResults ? onOpenResults(item.scan_id) : onOpenEvidence?.(item.scan_id))}
                        className="text-sm font-semibold text-[#101D35] hover:underline text-left cursor-pointer block truncate"
                      >
                        {item.product_name}
                      </button>
                      <div className="flex flex-wrap items-center gap-1.5 font-mono text-[11px] text-slate-500">
                        <span>{item.inspection_id || item.scan_id} • {item.scan_id}</span>
                        {item.submission_mode === 'batch' && (
                          <span className="px-1.5 py-0.2 rounded bg-[#DCEBFA] border border-[#8DBBE8] text-[10px] font-bold text-[#101D35]">
                            Batch{item.batch_position ? ` #${item.batch_position}` : ''}
                          </span>
                        )}
                      </div>
                    </div>
                  </div>
                  <span className={`px-2 py-0.5 rounded border font-bold shrink-0 ${INSP_BADGE[item.inspection_status]}`}>
                    {item.inspection_status}
                  </span>
                </div>
                {item.inspection_status === 'RETURNED' && item.workflow_explanation?.return_reason && (
                  <div className="text-[11px] text-red-900 bg-red-50 rounded px-2.5 py-1.5 border border-red-200">
                    <strong>Returned Reason:</strong> {item.workflow_explanation.return_reason}
                  </div>
                )}
                {item.workflow_explanation && (
                  <div className="text-[11px] text-slate-600 bg-slate-50 rounded px-2.5 py-1.5 border border-slate-200">
                    {item.workflow_explanation.summary}
                  </div>
                )}
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-1 text-[11px] text-slate-600">
                  <div>Inspector: <strong>{item.inspector_email || item.created_by}</strong></div>
                  <div>Reviewer: <strong>{item.reviewer_email || 'REVIEWER NOT ASSIGNED'}</strong></div>
                  <div>Img Q: <strong>{item.overall_image_quality_score}/100</strong> • OCR: <strong>{item.ocr_confidence_score ?? 'N/A'}%</strong></div>
                  <div>Updated: {formatIstDate(item.updated_at || item.created_at)}</div>
                </div>
                  <div className="flex flex-wrap items-center gap-1.5 pt-1 border-t border-slate-100">
                    {onOpenResults && (
                      <button
                        type="button"
                        onClick={() => onOpenResults(item.scan_id)}
                        className="nv-btn-secondary px-2.5 py-1 rounded font-bold cursor-pointer"
                      >
                        Results
                      </button>
                    )}
                    {onOpenEvidence && (
                      <button
                        onClick={() => onOpenEvidence(item.scan_id)}
                        className="px-2.5 py-1 rounded bg-[#101D35] text-[#8DBBE8] font-bold border border-[#8DBBE8] cursor-pointer"
                      >
                        Evidence
                      </button>
                    )}
                    {onOpenOcr && canEditOcr && (
                      <button
                        onClick={() => onOpenOcr(item.scan_id)}
                        className="px-2.5 py-1 rounded bg-[#8DBBE8] text-[#101D35] font-bold cursor-pointer"
                      >
                        OCR
                      </button>
                    )}
                    <button
                      onClick={() => void openDetail(item.scan_id)}
                      className="flex items-center gap-1 px-2.5 py-1 rounded border border-slate-300 text-[#101D35] cursor-pointer"
                    >
                      <Eye className="w-3.5 h-3.5" /> Manage
                    </button>
                    {user.role === 'admin' && (
                      <button
                        type="button"
                        onClick={() => setDeleteTarget(item)}
                        className="p-1.5 rounded border border-red-200 text-red-700 hover:bg-red-50 cursor-pointer"
                        title="Delete scan"
                        aria-label={`Delete scan ${item.scan_id}`}
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    )}
                  </div>
                </div>
              );
            })
        )}
      </div>

      {/* Pagination */}
      <div className="flex items-center justify-between text-xs text-slate-600">
        <span>Showing page {page} of {totalPages} ({total} inspections)</span>
        <div className="flex gap-2">
          <button
            disabled={page <= 1}
            onClick={() => {
              const p = Math.max(1, page - 1);
              setPage(p);
              syncUrl({ page: p });
            }}
            className="flex items-center gap-1 px-3 py-1.5 rounded border border-slate-300 bg-white disabled:opacity-40 cursor-pointer"
          >
            <ChevronLeft className="w-3.5 h-3.5" /> Prev
          </button>
          <button
            disabled={page >= totalPages}
            onClick={() => {
              const p = page + 1;
              setPage(p);
              syncUrl({ page: p });
            }}
            className="flex items-center gap-1 px-3 py-1.5 rounded border border-slate-300 bg-white disabled:opacity-40 cursor-pointer"
          >
            Next <ChevronRight className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      {/* Inspection Management Modal (Notes, Complete/Reopen, Audit Trail) */}
      {selected && (
        <div role="dialog" aria-modal="true" aria-label={`Inspection ${selected.inspection_id || selected.scan_id}`} className="fixed inset-0 bg-black/50 z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl max-w-4xl w-full max-h-[90vh] overflow-y-auto shadow-2xl border border-[#8DBBE8]">
            <div className="bg-[#101D35] text-white px-6 py-4 flex justify-between items-center border-b-2 border-[#8DBBE8]">
              <div>
                <div className="text-xs font-mono text-[#8DBBE8]">
                  {selected.inspection_id || selected.scan_id} • {selected.scan_id} • Product {selected.product_id}
                </div>
                <h3 className="font-bold">{selected.product_context.product_name}</h3>
              </div>
              <div className="flex items-center gap-2">
                {onOpenEvidence && (
                  <button
                    type="button"
                    onClick={() => {
                      const sid = selected.scan_id;
                      setSelected(null);
                      onOpenEvidence(sid);
                    }}
                    className="px-3 py-1.5 rounded-lg bg-[#8DBBE8] hover:bg-[#8DBBE8] text-[#101D35] text-xs font-bold cursor-pointer"
                  >
                    Open Evidence Viewer →
                  </button>
                )}
                <button onClick={() => setSelected(null)} aria-label="Close modal" className="cursor-pointer"><X className="w-5 h-5" /></button>
              </div>
            </div>

            <div className="px-6 pt-3 border-b border-slate-200 flex gap-2">
              <button
                onClick={() => setModalTab('overview')}
                className={`px-3 py-2 text-xs font-bold border-b-2 cursor-pointer ${
                  modalTab === 'overview' ? 'border-[#8DBBE8] text-[#101D35]' : 'border-transparent text-slate-500'
                }`}
              >
                Overview, Notes &amp; Lifecycle
              </button>
              <button
                onClick={() => setModalTab('audit')}
                className={`px-3 py-2 text-xs font-bold border-b-2 flex items-center gap-1 cursor-pointer ${
                  modalTab === 'audit' ? 'border-[#8DBBE8] text-[#101D35]' : 'border-transparent text-slate-500'
                }`}
              >
                <History className="w-3.5 h-3.5" /> Full Audit Trail ({auditTrail?.review_history.length || 0})
              </button>
              <button
                onClick={() => setModalTab('reports')}
                className={`px-3 py-2 text-xs font-bold border-b-2 flex items-center gap-1 cursor-pointer ${
                  modalTab === 'reports' ? 'border-[#8DBBE8] text-[#101D35]' : 'border-transparent text-slate-500'
                }`}
              >
                <FileText className="w-3.5 h-3.5" /> Compliance Reports ({selected.generated_reports?.length || 0})
              </button>
            </div>

            {modalTab === 'overview' ? (
              <div className="p-6 space-y-5 text-xs">
                {modalError && (
                  <div className="bg-red-50 border border-red-200 text-red-800 rounded-lg p-2.5 text-xs">
                    {modalError}
                  </div>
                )}
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 bg-slate-50 border border-slate-200 rounded-xl p-3">
                  <div><span className="text-slate-500">Status:</span><div className="font-bold">{selected.inspection_status}</div></div>
                  <div><span className="text-slate-500">Inspector:</span><div className="font-bold">{selected.inspector?.full_name || selected.created_by}</div></div>
                  <div><span className="text-slate-500">Rule Snapshot:</span><div className="font-mono font-bold">{selected.rule_set_snapshot_id}</div></div>
                  <div><span className="text-slate-500">Reopen Count:</span><div className="font-bold">{selected.reopen_count}</div></div>
                </div>

                {selected.workflow_explanation && (
                  <div className="nv-notice-banner p-3.5 space-y-1.5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-bold text-[#101D35]">Workflow Status Explanation ({selected.workflow_explanation.status})</span>
                      <span className="font-mono text-[11px] font-bold px-2 py-0.5 rounded bg-white border border-slate-200 text-[#101D35]">
                        Reviewer: {selected.workflow_explanation.assigned_reviewer}
                      </span>
                    </div>
                    <p className="text-slate-700">{selected.workflow_explanation.summary}</p>
                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 pt-1 text-[11px] text-slate-600">
                      <div><strong>Workflow Stage:</strong> {selected.workflow_explanation.workflow_stage}</div>
                      <div>
                        <strong>Evaluated / Submitted:</strong>{' '}
                        {selected.workflow_explanation.submitted_or_evaluated_at
                          ? formatIstDateTime(selected.workflow_explanation.submitted_or_evaluated_at)
                          : 'N/A'}
                      </div>
                      <div><strong>Pending Action:</strong> {selected.workflow_explanation.pending_action}</div>
                    </div>
                    {selected.workflow_explanation.return_reason && (
                      <div className="text-red-800 text-[11px]">
                        <strong>Return Reason:</strong> {selected.workflow_explanation.return_reason}
                      </div>
                    )}
                    {selected.workflow_explanation.approval_date && (
                      <div className="text-emerald-800 text-[11px]">
                        <strong>Approved On:</strong> {formatIstDateTime(selected.workflow_explanation.approval_date)}
                      </div>
                    )}
                  </div>
                )}

                {/* Complete / Approve / Return / Reopen Controls */}
                {canWriteNotesOrComplete && (
                  <div className="border border-slate-200 rounded-xl p-4 space-y-2 bg-[#F2F5F8]/40">
                    <div className="font-bold text-[#101D35]">Inspection Lifecycle Controls</div>
                    <input
                      value={transitionReason}
                      onChange={(e) => setTransitionReason(e.target.value)}
                      placeholder="Reason for completing, approving, returning, or reopening inspection..."
                      className="w-full px-3 py-2 border border-slate-300 rounded-lg bg-white"
                    />
                    <div className="flex flex-wrap gap-2">
                      {selected.inspection_status !== 'COMPLETED' && selected.inspection_status !== 'APPROVED' && (
                        <button
                          type="button"
                          disabled={actionLoading}
                          onClick={() => void handleComplete()}
                          className="flex items-center gap-1 px-3 py-1.5 rounded-lg bg-emerald-700 text-white font-semibold disabled:opacity-60 cursor-pointer"
                        >
                          <CheckCircle2 className="w-3.5 h-3.5" /> Submit / Complete
                        </button>
                      )}
                      {canReview && (
                        <>
                          {canApproveSelected ? (
                            <button
                              type="button"
                              disabled={actionLoading}
                              onClick={() => void handleApproveOrReturn('approve')}
                              className="flex items-center gap-1 px-3 py-1.5 rounded-lg bg-[#101D35] text-[#8DBBE8] font-semibold disabled:opacity-60 cursor-pointer"
                            >
                              Approve Results
                            </button>
                          ) : (
                            <span
                              title="Creators cannot approve their own inspection"
                              className="inline-flex items-center px-3 py-1.5 rounded-lg bg-slate-200 text-slate-600 font-semibold cursor-not-allowed"
                            >
                              Self-Approval Blocked
                            </span>
                          )}
                          <button
                            type="button"
                            disabled={actionLoading}
                            onClick={() => void handleApproveOrReturn('return')}
                            className="flex items-center gap-1 px-3 py-1.5 rounded-lg bg-red-700 text-white font-semibold disabled:opacity-60 cursor-pointer"
                          >
                            Return for Correction
                          </button>
                        </>
                      )}
                      {canReopenSelected && (
                        <button
                          type="button"
                          disabled={actionLoading}
                          onClick={() => void handleReopen()}
                          className="nv-btn-ice flex items-center gap-1 px-3 py-1.5 rounded-lg font-bold disabled:opacity-60 cursor-pointer"
                        >
                          <RotateCcw className="w-3.5 h-3.5" /> Reopen Inspection
                        </button>
                      )}
                    </div>
                  </div>
                )}

                {/* Inspection Notes */}
                <div className="space-y-2">
                  <div className="font-bold text-[#101D35]">Inspection Notes ({selected.inspection_notes.length})</div>
                  {canWriteNotesOrComplete && (
                    <form onSubmit={handleAddNote} className="flex gap-2">
                      <input
                        required
                        minLength={2}
                        value={noteText}
                        onChange={(e) => setNoteText(e.target.value)}
                        placeholder="Add field inspection note..."
                        className="flex-1 px-3 py-2 border border-slate-300 rounded-lg"
                      />
                      <button
                        type="submit"
                        disabled={actionLoading}
                        className="px-4 py-2 rounded-lg bg-[#101D35] text-white font-semibold disabled:opacity-60 cursor-pointer"
                      >
                        {actionLoading ? 'Saving...' : 'Add Note'}
                      </button>
                    </form>
                  )}
                  <div className="space-y-1.5">
                    {selected.inspection_notes.map((n) => (
                      <div key={n.note_id} className="border border-slate-200 rounded-lg p-2.5 bg-slate-50">
                        <div className="flex justify-between font-semibold text-[#101D35]">
                          <span>{n.author_email} ({n.author_role})</span>
                          <span className="text-slate-500">{formatIstDateTime(n.created_at)}</span>
                        </div>
                        <p className="text-slate-700 mt-1">{n.text}</p>
                      </div>
                    ))}
                  </div>
                </div>

                {/* Linked Images */}
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  {selected.images.map((img) => (
                    <div key={img.image_id} className="border border-slate-200 rounded-xl p-3 space-y-2">
                      <div className="flex justify-between font-bold text-[#101D35]">
                        <span className="uppercase">{img.side} — {img.original_filename}</span>
                        <span>{img.quality.quality_score}/100 ({img.quality.readability_status})</span>
                      </div>
                      {previewUrls[img.image_id] && (
                        <img src={previewUrls[img.image_id]} alt={img.side} className="w-full h-40 object-contain rounded bg-slate-50" />
                      )}
                    </div>
                  ))}
                </div>
              </div>
            ) : modalTab === 'audit' ? (
              <div className="p-6 space-y-4 text-xs">
                <div>
                  <h4 className="font-bold text-[#101D35] mb-2">Inspection &amp; Review History</h4>
                  <div className="space-y-1.5">
                    {(!auditTrail || auditTrail.review_history.length === 0) ? (
                      <div className="p-4 text-center text-slate-500 border border-dashed border-slate-200 rounded-lg">
                        No inspection review events recorded yet.
                      </div>
                    ) : (
                      auditTrail.review_history.map((h) => (
                        <div key={h.action_id} className="border border-slate-200 rounded-lg p-2.5 bg-slate-50">
                          <div className="flex justify-between font-bold text-[#101D35]">
                            <span>{h.action_type}</span>
                            <span className="font-normal text-slate-500">{formatIstDateTime(h.timestamp)}</span>
                          </div>
                          <p className="text-slate-700">{h.summary}</p>
                          <div className="text-slate-500">By: {h.actor_email} ({h.actor_role})</div>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              </div>
            ) : (
              <div className="p-6">
                <ReportsPanel scanId={selected.scan_id} user={user} />
              </div>
            )}
          </div>
        </div>
      )}

      {deleteTarget && (
        <div role="dialog" aria-modal="true" aria-label="Confirm inspection deletion" className="fixed inset-0 bg-black/50 z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl max-w-md w-full shadow-2xl border border-red-300 overflow-hidden">
            <div className="bg-[#101D35] text-white px-5 py-3.5 flex justify-between items-center border-b-2 border-[#8DBBE8]">
              <h3 className="font-bold text-sm">Confirm Inspection Deletion</h3>
              <button type="button" aria-label="Close confirmation modal" onClick={() => setDeleteTarget(null)} className="cursor-pointer"><X className="w-4 h-4" /></button>
            </div>
            <div className="p-5 space-y-3 text-xs text-slate-700">
              <p>
                Delete inspection <strong>{deleteTarget.inspection_id || deleteTarget.scan_id}</strong> ({deleteTarget.product_name}) and its uploaded inspection storage folder?
              </p>
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  disabled={deleting}
                  onClick={() => setDeleteTarget(null)}
                  className="px-3 py-1.5 rounded border border-slate-300 text-slate-700 font-semibold cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  disabled={deleting}
                  onClick={() => void handleDelete(deleteTarget.scan_id)}
                  className="px-3.5 py-1.5 rounded bg-red-700 hover:bg-red-800 text-white font-semibold disabled:opacity-60 cursor-pointer"
                >
                  {deleting ? 'Deleting...' : 'Delete Scan'}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
