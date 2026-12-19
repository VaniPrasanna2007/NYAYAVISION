import React, { useEffect, useState } from 'react';
import { BarChart3, Calendar, Filter, RefreshCw } from 'lucide-react';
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
import { ErrorBanner, LoadingCard, PageHeader } from '../components/ui/DesignPrimitives';
import type { DashboardOverviewResponse } from '../types/analytics';
import { getCategoryLabel } from '../utils/categories';

interface Props {
  onOpenEvidence: (scanId: string) => void;
}

const PIE_COLORS = ['#101D35', '#8DBBE8', '#172B49', '#64748B', '#065F46', '#B9C9D9'];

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
    return <LoadingCard message="Loading persisted analytics from MongoDB..." />;
  }

  if (error || !data) {
    return (
      <ErrorBanner
        message={error || 'Analytics unavailable'}
        onRetry={() => void load(appliedFrom, appliedTo)}
      />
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
    { name: 'PASS', count: kpis.passed_checks, color: '#059669' },
    { name: 'POTENTIAL ISSUE', count: kpis.potential_issues, color: '#DC2626' },
    { name: 'REVIEW REQUIRED', count: kpis.review_required, color: '#8DBBE8' },
    { name: 'NOT DETECTED', count: kpis.not_detected_checks ?? 0, color: '#64748B' },
    { name: 'NOT APPLICABLE', count: kpis.not_applicable_checks ?? 0, color: '#172B49' },
  ];

  const queue = data.manual_review_queue || [];

  return (
    <div className="space-y-4 nv-fade-in">
      <PageHeader
        icon={<BarChart3 className="w-5 h-5" />}
        title="Inspection & Compliance Analytics"
        subtitle="Aggregated from real inspection records (TEST scans excluded)."
        breadcrumbs={[{ label: 'Dashboard', to: '/' }, { label: 'Analytics' }]}
        actions={
          <form onSubmit={handleApplyFilter} className="flex flex-wrap items-center gap-2 text-xs">
            <div className="flex items-center gap-1.5">
              <Calendar className="w-3.5 h-3.5 text-[#172B49]/65" />
              <input
                aria-label="Filter analytics from date"
                type="date"
                value={dateFrom}
                onChange={(e) => setDateFrom(e.target.value)}
                className="nv-input px-2.5 py-1.5 text-xs"
              />
              <span className="text-[#172B49]/50">to</span>
              <input
                aria-label="Filter analytics to date"
                type="date"
                value={dateTo}
                onChange={(e) => setDateTo(e.target.value)}
                className="nv-input px-2.5 py-1.5 text-xs"
              />
            </div>
            <button
              type="submit"
              className="nv-btn-navy inline-flex items-center gap-1 px-3 py-1.5 rounded-lg font-semibold cursor-pointer"
            >
              <Filter className="w-3.5 h-3.5 text-[#8DBBE8]" /> Apply
            </button>
            {(appliedFrom || appliedTo) && (
              <button
                type="button"
                onClick={handleReset}
                className="nv-btn-secondary inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg font-semibold cursor-pointer"
              >
                <RefreshCw className="w-3 h-3" /> Reset
              </button>
            )}
          </form>
        }
      />

      {/* Unified Summary Strip */}
      <div className="nv-card grid grid-cols-2 lg:grid-cols-4 divide-y sm:divide-y-0 sm:divide-x divide-[#B9C9D9]/60 text-xs">
        <div className="p-4">
          <div className="text-[#172B49]/70 uppercase font-semibold tracking-wide text-[11px]">Products Scanned</div>
          <div className="text-2xl font-extrabold text-[#101D35] mt-0.5">{kpis.total_products_scanned}</div>
        </div>
        <div className="p-4">
          <div className="text-[#172B49]/70 uppercase font-semibold tracking-wide text-[11px]">Inspections</div>
          <div className="text-2xl font-extrabold text-[#101D35] mt-0.5">{kpis.total_inspections}</div>
        </div>
        <div className="p-4">
          <div className="text-[#172B49]/70 uppercase font-semibold tracking-wide text-[11px]">Rule Checks Executed</div>
          <div className="text-2xl font-extrabold text-[#172B49] mt-0.5">{totalChecks}</div>
        </div>
        <div className="p-4">
          <div className="text-[#172B49]/70 uppercase font-semibold tracking-wide text-[11px]">Products Needing Review</div>
          <div className="text-2xl font-extrabold text-[#101D35] mt-0.5">{kpis.products_requiring_manual_verification}</div>
        </div>
      </div>

      {/* Status Distribution + Category Distribution */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <div className="lg:col-span-7 min-w-0 nv-card p-5 space-y-2.5">
          <h3 className="text-sm font-bold text-[#101D35]">Compliance Status Distribution</h3>
          {totalChecks === 0 ? (
            <div className="h-56 flex items-center justify-center text-xs text-[#172B49]/65 border border-dashed border-[#B9C9D9] rounded-xl">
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

        <div className="lg:col-span-5 min-w-0 nv-card p-5 space-y-3">
          <h3 className="text-sm font-bold text-[#101D35]">Product Category Breakdown</h3>
          {data.product_category_distribution.length === 0 ? (
            <div className="h-56 flex items-center justify-center text-xs text-[#172B49]/65 border border-dashed border-[#B9C9D9] rounded-xl">
              DATA NOT AVAILABLE
            </div>
          ) : (
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={data.product_category_distribution.map((d) => ({
                      ...d,
                      categoryLabel: getCategoryLabel(d.category),
                    }))}
                    dataKey="count"
                    nameKey="categoryLabel"
                    cx="50%"
                    cy="50%"
                    innerRadius={44}
                    outerRadius={72}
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
        <div className="lg:col-span-7 min-w-0 nv-card p-5 space-y-3">
          <h3 className="text-sm font-bold text-[#101D35]">Inspection Trends</h3>
          {data.compliance_trends.length === 0 ? (
            <div className="h-56 flex items-center justify-center text-xs text-[#172B49]/65 border border-dashed border-[#B9C9D9] rounded-xl">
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
                  <Area type="monotone" dataKey="passed_checks" name="PASS" stroke="#059669" fill="#059669" fillOpacity={0.18} />
                  <Area type="monotone" dataKey="potential_issues" name="POTENTIAL ISSUE" stroke="#DC2626" fill="#DC2626" fillOpacity={0.18} />
                  <Area type="monotone" dataKey="review_required" name="REVIEW REQUIRED" stroke="#8DBBE8" fill="#8DBBE8" fillOpacity={0.24} />
                  <Area type="monotone" dataKey="not_detected_checks" name="NOT DETECTED" stroke="#64748B" fill="#64748B" fillOpacity={0.15} />
                  <Area type="monotone" dataKey="not_applicable_checks" name="NOT APPLICABLE" stroke="#172B49" fill="#172B49" fillOpacity={0.12} />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="lg:col-span-5 min-w-0 nv-card overflow-hidden">
          <div className="nv-panel-header px-4 py-3 flex items-center justify-between text-xs font-bold">
            <span>Manual Review Queue</span>
            <span className="text-[#8DBBE8]">{queue.length} pending</span>
          </div>
          <div className="divide-y divide-[#B9C9D9]/45 max-h-64 overflow-y-auto text-xs">
            {queue.length === 0 ? (
              <div className="p-6 text-center text-[#172B49]/65">No unapproved items requiring manual verification.</div>
            ) : (
              queue.map((item) => (
                <div key={item.scan_id} className="p-3.5 flex items-center justify-between gap-2 hover:bg-[#F2F5F8] transition">
                  <div>
                    <div className="font-mono font-bold text-[#101D35]">{item.inspection_id || item.scan_id}</div>
                    <div className="font-semibold text-[#172B49]">{item.product_name}</div>
                    <div className="text-[11px] text-[#172B49]/65">
                      {item.inspection_status} • {item.potential_issue_count} issue(s) • {item.review_required_count} review
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => onOpenEvidence(item.scan_id)}
                    className="px-2.5 py-1 rounded bg-[#101D35] text-[#8DBBE8] font-semibold cursor-pointer shrink-0"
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
