import React, { useEffect, useState } from 'react';
import {
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  ClipboardList,
  Eye,
  FileText,
  History,
  RotateCcw,
  Search,
  Trash2,
  X,
} from 'lucide-react';
import { inspectionsApi } from '../api/inspectionsApi';
import { getStoredToken } from '../api/client';
import { ReportsPanel } from '../components/reports/ReportsPanel';
import type {
  InspectionAuditTrailResponse,
  InspectionListItem,
  InspectionScanResponse,
  InspectionStatusEnum,
  ReadabilityStatus,
} from '../types/inspection';
import type { UserPublic } from '../types/rule';

const QUALITY_BADGE: Record<ReadabilityStatus, string> = {
  GOOD: 'bg-emerald-100 text-emerald-900 border-emerald-300',
  FAIR: 'bg-amber-100 text-amber-900 border-amber-300',
  POOR: 'bg-red-100 text-red-900 border-red-300',
};

const INSP_BADGE: Record<InspectionStatusEnum, string> = {
  OPEN: 'bg-sky-100 text-sky-900 border-sky-300',
  IN_REVIEW: 'bg-amber-100 text-amber-900 border-amber-300',
  COMPLETED: 'bg-emerald-100 text-emerald-900 border-emerald-300',
  APPROVED: 'bg-emerald-200 text-emerald-950 border-emerald-400',
  RETURNED: 'bg-red-100 text-red-900 border-red-300',
  REOPENED: 'bg-purple-100 text-purple-900 border-purple-300',
};

export const InspectionsListPage: React.FC<{
  user: UserPublic;
  onOpenOcr?: (scanId: string) => void;
  onOpenEvidence?: (scanId: string) => void;
}> = ({ user, onOpenOcr, onOpenEvidence }) => {
  const [items, setItems] = useState<InspectionListItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);

  const [search, setSearch] = useState('');
  const [category, setCategory] = useState('');
  const [inspStatus, setInspStatus] = useState('');
  const [issueType, setIssueType] = useState('');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [sortBy, setSortBy] = useState('created_at');
  const [sortDir, setSortDir] = useState<'desc' | 'asc'>('desc');

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [modalError, setModalError] = useState<string | null>(null);
  const [actionLoading, setActionLoading] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<InspectionListItem | null>(null);
  const [deleting, setDeleting] = useState(false);

  const [selected, setSelected] = useState<InspectionScanResponse | null>(null);
  const [auditTrail, setAuditTrail] = useState<InspectionAuditTrailResponse | null>(null);
  const [previewUrls, setPreviewUrls] = useState<Record<string, string>>({});
  const [noteText, setNoteText] = useState('');
  const [transitionReason, setTransitionReason] = useState('');
  const [modalTab, setModalTab] = useState<'overview' | 'audit' | 'reports'>('overview');

  const canReview = user.role === 'reviewer' || user.role === 'admin';
  const isCreator = selected
    ? selected.created_by.trim().toLowerCase() === user.email.trim().toLowerCase()
    : false;
  const canApproveSelected = canReview && !isCreator;
  const canReopenSelected = selected
    ? canReview
      ? ['COMPLETED', 'APPROVED', 'RETURNED'].includes(selected.inspection_status)
      : user.role === 'inspector' && selected.inspection_status === 'RETURNED'
    : false;

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await inspectionsApi.manage({
        search,
        category,
        inspection_status: inspStatus,
        issue_type: issueType,
        date_from: dateFrom,
        date_to: dateTo,
        sort_by: sortBy,
        sort_dir: sortDir,
        page,
        page_size: 10,
      });
      setItems(res.items);
      setTotal(res.total);
      setTotalPages(res.total_pages);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load inspections');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
  }, [search, category, inspStatus, issueType, dateFrom, dateTo, sortBy, sortDir, page]);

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
    } catch (err) {
      setModalError(err instanceof Error ? err.message : 'Failed to add note');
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
    } catch (err) {
      setModalError(err instanceof Error ? err.message : 'Failed to complete inspection');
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
    } catch (err) {
      setModalError(err instanceof Error ? err.message : 'Failed to reopen inspection');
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
      } else {
        await inspectionsApi.returnInspection(selected.scan_id, transitionReason.trim());
      }
      setTransitionReason('');
      await openDetail(selected.scan_id);
      await load();
    } catch (err) {
      setModalError(err instanceof Error ? err.message : 'Review action failed');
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
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to delete inspection');
    } finally {
      setDeleting(false);
    }
  };

  return (
    <div className="space-y-4 nv-fade-in">
      <div className="nv-card border-l-4 border-l-[#C89B3C] p-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-bold text-[#0F1E36] flex items-center gap-2">
            <ClipboardList className="w-5 h-5 text-[#C89B3C]" />
            Inspection Management &amp; Audit Ledger ({total})
          </h2>
          <p className="text-xs text-slate-600">
            Search, filter, manage inspection notes, complete or reopen cases, and inspect full audit trails.
          </p>
        </div>
      </div>

      {error && <div className="bg-red-50 border border-red-200 text-red-800 rounded-xl p-3 text-sm">{error}</div>}

      {/* Multi-Facet Search & Filter Bar */}
      <div className="bg-white rounded-xl border border-slate-200 p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-3 text-xs">
        <div className="relative lg:col-span-2">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
          <input
            value={search}
            onChange={(e) => {
              setPage(1);
              setSearch(e.target.value);
            }}
            placeholder="Search Product Name, Scan ID, or Inspection ID..."
            className="w-full pl-9 pr-3 py-2 border border-slate-300 rounded-lg text-sm"
          />
        </div>
        <select
          value={category}
          onChange={(e) => {
            setPage(1);
            setCategory(e.target.value);
          }}
          className="px-2.5 py-2 border border-slate-300 rounded-lg bg-white"
        >
          <option value="">All Categories</option>
          <option value="retail_non_food">Retail Non-Food</option>
          <option value="retail_food">Retail Food / Beverage</option>
          <option value="cosmetics_toiletries">Cosmetics &amp; Toiletries</option>
          <option value="electronics">Electronics</option>
          <option value="imported_retail">Imported Retail</option>
          <option value="medical_devices">Medical Devices</option>
        </select>
        <select
          aria-label="Filter by inspection status"
          value={inspStatus}
          onChange={(e) => {
            setPage(1);
            setInspStatus(e.target.value);
          }}
          className="px-2.5 py-2 border border-slate-300 rounded-lg bg-white"
        >
          <option value="">All Inspection Statuses</option>
          <option value="OPEN">OPEN</option>
          <option value="IN_REVIEW">IN_REVIEW</option>
          <option value="COMPLETED">COMPLETED</option>
          <option value="APPROVED">APPROVED</option>
          <option value="RETURNED">RETURNED</option>
          <option value="REOPENED">REOPENED</option>
        </select>
        <select
          value={issueType}
          onChange={(e) => {
            setPage(1);
            setIssueType(e.target.value);
          }}
          className="px-2.5 py-2 border border-slate-300 rounded-lg bg-white"
        >
          <option value="">All Issue Types</option>
          <option value="PASS">PASS</option>
          <option value="POTENTIAL_ISSUE">POTENTIAL ISSUE</option>
          <option value="REVIEW_REQUIRED">REVIEW REQUIRED</option>
          <option value="NOT_DETECTED">NOT DETECTED</option>
          <option value="NOT_APPLICABLE">NOT APPLICABLE</option>
        </select>
        <div className="flex gap-1.5">
          <input
            type="date"
            value={dateFrom}
            onChange={(e) => {
              setPage(1);
              setDateFrom(e.target.value);
            }}
            className="w-1/2 px-2 py-1.5 border border-slate-300 rounded-lg"
            title="From date"
          />
          <input
            type="date"
            value={dateTo}
            onChange={(e) => {
              setPage(1);
              setDateTo(e.target.value);
            }}
            className="w-1/2 px-2 py-1.5 border border-slate-300 rounded-lg"
            title="To date"
          />
        </div>
        <div className="lg:col-span-6 flex flex-wrap items-center justify-between gap-2 pt-1 border-t border-slate-100">
          <span className="text-slate-500">Sort inspections by:</span>
          <div className="flex items-center gap-2">
            <select
              aria-label="Sort inspections field"
              value={sortBy}
              onChange={(e) => {
                setPage(1);
                setSortBy(e.target.value);
              }}
              className="px-2.5 py-1.5 border border-slate-300 rounded-lg bg-white"
            >
              <option value="created_at">Created Date</option>
              <option value="product_name">Product Name</option>
              <option value="inspection_status">Status</option>
              <option value="quality">Image Quality</option>
            </select>
            <select
              aria-label="Sort direction"
              value={sortDir}
              onChange={(e) => {
                setPage(1);
                setSortDir(e.target.value as 'asc' | 'desc');
              }}
              className="px-2.5 py-1.5 border border-slate-300 rounded-lg bg-white"
            >
              <option value="desc">Newest / Desc</option>
              <option value="asc">Oldest / Asc</option>
            </select>
          </div>
        </div>
      </div>

      {/* Table */}
      <div className="bg-white rounded-xl border border-slate-200 overflow-x-auto shadow-sm">
        <table className="w-full text-left border-collapse">
          <thead>
            <tr className="bg-[#0F1E36] text-white text-xs uppercase tracking-wider">
              <th className="py-3 px-4">Inspection / Scan ID</th>
              <th className="py-3 px-4">Product &amp; Category</th>
              <th className="py-3 px-4">Inspector</th>
              <th className="py-3 px-4">Reviewer</th>
              <th className="py-3 px-4">Status</th>
              <th className="py-3 px-4">Quality &amp; Issues</th>
              <th className="py-3 px-4">Date</th>
              <th className="py-3 px-4">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200 text-sm">
            {loading ? (
              <tr><td colSpan={8} className="py-8 text-center text-slate-500">Loading inspections from MongoDB...</td></tr>
            ) : items.length === 0 ? (
              <tr><td colSpan={8} className="py-8 text-center text-slate-500">No matching inspections found.</td></tr>
            ) : (
              items.map((item) => (
                <tr key={item.scan_id} className="hover:bg-slate-50">
                  <td className="py-3 px-4 font-mono text-xs">
                    <div className="font-bold text-[#0F1E36]">{item.inspection_id || item.scan_id}</div>
                    <div className="text-[11px] text-slate-500">{item.scan_id}</div>
                  </td>
                  <td className="py-3 px-4">
                    <div className="font-semibold text-[#0F1E36]">{item.product_name}</div>
                    <div className="text-xs text-slate-500">{item.brand || '—'} • {item.category}</div>
                  </td>
                  <td className="py-3 px-4 text-xs">
                    <div className="font-semibold text-[#0F1E36]">{item.inspector_name || item.created_by}</div>
                    <div className="text-[11px] text-slate-500">{item.inspector_email || item.created_by}</div>
                  </td>
                  <td className="py-3 px-4 text-xs text-slate-600">
                    {item.reviewer_email ? (
                      <span className="font-mono text-[11px] text-[#0F1E36]">{item.reviewer_email}</span>
                    ) : (
                      <span className="text-slate-400">Pending Review</span>
                    )}
                  </td>
                  <td className="py-3 px-4 text-xs">
                    <span className={`px-2 py-0.5 rounded border font-bold ${INSP_BADGE[item.inspection_status]}`}>
                      {item.inspection_status}
                    </span>
                    {item.reopen_count > 0 && (
                      <div className="text-[10px] text-purple-800 mt-0.5">Reopened ×{item.reopen_count}</div>
                    )}
                  </td>
                  <td className="py-3 px-4 text-xs space-y-1">
                    <span className={`inline-block px-2 py-0.5 rounded border font-bold ${QUALITY_BADGE[item.overall_readability_status]}`}>
                      Q: {item.overall_image_quality_score}/100
                    </span>
                    <div className="font-mono text-[11px] whitespace-nowrap">
                      <span className="text-emerald-700 font-bold" title="Passed">{item.verified_count}P</span> /{' '}
                      <span className="text-red-700 font-bold" title="Potential Issues">{item.potential_issue_count}I</span> /{' '}
                      <span className="text-amber-700 font-bold" title="Review Required">{item.review_required_count}R</span> /{' '}
                      <span className="text-slate-700 font-bold" title="Not Detected">{item.not_detected_count ?? 0}ND</span> /{' '}
                      <span className="text-indigo-700 font-bold" title="Not Applicable">{item.not_applicable_count ?? 0}NA</span>
                    </div>
                  </td>
                  <td className="py-3 px-4 text-xs text-slate-600">
                    {new Date(item.created_at).toLocaleString()}
                  </td>
                  <td className="py-3 px-4">
                    <div className="flex flex-wrap items-center gap-1.5">
                      {onOpenEvidence && (
                        <button
                          onClick={() => onOpenEvidence(item.scan_id)}
                          className="px-2.5 py-1 rounded bg-[#0F1E36] text-[#DDB75F] text-xs font-bold border border-[#C89B3C] cursor-pointer"
                        >
                          Evidence
                        </button>
                      )}
                      {onOpenOcr && (
                        <button
                          onClick={() => onOpenOcr(item.scan_id)}
                          className="px-2.5 py-1 rounded bg-[#C89B3C] text-[#0A1628] text-xs font-bold cursor-pointer"
                        >
                          OCR
                        </button>
                      )}
                      <button
                        onClick={() => void openDetail(item.scan_id)}
                        className="flex items-center gap-1 px-2 py-1 rounded border border-slate-300 text-[#0F1E36] text-xs cursor-pointer"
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
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {/* Pagination */}
      <div className="flex items-center justify-between text-xs text-slate-600">
        <span>Showing page {page} of {totalPages} ({total} inspections)</span>
        <div className="flex gap-2">
          <button
            disabled={page <= 1}
            onClick={() => setPage((p) => p - 1)}
            className="flex items-center gap-1 px-3 py-1.5 rounded border border-slate-300 bg-white disabled:opacity-40 cursor-pointer"
          >
            <ChevronLeft className="w-3.5 h-3.5" /> Prev
          </button>
          <button
            disabled={page >= totalPages}
            onClick={() => setPage((p) => p + 1)}
            className="flex items-center gap-1 px-3 py-1.5 rounded border border-slate-300 bg-white disabled:opacity-40 cursor-pointer"
          >
            Next <ChevronRight className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      {/* Inspection Management Modal (Notes, Complete/Reopen, Audit Trail) */}
      {selected && (
        <div role="dialog" aria-modal="true" aria-label={`Inspection ${selected.inspection_id || selected.scan_id}`} className="fixed inset-0 bg-black/50 z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl max-w-4xl w-full max-h-[90vh] overflow-y-auto shadow-2xl border border-[#C89B3C]">
            <div className="bg-[#0F1E36] text-white px-6 py-4 flex justify-between items-center border-b-2 border-[#C89B3C]">
              <div>
                <div className="text-xs font-mono text-[#DDB75F]">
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
                    className="px-3 py-1.5 rounded-lg bg-[#C89B3C] hover:bg-[#DDB75F] text-[#0A1628] text-xs font-bold cursor-pointer"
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
                  modalTab === 'overview' ? 'border-[#C89B3C] text-[#0F1E36]' : 'border-transparent text-slate-500'
                }`}
              >
                Overview, Notes &amp; Lifecycle
              </button>
              <button
                onClick={() => setModalTab('audit')}
                className={`px-3 py-2 text-xs font-bold border-b-2 flex items-center gap-1 cursor-pointer ${
                  modalTab === 'audit' ? 'border-[#C89B3C] text-[#0F1E36]' : 'border-transparent text-slate-500'
                }`}
              >
                <History className="w-3.5 h-3.5" /> Full Audit Trail ({auditTrail?.review_history.length || 0})
              </button>
              <button
                onClick={() => setModalTab('reports')}
                className={`px-3 py-2 text-xs font-bold border-b-2 flex items-center gap-1 cursor-pointer ${
                  modalTab === 'reports' ? 'border-[#C89B3C] text-[#0F1E36]' : 'border-transparent text-slate-500'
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

                {/* Complete / Approve / Return / Reopen Controls */}
                {canWriteNotesOrComplete && (
                  <div className="border border-slate-200 rounded-xl p-4 space-y-2 bg-[#FBF5E6]/40">
                    <div className="font-bold text-[#0F1E36]">Inspection Lifecycle Controls</div>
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
                              className="flex items-center gap-1 px-3 py-1.5 rounded-lg bg-[#0F1E36] text-[#DDB75F] font-semibold disabled:opacity-60 cursor-pointer"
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
                          className="flex items-center gap-1 px-3 py-1.5 rounded-lg bg-purple-700 text-white font-semibold disabled:opacity-60 cursor-pointer"
                        >
                          <RotateCcw className="w-3.5 h-3.5" /> Reopen Inspection
                        </button>
                      )}
                    </div>
                  </div>
                )}

                {/* Inspection Notes */}
                <div className="space-y-2">
                  <div className="font-bold text-[#0F1E36]">Inspection Notes ({selected.inspection_notes.length})</div>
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
                        className="px-4 py-2 rounded-lg bg-[#0F1E36] text-white font-semibold disabled:opacity-60 cursor-pointer"
                      >
                        {actionLoading ? 'Saving...' : 'Add Note'}
                      </button>
                    </form>
                  )}
                  <div className="space-y-1.5">
                    {selected.inspection_notes.map((n) => (
                      <div key={n.note_id} className="border border-slate-200 rounded-lg p-2.5 bg-slate-50">
                        <div className="flex justify-between font-semibold text-[#0F1E36]">
                          <span>{n.author_email} ({n.author_role})</span>
                          <span className="text-slate-500">{new Date(n.created_at).toLocaleString()}</span>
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
                      <div className="flex justify-between font-bold text-[#0F1E36]">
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
                  <h4 className="font-bold text-[#0F1E36] mb-2">Inspection Review History</h4>
                  <div className="space-y-1.5">
                    {auditTrail?.review_history.map((h) => (
                      <div key={h.action_id} className="border border-slate-200 rounded-lg p-2.5 bg-slate-50">
                        <div className="flex justify-between font-bold text-[#0F1E36]">
                          <span>{h.action_type}</span>
                          <span className="font-normal text-slate-500">{new Date(h.timestamp).toLocaleString()}</span>
                        </div>
                        <p className="text-slate-700">{h.summary}</p>
                        <div className="text-slate-500">By: {h.actor_email} ({h.actor_role})</div>
                      </div>
                    ))}
                  </div>
                </div>
                <div>
                  <h4 className="font-bold text-[#0F1E36] mb-2">System Audit Logs</h4>
                  <div className="space-y-1.5">
                    {auditTrail?.system_audit_logs.map((a, idx) => (
                      <div key={idx} className="border border-slate-200 rounded-lg p-2 font-mono text-[11px]">
                        [{new Date(a.timestamp).toLocaleString()}] {a.action} — {a.actor_email}
                      </div>
                    ))}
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
            <div className="bg-[#0F1E36] text-white px-5 py-3.5 flex justify-between items-center border-b-2 border-[#C89B3C]">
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
