import React, { useCallback, useEffect, useState } from 'react';
import { AlertTriangle, CheckCircle2, FileWarning, MapPin, ShieldAlert, Upload } from 'lucide-react';
import { consumerReportsApi, type ConsumerReportRecord, type ConsumerReportStatus } from '../api/consumerReportsApi';
import { EmptyState, ErrorBanner, LoadingCard, PageHeader, StatusBadge } from '../components/ui/DesignPrimitives';
import { SpeakButton } from '../components/ui/SpeakButton';
import { useToast } from '../context/ToastContext';
import { useLanguage } from '../i18n/LanguageContext';
import type { LocationCapture } from '../types/inspection';
import type { UserPublic } from '../types/rule';
import { ACTIVE_FOOD_CATEGORIES, DEFAULT_FOOD_CATEGORY, getCategoryLabel } from '../utils/categories';
import { formatIstDateTime } from '../utils/dateTime';

const ISSUE_TYPE_OPTIONS = [
  { value: 'overcharging_above_mrp', label: 'Overcharging / Unclear MRP' },
  { value: 'missing_mandatory_declarations', label: 'Missing Mandatory Declarations (MRP / Qty / Mfd)' },
  { value: 'conflicting_price_or_weight', label: 'Conflicting Price or Net Quantity' },
  { value: 'unreadable_or_tampered_label', label: 'Unreadable / Tampered Label' },
  { value: 'suspected_labeling_issue', label: 'Other Suspected Packaging Issue' },
];

export const ConsumerReportsPage: React.FC<{ user: UserPublic }> = ({ user }) => {
  const { t } = useLanguage();
  const toast = useToast();
  const canSubmit = user.role === 'consumer' || user.role === 'viewer' || user.role === 'admin';
  const canTriage = user.role === 'inspector' || user.role === 'admin';

  const [reports, setReports] = useState<ConsumerReportRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [statusFilter, setStatusFilter] = useState('');

  // Submission state
  const [productName, setProductName] = useState('');
  const [brand, setBrand] = useState('');
  const [category, setCategory] = useState(DEFAULT_FOOD_CATEGORY);
  const [purchaseLocation, setPurchaseLocation] = useState('');
  const [purchaseDate, setPurchaseDate] = useState('');
  const [pricePaid, setPricePaid] = useState('');
  const [mrpPrinted, setMrpPrinted] = useState('');
  const [issueType, setIssueType] = useState('suspected_labeling_issue');
  const [issueDescription, setIssueDescription] = useState('');
  const [files, setFiles] = useState<File[]>([]);
  const [locationMeta, setLocationMeta] = useState<LocationCapture>({ permission_status: 'not_requested' });
  const [submitting, setSubmitting] = useState(false);
  const [confirmedRef, setConfirmedRef] = useState<string | null>(null);

  // Triage state (Inspector / Admin)
  const [triageDrafts, setTriageDrafts] = useState<Record<string, { status: ConsumerReportStatus; note: string }>>({});
  const [savingId, setSavingId] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const list = await consumerReportsApi.list(statusFilter || undefined);
      setReports(list);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load consumer reports');
    } finally {
      setLoading(false);
    }
  }, [statusFilter]);

  useEffect(() => {
    void load();
  }, [load]);

  const handleCaptureLocation = () => {
    if (!('geolocation' in navigator)) {
      setLocationMeta({ permission_status: 'unavailable' });
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setLocationMeta({
          latitude: Number(pos.coords.latitude.toFixed(6)),
          longitude: Number(pos.coords.longitude.toFixed(6)),
          accuracy_meters: Number(pos.coords.accuracy.toFixed(1)),
          permission_status: 'granted',
        });
      },
      (err) => {
        setLocationMeta({
          permission_status: err.code === err.PERMISSION_DENIED ? 'denied' : 'unavailable',
        });
      },
      { enableHighAccuracy: false, timeout: 7000 },
    );
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (submitting) return;
    if (files.length === 0) {
      toast.error('Please attach at least 1 product photograph.');
      return;
    }
    setSubmitting(true);
    setConfirmedRef(null);
    try {
      const created = await consumerReportsApi.submit({
        product_name: productName.trim(),
        brand: brand.trim() || undefined,
        category,
        purchase_location: purchaseLocation.trim() || undefined,
        purchase_date: purchaseDate || undefined,
        price_paid: pricePaid || undefined,
        mrp_printed: mrpPrinted || undefined,
        issue_type: issueType,
        issue_description: issueDescription.trim(),
        location: locationMeta,
        files,
      });
      setConfirmedRef(created.reference_code);
      toast.success(`Submitted report ${created.reference_code}.`);
      setProductName('');
      setBrand('');
      setPurchaseLocation('');
      setPurchaseDate('');
      setPricePaid('');
      setMrpPrinted('');
      setIssueDescription('');
      setFiles([]);
      await load();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Report submission failed');
    } finally {
      setSubmitting(false);
    }
  };

  const handleUpdateTriage = async (reportId: string) => {
    const draft = triageDrafts[reportId];
    if (!draft) return;
    setSavingId(reportId);
    try {
      await consumerReportsApi.updateStatus(reportId, {
        status: draft.status,
        review_note: draft.note.trim() || undefined,
      });
      toast.success(`Updated ${reportId} to ${draft.status}.`);
      await load();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Failed to update report status');
    } finally {
      setSavingId(null);
    }
  };

  return (
    <div className="space-y-5 nv-fade-in">
      <PageHeader
        icon={<FileWarning className="w-5 h-5" />}
        title={t('cr.title')}
        subtitle={t('cr.subtitle')}
        breadcrumbs={[{ label: t('nav.dashboard'), to: '/' }, { label: t('nav.consumerReports') }]}
        actions={
          <SpeakButton
            text={`${t('cr.title')}. ${t('cr.subtitle')}`}
            variant="result"
            compact
          />
        }
      />

      {confirmedRef && (
        <div
          role="status"
          className="bg-emerald-50 border border-emerald-200 text-emerald-950 rounded-xl p-4 flex flex-wrap items-center justify-between gap-3"
        >
          <div className="flex items-center gap-2.5 text-xs sm:text-sm">
            <CheckCircle2 className="w-5 h-5 text-emerald-700 shrink-0" />
            <div>
              <span className="font-bold">{t('cr.refCode')}: </span>
              <code className="font-mono font-bold bg-white px-2 py-0.5 rounded border border-emerald-200">
                {confirmedRef}
              </code>
            </div>
          </div>
          <SpeakButton text={`Report submitted. Confirmation reference ID ${confirmedRef}.`} compact />
        </div>
      )}

      {canSubmit && (
        <form onSubmit={handleSubmit} className="nv-card p-4 sm:p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-sm sm:text-base font-bold text-[#101D35]">{t('cr.newReport')}</h2>
            <button
              type="button"
              onClick={handleCaptureLocation}
              className="nv-btn-secondary inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold cursor-pointer"
            >
              <MapPin className="w-3.5 h-3.5 text-[#101D35]" />
              <span>{t('scan.captureLocation')}</span>
            </button>
          </div>

          <div className="text-[11px] text-[#172B49]/75 flex items-center gap-1.5">
            <MapPin className="w-3.5 h-3.5 shrink-0" />
            <span>
              {locationMeta.permission_status === 'granted' && locationMeta.latitude != null
                ? `${t('scan.locationGranted')}: ${locationMeta.latitude}, ${locationMeta.longitude}`
                : locationMeta.permission_status === 'denied'
                ? t('scan.locationDenied')
                : locationMeta.permission_status === 'unavailable'
                ? t('scan.locationUnavailable')
                : t('scan.locationNotRequested')}
            </span>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3 text-xs">
            <label className="space-y-1">
              <span className="font-semibold text-[#101D35]">{t('cr.productName')} *</span>
              <input
                required
                minLength={2}
                value={productName}
                onChange={(e) => setProductName(e.target.value)}
                className="nv-input w-full px-3 py-2 text-xs"
              />
            </label>
            <label className="space-y-1">
              <span className="font-semibold text-[#101D35]">{t('cr.brand')}</span>
              <input
                value={brand}
                onChange={(e) => setBrand(e.target.value)}
                className="nv-input w-full px-3 py-2 text-xs"
              />
            </label>
            <label className="space-y-1">
              <span className="font-semibold text-[#101D35]">{t('common.category')}</span>
              <select
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                className="nv-select w-full px-3 py-2 text-xs"
              >
                {ACTIVE_FOOD_CATEGORIES.map((c) => (
                  <option key={c.value} value={c.value}>
                    {c.label}
                  </option>
                ))}
              </select>
            </label>
            <label className="space-y-1">
              <span className="font-semibold text-[#101D35]">{t('cr.purchaseLocation')}</span>
              <input
                value={purchaseLocation}
                onChange={(e) => setPurchaseLocation(e.target.value)}
                className="nv-input w-full px-3 py-2 text-xs"
              />
            </label>
            <label className="space-y-1">
              <span className="font-semibold text-[#101D35]">{t('cr.purchaseDate')}</span>
              <input
                type="date"
                value={purchaseDate}
                onChange={(e) => setPurchaseDate(e.target.value)}
                className="nv-input w-full px-3 py-2 text-xs"
              />
            </label>
            <div className="grid grid-cols-2 gap-2">
              <label className="space-y-1">
                <span className="font-semibold text-[#101D35]">{t('cr.pricePaid')}</span>
                <input
                  type="number"
                  min={0}
                  step="0.01"
                  value={pricePaid}
                  onChange={(e) => setPricePaid(e.target.value)}
                  className="nv-input w-full px-3 py-2 text-xs"
                />
              </label>
              <label className="space-y-1">
                <span className="font-semibold text-[#101D35]">{t('cr.mrpPrinted')}</span>
                <input
                  type="number"
                  min={0}
                  step="0.01"
                  value={mrpPrinted}
                  onChange={(e) => setMrpPrinted(e.target.value)}
                  className="nv-input w-full px-3 py-2 text-xs"
                />
              </label>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
            <label className="space-y-1">
              <span className="font-semibold text-[#101D35]">{t('cr.issueType')}</span>
              <select
                value={issueType}
                onChange={(e) => setIssueType(e.target.value)}
                className="nv-select w-full px-3 py-2 text-xs"
              >
                {ISSUE_TYPE_OPTIONS.map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </select>
            </label>
            <label className="space-y-1">
              <span className="font-semibold text-[#101D35]">{t('cr.photos')} *</span>
              <div className="flex items-center gap-2">
                <label className="nv-btn-secondary inline-flex items-center gap-1.5 px-3 py-2 rounded-lg text-xs font-semibold cursor-pointer">
                  <Upload className="w-3.5 h-3.5" />
                  <span>{files.length > 0 ? `${files.length} file(s) selected` : 'Select Photos'}</span>
                  <input
                    type="file"
                    accept="image/jpeg,image/png,image/webp"
                    multiple
                    className="sr-only"
                    onChange={(e) => setFiles(Array.from(e.target.files || []).slice(0, 4))}
                  />
                </label>
              </div>
            </label>
          </div>

          <label className="block space-y-1 text-xs">
            <span className="font-semibold text-[#101D35]">{t('cr.issueDesc')} *</span>
            <textarea
              required
              minLength={10}
              rows={3}
              value={issueDescription}
              onChange={(e) => setIssueDescription(e.target.value)}
              className="nv-input w-full px-3 py-2 text-xs"
            />
          </label>

          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-[11px] text-[#172B49]/70 flex items-center gap-1.5">
              <ShieldAlert className="w-3.5 h-3.5 text-amber-700 shrink-0" />
              <span>Submitted reports support preliminary field verification and are never treated as automatic legal verdicts.</span>
            </p>
            <button
              type="submit"
              disabled={submitting}
              className="nv-btn-navy px-4 py-2 rounded-lg text-xs font-semibold cursor-pointer disabled:opacity-60"
            >
              {submitting ? t('cr.submitting') : t('cr.submitBtn')}
            </button>
          </div>
        </form>
      )}

      <div className="nv-card p-4 sm:p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm sm:text-base font-bold text-[#101D35]">
            {canTriage ? t('cr.queueTitle') : t('cr.myReports')} ({reports.length})
          </h2>
          <select
            aria-label="Filter consumer reports by status"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="nv-select px-3 py-1.5 text-xs"
          >
            <option value="">All Statuses</option>
            <option value="SUBMITTED">SUBMITTED</option>
            <option value="UNDER_REVIEW">UNDER_REVIEW</option>
            <option value="ESCALATED_TO_INSPECTION">ESCALATED_TO_INSPECTION</option>
            <option value="RESOLVED">RESOLVED</option>
            <option value="DISMISSED">DISMISSED</option>
          </select>
        </div>

        {loading ? (
          <LoadingCard message={t('common.loading')} />
        ) : error ? (
          <ErrorBanner message={error} onRetry={() => void load()} />
        ) : reports.length === 0 ? (
          <EmptyState icon={<AlertTriangle className="w-5 h-5" />} title={t('common.noData')} />
        ) : (
          <div className="space-y-3">
            {reports.map((rep) => {
              const draft = triageDrafts[rep.report_id] || {
                status: rep.status,
                note: rep.review_note || '',
              };
              return (
                <div key={rep.report_id} className="border border-[#B9C9D9]/80 rounded-xl p-3.5 bg-[#F8FAFC] space-y-2.5 text-xs">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="space-y-0.5 min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <code className="font-mono font-bold text-[#101D35] bg-white px-2 py-0.5 rounded border border-[#B9C9D9]">
                          {rep.reference_code}
                        </code>
                        <span className="font-bold text-[#101D35] text-sm">{rep.product_name}</span>
                        {rep.brand && <span className="text-[#172B49]/75">({rep.brand})</span>}
                      </div>
                      <p className="text-[11px] text-[#172B49]/75">
                        {getCategoryLabel(rep.category)} • {formatIstDateTime(rep.created_at)} • {rep.images.length} photo(s)
                        {rep.purchase_location ? ` • ${rep.purchase_location}` : ''}
                      </p>
                    </div>
                    <div className="flex items-center gap-2">
                      <StatusBadge status={rep.status} />
                      <SpeakButton
                        text={`Report ${rep.reference_code} for ${rep.product_name}. Status is ${rep.status}. ${rep.review_note || rep.issue_description}`}
                        compact
                      />
                    </div>
                  </div>

                  <p className="text-[#172B49] leading-relaxed">{rep.issue_description}</p>
                  {rep.review_note && (
                    <div className="bg-white border border-[#B9C9D9]/60 rounded-lg px-3 py-2 text-[11px] text-[#101D35]">
                      <strong>{t('cr.reviewNote')}:</strong> {rep.review_note}
                    </div>
                  )}

                  {canTriage && (
                    <div className="pt-2 border-t border-[#E2E8F0] flex flex-wrap items-center gap-2">
                      <select
                        aria-label={`Triage status for ${rep.reference_code}`}
                        value={draft.status}
                        onChange={(e) =>
                          setTriageDrafts((prev) => ({
                            ...prev,
                            [rep.report_id]: { ...draft, status: e.target.value as ConsumerReportStatus },
                          }))
                        }
                        className="nv-select px-2.5 py-1.5 text-xs"
                      >
                        <option value="SUBMITTED">SUBMITTED</option>
                        <option value="UNDER_REVIEW">UNDER_REVIEW</option>
                        <option value="ESCALATED_TO_INSPECTION">ESCALATED_TO_INSPECTION</option>
                        <option value="RESOLVED">RESOLVED</option>
                        <option value="DISMISSED">DISMISSED</option>
                      </select>
                      <input
                        value={draft.note}
                        onChange={(e) =>
                          setTriageDrafts((prev) => ({
                            ...prev,
                            [rep.report_id]: { ...draft, note: e.target.value },
                          }))
                        }
                        placeholder={t('cr.reviewNote')}
                        className="nv-input flex-1 min-w-[180px] px-2.5 py-1.5 text-xs"
                      />
                      <button
                        type="button"
                        disabled={savingId === rep.report_id}
                        onClick={() => void handleUpdateTriage(rep.report_id)}
                        className="nv-btn-navy px-3 py-1.5 rounded-lg text-xs font-semibold cursor-pointer disabled:opacity-60"
                      >
                        {t('cr.triageUpdate')}
                      </button>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
};
