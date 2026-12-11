import React, { useEffect, useState } from 'react';
import {
  AlertOctagon,
  AlertTriangle,
  CheckCircle2,
  ClipboardCheck,
  MinusCircle,
  PackageCheck,
  RefreshCw,
  ScanLine,
  SearchX,
  ShieldAlert,
} from 'lucide-react';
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
  onNewScan: () => void;
  onOpenEvidence: (scanId: string) => void;
}

const PIE_COLORS = ['#0F1E36', '#C89B3C', '#1E3A5F', '#15803D', '#B45309', '#475569'];

export const DashboardPage: React.FC<Props> = ({ onNewScan, onOpenEvidence }) => {
  const [data, setData] = useState<DashboardOverviewResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await analyticsApi.getOverview();
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load live dashboard analytics');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
  }, []);

  if (loading) {
    return (
      <div className="space-y-4">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {Array.from({ length: 8 }).map((_, i) => (
            <div key={i} className="h-24 bg-white rounded-xl border border-slate-200 animate-pulse" />
          ))}
        </div>
        <div className="h-72 bg-white rounded-xl border border-slate-200 animate-pulse" />
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="bg-red-50 border border-red-200 text-red-800 rounded-xl p-5 flex items-center justify-between">
        <span className="text-sm">{error || 'Unable to load dashboard'}</span>
        <button onClick={() => void load()} className="px-3 py-1.5 rounded bg-[#0F1E36] text-white text-xs cursor-pointer">
          Retry
        </button>
      </div>
    );
  }

  const { kpis } = data;

  return (
    <div className="space-y-5 nv-fade-in">
      {/* Header */}
      <div className="nv-card border-l-4 border-l-[#C89B3C] p-5 flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="text-[11px] font-bold uppercase tracking-wider text-[#A87E25]">
            Live Enforcement Telemetry • MongoDB Aggregations
          </div>
          <h2 className="text-lg font-bold text-[#0F1E36] mt-0.5">
            Live Compliance &amp; Inspection Operations Dashboard
          </h2>
          <p className="text-xs text-slate-600 mt-0.5">
            Real-time metrics computed directly from persisted `products` and `inspections` records.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={() => void load()}
            className="flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-300 text-xs font-semibold text-[#0F1E36] hover:bg-slate-50 transition cursor-pointer"
          >
            <RefreshCw className="w-3.5 h-3.5 text-[#C89B3C]" /> Refresh
          </button>
          <button
            onClick={onNewScan}
            className="flex items-center gap-1.5 px-4 py-2 rounded-lg bg-[#0F1E36] hover:bg-[#162B4D] text-white text-xs font-semibold border-b-2 border-[#C89B3C] transition cursor-pointer"
          >
            <ScanLine className="w-3.5 h-3.5 text-[#C89B3C]" /> New Product Scan
          </button>
        </div>
      </div>

      {/* 8 Live KPI Cards (all 5 compliance statuses explicitly separated) */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {[
          {
            label: 'Total Products Scanned',
            val: kpis.total_products_scanned,
            icon: PackageCheck,
            accent: 'border-l-[#0F1E36]',
            color: 'text-[#0F1E36]',
          },
          {
            label: 'Total Inspections',
            val: kpis.total_inspections,
            icon: ClipboardCheck,
            accent: 'border-l-[#C89B3C]',
            color: 'text-[#0F1E36]',
          },
          {
            label: 'Passed Checks (PASS)',
            val: kpis.passed_checks,
            icon: CheckCircle2,
            accent: 'border-l-emerald-600',
            color: 'text-emerald-800',
          },
          {
            label: 'Potential Issues',
            val: kpis.potential_issues,
            icon: AlertOctagon,
            accent: 'border-l-red-600',
            color: 'text-red-800',
          },
          {
            label: 'Review Required',
            val: kpis.review_required,
            icon: AlertTriangle,
            accent: 'border-l-amber-500',
            color: 'text-amber-800',
          },
          {
            label: 'Not Detected',
            val: kpis.not_detected_checks ?? 0,
            icon: SearchX,
            accent: 'border-l-slate-500',
            color: 'text-slate-800',
          },
          {
            label: 'Not Applicable',
            val: kpis.not_applicable_checks ?? 0,
            icon: MinusCircle,
            accent: 'border-l-indigo-500',
            color: 'text-indigo-800',
          },
          {
            label: 'Products Requiring Manual Verification',
            val: kpis.products_requiring_manual_verification,
            icon: ShieldAlert,
            accent: 'border-l-[#1E3A5F]',
            color: 'text-[#1E3A5F]',
          },
        ].map((card) => {
          const Icon = card.icon;
          return (
            <div key={card.label} className={`bg-white rounded-xl border border-slate-200 border-l-4 ${card.accent} p-4 flex items-center justify-between shadow-sm`}>
              <div>
                <div className="text-xs font-semibold uppercase tracking-wider text-slate-500">{card.label}</div>
                <div className={`text-2xl font-bold mt-1 ${card.color}`}>{card.val}</div>
              </div>
              <div className="w-10 h-10 rounded-lg bg-slate-100 flex items-center justify-center">
                <Icon className={`w-5 h-5 ${card.color}`} />
              </div>
            </div>
          );
        })}
      </div>

      {/* Charts Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Compliance Trends Over Time */}
        <div className="lg:col-span-7 bg-white rounded-xl border border-slate-200 p-5 space-y-3 shadow-sm">
          <h3 className="text-sm font-bold text-[#0F1E36]">Compliance Trends Over Time</h3>
          {data.compliance_trends.length === 0 ? (
            <div className="h-64 flex items-center justify-center text-xs text-slate-500 border border-dashed border-slate-200 rounded-lg">
              No inspections recorded yet. Upload and evaluate a product scan to populate trend lines.
            </div>
          ) : (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={data.compliance_trends}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                  <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Area type="monotone" dataKey="passed_checks" name="Passed" stroke="#15803D" fill="#15803D" fillOpacity={0.18} />
                  <Area type="monotone" dataKey="potential_issues" name="Potential Issues" stroke="#B91C1C" fill="#B91C1C" fillOpacity={0.18} />
                  <Area type="monotone" dataKey="review_required" name="Review Required" stroke="#C89B3C" fill="#C89B3C" fillOpacity={0.22} />
                  <Area type="monotone" dataKey="not_detected_checks" name="Not Detected" stroke="#475569" fill="#475569" fillOpacity={0.15} />
                  <Area type="monotone" dataKey="not_applicable_checks" name="Not Applicable" stroke="#4338CA" fill="#4338CA" fillOpacity={0.12} />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        {/* Product Category Distribution */}
        <div className="lg:col-span-5 bg-white rounded-xl border border-slate-200 p-5 space-y-3 shadow-sm">
          <h3 className="text-sm font-bold text-[#0F1E36]">Product Category Distribution</h3>
          {data.product_category_distribution.length === 0 ? (
            <div className="h-64 flex items-center justify-center text-xs text-slate-500 border border-dashed border-slate-200 rounded-lg">
              No category data yet.
            </div>
          ) : (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={data.product_category_distribution}
                    dataKey="count"
                    nameKey="category"
                    cx="50%"
                    cy="50%"
                    outerRadius={80}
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

      {/* Most Common Missing Declarations + Recent Inspections */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-5 bg-white rounded-xl border border-slate-200 p-5 space-y-3 shadow-sm">
          <h3 className="text-sm font-bold text-[#0F1E36]">Most Common Missing / Unreadable Declarations</h3>
          {data.most_common_missing_declarations.length === 0 ? (
            <div className="h-64 flex items-center justify-center text-xs text-slate-500 border border-dashed border-slate-200 rounded-lg">
              No missing or unreadable declarations recorded across inspected scans.
            </div>
          ) : (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.most_common_missing_declarations} layout="vertical" margin={{ left: 20 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                  <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11 }} />
                  <YAxis dataKey="label" type="category" width={140} tick={{ fontSize: 10 }} />
                  <Tooltip />
                  <Bar dataKey="count" name="Missing / Unreadable Count" fill="#0F1E36" radius={[0, 4, 4, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="lg:col-span-7 bg-white rounded-xl border border-slate-200 overflow-hidden shadow-sm">
          <div className="bg-[#0F1E36] text-white px-5 py-3 flex items-center justify-between">
            <h3 className="text-sm font-bold">Recent Inspections</h3>
            <span className="text-xs text-[#DDB75F]">Latest {data.recent_inspections.length}</span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="bg-slate-50 border-b border-slate-200 text-[#0F1E36] uppercase">
                  <th className="py-2.5 px-3">Inspection / Scan</th>
                  <th className="py-2.5 px-3">Product</th>
                  <th className="py-2.5 px-3">Status</th>
                  <th className="py-2.5 px-3">Findings</th>
                  <th className="py-2.5 px-3">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {data.recent_inspections.length === 0 ? (
                  <tr>
                    <td colSpan={5} className="py-8 text-center text-slate-500">
                      No inspections recorded yet.
                    </td>
                  </tr>
                ) : (
                  data.recent_inspections.map((item) => (
                    <tr key={item.scan_id} className="hover:bg-slate-50">
                      <td className="py-2.5 px-3 font-mono">
                        <div className="font-bold text-[#0F1E36]">{item.inspection_id || item.scan_id}</div>
                        <div className="text-[10px] text-slate-500">{item.scan_id}</div>
                      </td>
                      <td className="py-2.5 px-3">
                        <div className="font-semibold text-[#0F1E36]">{item.product_name}</div>
                        <div className="text-[10px] text-slate-500">{item.category}</div>
                      </td>
                      <td className="py-2.5 px-3">
                        <span className="px-2 py-0.5 rounded bg-slate-100 border border-slate-300 font-semibold">
                          {item.inspection_status}
                        </span>
                      </td>
                      <td className="py-2.5 px-3 font-mono whitespace-nowrap">
                        <span className="text-emerald-700 font-bold" title="Passed">{item.verified_count}P</span> /{' '}
                        <span className="text-red-700 font-bold" title="Potential Issues">{item.potential_issue_count}I</span> /{' '}
                        <span className="text-amber-700 font-bold" title="Review Required">{item.review_required_count}R</span> /{' '}
                        <span className="text-slate-700 font-bold" title="Not Detected">{item.not_detected_count ?? 0}ND</span> /{' '}
                        <span className="text-indigo-700 font-bold" title="Not Applicable">{item.not_applicable_count ?? 0}NA</span>
                      </td>
                      <td className="py-2.5 px-3">
                        <button
                          onClick={() => onOpenEvidence(item.scan_id)}
                          className="px-2.5 py-1 rounded bg-[#0F1E36] text-[#DDB75F] font-semibold cursor-pointer"
                        >
                          Inspect
                        </button>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {/* Manual Review Queue & Evidence Availability */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-7 bg-white rounded-xl border border-slate-200 overflow-hidden shadow-sm">
          <div className="bg-[#0F1E36] text-white px-5 py-3 flex items-center justify-between">
            <h3 className="text-sm font-bold">Manual Review Queue</h3>
            <span className="text-xs text-[#DDB75F]">{(data.manual_review_queue || []).length} pending verification</span>
          </div>
          <div className="divide-y divide-slate-200 text-xs">
            {(data.manual_review_queue || []).length === 0 ? (
              <div className="p-6 text-center text-slate-500">No unapproved inspections awaiting manual review.</div>
            ) : (
              (data.manual_review_queue || []).map((item) => (
                <div key={item.scan_id} className="p-3.5 flex flex-wrap items-center justify-between gap-2 hover:bg-slate-50">
                  <div>
                    <div className="font-mono font-bold text-[#0F1E36]">
                      {item.inspection_id || item.scan_id} • <span className="font-sans">{item.product_name}</span>
                    </div>
                    <div className="text-[11px] text-slate-500">
                      Status: <strong>{item.inspection_status}</strong> • Issues: {item.potential_issue_count} • Review: {item.review_required_count}
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => onOpenEvidence(item.scan_id)}
                    className="px-2.5 py-1 rounded bg-[#0F1E36] text-[#DDB75F] font-semibold cursor-pointer"
                  >
                    Open Evidence
                  </button>
                </div>
              ))
            )}
          </div>
        </div>

        <div className="lg:col-span-5 bg-white rounded-xl border border-slate-200 p-5 space-y-3 shadow-sm">
          <h3 className="text-sm font-bold text-[#0F1E36]">Evidence Availability</h3>
          <div className="grid grid-cols-2 gap-3 text-xs">
            {[
              { label: 'With Package Images', val: data.evidence_availability?.scans_with_images ?? 0 },
              { label: 'OCR Extracted', val: data.evidence_availability?.scans_with_ocr ?? 0 },
              { label: 'Rules Evaluated', val: data.evidence_availability?.scans_with_evaluated_evidence ?? 0 },
              { label: 'Reports Generated', val: data.evidence_availability?.scans_with_reports ?? 0 },
            ].map((ev) => (
              <div key={ev.label} className="bg-slate-50 border border-slate-200 rounded-lg p-3">
                <div className="text-[11px] text-slate-500 font-semibold">{ev.label}</div>
                <div className="text-xl font-bold text-[#0F1E36] mt-0.5">{ev.val}</div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};
