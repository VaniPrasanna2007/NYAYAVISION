import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  BookOpen,
  CheckCircle2,
  Clock,
  Download,
  ExternalLink,
  Eye,
  FileText,
  History,
  Layers,
  LogOut,
  Plus,
  Search,
  ShieldAlert,
  X,
} from 'lucide-react';
import { api } from '../api/client';
import { formatIstDateTime } from '../utils/dateTime';
import { ErrorBanner, PageHeader, SectionNotice, StatusBadge } from '../components/ui/DesignPrimitives';
import type {
  LegalRule,
  RequirementType,
  RuleSetSnapshotSummary,
  RuleVersionRecord,
  SourceDocument,
  UserPublic,
  VerificationStatus,
} from '../types/rule';

interface Props {
  user: UserPublic;
  onLogout: () => void;
  embedded?: boolean;
}

type TabKey = 'rules' | 'snapshots' | 'sources';

export const AdminRulesPage: React.FC<Props> = ({ user, onLogout, embedded = false }) => {
  const [activeTab, setActiveTab] = useState<TabKey>('rules');
  const [rules, setRules] = useState<LegalRule[]>([]);
  const [snapshots, setSnapshots] = useState<RuleSetSnapshotSummary[]>([]);
  const [sources, setSources] = useState<SourceDocument[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Filters
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [reqTypeFilter, setReqTypeFilter] = useState('');
  const [effectiveFilter, setEffectiveFilter] = useState('');

  // Selected rule drawer + version history
  const [selectedRule, setSelectedRule] = useState<LegalRule | null>(null);
  const [ruleVersions, setRuleVersions] = useState<RuleVersionRecord[]>([]);
  const [editStatus, setEditStatus] = useState<VerificationStatus>('PENDING_LEGAL_REVIEW');
  const [editRequirement, setEditRequirement] = useState('');
  const [editValidationLogic, setEditValidationLogic] = useState('');
  const [editIsActive, setEditIsActive] = useState(true);
  const [changeReason, setChangeReason] = useState('');
  const [savingEdit, setSavingEdit] = useState(false);
  const [savingCreate, setSavingCreate] = useState(false);
  const [modalError, setModalError] = useState<string | null>(null);

  // Create Rule modal
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [newRule, setNewRule] = useState({
    rule_id: '',
    rule_number_subrule: '',
    rule_title: '',
    requirement_type: 'STATUTORY' as RequirementType,
    legal_requirement: '',
    applicable_product_category: 'biscuits_bakery',
    required_declaration: '',
    validation_mode: 'field_presence',
    validation_logic: '',
    effective_from_date: '2026-12-09',
    effective_until_date: '',
    official_source_url: 'https://consumeraffairs.gov.in/pages/legal-metrology-act',
    source_document_name: '',
    source_page_number: '',
    notification_number: '',
    publication_date: '',
    change_reason: 'Added via Knowledge Base Admin UI',
  });

  const canModifyRules = user.role === 'admin';
  const canCreateRules = user.role === 'admin';

  const loadAll = async () => {
    setLoading(true);
    setError(null);
    try {
      const [r, sn, src] = await Promise.all([
        api.listRules({
          search,
          verification_status: statusFilter,
          requirement_type: reqTypeFilter,
          only_effective: effectiveFilter,
        }),
        api.listSnapshots(),
        api.listSources(),
      ]);
      setRules(r);
      setSnapshots(sn);
      setSources(src);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load Knowledge Base');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadAll();
  }, [search, statusFilter, reqTypeFilter, effectiveFilter]);

  const openRuleDetail = async (rule: LegalRule) => {
    setSelectedRule(rule);
    setEditStatus(rule.verification_status);
    setEditRequirement(rule.legal_requirement);
    setEditValidationLogic(rule.validation_condition.logic);
    setEditIsActive(rule.is_active);
    setChangeReason('');
    try {
      const hist = await api.getRuleVersions(rule.rule_id);
      setRuleVersions(hist);
    } catch {
      setRuleVersions([]);
    }
  };

  const handleSaveRuleUpdate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedRule) return;
    setSavingEdit(true);
    setModalError(null);
    try {
      const updated = await api.updateRule(selectedRule.rule_id, {
        verification_status: editStatus,
        legal_requirement: editRequirement,
        validation_condition: {
          ...selectedRule.validation_condition,
          logic: editValidationLogic,
        },
        is_active: editIsActive,
        change_reason: changeReason.trim(),
      });
      await loadAll();
      await openRuleDetail(updated);
    } catch (err) {
      setModalError(err instanceof Error ? err.message : 'Failed to update rule');
    } finally {
      setSavingEdit(false);
    }
  };

  const handleCreateRule = async (e: React.FormEvent) => {
    e.preventDefault();
    setModalError(null);
    setSavingCreate(true);
    try {
      await api.createRule({
        rule_id: newRule.rule_id.trim(),
        rule_number_subrule: newRule.rule_number_subrule.trim(),
        rule_title: newRule.rule_title.trim(),
        requirement_type: newRule.requirement_type,
        legal_requirement: newRule.legal_requirement.trim(),
        applicable_product_category: newRule.applicable_product_category
          .split(',')
          .map((s) => s.trim())
          .filter(Boolean),
        excluded_categories: [],
        required_declaration: newRule.required_declaration.trim(),
        validation_condition: {
          mode: newRule.validation_mode,
          statutory: newRule.requirement_type === 'STATUTORY',
          logic: newRule.validation_logic.trim(),
        },
        effective_from_date: newRule.effective_from_date,
        effective_until_date: newRule.effective_until_date || null,
        official_source_url: newRule.official_source_url.trim(),
        source_document_name: newRule.source_document_name.trim(),
        source_page_number: newRule.source_page_number.trim(),
        notification_number: newRule.notification_number.trim() || null,
        publication_date: newRule.publication_date.trim() || null,
        verification_status: 'PENDING_LEGAL_REVIEW',
        is_active: true,
        amendment_history: [],
        change_reason: newRule.change_reason.trim(),
      });
      setShowCreateModal(false);
      await loadAll();
    } catch (err) {
      setModalError(err instanceof Error ? err.message : 'Failed to create rule');
    } finally {
      setSavingCreate(false);
    }
  };

  const pendingCount = rules.filter((r) => r.verification_status === 'PENDING_LEGAL_REVIEW').length;
  const effectiveCount = rules.filter((r) => r.currently_effective).length;

  return (
    <div className={embedded ? 'space-y-6' : 'min-h-screen bg-[#F2F5F8] flex flex-col'}>
      {!embedded && (
        <header className="bg-gradient-to-r from-[#101D35] via-[#132340] to-[#172B49] text-white border-b border-[#8DBBE8]/30 px-4 sm:px-6 h-14 flex items-center">
          <div className="max-w-[1440px] w-full mx-auto flex items-center justify-between gap-4">
            <img
              src="/assets/nyaya-vision-logo-header.png"
              alt="NYAYA VISION — Legal Metrology • AI-Powered Packaged Commodity Inspection"
              className="h-[46px] sm:h-[50px] w-auto max-w-[245px] object-contain object-left"
            />

            <div className="flex items-center gap-4">
              <div className="text-right">
                <div className="text-sm font-medium">{user.full_name}</div>
                <div className="text-[11px] uppercase tracking-wider text-[#8DBBE8]">{user.role}</div>
              </div>
              <button
                onClick={onLogout}
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-[#8DBBE8]/50 hover:bg-[#172B49] text-xs font-medium cursor-pointer"
              >
                <LogOut className="w-3.5 h-3.5 text-[#8DBBE8]" />
                Sign Out
              </button>
            </div>
          </div>
        </header>
      )}

      <main className={embedded ? 'space-y-4 nv-fade-in' : 'max-w-[1440px] w-full mx-auto px-5 py-5 space-y-4 flex-1 nv-fade-in'}>
        <PageHeader
          icon={<BookOpen className="w-5 h-5" />}
          title="Legal Knowledge Base"
          subtitle={`${rules.length} rules • ${effectiveCount} effective • ${pendingCount} pending legal review • ${sources.length} Gazette PDFs`}
          breadcrumbs={embedded ? [{ label: 'Dashboard', to: '/' }, { label: 'Knowledge Base' }] : undefined}
          actions={
            canCreateRules && activeTab === 'rules' ? (
              <button
                onClick={() => setShowCreateModal(true)}
                className="nv-btn-ice inline-flex items-center gap-1.5 px-4 py-2 rounded-lg font-bold text-xs cursor-pointer"
              >
                <Plus className="w-4 h-4" />
                Add Rule Record
              </button>
            ) : undefined
          }
        />

        <SectionNotice icon={<ShieldAlert className="w-4 h-4 text-[#172B49] shrink-0" />}>
          <strong>Legal Verification Notice:</strong> Rules are NOT legally verified until reviewed against preserved Gazette PDFs. Deferred/omitted amendments remain isolated.
        </SectionNotice>

        {error && <ErrorBanner message={error} />}

        {/* Navigation Tabs */}
        <div className="flex flex-wrap items-center gap-2 border-b border-[#B9C9D9]/55 pb-3">
          {[
            { id: 'rules' as TabKey, label: 'Rules & Validation Logic', icon: BookOpen },
            { id: 'snapshots' as TabKey, label: `Snapshots (${snapshots.length})`, icon: Layers },
            { id: 'sources' as TabKey, label: `Gazette PDFs (${sources.length})`, icon: FileText },
          ].map((tab) => {
            const Icon = tab.icon;
            const active = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                onClick={() => setActiveTab(tab.id)}
                className={`flex items-center gap-1.5 px-3.5 py-2 rounded-lg text-xs font-semibold transition cursor-pointer ${
                  active ? 'nv-tab-active' : 'nv-tab-idle'
                }`}
              >
                <Icon className={`w-3.5 h-3.5 ${active ? 'text-[#8DBBE8]' : 'text-[#172B49]'}`} />
                {tab.label}
              </button>
            );
          })}
        </div>

        {/* TAB 1: RULES TABLE */}
        {activeTab === 'rules' && (
          <div className="space-y-4">
            <div className="nv-card p-3.5 grid grid-cols-1 md:grid-cols-4 gap-3">
              <div className="relative">
                <Search className="w-4 h-4 text-[#172B49]/45 absolute left-3 top-2.5" />
                <input
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Search rule ID, G.S.R., title..."
                  className="nv-input w-full pl-9 pr-3 py-1.5 text-xs"
                />
              </div>
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="nv-select px-3 py-1.5 text-xs"
              >
                <option value="">All Verification Statuses</option>
                <option value="PENDING_LEGAL_REVIEW">PENDING_LEGAL_REVIEW</option>
                <option value="LEGALLY_VERIFIED">LEGALLY_VERIFIED</option>
                <option value="NOT_YET_EFFECTIVE">NOT_YET_EFFECTIVE</option>
                <option value="SUPERSEDED">SUPERSEDED</option>
                <option value="MANUAL_LEGAL_REVIEW">MANUAL_LEGAL_REVIEW</option>
              </select>
              <select
                value={reqTypeFilter}
                onChange={(e) => setReqTypeFilter(e.target.value)}
                className="nv-select px-3 py-1.5 text-xs"
              >
                <option value="">All Requirement Types</option>
                <option value="STATUTORY">STATUTORY</option>
                <option value="OPTIONAL_PERMISSIBLE">OPTIONAL_PERMISSIBLE</option>
                <option value="EXEMPTION_SCOPE">EXEMPTION_SCOPE</option>
              </select>
              <select
                value={effectiveFilter}
                onChange={(e) => setEffectiveFilter(e.target.value)}
                className="nv-select px-3 py-1.5 text-xs"
              >
                <option value="">All Effective States</option>
                <option value="true">Currently Effective Only</option>
                <option value="false">Non-Effective / Deferred / Omitted</option>
              </select>
              {(search || statusFilter || reqTypeFilter || effectiveFilter) && (
                <div className="md:col-span-4 flex justify-end">
                  <button
                    type="button"
                    onClick={() => {
                      setSearch('');
                      setStatusFilter('');
                      setReqTypeFilter('');
                      setEffectiveFilter('');
                    }}
                    className="nv-btn-secondary px-3 py-1.5 rounded-lg text-xs font-semibold cursor-pointer"
                  >
                    Clear Filters
                  </button>
                </div>
              )}
            </div>

            <div className="nv-card overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="nv-panel-header text-[11px] uppercase tracking-wider">
                    <th className="py-2.5 px-3">Rule ID / Sub-Rule</th>
                    <th className="py-2.5 px-3">Title &amp; Declaration</th>
                    <th className="py-2.5 px-3">Type</th>
                    <th className="py-2.5 px-3">Effective</th>
                    <th className="py-2.5 px-3">Official Source</th>
                    <th className="py-2.5 px-3">Verification</th>
                    <th className="py-2.5 px-3">Ver</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#B9C9D9]/45 text-sm">
                  {loading ? (
                    <tr>
                      <td colSpan={7} className="py-8 text-center text-[#172B49]/65 text-xs">
                        Loading rules from MongoDB...
                      </td>
                    </tr>
                  ) : rules.length === 0 ? (
                    <tr>
                      <td colSpan={7} className="py-8 text-center text-[#172B49]/65 text-xs">
                        No rules match the current filters.
                      </td>
                    </tr>
                  ) : (
                    rules.map((r) => (
                      <tr
                        key={r.rule_id}
                        onClick={() => void openRuleDetail(r)}
                        className="hover:bg-[#F2F5F8]/70 cursor-pointer transition"
                      >
                        <td className="py-2.5 px-3 align-top">
                          <div className="font-mono text-xs font-bold text-[#101D35] whitespace-nowrap">{r.rule_id}</div>
                          <div className="text-[11px] text-[#172B49]/65 max-w-[140px] truncate" title={r.rule_number_subrule}>{r.rule_number_subrule}</div>
                        </td>
                        <td className="py-2.5 px-3 align-top max-w-[230px]">
                          <div className="text-xs font-semibold text-[#101D35]">{r.rule_title}</div>
                          <div className="text-[11px] text-[#172B49]/60 font-mono truncate">{r.required_declaration}</div>
                        </td>
                        <td className="py-2.5 px-3 align-top whitespace-nowrap">
                          <StatusBadge status={r.requirement_type} />
                        </td>
                        <td className="py-2.5 px-3 align-top text-[11px] whitespace-nowrap text-[#172B49]">
                          <div>{r.effective_from_date}</div>
                          <div className={`font-semibold ${r.currently_effective ? 'text-emerald-700' : 'text-[#172B49]/55'}`}>
                            {r.currently_effective ? '● Effective' : `○ Until ${r.effective_until_date || 'Deferred'}`}
                          </div>
                        </td>
                        <td className="py-2.5 px-3 align-top text-[11px] max-w-[180px]">
                          <div className="font-semibold text-[#101D35] truncate">{r.notification_number || '—'}</div>
                          <div className="text-[#172B49]/70 truncate">{r.source_document_name} • p. {r.source_page_number}</div>
                        </td>
                        <td className="py-2.5 px-3 align-top whitespace-nowrap">
                          <StatusBadge status={r.verification_status} label={r.verification_status} />
                        </td>
                        <td className="py-2.5 px-3 align-top font-mono text-xs font-bold text-[#101D35] whitespace-nowrap">v{r.version}</td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {/* TAB 2: RULE SET SNAPSHOTS */}
        {activeTab === 'snapshots' && (
          <div className="bg-white rounded-xl border border-slate-200 overflow-hidden shadow-sm">
            <div className="p-4 bg-[#101D35] text-white text-sm font-semibold">
              Immutable Rule Set Snapshots (Inspection Historical Version Binding)
            </div>
            <div className="divide-y divide-slate-200">
              {snapshots.map((s) => (
                <div key={s.snapshot_id} className="p-4 flex flex-col gap-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-sm font-bold text-[#101D35]">{s.snapshot_id}</span>
                      <span className="text-xs px-2 py-0.5 rounded bg-[#F2F5F8] border border-[#8DBBE8] text-[#101D35] font-semibold">
                        {s.rule_count} rules
                      </span>
                    </div>
                    <div className="text-xs text-slate-500">
                      Created by <strong>{s.created_by}</strong> • {formatIstDateTime(s.created_at)}
                    </div>
                  </div>
                  <p className="text-xs text-slate-700">{s.reason}</p>
                  <div className="flex flex-wrap gap-1.5 pt-1">
                    {Object.entries(s.rule_versions).map(([rid, ver]) => (
                      <span key={rid} className="text-[11px] font-mono bg-slate-100 px-2 py-0.5 rounded border border-slate-200">
                        {rid}:v{ver}
                      </span>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* TAB 3: PRESERVED OFFICIAL SOURCES */}
        {activeTab === 'sources' && (
          <div className="bg-white rounded-xl border border-slate-200 overflow-x-auto shadow-sm">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="bg-[#101D35] text-white text-xs uppercase tracking-wider">
                  <th className="py-3 px-4">Document Title &amp; File</th>
                  <th className="py-3 px-4">Notification</th>
                  <th className="py-3 px-4">Pub / Effective Date</th>
                  <th className="py-3 px-4">Legal Status</th>
                  <th className="py-3 px-4">SHA-256 (Prefix)</th>
                  <th className="py-3 px-4">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200 text-sm">
                {sources.map((src) => (
                  <tr key={src.local_filename} className="hover:bg-slate-50">
                    <td className="py-3 px-4">
                      <div className="font-semibold text-[#101D35]">{src.document_title}</div>
                      <div className="text-xs font-mono text-slate-500">
                        {src.local_filename} ({src.pages} pp.)
                      </div>
                    </td>
                    <td className="py-3 px-4 text-xs font-semibold">{src.notification_number}</td>
                    <td className="py-3 px-4 text-xs">
                      <div>Pub: {src.publication_date}</div>
                      <div>Eff: {src.effective_date}</div>
                    </td>
                    <td className="py-3 px-4 text-xs">
                      <span className="px-2 py-0.5 rounded bg-slate-100 border border-slate-300 font-mono text-[11px]">
                        {src.legal_status}
                      </span>
                    </td>
                    <td className="py-3 px-4 font-mono text-xs text-slate-600">{src.sha256.slice(0, 16)}...</td>
                    <td className="py-3 px-4">
                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          onClick={() => void api.previewSourcePdf(src.local_filename)}
                          className="flex items-center gap-1 px-2.5 py-1 rounded border border-[#8DBBE8] bg-[#EAF3FC] text-[#101D35] text-xs font-semibold hover:bg-[#DCEBFA] cursor-pointer"
                        >
                          <Eye className="w-3.5 h-3.5" />
                          Preview
                        </button>
                        <button
                          onClick={() => void api.downloadSourcePdf(src.local_filename)}
                          className="flex items-center gap-1 px-2.5 py-1 rounded bg-[#101D35] text-white text-xs hover:bg-[#172B49] cursor-pointer"
                        >
                          <Download className="w-3.5 h-3.5 text-[#8DBBE8]" />
                          PDF
                        </button>
                        <a
                          href={src.official_source_url}
                          target="_blank"
                          rel="noreferrer"
                          className="flex items-center gap-1 px-2.5 py-1 rounded border border-slate-300 text-xs text-[#101D35] hover:bg-slate-100"
                        >
                          <ExternalLink className="w-3.5 h-3.5" />
                          Portal
                        </a>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </main>

      {/* RULE DETAIL & VERSIONING DRAWER */}
      {selectedRule && (
        <div className="fixed inset-0 bg-black/50 z-50 flex justify-end">
          <div className="bg-white w-full max-w-2xl h-full overflow-y-auto shadow-2xl flex flex-col">
            <div className="bg-[#101D35] text-white px-6 py-4 border-b-2 border-[#8DBBE8] flex items-center justify-between sticky top-0 z-10">
              <div>
                <div className="font-mono text-xs text-[#8DBBE8]">
                  {selectedRule.rule_id} • v{selectedRule.version}
                </div>
                <h2 className="text-base font-bold">{selectedRule.rule_title}</h2>
              </div>
              <button type="button" aria-label="Close rule detail drawer" onClick={() => setSelectedRule(null)} className="p-1 hover:bg-[#172B49] rounded cursor-pointer">
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="p-6 space-y-6">
              {/* Source Provenance Box */}
              <div className="bg-[#F2F5F8] border border-[#8DBBE8] rounded-xl p-4 space-y-2 text-xs">
                <div className="font-bold text-[#101D35] uppercase tracking-wider">Official Statutory Provenance</div>
                <div className="grid grid-cols-2 gap-2">
                  <div><span className="text-slate-600">Rule / Sub-rule:</span> <strong>{selectedRule.rule_number_subrule}</strong></div>
                  <div><span className="text-slate-600">Notification:</span> <strong>{selectedRule.notification_number || '—'}</strong></div>
                  <div><span className="text-slate-600">Effective From:</span> <strong>{selectedRule.effective_from_date}</strong></div>
                  <div><span className="text-slate-600">Effective Until:</span> <strong>{selectedRule.effective_until_date || 'In force'}</strong></div>
                  <div className="col-span-2"><span className="text-slate-600">Source Document:</span> <strong>{selectedRule.source_document_name}</strong></div>
                  <div><span className="text-slate-600">Page Number(s):</span> <strong>{selectedRule.source_page_number}</strong></div>
                  <div>
                    <a
                      href={selectedRule.official_source_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 text-[#101D35] underline font-semibold"
                    >
                      Official Portal PDF <ExternalLink className="w-3 h-3" />
                    </a>
                  </div>
                </div>
              </div>

              {/* Categories */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                <div className="border border-slate-200 rounded-lg p-3">
                  <div className="font-semibold text-[#101D35] mb-1">Applicable Categories</div>
                  <div className="flex flex-wrap gap-1">
                    {selectedRule.applicable_product_category.length > 0
                      ? selectedRule.applicable_product_category.map((c) => (
                          <span key={c} className="px-2 py-0.5 bg-slate-100 rounded font-mono">{c}</span>
                        ))
                      : <span className="text-slate-400">None</span>}
                  </div>
                </div>
                <div className="border border-slate-200 rounded-lg p-3">
                  <div className="font-semibold text-[#101D35] mb-1">Excluded / Exempt Categories</div>
                  <div className="flex flex-wrap gap-1">
                    {selectedRule.excluded_categories.length > 0
                      ? selectedRule.excluded_categories.map((c) => (
                          <span key={c} className="px-2 py-0.5 bg-red-50 text-red-800 rounded font-mono">{c}</span>
                        ))
                      : <span className="text-slate-400">None</span>}
                  </div>
                </div>
              </div>

            <form onSubmit={handleSaveRuleUpdate} className="space-y-4 border-t border-slate-200 pt-4">
              {modalError && <div className="bg-red-50 border border-red-200 text-red-800 rounded-lg p-2.5 text-xs">{modalError}</div>}
                <h3 className="text-sm font-bold text-[#101D35] flex items-center gap-2">
                  <CheckCircle2 className="w-4 h-4 text-[#8DBBE8]" />
                  Legal Requirement &amp; Proposed Validation Logic
                </h3>

                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Verification Status</label>
                  <select
                    disabled={!canModifyRules}
                    value={editStatus}
                    onChange={(e) => setEditStatus(e.target.value as VerificationStatus)}
                    className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm bg-white disabled:bg-slate-100"
                  >
                    <option value="PENDING_LEGAL_REVIEW">PENDING_LEGAL_REVIEW</option>
                    <option value="LEGALLY_VERIFIED">LEGALLY_VERIFIED</option>
                    <option value="MANUAL_LEGAL_REVIEW">MANUAL_LEGAL_REVIEW</option>
                    <option value="NOT_YET_EFFECTIVE">NOT_YET_EFFECTIVE</option>
                    <option value="SUPERSEDED">SUPERSEDED</option>
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Legal Requirement</label>
                  <textarea
                    disabled={!canModifyRules}
                    rows={3}
                    value={editRequirement}
                    onChange={(e) => setEditRequirement(e.target.value)}
                    className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm disabled:bg-slate-100"
                  />
                </div>

                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">
                    Validation Condition ({selectedRule.validation_condition.mode})
                  </label>
                  <textarea
                    disabled={!canModifyRules}
                    rows={3}
                    value={editValidationLogic}
                    onChange={(e) => setEditValidationLogic(e.target.value)}
                    className="w-full px-3 py-2 border border-slate-300 rounded-lg text-xs font-mono disabled:bg-slate-100"
                  />
                </div>

                <label className="flex items-center gap-2 text-sm text-[#101D35]">
                  <input
                    type="checkbox"
                    disabled={!canModifyRules}
                    checked={editIsActive}
                    onChange={(e) => setEditIsActive(e.target.checked)}
                  />
                  Rule Active in Evaluation Engine
                </label>

                {canModifyRules && (
                  <>
                    <div>
                      <label className="block text-xs font-semibold text-slate-700 mb-1">
                        Mandatory Change / Verification Reason (creates new Rule Version &amp; Snapshot)
                      </label>
                      <input
                        required
                        value={changeReason}
                        onChange={(e) => setChangeReason(e.target.value)}
                        placeholder="e.g., Verified against Gazette PDF G.S.R. 629(E) p. 10"
                        className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
                      />
                    </div>
                    <button
                      type="submit"
                      disabled={savingEdit}
                      className="px-4 py-2 rounded-lg bg-[#101D35] hover:bg-[#172B49] text-white font-semibold text-sm border-b-2 border-[#8DBBE8] cursor-pointer"
                    >
                      {savingEdit ? 'Saving New Version...' : `Save as Version v${selectedRule.version + 1}`}
                    </button>
                  </>
                )}
              </form>

              {/* Version History */}
              <div className="border-t border-slate-200 pt-4 space-y-2">
                <h3 className="text-sm font-bold text-[#101D35] flex items-center gap-2">
                  <History className="w-4 h-4 text-[#8DBBE8]" />
                  Immutable Version History
                </h3>
                <div className="space-y-2">
                  {ruleVersions.map((v) => (
                    <div key={v.version} className="border border-slate-200 rounded-lg p-3 text-xs bg-slate-50">
                      <div className="flex justify-between font-semibold text-[#101D35]">
                        <span>Version v{v.version}</span>
                        <span className="flex items-center gap-1 text-slate-500">
                          <Clock className="w-3 h-3" /> {formatIstDateTime(v.changed_at)}
                        </span>
                      </div>
                      <div className="text-slate-700 mt-1">{v.change_reason}</div>
                      <div className="text-slate-500 mt-0.5">By: {v.changed_by}</div>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* CREATE RULE MODAL */}
      {showCreateModal && (
        <div className="fixed inset-0 bg-black/50 z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl max-w-xl w-full max-h-[90vh] overflow-y-auto shadow-2xl border border-[#8DBBE8]">
            <div className="bg-[#101D35] text-white px-6 py-4 flex justify-between items-center border-b-2 border-[#8DBBE8]">
              <h2 className="font-bold text-base">Register New Legal Metrology Rule</h2>
              <button onClick={() => setShowCreateModal(false)} className="cursor-pointer">
                <X className="w-5 h-5" />
              </button>
            </div>
            <form onSubmit={handleCreateRule} className="p-6 space-y-3 text-sm">
              {modalError && <div className="bg-red-50 border border-red-200 text-red-800 rounded-lg p-2.5 text-xs">{modalError}</div>}
              <div className="grid grid-cols-2 gap-3">
                <input
                  required
                  placeholder="Rule ID (e.g., LM-PCR-R6-10)"
                  value={newRule.rule_id}
                  onChange={(e) => setNewRule({ ...newRule, rule_id: e.target.value })}
                  className="px-3 py-2 border border-slate-300 rounded-lg"
                />
                <input
                  required
                  placeholder="Rule & Sub-rule (e.g., Rule 6(10))"
                  value={newRule.rule_number_subrule}
                  onChange={(e) => setNewRule({ ...newRule, rule_number_subrule: e.target.value })}
                  className="px-3 py-2 border border-slate-300 rounded-lg"
                />
              </div>
              <input
                required
                placeholder="Rule Title"
                value={newRule.rule_title}
                onChange={(e) => setNewRule({ ...newRule, rule_title: e.target.value })}
                className="w-full px-3 py-2 border border-slate-300 rounded-lg"
              />
              <textarea
                required
                rows={2}
                placeholder="Legal Requirement (quoted or faithful summary from Gazette)"
                value={newRule.legal_requirement}
                onChange={(e) => setNewRule({ ...newRule, legal_requirement: e.target.value })}
                className="w-full px-3 py-2 border border-slate-300 rounded-lg"
              />
              <div className="grid grid-cols-2 gap-3">
                <input
                  required
                  placeholder="Required Declaration key"
                  value={newRule.required_declaration}
                  onChange={(e) => setNewRule({ ...newRule, required_declaration: e.target.value })}
                  className="px-3 py-2 border border-slate-300 rounded-lg"
                />
                <input
                  required
                  placeholder="Applicable categories (comma-sep)"
                  value={newRule.applicable_product_category}
                  onChange={(e) => setNewRule({ ...newRule, applicable_product_category: e.target.value })}
                  className="px-3 py-2 border border-slate-300 rounded-lg"
                />
              </div>
              <textarea
                required
                rows={2}
                placeholder="Proposed Validation Logic"
                value={newRule.validation_logic}
                onChange={(e) => setNewRule({ ...newRule, validation_logic: e.target.value })}
                className="w-full px-3 py-2 border border-slate-300 rounded-lg font-mono text-xs"
              />
              <div className="grid grid-cols-2 gap-3">
                <input
                  required
                  type="date"
                  value={newRule.effective_from_date}
                  onChange={(e) => setNewRule({ ...newRule, effective_from_date: e.target.value })}
                  className="px-3 py-2 border border-slate-300 rounded-lg"
                />
                <input
                  type="date"
                  value={newRule.effective_until_date}
                  onChange={(e) => setNewRule({ ...newRule, effective_until_date: e.target.value })}
                  className="px-3 py-2 border border-slate-300 rounded-lg"
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <input
                  required
                  placeholder="Source Document Name"
                  value={newRule.source_document_name}
                  onChange={(e) => setNewRule({ ...newRule, source_document_name: e.target.value })}
                  className="px-3 py-2 border border-slate-300 rounded-lg"
                />
                <input
                  required
                  placeholder="Source Page Number(s)"
                  value={newRule.source_page_number}
                  onChange={(e) => setNewRule({ ...newRule, source_page_number: e.target.value })}
                  className="px-3 py-2 border border-slate-300 rounded-lg"
                />
              </div>
              <input
                required
                placeholder="Official Source URL"
                value={newRule.official_source_url}
                onChange={(e) => setNewRule({ ...newRule, official_source_url: e.target.value })}
                className="w-full px-3 py-2 border border-slate-300 rounded-lg"
              />
              <button
                type="submit"
                disabled={savingCreate}
                className="w-full py-2.5 rounded-lg bg-[#101D35] text-white font-semibold border-b-2 border-[#8DBBE8] disabled:opacity-60 cursor-pointer"
              >
                {savingCreate ? 'Creating Rule...' : 'Create Rule (PENDING_LEGAL_REVIEW)'}
              </button>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
