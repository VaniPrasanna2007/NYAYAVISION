import React, { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { FileCheck2, Search, ShieldAlert } from 'lucide-react';
import { inspectionsApi } from '../api/inspectionsApi';
import { ReportsPanel } from '../components/reports/ReportsPanel';
import type { InspectionListItem } from '../types/inspection';
import type { UserPublic } from '../types/rule';

interface Props {
  user: UserPublic;
  onOpenEvidence: (scanId: string) => void;
}

export const ReportsPage: React.FC<Props> = ({ user, onOpenEvidence }) => {
  const [searchParams, setSearchParams] = useSearchParams();
  const initialScanId = searchParams.get('scan_id') || '';

  const [items, setItems] = useState<InspectionListItem[]>([]);
  const [search, setSearch] = useState('');
  const [selectedScanId, setSelectedScanId] = useState(initialScanId);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = async (q?: string) => {
    setLoading(true);
    setError(null);
    try {
      const res = await inspectionsApi.manage({ search: q, page: 1, page_size: 50 });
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
    void load(search);
  }, [search]);

  const selectedItem = items.find((i) => i.scan_id === selectedScanId) || null;

  const handleSelect = (scanId: string) => {
    setSelectedScanId(scanId);
    if (scanId) {
      setSearchParams({ scan_id: scanId });
    } else {
      setSearchParams({});
    }
  };

  return (
    <div className="space-y-5 nv-fade-in">
      <div className="nv-card border-l-4 border-l-[#C89B3C] p-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-bold text-[#0F1E36] flex items-center gap-2">
            <FileCheck2 className="w-5 h-5 text-[#C89B3C]" />
            Preliminary Compliance Reports (PDF &amp; Editable DOCX)
          </h2>
          <p className="text-xs text-slate-600">
            Select an inspection record to generate, download, attach supporting evidence photos, and review report history.
          </p>
        </div>
        <div className="relative w-full sm:w-72">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
          <input
            aria-label="Filter inspections for reports"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Filter by product or inspection ID..."
            className="w-full pl-9 pr-3 py-1.5 border border-slate-300 rounded-lg text-xs bg-white"
          />
        </div>
      </div>

      <div className="bg-[#FBF5E6] border border-[#C89B3C] rounded-xl p-3 flex items-start gap-2.5 text-xs text-[#0F1E36]">
        <ShieldAlert className="w-4 h-4 text-[#A87E25] shrink-0 mt-0.5" />
        <span>
          Generated reports provide preliminary Legal Metrology screening support backed by stored photographs, OCR records, and rule snapshots. They are <strong>not</strong> official Government of India compliance certificates.
        </span>
      </div>

      {error && (
        <div className="bg-red-50 border border-red-200 text-red-800 rounded-xl p-3 text-sm">{error}</div>
      )}

      {loading ? (
        <div className="nv-card p-8 text-center text-xs text-slate-500">Loading persisted inspections...</div>
      ) : items.length === 0 ? (
        <div className="nv-card p-10 text-center space-y-2">
          <p className="text-sm font-semibold text-[#0F1E36]">No inspections available</p>
          <p className="text-xs text-slate-500">
            Scan a packaged product and complete OCR/rule evaluation to generate PDF and DOCX reports.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
          {/* Left: Inspection Selector */}
          <div className="lg:col-span-4 nv-card overflow-hidden h-fit">
            <div className="bg-[#0F1E36] text-white px-4 py-3 text-xs font-bold uppercase tracking-wider">
              Select Inspection ({items.length})
            </div>
            <div className="divide-y divide-slate-200 max-h-[540px] overflow-y-auto">
              {items.map((item) => {
                const active = item.scan_id === selectedScanId;
                return (
                  <button
                    key={item.scan_id}
                    type="button"
                    onClick={() => handleSelect(item.scan_id)}
                    className={`w-full text-left p-3.5 transition cursor-pointer ${
                      active ? 'bg-[#FBF5E6] border-l-4 border-l-[#C89B3C]' : 'hover:bg-slate-50'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono text-xs font-bold text-[#0F1E36]">
                        {item.inspection_id || item.scan_id}
                      </span>
                      <span className="text-[10px] font-bold px-2 py-0.5 rounded bg-slate-100 border border-slate-300 text-[#0F1E36]">
                        {item.inspection_status}
                      </span>
                    </div>
                    <div className="text-xs font-semibold text-[#0F1E36] mt-1">{item.product_name}</div>
                    <div className="text-[11px] text-slate-500 flex justify-between mt-1">
                      <span>{item.scan_id}</span>
                      <span>{new Date(item.created_at).toLocaleDateString()}</span>
                    </div>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Right: Reports Panel for Selected Inspection */}
          <div className="lg:col-span-8 space-y-4">
            {selectedItem && (
              <div className="nv-card p-4 flex flex-wrap items-center justify-between gap-3">
                <div>
                  <div className="text-[11px] font-mono text-[#A87E25] font-bold">
                    {selectedItem.inspection_id || selectedItem.scan_id} • {selectedItem.scan_id}
                  </div>
                  <h3 className="text-sm font-bold text-[#0F1E36]">{selectedItem.product_name}</h3>
                  <div className="text-xs text-slate-500 mt-0.5">
                    Status: <strong>{selectedItem.inspection_status}</strong> •{' '}
                    <span className="font-mono">
                      {selectedItem.verified_count}P / {selectedItem.potential_issue_count}I /{' '}
                      {selectedItem.review_required_count}R / {selectedItem.not_detected_count ?? 0}ND /{' '}
                      {selectedItem.not_applicable_count ?? 0}NA
                    </span>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => onOpenEvidence(selectedItem.scan_id)}
                  className="px-3 py-1.5 rounded-lg bg-[#0F1E36] text-[#DDB75F] text-xs font-semibold border border-[#C89B3C] cursor-pointer"
                >
                  Open Evidence Viewer →
                </button>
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
