import React, { useEffect, useState } from 'react';
import { FileText, ScanLine, Search } from 'lucide-react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { inspectionsApi } from '../api/inspectionsApi';
import { EmptyState, ErrorBanner, LoadingCard, PageHeader, StatusBadge } from '../components/ui/DesignPrimitives';
import { ScanOcrWorkspace } from './ScanOcrWorkspace';
import type { InspectionListItem } from '../types/inspection';

export const OcrResultsHubPage: React.FC = () => {
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const urlScanId = searchParams.get('scan_id') || '';

  const [items, setItems] = useState<InspectionListItem[]>([]);
  const [selectedScanId, setSelectedScanId] = useState(urlScanId);
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = async (q?: string) => {
    setLoading(true);
    setError(null);
    try {
      const res = await inspectionsApi.manage({ search: q, page: 1, page_size: 40 });
      setItems(res.items);
      if (res.items.length > 0 && (!selectedScanId || !res.items.some((i) => i.scan_id === selectedScanId))) {
        const nextId = res.items[0].scan_id;
        setSelectedScanId(nextId);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load inspections for OCR results');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load(search);
  }, [search]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (urlScanId && urlScanId !== selectedScanId) {
      setSelectedScanId(urlScanId);
    }
  }, [urlScanId]); // eslint-disable-line react-hooks/exhaustive-deps

  const handleSelect = (scanId: string) => {
    setSelectedScanId(scanId);
    setSearchParams(scanId ? { scan_id: scanId } : {}, { replace: true });
  };

  return (
    <div className="space-y-4 nv-fade-in">
      <PageHeader
        icon={<FileText className="w-5 h-5" />}
        title="OCR & Declaration Results"
        subtitle="Inspect extracted label text, statutory declarations, bounding-box source regions, OCR confidence, and preserved correction history."
        breadcrumbs={[{ label: 'Inspector Dashboard', to: '/' }, { label: 'OCR & Declaration Results' }]}
        actions={
          <div className="flex flex-wrap items-center gap-2 w-full sm:w-auto">
            <div className="relative w-full sm:w-56">
              <Search className="w-3.5 h-3.5 text-[#172B49]/50 absolute left-3 top-2.5" />
              <input
                aria-label="Filter inspections for OCR workspace"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search product or ID..."
                className="nv-input w-full pl-8 pr-3 py-1.5 text-xs"
              />
            </div>
            {items.length > 0 && (
              <select
                aria-label="Select inspection for OCR review"
                value={selectedScanId}
                onChange={(e) => handleSelect(e.target.value)}
                className="nv-select px-3 py-1.5 text-xs max-w-xs"
              >
                {items.map((it) => (
                  <option key={it.scan_id} value={it.scan_id}>
                    {it.inspection_id || it.scan_id} — {it.product_name}
                  </option>
                ))}
              </select>
            )}
          </div>
        }
      />

      {error && <ErrorBanner message={error} onRetry={() => void load(search)} />}

      {loading ? (
        <LoadingCard message="Loading inspections for OCR & declaration review..." />
      ) : items.length === 0 ? (
        <EmptyState
          icon={<ScanLine className="w-5 h-5" />}
          title="No scanned inspections available"
          description="Upload and scan a packaged product in Scan & Inspect first to review extracted OCR text and statutory declarations."
          action={
            <button
              type="button"
              onClick={() => navigate('/scan')}
              className="nv-btn-ice px-4 py-2 rounded-lg text-xs font-bold cursor-pointer"
            >
              Go to Scan &amp; Inspect
            </button>
          }
        />
      ) : (
        <>
          <div className="bg-[#EAF3FC] border border-[#B9C9D9] rounded-xl px-3.5 py-2 flex flex-wrap items-center justify-between gap-2 text-xs">
            <div className="flex flex-wrap items-center gap-2">
              {items.slice(0, 6).map((it) => {
                const active = it.scan_id === selectedScanId;
                return (
                  <button
                    key={it.scan_id}
                    type="button"
                    onClick={() => handleSelect(it.scan_id)}
                    className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg border text-[11px] font-semibold cursor-pointer transition ${
                      active
                        ? 'bg-[#101D35] text-white border-[#101D35]'
                        : 'bg-white/90 text-[#101D35] border-[#B9C9D9] hover:border-[#8DBBE8]'
                    }`}
                  >
                    <span className="truncate max-w-[140px]">{it.product_name}</span>
                    <span className="font-mono text-[10px] opacity-80">{it.inspection_id || it.scan_id}</span>
                  </button>
                );
              })}
            </div>
            {items.find((i) => i.scan_id === selectedScanId) && (
              <StatusBadge status={items.find((i) => i.scan_id === selectedScanId)!.inspection_status} />
            )}
          </div>

          {selectedScanId && (
            <ScanOcrWorkspace
              scanId={selectedScanId}
              embedded
              onBack={() => navigate('/inspections')}
              onOpenEvidence={(id) => navigate(`/inspections/${encodeURIComponent(id)}/evidence`)}
            />
          )}
        </>
      )}
    </div>
  );
};
