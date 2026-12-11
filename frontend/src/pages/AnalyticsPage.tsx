import React, { useEffect, useState } from 'react';
import { BarChart3, Calendar, Filter, RefreshCw, ShieldCheck } from 'lucide-react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { analyticsApi } from '../api/analyticsAndProductsApi';
import type { DashboardOverviewResponse } from '../types/analytics';

interface Props {
  onOpenEvidence: (scanId: string) => void;
}

const PIE_COLORS = ['#0F1E36', '#C89B3C', '#15803D', '#1E3A5F', '#B45309', '#475569'];

export const AnalyticsPage: React.FC<Props> = ({ onOpenEvidence }) => {
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [appliedFrom, setAppliedFrom] = useState('');
  const [appliedTo, setAppliedTo] = useState('');

  const [data, setData] = useState<DashboardOverviewResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = async (from?: string, to?: string) => {
    setLoading(true);
    setError(null);
    try {
      const res = await analyticsApi.getOverview({
        date_from: from || undefined,
        date_to: to || undefined,
      });
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load persisted analytics');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load(appliedFrom, appliedTo);
  }, [appliedFrom, appliedTo]);

  const handleApplyFilter = (e: React.FormEvent) => {
    e.preventDefault();
    setAppliedFrom(dateFrom);
    setAppliedTo(dateTo);
  };

  const handleReset = () => {
    setDateFrom('');
    setDateTo('');
    setAppliedFrom('');
    setAppliedTo('');
  };

  if (loading) {
    return <div className="nv-card p-8 text-center text-xs text-slate-500">Loading persisted analytics from MongoDB...</div>;
  }

  if (error || !data) {
    return (
      <div className="bg-red-50 border border-red-200 text-red-800 rounded-xl p-4 flex items-center justify-between text-sm">
        <span>{error || 'Analytics unavailable'}</span>
        <button
          type="button"
          onClick={() => void load(appliedFrom, appliedTo)}
          className="px-3 py-1.5 rounded bg-[#0F1E36] text-white text-xs cursor-pointer"
        >
          Retry
        </button>
      </div>
    );
  }

  const { kpis } = data;
  const totalChecks =
    kpis.passed_checks +
    kpis.potential_issues +
    kpis.review_required +
    (kpis.not_detected_checks ?? 0) +
    (kpis.not_applicable_checks ?? 0);

  const statusDist = [
    { name: 'PASS', count: kpis.passed_checks, color: '#15803D' },
    { name: 'POTENTIAL ISSUE', count: kpis.potential_issues, color: '#B91C1C' },
    { name: 'REVIEW REQUIRED', count: kpis.review_required, color: '#C89B3C' },
    { name: 'NOT DETECTED', count: kpis.not_detected_checks ?? 0, color: '#475569' },
    { name: 'NOT APPLICABLE', count: kpis.not_applicable_checks ?? 0, color: '#4338CA' },
  ];

  const queue = data.manual_review_queue || [];

  return (
    <div className="space-y-5 nv-fade-in">
      {/* Header + Date Range Filter */}
      <div className="nv-card border-l-4 border-l-[#C89B3C] p-4 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-base font-bold text-[#0F1E36] flex items-center gap-2">
            <BarChart3 className="w-5 h-5 text-[#C89B3C]" />
            Inspection &amp; Compliance Analytics
          </h2>
          <p className="text-xs text-slate-600 flex items-center gap-1.5 mt-0.5">
            <ShieldCheck className="w-3.5 h-3.5 text-emerald-700" />
            Computed exclusively from real MongoDB inspections &amp; products (isolated TEST records excluded).
          </p>
        </div>

        <form onSubmit={handleApplyFilter} className="flex flex-wrap items-center gap-2 text-xs">
          <div className="flex items-center gap-1.5">
            <Calendar className="w-3.5 h-3.5 text-slate-500" />
            <input
              aria-label="Filter analytics from date"
              type="date"
              value={dateFrom}
              onChange={(e) => setDateFrom(e.target.value)}
              className="px-2.5 py-1.5 border border-slate-300 rounded-lg bg-white"
            />
            <span className="text-slate-400">to</span>
            <input
              aria-label="Filter analytics to date"
              type="date"
              value={dateTo}
              onChange={(e) => setDateTo(e.target.value)}
              className="px-2.5 py-1.5 border border-slate-300 rounded-lg bg-white"
            />
          </div>
          <button
            type="submit"
            className="flex items-center gap-1 px-3 py-1.5 rounded-lg bg-[#0F1E36] text-white font-semibold cursor-pointer"
          >
            <Filter className="w-3.5 h-3.5 text-[#C89B3C]" /> Apply
          </button>
          {(appliedFrom || appliedTo) && (
            <button
              type="button"
              onClick={handleReset}
              className="flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-slate-300 text-slate-700 hover:bg-slate-50 cursor-pointer"
            >
              <RefreshCw className="w-3 h-3" /> Reset
            </button>
          )}
        </form>
      </div>

      {/* Product & Inspection Summary Strip */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 text-xs">
        <div className="nv-card p-4 border-l-4 border-l-[#0F1E36]">
          <div className="text-slate-500 uppercase font-semibold">Products Scanned</div>
          <div className="text-2xl font-bold text-[#0F1E36] mt-1">{kpis.total_products_scanned}</div>
        </div>
        <div className="nv-card p-4 border-l-4 border-l-[#C89B3C]">
          <div className="text-slate-500 uppercase font-semibold">Inspections</div>
          <div className="text-2xl font-bold text-[#0F1E36] mt-1">{kpis.total_inspections}</div>
        </div>
        <div className="nv-card p-4 border-l-4 border-l-emerald-600">
          <div className="text-slate-500 uppercase font-semibold">Rule Checks Executed</div>
          <div className="text-2xl font-bold text-emerald-800 mt-1">{totalChecks}</div>
        </div>
        <div className="nv-card p-4 border-l-4 border-l-amber-500">
          <div className="text-slate-500 uppercase font-semibold">Products Needing Review</div>
          <div className="text-2xl font-bold text-amber-800 mt-1">{kpis.products_requiring_manual_verification}</div>
        </div>
      </div>

      {/* Status Distribution + Category Distribution */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <div className="lg:col-span-7 nv-card p-5 space-y-3">
          <h3 className="text-sm font-bold text-[#0F1E36]">Compliance Status Distribution (5 Statutory Screening Outcomes)</h3>
          {totalChecks === 0 ? (
            <div className="h-56 flex items-center justify-center text-xs text-slate-500 border border-dashed border-slate-200 rounded-lg">
              DATA NOT AVAILABLE — No evaluated rule findings within selected date range.
            </div>
          ) : (
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={statusDist}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                  <XAxis dataKey="name" tick={{ fontSize: 10 }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Bar dataKey="count" name="Findings" radius={[4, 4, 0, 0]}>
                    {statusDist.map((entry) => (
                      <Cell key={entry.name} fill={entry.color} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="lg:col-span-5 nv-card p-5 space-y-3">
          <h3 className="text-sm font-bold text-[#0F1E36]">Product Category Breakdown</h3>
          {data.product_category_distribution.length === 0 ? (
            <div className="h-56 flex items-center justify-center text-xs text-slate-500 border border-dashed border-slate-200 rounded-lg">
              DATA NOT AVAILABLE
            </div>
          ) : (
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={data.product_category_distribution}
                    dataKey="count"
                    nameKey="category"
                    cx="50%"
                    cy="50%"
                    outerRadius={75}
                    label
                  >
                    {data.product_category_distribution.map((_, idx) => (
                      <Cell key={idx} fill={PIE_COLORS[idx % PIE_COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                </PieChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      </div>

      {/* Trends & Review Queue */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <div className="lg:col-span-7 nv-card p-5 space-y-3">
          <h3 className="text-sm font-bold text-[#0F1E36]">Inspection Trends</h3>
          {data.compliance_trends.length === 0 ? (
            <div className="h-56 flex items-center justify-center text-xs text-slate-500 border border-dashed border-slate-200 rounded-lg">
              No inspection trend points within selected date range.
            </div>
          ) : (
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={data.compliance_trends}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                  <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  <Area type="monotone" dataKey="passed_checks" name="PASS" stroke="#15803D" fill="#15803D" fillOpacity={0.18} />
                  <Area type="monotone" dataKey="potential_issues" name="POTENTIAL ISSUE" stroke="#B91C1C" fill="#B91C1C" fillOpacity={0.18} />
                  <Area type="monotone" dataKey="review_required" name="REVIEW REQUIRED" stroke="#C89B3C" fill="#C89B3C" fillOpacity={0.22} />
                  <Area type="monotone" dataKey="not_detected_checks" name="NOT DETECTED" stroke="#475569" fill="#475569" fillOpacity={0.15} />
                  <Area type="monotone" dataKey="not_applicable_checks" name="NOT APPLICABLE" stroke="#4338CA" fill="#4338CA" fillOpacity={0.12} />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="lg:col-span-5 nv-card overflow-hidden">
          <div className="bg-[#0F1E36] text-white px-4 py-3 flex items-center justify-between text-xs font-bold">
            <span>Manual Review Queue</span>
            <span className="text-[#DDB75F]">{queue.length} pending</span>
          </div>
          <div className="divide-y divide-slate-200 max-h-64 overflow-y-auto text-xs">
            {queue.length === 0 ? (
              <div className="p-6 text-center text-slate-500">No unapproved items requiring manual verification.</div>
            ) : (
              queue.map((item) => (
                <div key={item.scan_id} className="p-3.5 flex items-center justify-between gap-2 hover:bg-slate-50">
                  <div>
                    <div className="font-mono font-bold text-[#0F1E36]">{item.inspection_id || item.scan_id}</div>
                    <div className="font-semibold text-slate-700">{item.product_name}</div>
                    <div className="text-[11px] text-slate-500">
                      {item.inspection_status} • {item.potential_issue_count} issue(s) • {item.review_required_count} review
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => onOpenEvidence(item.scan_id)}
                    className="px-2.5 py-1 rounded bg-[#0F1E36] text-[#DDB75F] font-semibold cursor-pointer shrink-0"
                  >
                    Review
                  </button>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
