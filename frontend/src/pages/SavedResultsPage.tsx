import React, { useCallback, useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { ArrowLeft } from 'lucide-react';
import { evidenceApi } from '../api/evidenceApi';
import { inspectionsApi } from '../api/inspectionsApi';
import { ocrApi } from '../api/ocrApi';
import { CompletedInspectionResultsView } from '../components/inspection/CompletedInspectionResultsView';
import { ErrorBanner, LoadingCard } from '../components/ui/DesignPrimitives';
import type { EvidenceWorkspaceResponse } from '../types/evidence';
import type { InspectionScanResponse } from '../types/inspection';
import type { LiveSideStatus } from '../types/livePipeline';
import type { ScanOCRResponse } from '../types/ocr';
import type { UserPublic } from '../types/rule';
import {
  clearSessionCompletedScan,
  clearSingleScanDraft,
  setIncompleteBackendScanRef,
} from '../utils/scanDraftStore';

interface Props {
  user: UserPublic;
}

export const SavedResultsPage: React.FC<Props> = ({ user }) => {
  const { scanId = '' } = useParams();
  const navigate = useNavigate();

  const [scan, setScan] = useState<InspectionScanResponse | null>(null);
  const [ocr, setOcr] = useState<ScanOCRResponse | null>(null);
  const [evidence, setEvidence] = useState<EvidenceWorkspaceResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadResults = useCallback(async () => {
    if (!scanId) {
      setError('No inspection scan ID was provided.');
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const [scanRes, ocrRes, evRes] = await Promise.all([
        inspectionsApi.get(scanId),
        ocrApi.getExtraction(scanId).catch(() => null),
        evidenceApi.getWorkspace(scanId),
      ]);
      setScan(scanRes);
      setOcr(ocrRes);
      setEvidence(evRes);
    } catch (err) {
      setError(err instanceof Error ? err.message : `Failed to load saved results for ${scanId}.`);
    } finally {
      setLoading(false);
    }
  }, [scanId]);

  useEffect(() => {
    void loadResults();
  }, [loadResults]);

  const handleScanAnotherProduct = async () => {
    await clearSingleScanDraft();
    setIncompleteBackendScanRef(null);
    clearSessionCompletedScan(user.email);
    navigate('/scan', { state: { freshScanAt: Date.now() } });
  };

  if (loading) {
    return <LoadingCard message={`Loading saved inspection results for ${scanId}...`} />;
  }

  if (error || !scan || !evidence) {
    return (
      <div className="space-y-3">
        <button
          type="button"
          onClick={() => navigate('/inspections')}
          className="nv-btn-secondary inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold cursor-pointer"
        >
          <ArrowLeft className="w-3.5 h-3.5" /> Back to My Inspections
        </button>
        <ErrorBanner
          message={error || `Saved inspection ${scanId} could not be found.`}
          onRetry={() => void loadResults()}
        />
      </div>
    );
  }

  const sidesState: Record<string, LiveSideStatus> = {
    front: 'NOT_PROVIDED',
    back: 'NOT_PROVIDED',
    side: 'NOT_PROVIDED',
  };
  scan.images.forEach((im) => {
    sidesState[im.side] = 'COMPLETED';
  });

  const canCreateNewScan = user.role === 'inspector' || user.role === 'admin';
  const canEditOcr = user.role === 'inspector' || user.role === 'admin';

  return (
    <CompletedInspectionResultsView
      scan={scan}
      ocr={ocr}
      evidence={evidence}
      sidesState={sidesState}
      sidePreviewUrls={{}}
      onBackToInspections={() => navigate('/inspections')}
      onResetNewScan={canCreateNewScan ? () => void handleScanAnotherProduct() : undefined}
      onOpenOcr={canEditOcr ? (id) => navigate(`/inspections/${encodeURIComponent(id)}/ocr`) : undefined}
      onOpenEvidence={(id) => navigate(`/inspections/${encodeURIComponent(id)}/evidence`)}
      onOpenReports={(id) => navigate(`/reports?scan_id=${encodeURIComponent(id)}`)}
      onRefreshTerminalScan={async () => {
        const [refreshed, evRes] = await Promise.all([
          inspectionsApi.get(scan.scan_id),
          evidenceApi.getWorkspace(scan.scan_id),
        ]);
        setScan(refreshed);
        setEvidence(evRes);
      }}
      onRefreshResults={loadResults}
    />
  );
};
