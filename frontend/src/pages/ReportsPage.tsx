import React, { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { ArrowRight, FileCheck2, Search } from 'lucide-react';
import { inspectionsApi } from '../api/inspectionsApi';
import { ReportsPanel } from '../components/reports/ReportsPanel';
import { EmptyState, ErrorBanner, LoadingCard, PageHeader, StatusBadge } from '../components/ui/DesignPrimitives';
import type { InspectionListItem } from '../types/inspection';
import type { UserPublic } from '../types/rule';
import { ACTIVE_FOOD_CATEGORIES, getCategoryLabel } from '../utils/categories';
import { formatIstDate } from '../utils/dateTime';

interface Props {
  user: UserPublic;
  onOpenEvidence: (scanId: string) => void;
}

export const ReportsPage: React.FC<Props> = ({ user, onOpenEvidence }) => {
  const [searchParams, setSearchParams] = useSearchParams();
  const initialScanId = searchParams.get('scan_id') || '';

  const [items, setItems] = useState<InspectionListItem[]>([]);
  const [search, setSearch] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [selectedScanId, setSelectedScanId] = useState(initialScanId);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = async (q?: string, cat?: string) => {
    setLoading(true);
    setError(null);
    try {
      const res = await inspectionsApi.manage({
        search: q || undefined,
        category: cat || undefined,
        page: 1,
        page_size: 50,
      });
      setItems(res.items);
      if (res.items.length > 0 && (!selectedScanId || !res.items.some((i) => i.scan_id === selectedScanId))) {
        const firstId = res.items[0].scan_id;
        setSelectedScanId(firstId);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load inspections for reporting');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load(search, categoryFilter);
  }, [search, categoryFilter]);

  const filteredItems = statusFilter
    ? items.filter((i) => i.inspection_status === statusFilter)
    : items;

  const selectedItem = items.find((i) => i.scan_id === selectedScanId) || null;
  const inReviewCount = items.filter((i) => i.inspection_status === 'IN_REVIEW').length;
  const approvedCount = items.filter((i) => i.inspection_status === 'APPROVED').length;
  const issuesCount = items.filter((i) => i.potential_issue_count > 0).length;

  const handleSelect = (scanId: string) => {
    setSelectedScanId(scanId);
    if (scanId) {
      setSearchParams({ scan_id: scanId });
    } else {
      setSearchParams({});
    }
  };

  return (
    <div className="space-y-4 nv-fade-in">
      <PageHeader
        icon={<FileCheck2 className="w-5 h-5" />}
        title="Inspection-Support Reports"
        subtitle="Generate, download, and attach supporting photos for preliminary PDF and editable DOCX inspection-support reports (not an official certificate)."
        breadcrumbs={[{ label: 'Dashboard', to: '/' }, { label: 'Reports' }]}
        actions={
          <div className="flex flex-wrap items-center gap-2 w-full sm:w-auto">
            <select
              aria-label="Filter report inspections by food category"
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value)}
              className="nv-select px-3 py-1.5 text-xs"
            >
              <option value="">All Categories</option>
              {ACTIVE_FOOD_CATEGORIES.map((cat) => (
                <option key={cat.value} value={cat.value}>
                  {cat.label}
                </option>
              ))}
            </select>
            <select
              aria-label="Filter report inspections by workflow status"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="nv-select px-3 py-1.5 text-xs"
            >
              <option value="">All Statuses ({items.length})</option>
              <option value="IN_REVIEW">In Review ({inReviewCount})</option>
              <option value="APPROVED">Approved ({approvedCount})</option>
              <option value="RETURNED">Returned</option>
            </select>
            <div className="relative w-full sm:w-56">
              <Search className="w-4 h-4 text-[#172B49]/50 absolute left-3 top-2" />
              <input
                aria-label="Filter inspections for reports"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Filter product or ID..."
                className="nv-input w-full pl-9 pr-3 py-1.5 text-xs"
              />
            </div>
            {(search || statusFilter || categoryFilter) && (
              <button
                type="button"
                onClick={() => {
                  setSearch('');
                  setCategoryFilter('');
                  setStatusFilter('');
                }}
                className="nv-btn-secondary px-3 py-1.5 rounded-lg text-xs font-semibold cursor-pointer"
              >
                Clear Filters
              </button>
            )}
          </div>
        }
      />

      {/* Compact Report Overview Strip */}
      <div className="nv-card grid grid-cols-2 sm:grid-cols-4 divide-y sm:divide-y-0 sm:divide-x divide-[#B9C9D9]/60 text-xs">
        <div className="px-4 py-3">
          <div className="text-[11px] font-semibold text-[#172B49]/70 uppercase tracking-wide">Inspections</div>
          <div className="text-xl font-extrabold text-[#101D35] mt-0.5">{items.length}</div>
        </div>
        <div className="px-4 py-3">
          <div className="text-[11px] font-semibold text-[#172B49]/70 uppercase tracking-wide">In Review</div>
          <div className="text-xl font-extrabold text-[#172B49] mt-0.5">{inReviewCount}</div>
        </div>
        <div className="px-4 py-3">
          <div className="text-[11px] font-semibold text-[#172B49]/70 uppercase tracking-wide">Approved</div>
          <div className="text-xl font-extrabold text-emerald-700 mt-0.5">{approvedCount}</div>
        </div>
        <div className="px-4 py-3">
          <div className="text-[11px] font-semibold text-[#172B49]/70 uppercase tracking-wide">With Issues</div>
          <div className="text-xl font-extrabold text-red-700 mt-0.5">{issuesCount}</div>
        </div>
      </div>

      {error && <ErrorBanner message={error} onRetry={() => void load(search)} />}

      {loading ? (
        <LoadingCard message="Loading persisted inspections for reporting..." />
      ) : filteredItems.length === 0 ? (
        <EmptyState
          icon={<FileCheck2 className="w-5 h-5" />}
          title="No matching inspections available"
          description="Scan a packaged product or clear filters to generate preliminary PDF and DOCX compliance reports."
        />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
          {/* Left: Inspection Selector */}
          <div className="lg:col-span-4 min-w-0 nv-card overflow-hidden">
            <div className="nv-panel-header px-4 py-2.5 text-xs font-bold uppercase tracking-wider">
              Select Inspection ({filteredItems.length})
            </div>
            <div className="divide-y divide-[#B9C9D9]/45 max-h-[540px] overflow-y-auto">
              {filteredItems.map((item) => {
                const active = item.scan_id === selectedScanId;
                return (
                  <button
                    key={item.scan_id}
                    type="button"
                    onClick={() => handleSelect(item.scan_id)}
                    className={`w-full text-left p-3.5 transition cursor-pointer ${
                      active ? 'bg-[#EBF3FB]/70 border-l-4 border-l-[#8DBBE8]' : 'hover:bg-[#F2F5F8]'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono text-xs font-bold text-[#101D35]">
                        {item.inspection_id || item.scan_id}
                      </span>
                      <StatusBadge status={item.inspection_status} />
                    </div>
                    <div className="text-xs font-semibold text-[#101D35] mt-1">{item.product_name}</div>
                    <div className="text-[11px] text-[#172B49]/70">{getCategoryLabel(item.category)}</div>
                    <div className="text-[11px] text-[#172B49]/65 flex justify-between mt-1">
                      <span>{item.scan_id}</span>
                      <span>{formatIstDate(item.created_at)}</span>
                    </div>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Right: Reports Panel for Selected Inspection */}
          <div className="lg:col-span-8 min-w-0 space-y-4">
            {selectedItem && (
              <div className="nv-card p-4 space-y-2.5">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <div className="text-[11px] font-mono text-[#172B49]/75 font-bold">
                      {selectedItem.inspection_id || selectedItem.scan_id} • {selectedItem.scan_id}
                    </div>
                    <div className="flex flex-wrap items-center gap-2 mt-0.5">
                      <h3 className="text-sm font-bold text-[#101D35]">{selectedItem.product_name}</h3>
                      <StatusBadge status={selectedItem.inspection_status} />
                    </div>
                    <div className="text-xs text-[#172B49]/75 mt-1 font-mono">
                      {selectedItem.verified_count} Pass • {selectedItem.potential_issue_count} Issue •{' '}
                      {selectedItem.review_required_count} Review • {selectedItem.not_detected_count ?? 0} Not Detected •{' '}
                      {selectedItem.not_applicable_count ?? 0} N/A
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => onOpenEvidence(selectedItem.scan_id)}
                    className="nv-btn-navy inline-flex items-center gap-1.5 px-3.5 py-2 rounded-full text-xs font-semibold cursor-pointer"
                  >
                    <span>Open Evidence Viewer</span>
                    <ArrowRight className="w-3.5 h-3.5 text-[#8DBBE8]" />
                  </button>
                </div>

                {(selectedItem.potential_issue_count > 0 ||
                  selectedItem.review_required_count > 0 ||
                  (selectedItem.not_detected_count ?? 0) > 0 ||
                  selectedItem.image_count < 3) && (
                  <div className="bg-[#EAF3FC] border border-[#8DBBE8] rounded-xl px-3 py-2 text-[11px] text-[#101D35] space-y-0.5">
                    <div className="font-bold">Unresolved Items &amp; Evidence Coverage Included in Report:</div>
                    <div>
                      • Open screening findings: {selectedItem.potential_issue_count} Potential Issue(s),{' '}
                      {selectedItem.review_required_count} Review Required,{' '}
                      {selectedItem.not_detected_count ?? 0} Not Detected
                    </div>
                    {selectedItem.image_count < 3 && (
                      <div>
                        • Missing packaging views: {selectedItem.image_count}/3 primary sides captured (FRONT/BACK/SIDE coverage incomplete)
                      </div>
                    )}
                  </div>
                )}
              </div>
            )}

            {selectedScanId && (
              <div className="nv-card p-4">
                <ReportsPanel scanId={selectedScanId} user={user} />
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
