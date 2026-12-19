import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertCircle,
  Boxes,
  Camera,
  CheckCircle2,
  Edit3,
  FileText,
  History,
  Image as ImageIcon,
  Loader2,
  Package,
  Play,
  Plus,
  RefreshCw,
  RotateCcw,
  Trash2,
  Upload,
} from 'lucide-react';
import { getAuthSessionId } from '../../api/client';
import { evidenceApi } from '../../api/evidenceApi';
import {
  initLiveScanWithProgress,
  inspectionsApi,
} from '../../api/inspectionsApi';
import { ocrApi } from '../../api/ocrApi';
import type { LiveInspectionProductState } from '../../utils/livePipelineRunner';
import { ACTIVE_FOOD_CATEGORIES, DEFAULT_FOOD_CATEGORY } from '../../utils/categories';
import { clearSessionBatch, saveSessionBatchState } from '../../utils/scanDraftStore';
import type { EvidenceWorkspaceResponse } from '../../types/evidence';
import type {
  ImageProvenance,
  InspectionScanResponse,
  PackageSide,
} from '../../types/inspection';
import type { BatchRecordResponse, LiveSideStatus } from '../../types/livePipeline';
import type { ScanOCRResponse } from '../../types/ocr';
import { useToast } from '../../context/ToastContext';
import { LoadingCard } from '../ui/DesignPrimitives';
import { BatchImagePreviewModal } from './BatchImagePreviewModal';
import { CameraCaptureModal } from './CameraCaptureModal';
import { CompletedInspectionResultsView } from './CompletedInspectionResultsView';

const SIDES: PackageSide[] = ['front', 'back', 'side'];

interface HydratedScanBundle {
  scan: InspectionScanResponse;
  ocr: ScanOCRResponse | null;
  evidence: EvidenceWorkspaceResponse;
}

interface SampleManifestSide {
  path: string;
  filename: string;
  width_px: number;
  height_px: number;
  size_bytes: number;
  source_url: string;
  description: string;
}

interface SampleManifestEntry {
  sample_id: string;
  slot_label: string;
  product_name: string;
  brand: string;
  category: string;
  package_type: string;
  manufacturer_or_packer: string;
  country_of_origin: string;
  barcode: string;
  source_page: string;
  license: string;
  sides: Partial<Record<PackageSide, SampleManifestSide>>;
  unavailable_sides: PackageSide[];
  notes: string;
}

interface BatchFile {
  id: string;
  file: File;
  previewUrl: string;
  side: PackageSide;
  sourceUrl?: string;
  description?: string;
}

type ItemStatus = 'QUEUED' | 'PROCESSING' | 'COMPLETED' | 'FAILED';

interface BatchProductSlot {
  slotId: string;
  productName: string;
  brand: string;
  category: string;
  packageType: string;
  manufacturerOrPacker: string;
  countryOfOrigin: string;
  isSample: boolean;
  sampleId?: string;
  sampleBatchId?: string;
  slotLabel?: string;
  sourcePage?: string;
  license?: string;
  unavailableSides?: PackageSide[];
  editingDetails?: boolean;
  files: BatchFile[];
  allowDuplicate: boolean;
  status: ItemStatus;
  itemState?: 'QUEUED' | 'PROCESSING' | 'COMPLETED' | 'FAILED' | 'INTERRUPTED';
  overallPercent?: number;
  stageText: string;
  scanId?: string;
  inspectionId?: string;
  error?: string;
  workspace?: EvidenceWorkspaceResponse;
}

interface Props {
  userEmail?: string | null;
  isActive?: boolean;
  urlBatchId?: string | null;
  urlSelectedScanId?: string | null;
  onBatchUrlSync?: (batchId: string | null, selectedScanId?: string | null) => void;
  onOpenWorkspace: (scanId: string) => void;
  onOpenOcr?: (scanId: string) => void;
  onOpenReports?: (scanId: string) => void;
  onBackToInspections?: () => void;
  onUnsavedChange?: (dirty: boolean) => void;
}

function createEmptySlot(index: number): BatchProductSlot {
  return {
    slotId: `slot-${Date.now()}-${index}-${Math.random().toString(36).slice(2, 6)}`,
    productName: '',
    brand: '',
    category: DEFAULT_FOOD_CATEGORY,
    packageType: '',
    manufacturerOrPacker: '',
    countryOfOrigin: '',
    isSample: false,
    files: [],
    allowDuplicate: false,
    status: 'QUEUED',
    stageText: 'Upload genuine front, back, or side photos',
  };
}

export const BatchScreeningWorkspace: React.FC<Props> = ({
  userEmail,
  isActive = true,
  urlBatchId,
  urlSelectedScanId,
  onBatchUrlSync,
  onOpenWorkspace,
  onOpenOcr,
  onOpenReports,
  onBackToInspections,
  onUnsavedChange,
}) => {
  const toast = useToast();
  const [slots, setSlots] = useState<BatchProductSlot[]>(() => [
    createEmptySlot(1),
    createEmptySlot(2),
  ]);
  const [batchId, setBatchId] = useState<string | null>(urlBatchId || null);
  const [batchName, setBatchName] = useState('');
  const [savedBatches, setSavedBatches] = useState<BatchRecordResponse[]>([]);
  const [loadingBatches, setLoadingBatches] = useState(false);
  const [hydratingBatch, setHydratingBatch] = useState(false);
  const [backendPollingActive, setBackendPollingActive] = useState(false);
  const [interruptedCount, setInterruptedCount] = useState(0);
  const [selectedResultScanId, setSelectedResultScanId] = useState<string | null>(urlSelectedScanId || null);
  const [hydratedResultsByScanId, setHydratedResultsByScanId] = useState<
    Record<string, HydratedScanBundle>
  >({});

  const [runningBatch, setRunningBatch] = useState(false);
  const [loadingSampleBatch, setLoadingSampleBatch] = useState(false);
  const [sampleBannerNote, setSampleBannerNote] = useState<string | null>(null);
  const [sampleError, setSampleError] = useState<string | null>(null);

  const [cameraSlotId, setCameraSlotId] = useState<string | null>(null);
  const [previewModalState, setPreviewModalState] = useState<{
    slotId: string;
    initialSide?: PackageSide;
  } | null>(null);

  const fileInputsRef = useRef<Record<string, HTMLInputElement | null>>({});
  const replaceSideInputsRef = useRef<Record<string, HTMLInputElement | null>>({});
  const resultsAnchorRef = useRef<HTMLDivElement | null>(null);
  const batchIdRef = useRef<string | null>(batchId);
  batchIdRef.current = batchId;
  const loadedBatchIdRef = useRef<string | null>(null);
  const hydratingInFlightRef = useRef<boolean>(false);
  const hydratedCacheRef = useRef<Record<string, HydratedScanBundle>>({});
  const onBatchUrlSyncRef = useRef(onBatchUrlSync);
  onBatchUrlSyncRef.current = onBatchUrlSync;
  const resetBatchRef = useRef<boolean>(false);
  const slotsRef = useRef<BatchProductSlot[]>(slots);
  slotsRef.current = slots;
  const isRunningBatchRef = useRef<boolean>(false);

  const fetchScanBundle = useCallback(async (targetScanId: string): Promise<HydratedScanBundle> => {
    const [scan, ocr, evidence] = await Promise.all([
      inspectionsApi.get(targetScanId),
      ocrApi.getExtraction(targetScanId).catch(() => null),
      evidenceApi.getWorkspace(targetScanId),
    ]);
    const bundle = { scan, ocr, evidence };
    hydratedCacheRef.current[targetScanId] = bundle;
    setHydratedResultsByScanId((prev) => ({
      ...prev,
      [targetScanId]: bundle,
    }));
    return bundle;
  }, []);

  const refreshSavedBatches = useCallback(async () => {
    setLoadingBatches(true);
    try {
      const list = await inspectionsApi.listBatches(true);
      setSavedBatches(list);
    } catch {
      // Ignore background list errors
    } finally {
      setLoadingBatches(false);
    }
  }, []);

  useEffect(() => {
    void refreshSavedBatches();
  }, [refreshSavedBatches]);

  const applyBatchRecord = useCallback(
    async (record: BatchRecordResponse, isInitialLoad: boolean) => {
      const items = record.items || [];
      const isItemDone = (it: (typeof items)[number]) =>
        it.item_state === 'COMPLETED' ||
        it.status === 'COMPLETED' ||
        it.status === 'EVIDENCE_EVALUATED' ||
        ['IN_REVIEW', 'COMPLETED', 'APPROVED', 'RETURNED'].includes(
          String(it.inspection_status || '').toUpperCase(),
        );
      const isItemFailed = (it: (typeof items)[number]) =>
        it.item_state === 'FAILED' || it.status === 'FAILED' || it.status === 'PIPELINE_FAILED';

      const terminalScanIds = items
        .filter((it) => isItemDone(it) && it.scan_id)
        .map((it) => it.scan_id);

      const uncachedTerminal = terminalScanIds.filter((sid) => !hydratedCacheRef.current[sid]);
      if (uncachedTerminal.length > 0) {
        await Promise.all(
          uncachedTerminal.map(async (sid) => {
            try {
              await fetchScanBundle(sid);
            } catch {
              // Ignore single bundle failure; retried on tab click
            }
          }),
        );
      }

      const existingSlotsByScan = new Map(
        slotsRef.current.filter((s) => s.scanId).map((s) => [s.scanId!, s]),
      );

      const rebuiltSlots: BatchProductSlot[] = items.map((item, idx) => {
        const b = hydratedCacheRef.current[item.scan_id];
        const prevSlot = existingSlotsByScan.get(item.scan_id);
        const done = isItemDone(item);
        const failed = isItemFailed(item);
        const isProc = !done && !failed && (item.item_state === 'PROCESSING' || item.item_state === 'QUEUED') && Boolean(record.is_active_in_backend || record.processing_count > 0);
        const isInterrupted = !done && !failed && !isProc && item.item_state === 'INTERRUPTED';

        let stageText = 'Queued in batch';
        if (done) {
          stageText = `Saved in MongoDB (${b?.evidence.findings.length ?? 0} rules)`;
        } else if (failed) {
          stageText = item.error_message || 'Failed — click Retry';
        } else if (item.item_state === 'PROCESSING') {
          const pct = item.overall_percent ?? 0;
          const sideLbl = item.processing_side ? ` • ${item.processing_side.toUpperCase()}` : '';
          stageText = `Processing in backend (${pct}%)${sideLbl}`;
        } else if (isProc) {
          stageText = 'Queued in backend worker...';
        } else if (isInterrupted) {
          stageText = 'Interrupted — click Resume Interrupted Products';
        }

        return {
          slotId: prevSlot?.slotId || `saved-${item.scan_id || idx}`,
          productName: b?.scan.product_context.product_name || item.product_name || item.scan_id,
          brand: b?.scan.product_context.brand || item.brand || '',
          category: b?.scan.product_context.category || item.category || DEFAULT_FOOD_CATEGORY,
          packageType: prevSlot?.packageType || b?.scan.product_context.package_type || '',
          manufacturerOrPacker:
            prevSlot?.manufacturerOrPacker || b?.scan.product_context.manufacturer_or_packer || '',
          countryOfOrigin: prevSlot?.countryOfOrigin || b?.scan.product_context.country_of_origin || '',
          isSample: Boolean(record.is_sample_batch || b?.scan.is_sample_batch || prevSlot?.isSample),
          files: prevSlot?.files || [],
          allowDuplicate: prevSlot?.allowDuplicate || false,
          status: done ? 'COMPLETED' : failed ? 'FAILED' : isProc ? 'PROCESSING' : 'QUEUED',
          itemState: item.item_state,
          overallPercent: item.overall_percent ?? (done ? 100 : 0),
          stageText,
          scanId: item.scan_id,
          inspectionId: item.inspection_id || undefined,
          error: item.error_message || undefined,
          workspace: b?.evidence || prevSlot?.workspace,
        };
      });

      if (isInitialLoad) {
        const nextIds = new Set(rebuiltSlots.map((s) => s.slotId));
        slotsRef.current.forEach((s) => {
          if (!nextIds.has(s.slotId)) {
            s.files.forEach((f) => URL.revokeObjectURL(f.previewUrl));
          }
        });
      }

      loadedBatchIdRef.current = record.batch_id;
      batchIdRef.current = record.batch_id;
      setBatchId(record.batch_id);
      setBatchName(record.batch_name || '');
      if (rebuiltSlots.length > 0) {
        setSlots(rebuiltSlots);
      } else if (isInitialLoad) {
        setSlots([createEmptySlot(1), createEmptySlot(2)]);
      }

      const activeBackend = Boolean(record.is_active_in_backend || record.processing_count > 0);
      setBackendPollingActive(activeBackend);
      setInterruptedCount(Number(record.interrupted_count || 0));

      const firstDoneScanId = terminalScanIds[0] || null;
      const chosenScan = (selectedResultScanId && terminalScanIds.includes(selectedResultScanId) ? selectedResultScanId : firstDoneScanId);
      if (chosenScan) {
        setSelectedResultScanId((prev) => prev || chosenScan);
      }
      saveSessionBatchState(userEmail, getAuthSessionId(), record.batch_id, chosenScan);
      if (isInitialLoad) {
        onBatchUrlSyncRef.current?.(record.batch_id, chosenScan);
      }
    },
    [fetchScanBundle],
  );

  const hydrateBatchFromBackend = useCallback(
    async (targetBatchId: string) => {
      if (!targetBatchId || hydratingInFlightRef.current || isRunningBatchRef.current) return;
      hydratingInFlightRef.current = true;
      loadedBatchIdRef.current = targetBatchId;
      setHydratingBatch(true);
      setSampleError(null);
      try {
        const record = await inspectionsApi.getBatch(targetBatchId);
        await applyBatchRecord(record, true);
      } catch (err) {
        loadedBatchIdRef.current = null;
        setSampleError(err instanceof Error ? err.message : `Unable to restore batch ${targetBatchId}.`);
      } finally {
        hydratingInFlightRef.current = false;
        setHydratingBatch(false);
      }
    },
    [applyBatchRecord],
  );

  // Hydrate saved batch when opened via ?batch_id=... or reset cleanly when viewing fresh ?mode=batch without ?batch_id
  useEffect(() => {
    if (!isActive) return;
    if (!urlBatchId) {
      resetBatchRef.current = false;
      if (batchIdRef.current && !isRunningBatchRef.current && !hydratingInFlightRef.current && !backendPollingActive) {
        loadedBatchIdRef.current = null;
        hydratedCacheRef.current = {};
        setBatchId(null);
        batchIdRef.current = null;
        setBatchName('');
        setInterruptedCount(0);
        setSelectedResultScanId(null);
        setHydratedResultsByScanId({});
        setSlots([createEmptySlot(1), createEmptySlot(2)]);
      }
      return;
    }
    if (
      resetBatchRef.current ||
      isRunningBatchRef.current ||
      hydratingInFlightRef.current ||
      loadedBatchIdRef.current === urlBatchId
    ) {
      return;
    }
    void hydrateBatchFromBackend(urlBatchId);
  }, [isActive, urlBatchId, backendPollingActive, hydrateBatchFromBackend]);

  // Real backend polling while FastAPI processes queued batch items in background
  useEffect(() => {
    if (!backendPollingActive || !batchId) return;
    let cancelled = false;
    const pollOnce = async () => {
      try {
        const record = await inspectionsApi.getBatch(batchId);
        if (cancelled) return;
        await applyBatchRecord(record, false);
        const stillRunning = Boolean(record.is_active_in_backend || record.processing_count > 0);
        if (!stillRunning) {
          setBackendPollingActive(false);
          if (record.failed_count > 0) {
            toast.error(
              `Batch processing completed with ${record.failed_count} failed item(s).`,
              { dedupKey: `batch-done-${record.batch_id}` },
            );
          } else {
            toast.success(
              `Batch processing completed (${record.completed_count}/${record.items.length} products).`,
              { dedupKey: `batch-done-${record.batch_id}` },
            );
          }
          void refreshSavedBatches();
        }
      } catch {
        // Keep trying on transient network glitches
      }
    };
    const timer = window.setInterval(() => {
      void pollOnce();
    }, 1300);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [backendPollingActive, batchId, applyBatchRecord, refreshSavedBatches]);

  const handleStartNewBatch = () => {
    if (runningBatch || backendPollingActive) return;
    resetBatchRef.current = true;
    clearSessionBatch(userEmail);
    loadedBatchIdRef.current = null;
    hydratedCacheRef.current = {};
    slotsRef.current.forEach((s) => s.files.forEach((f) => URL.revokeObjectURL(f.previewUrl)));
    setBatchId(null);
    batchIdRef.current = null;
    setBatchName('');
    setInterruptedCount(0);
    setSlots([createEmptySlot(1), createEmptySlot(2)]);
    setSelectedResultScanId(null);
    setHydratedResultsByScanId({});
    setSampleBannerNote(null);
    setSampleError(null);
    onBatchUrlSyncRef.current?.(null, null);
  };

  useEffect(() => {
    const dirty = slots.some((s) => s.files.length > 0 && s.status !== 'COMPLETED');
    onUnsavedChange?.(dirty);
  }, [slots, onUnsavedChange]);

  useEffect(() => {
    return () => {
      slotsRef.current.forEach((s) => s.files.forEach((f) => URL.revokeObjectURL(f.previewUrl)));
    };
  }, []);

  const handleLoadSampleBatch = async () => {
    if (loadingSampleBatch || runningBatch) return;
    setLoadingSampleBatch(true);
    setSampleError(null);
    setSampleBannerNote(null);

    try {
      const manifestRes = await fetch('/sample-batch/manifest.json', { cache: 'no-store' });
      if (!manifestRes.ok) {
        throw new Error(`Failed to load sample batch manifest (${manifestRes.status}).`);
      }
      const manifestJson = (await manifestRes.json()) as { samples: SampleManifestEntry[] };
      const entries = manifestJson.samples || [];
      if (entries.length === 0) {
        throw new Error('Sample batch manifest contains zero verified products.');
      }

      const batchTag = `SB-${Date.now().toString(36).toUpperCase()}`;
      let totalLoadedPhotos = 0;

      const builtSlots: BatchProductSlot[] = await Promise.all(
        entries.map(async (item, idx) => {
          const loadedFiles: BatchFile[] = [];
          for (const side of SIDES) {
            const sideAsset = item.sides[side];
            if (!sideAsset) continue;
            const imgResp = await fetch(sideAsset.path);
            if (!imgResp.ok) {
              throw new Error(`Missing local sample asset: ${sideAsset.path}`);
            }
            const blob = await imgResp.blob();
            const fileObj = new File([blob], sideAsset.filename, { type: blob.type || 'image/jpeg' });
            loadedFiles.push({
              id: `${item.sample_id}-${side}-${Date.now()}-${idx}`,
              file: fileObj,
              previewUrl: URL.createObjectURL(fileObj),
              side,
              sourceUrl: sideAsset.source_url,
              description: sideAsset.description,
            });
            totalLoadedPhotos++;
          }

          return {
            slotId: `sample-${item.sample_id}-${Date.now()}-${idx}`,
            productName: item.product_name,
            brand: item.brand,
            category: item.category,
            packageType: item.package_type,
            manufacturerOrPacker: item.manufacturer_or_packer,
            countryOfOrigin: item.country_of_origin,
            isSample: true,
            sampleId: item.sample_id,
            sampleBatchId: batchTag,
            slotLabel: item.slot_label,
            sourcePage: item.source_page,
            license: item.license,
            unavailableSides: item.unavailable_sides || [],
            editingDetails: false,
            files: loadedFiles,
            allowDuplicate: true,
            status: 'QUEUED',
            stageText: `${loadedFiles.length} verified photo(s) ready • Isolated Sample Batch`,
          };
        }),
      );

      // Revoke old staged preview URLs cleanly before replacing
      slotsRef.current.forEach((s) => s.files.forEach((f) => URL.revokeObjectURL(f.previewUrl)));
      resetBatchRef.current = true;
      loadedBatchIdRef.current = null;
      hydratedCacheRef.current = {};
      setBatchId(null);
      batchIdRef.current = null;
      setBatchName(`Sample Food Batch (${builtSlots.length} Products)`);
      setInterruptedCount(0);
      setSelectedResultScanId(null);
      setHydratedResultsByScanId({});
      setSlots(builtSlots);
      onBatchUrlSyncRef.current?.(null, null);
      setSampleBannerNote(
        `${builtSlots.length} sample products loaded with ${totalLoadedPhotos} genuine packaging photographs (isolated as SAMPLE BATCH — DEMONSTRATION).`,
      );
    } catch (err) {
      setSampleError(err instanceof Error ? err.message : 'Unable to load sample batch assets.');
    } finally {
      setLoadingSampleBatch(false);
    }
  };

  const handleClearSampleBatch = () => {
    if (runningBatch || backendPollingActive) return;
    slotsRef.current.forEach((s) => {
      if (s.isSample) {
        s.files.forEach((f) => URL.revokeObjectURL(f.previewUrl));
      }
    });
    const remainingCustom = slotsRef.current.filter((s) => !s.isSample);
    setSampleBannerNote(null);
    setSampleError(null);
    setSlots(remainingCustom.length > 0 ? remainingCustom : [createEmptySlot(1), createEmptySlot(2)]);
  };

  const addFilesToSlot = (slotId: string, fileList: FileList | null, forcedSide?: PackageSide) => {
    const incomingFiles = fileList ? Array.from(fileList) : [];
    if (incomingFiles.length === 0) return;
    setSlots((prev) =>
      prev.map((slot) => {
        if (slot.slotId !== slotId) return slot;
        let nextFiles = [...slot.files];
        for (const f of incomingFiles) {
          const validMime = ['image/jpeg', 'image/png', 'image/webp'].includes(f.type);
          const validExt = /\.(jpe?g|png|webp)$/i.test(f.name);
          if (!validMime && !validExt) continue;
          if (forcedSide) {
            const old = nextFiles.find((x) => x.side === forcedSide);
            if (old) URL.revokeObjectURL(old.previewUrl);
            nextFiles = nextFiles.filter((x) => x.side !== forcedSide);
            nextFiles.push({
              id: `${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
              file: f,
              previewUrl: URL.createObjectURL(f),
              side: forcedSide,
              description: `Inspector uploaded ${forcedSide.toUpperCase()} image`,
            });
            break;
          }
          if (nextFiles.length >= 3) break;
          const used = nextFiles.map((x) => x.side);
          const nextSide = SIDES.find((s) => !used.includes(s)) || 'front';
          nextFiles.push({
            id: `${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
            file: f,
            previewUrl: URL.createObjectURL(f),
            side: nextSide,
          });
        }
        return {
          ...slot,
          files: nextFiles,
          unavailableSides: (slot.unavailableSides || []).filter(
            (u) => !nextFiles.some((f) => f.side === u),
          ),
          error: undefined,
        };
      }),
    );
  };

  const addCapturedToSlot = (slotId: string, file: File, side: PackageSide) => {
    setSlots((prev) =>
      prev.map((slot) => {
        if (slot.slotId !== slotId) return slot;
        const filtered = slot.files.filter((f) => f.side !== side);
        const removed = slot.files.find((f) => f.side === side);
        if (removed) URL.revokeObjectURL(removed.previewUrl);
        return {
          ...slot,
          files: [
            ...filtered,
            {
              id: `${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
              file,
              previewUrl: URL.createObjectURL(file),
              side,
            },
          ],
          error: undefined,
        };
      }),
    );
  };

  const removeFileFromSlot = (slotId: string, fileId: string) => {
    setSlots((prev) =>
      prev.map((slot) => {
        if (slot.slotId !== slotId) return slot;
        const tgt = slot.files.find((f) => f.id === fileId);
        if (tgt) URL.revokeObjectURL(tgt.previewUrl);
        return { ...slot, files: slot.files.filter((f) => f.id !== fileId) };
      }),
    );
  };

  const removeSlot = (slotId: string) => {
    setSlots((prev) => {
      const target = prev.find((s) => s.slotId === slotId);
      target?.files.forEach((f) => URL.revokeObjectURL(f.previewUrl));
      const remaining = prev.filter((s) => s.slotId !== slotId);
      return remaining.length > 0 ? remaining : [createEmptySlot(1)];
    });
  };

  const ensureBatchCreated = async (): Promise<string> => {
    let activeBatchId = batchIdRef.current;
    if (!activeBatchId) {
      const created = await inspectionsApi.createBatch({
        batch_name: batchName.trim() || undefined,
        is_sample_batch: slotsRef.current.some((s) => s.isSample),
        planned_count: slotsRef.current.filter((s) => s.files.length > 0 || Boolean(s.scanId)).length || 1,
      });
      activeBatchId = created.batch_id;
      loadedBatchIdRef.current = activeBatchId;
      batchIdRef.current = activeBatchId;
      setBatchId(activeBatchId);
      saveSessionBatchState(userEmail, getAuthSessionId(), activeBatchId, selectedResultScanId);
      onBatchUrlSyncRef.current?.(activeBatchId, selectedResultScanId);
    } else {
      loadedBatchIdRef.current = activeBatchId;
    }
    return activeBatchId;
  };

  const initSlotIfNeeded = async (
    slot: BatchProductSlot,
    resolvedBatchId: string,
    slotPosition: number,
  ): Promise<string | null> => {
    if (slot.scanId) return slot.scanId;
    if (slot.files.length === 0) return null;

    setSlots((prev) =>
      prev.map((s) =>
        s.slotId === slot.slotId
          ? { ...s, status: 'PROCESSING', stageText: 'Uploading & persisting images...', error: undefined }
          : s,
      ),
    );

    const sampleProv: ImageProvenance | undefined = slot.isSample
      ? {
          image_source_type: 'public_web_url',
          source_url: slot.sourcePage || undefined,
          image_owner: 'Open Food Facts / Open Beauty Facts Contributors',
          usage_permitted: true,
          usage_permission_note: slot.license || 'CC-BY-SA 3.0',
          manually_verified: false,
        }
      : undefined;

    try {
      const initRes = await initLiveScanWithProgress(
        slot.files.map((f) => f.file),
        {
          product_context: {
            product_name: slot.productName.trim() || undefined,
            brand: slot.brand.trim() || undefined,
            category: slot.category,
            package_type: slot.packageType.trim() || undefined,
            manufacturer_or_packer: slot.manufacturerOrPacker.trim() || undefined,
            country_of_origin: slot.countryOfOrigin.trim() || undefined,
            is_imported: false,
            is_food: true,
            is_ecommerce: false,
            is_small_pack: false,
            is_pan_masala: false,
          },
          calibration: { mode: 'none' },
          provenance: sampleProv,
          assignments: slot.files.map((f) => ({ side: f.side, crop: null })),
          allow_duplicate_across_scans: slot.allowDuplicate,
          submission_mode: 'batch',
          batch_id: resolvedBatchId,
          batch_position: slotPosition,
          batch_name: batchName.trim() || undefined,
          is_test_record: slot.isSample,
          is_sample_batch: slot.isSample,
          sample_batch_id: slot.sampleBatchId || null,
        },
        (pct) => {
          setSlots((prev) =>
            prev.map((s) =>
              s.slotId === slot.slotId ? { ...s, stageText: `Uploading (${pct}%)...` } : s,
            ),
          );
        },
      );

      setSlots((prev) =>
        prev.map((s) =>
          s.slotId === slot.slotId
            ? {
                ...s,
                scanId: initRes.scan_id,
                inspectionId: initRes.inspection_id || undefined,
                productName: s.productName || initRes.product_context.product_name || initRes.scan_id,
                stageText: 'Images saved in MongoDB — queued for OCR',
              }
            : s,
        ),
      );
      return initRes.scan_id;
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Image upload failed.';
      setSlots((prev) =>
        prev.map((s) =>
          s.slotId === slot.slotId
            ? { ...s, status: 'FAILED', stageText: 'Upload failed', error: msg }
            : s,
        ),
      );
      return null;
    }
  };

  const runSingleSlot = async (
    slot: BatchProductSlot,
    explicitBatchId?: string | null,
    explicitPosition?: number,
  ) => {
    if ((slot.files.length === 0 && !slot.scanId) || slot.status === 'PROCESSING') return;
    isRunningBatchRef.current = true;
    setRunningBatch(true);
    try {
      const activeBatchId = explicitBatchId || (await ensureBatchCreated());
      const pos =
        explicitPosition ??
        Math.max(1, slotsRef.current.findIndex((s) => s.slotId === slot.slotId) + 1);
      const sid = await initSlotIfNeeded(slot, activeBatchId, pos);
      if (!sid) return;

      const updated = await inspectionsApi.startBatch(activeBatchId, true);
      await applyBatchRecord(updated, false);
      setBackendPollingActive(true);
    } finally {
      isRunningBatchRef.current = false;
      setRunningBatch(false);
    }
  };

  const handleResumePendingBatch = async () => {
    if (!batchId || runningBatch || backendPollingActive) return;
    setSampleError(null);
    try {
      const updated = await inspectionsApi.startBatch(batchId, true);
      await applyBatchRecord(updated, false);
      setBackendPollingActive(true);
    } catch (err) {
      setSampleError(err instanceof Error ? err.message : 'Unable to resume interrupted batch.');
    }
  };

  const handleRunBatch = async () => {
    if (isRunningBatchRef.current || runningBatch || backendPollingActive) return;
    const readySlots = slotsRef.current.filter(
      (s) => (s.files.length > 0 || Boolean(s.scanId)) && s.status !== 'COMPLETED',
    );
    if (readySlots.length === 0) return;

    isRunningBatchRef.current = true;
    setRunningBatch(true);
    setSampleError(null);

    try {
      const activeBatchId = await ensureBatchCreated();

      // Step 1: Upload and persist ALL pending product photographs upfront so images & metadata survive any navigation
      const uploadIds: string[] = [];
      for (const s of readySlots) {
        const slotIdx = Math.max(1, slotsRef.current.findIndex((x) => x.slotId === s.slotId) + 1);
        const sid = await initSlotIfNeeded(s, activeBatchId, slotIdx);
        if (sid) uploadIds.push(sid);
      }

      if (uploadIds.length > 0) {
        // Step 2: Launch true backend-managed background workers (max 2 parallel) + begin polling
        const started = await inspectionsApi.startBatch(activeBatchId, true);
        await applyBatchRecord(started, false);
        setBackendPollingActive(true);
      }
      await refreshSavedBatches();
    } catch (err) {
      const m = err instanceof Error ? err.message : 'Failed to start batch processing.';
      setSampleError(m);
      toast.error(m);
    } finally {
      isRunningBatchRef.current = false;
      setRunningBatch(false);
    }
  };

  const activeSlots = slots.filter((s) => s.files.length > 0 || Boolean(s.scanId));
  const pendingOrFailedReady = slots.filter(
    (s) => (s.files.length > 0 || Boolean(s.scanId)) && s.status !== 'COMPLETED',
  ).length;
  const completedSlots = slots.filter((s) => s.status === 'COMPLETED' && Boolean(s.scanId));
  const completedCount = completedSlots.length;
  const processingCount = activeSlots.filter((s) => s.status === 'PROCESSING').length;
  const failedCount = activeSlots.filter((s) => s.status === 'FAILED').length;
  const hasSampleSlots = slots.some((s) => s.isSample);
  const isBusy = runningBatch || backendPollingActive || processingCount > 0;
  const batchPercent =
    activeSlots.length > 0
      ? Math.round(
          activeSlots.reduce(
            (acc, s) => acc + (s.status === 'COMPLETED' ? 100 : s.overallPercent ?? 0),
            0,
          ) / activeSlots.length,
        )
      : 0;

  const isBatchTerminal =
    completedCount > 0 && processingCount === 0 && !isBusy && interruptedCount === 0;
  const [showStagingSlotsWhenDone, setShowStagingSlotsWhenDone] = useState(false);

  const effectiveSelectedScanId = useMemo(() => {
    if (selectedResultScanId && completedSlots.some((s) => s.scanId === selectedResultScanId)) {
      return selectedResultScanId;
    }
    return completedSlots[0]?.scanId || null;
  }, [selectedResultScanId, completedSlots]);

  const selectedCompletedSlot =
    completedSlots.find((s) => s.scanId === effectiveSelectedScanId) || null;

  const selectedBundle = effectiveSelectedScanId
    ? hydratedResultsByScanId[effectiveSelectedScanId] || null
    : null;

  useEffect(() => {
    if (!effectiveSelectedScanId || selectedBundle) return;
    void fetchScanBundle(effectiveSelectedScanId);
  }, [effectiveSelectedScanId, selectedBundle, fetchScanBundle]);

  const selectedSidesState = useMemo(() => {
    const out: Record<string, LiveSideStatus> = {
      front: 'NOT_PROVIDED',
      back: 'NOT_PROVIDED',
      side: 'NOT_PROVIDED',
    };
    if (selectedBundle?.scan?.images) {
      selectedBundle.scan.images.forEach((im) => {
        out[im.side] = 'COMPLETED';
      });
    }
    return out;
  }, [selectedBundle]);

  const selectedPreviewUrls = useMemo(() => {
    const map: Partial<Record<PackageSide, string>> = {};
    selectedCompletedSlot?.files.forEach((f) => {
      map[f.side] = f.previewUrl;
    });
    return map;
  }, [selectedCompletedSlot]);

  const activeCameraSlot = slots.find((s) => s.slotId === cameraSlotId);
  const previewModalSlot = previewModalState
    ? slots.find((s) => s.slotId === previewModalState.slotId) || null
    : null;

  const activeIncompleteBatch = useMemo(
    () =>
      savedBatches.find(
        (b) =>
          (b.processing_count > 0 || (b.interrupted_count ?? 0) > 0 || Boolean(b.is_active_in_backend)) &&
          b.batch_id !== batchId,
      ) || null,
    [savedBatches, batchId],
  );

  if (hydratingBatch) {
    return <LoadingCard message="Restoring saved batch inspections from MongoDB..." />;
  }

  return (
    <div className="space-y-4">
      {activeIncompleteBatch && !isBusy && (
        <div className="bg-white border border-[#8DBBE8] rounded-xl px-3.5 py-2 flex flex-wrap items-center justify-between gap-2 text-xs">
          <span className="text-[#101D35]">
            <strong>Active Incomplete Batch:</strong>{' '}
            {activeIncompleteBatch.batch_name || activeIncompleteBatch.batch_id} ({activeIncompleteBatch.completed_count}/{activeIncompleteBatch.total_items} completed)
          </span>
          <button
            type="button"
            onClick={() => {
              resetBatchRef.current = false;
              void hydrateBatchFromBackend(activeIncompleteBatch.batch_id);
            }}
            className="nv-btn-ice inline-flex items-center gap-1.5 px-3 py-1 rounded-lg text-[11px] font-bold cursor-pointer"
          >
            <Play className="w-3 h-3 text-[#101D35]" /> Resume Active Batch ({activeIncompleteBatch.batch_id})
          </button>
        </div>
      )}

      {/* Batch Package Controls, Saved Batches & 5-Product Sample Loader */}
      <div className="bg-[#EAF3FC] border border-[#B9C9D9] rounded-2xl p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-start gap-3 min-w-0">
            <div className="w-10 h-10 rounded-xl bg-[#101D35] border border-[#8DBBE8]/50 flex items-center justify-center shrink-0">
              <Boxes className="w-5 h-5 text-[#8DBBE8]" />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h3 className="text-xs sm:text-sm font-extrabold text-[#101D35]">
                  Batch Package Screening (Isolated Per-Product Inspections)
                </h3>
                {batchId && (
                  <span className="px-2 py-0.5 rounded-full bg-white border border-[#8DBBE8] font-mono text-[10px] font-bold text-[#101D35]">
                    {batchId}
                  </span>
                )}
                {hasSampleSlots && (
                  <span className="px-2 py-0.5 rounded-full bg-[#101D35] text-[#8DBBE8] text-[10px] font-bold">
                    SAMPLE BATCH — DEMONSTRATION
                  </span>
                )}
              </div>
              <p className="text-[11px] text-[#172B49]/80 mt-0.5">
                Every uploaded batch product saves independently to MongoDB and opens the exact same Legal Metrology results workspace as Single Product Inspection.
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 w-full lg:w-auto">
            <button
              type="button"
              disabled={loadingSampleBatch || isBusy}
              onClick={() => void handleLoadSampleBatch()}
              className="nv-btn-ice inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg text-xs font-bold cursor-pointer disabled:opacity-50"
            >
              {loadingSampleBatch ? (
                <Loader2 className="w-4 h-4 animate-spin" />
              ) : (
                <Boxes className="w-4 h-4" />
              )}
              {loadingSampleBatch ? 'Loading Sample Batch...' : 'Load Sample Food Batch'}
            </button>

            {hasSampleSlots && !isBusy && (
              <button
                type="button"
                onClick={handleClearSampleBatch}
                className="nv-btn-secondary inline-flex items-center gap-1 px-3 py-2 rounded-lg text-xs font-semibold cursor-pointer"
              >
                <Trash2 className="w-3.5 h-3.5 text-red-700" /> Clear Sample Batch
              </button>
            )}

            {(batchId || completedCount > 0) && !isBusy && (
              <button
                type="button"
                onClick={handleStartNewBatch}
                className="nv-btn-secondary inline-flex items-center gap-1 px-3 py-2 rounded-lg text-xs font-semibold cursor-pointer"
              >
                <RotateCcw className="w-3.5 h-3.5 text-[#172B49]" /> Start New Batch
              </button>
            )}

            <button
              type="button"
              onClick={() => {
                setShowStagingSlotsWhenDone(true);
                setSlots((prev) => [...prev, createEmptySlot(prev.length + 1)]);
              }}
              disabled={isBusy}
              className="nv-btn-secondary inline-flex items-center gap-1 px-3 py-2 rounded-lg text-xs font-semibold cursor-pointer disabled:opacity-50"
            >
              <Plus className="w-3.5 h-3.5 text-[#172B49]" /> Add Custom Slot
            </button>

            {interruptedCount > 0 && !isBusy ? (
              <button
                type="button"
                onClick={() => void handleResumePendingBatch()}
                className="nv-btn-navy inline-flex items-center gap-1.5 px-4 py-2 rounded-lg text-xs font-bold cursor-pointer"
              >
                <RefreshCw className="w-3.5 h-3.5 text-[#8DBBE8]" />
                Resume Interrupted Products ({interruptedCount})
              </button>
            ) : (
              <button
                type="button"
                disabled={isBusy || pendingOrFailedReady === 0}
                onClick={() => void handleRunBatch()}
                className="nv-btn-navy inline-flex items-center gap-1.5 px-4 py-2 rounded-lg text-xs font-bold disabled:opacity-45 cursor-pointer"
              >
                <Play className="w-3.5 h-3.5 text-[#8DBBE8]" />
                {isBusy
                  ? `Processing Batch (${completedCount}/${activeSlots.length})...`
                  : `Process Batch (${pendingOrFailedReady} Product${pendingOrFailedReady === 1 ? '' : 's'})`}
              </button>
            )}
          </div>
        </div>

        {/* Batch Label + Permanent MongoDB Saved Batch Loader */}
        <div className="grid grid-cols-1 md:grid-cols-12 gap-2.5 pt-1 border-t border-[#B9C9D9]/70 text-xs">
          <div className="md:col-span-5">
            <label className="block text-[10px] font-bold uppercase tracking-wider text-[#172B49]/75 mb-1">
              Batch Reference Label (Optional)
            </label>
            <input
              value={batchName}
              disabled={runningBatch}
              onChange={(e) => setBatchName(e.target.value)}
              placeholder="e.g., Supermarket Shelf Audit — Sector 4"
              className="nv-input w-full px-2.5 py-1.5 text-xs bg-white"
            />
          </div>
          <div className="md:col-span-7">
            <label className="flex items-center justify-between text-[10px] font-bold uppercase tracking-wider text-[#172B49]/75 mb-1">
              <span className="inline-flex items-center gap-1">
                <History className="w-3 h-3" /> Reload Saved Batch from MongoDB
              </span>
              {loadingBatches && <span className="text-[10px] font-normal">Refreshing...</span>}
            </label>
            <div className="flex items-center gap-2">
              <select
                value={batchId || ''}
                disabled={runningBatch}
                onChange={(e) => {
                  const chosen = e.target.value;
                  if (chosen) {
                    resetBatchRef.current = false;
                    void hydrateBatchFromBackend(chosen);
                  }
                }}
                className="nv-select flex-1 px-2.5 py-1.5 text-xs bg-white"
              >
                <option value="">
                  {savedBatches.length > 0
                    ? `Select a previously saved batch (${savedBatches.length} in database)...`
                    : 'No saved batches yet — run a 1+ product batch to persist'}
                </option>
                {savedBatches.map((b) => (
                  <option key={b.batch_id} value={b.batch_id}>
                    {b.batch_id}
                    {b.batch_name ? ` — ${b.batch_name}` : ''} ({b.completed_count}/{b.total_items} completed
                    {b.is_sample_batch ? ', Sample' : ''})
                  </option>
                ))}
              </select>
              <button
                type="button"
                disabled={loadingBatches || runningBatch}
                onClick={() => void refreshSavedBatches()}
                title="Refresh saved batch list"
                className="nv-btn-secondary px-2.5 py-1.5 rounded-lg text-xs cursor-pointer disabled:opacity-50"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${loadingBatches ? 'animate-spin' : ''}`} />
              </button>
            </div>
          </div>
        </div>

        {sampleBannerNote && (
          <div className="bg-white border border-[#8DBBE8] rounded-xl px-3.5 py-2 text-xs text-[#101D35] flex flex-wrap items-center justify-between gap-2">
            <span className="flex items-center gap-2 font-medium">
              <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
              {sampleBannerNote}
            </span>
            <span className="text-[11px] text-[#172B49]/75">
              Inspect or edit any product details/photos before clicking Process Batch.
            </span>
          </div>
        )}

        {sampleError && (
          <div className="bg-red-50 border border-red-200 rounded-xl px-3.5 py-2 text-xs text-red-900 flex items-center gap-2">
            <AlertCircle className="w-4 h-4 shrink-0 text-red-700" /> {sampleError}
          </div>
        )}
      </div>

      {/* Overall Batch Progress Bar (distinct from active slot progress) */}
      {activeSlots.length > 0 && (
        <div className="bg-[#EAF3FC] border border-[#B9C9D9] rounded-2xl p-3.5 space-y-2 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="space-y-0.5">
              <span className="font-bold text-[#101D35]">
                Overall Batch Screening Progress: {completedCount}/{activeSlots.length} product(s) completed
                {processingCount > 0 ? ` • ${processingCount} running` : ''}
                {failedCount > 0 ? ` • ${failedCount} failed` : ''}
              </span>
              <div className="text-[11px] text-[#172B49]/75">
                {isBusy
                  ? 'Backend workers are processing up to 2 products concurrently in MongoDB — you can safely navigate to other pages and return anytime.'
                  : interruptedCount > 0
                  ? `${interruptedCount} product(s) were interrupted prior to completion. Click Resume Interrupted Products to finish remaining items without rerunning completed OCR.`
                  : completedCount === activeSlots.length && failedCount === 0 && processingCount === 0
                  ? 'All uploaded batch products reached terminal synthesis independently and are saved permanently in MongoDB.'
                  : 'Click any product thumbnail or View Images to inspect photos, or click Process Batch to begin.'}
              </div>
            </div>
            <div className="flex items-center gap-2">
              {isBatchTerminal && failedCount === 0 && (
                <button
                  type="button"
                  onClick={() => setShowStagingSlotsWhenDone((v) => !v)}
                  className="nv-btn-secondary px-2.5 py-1 rounded-lg text-[11px] font-semibold cursor-pointer"
                >
                  {showStagingSlotsWhenDone ? 'Hide Batch Slots' : `Show Batch Slots (${slots.length})`}
                </button>
              )}
              <span className="px-2.5 py-0.5 rounded-full bg-[#DCEBFA] border border-[#8DBBE8] font-mono font-bold text-[#101D35]">
                Batch: {batchPercent}%
              </span>
            </div>
          </div>
          <div className="w-full h-2.5 bg-[#F2F5F8] border border-[#B9C9D9] rounded-full overflow-hidden">
            <div
              className={`h-full transition-all duration-200 ${
                failedCount > 0 && !runningBatch
                  ? 'bg-amber-600'
                  : completedCount === activeSlots.length
                  ? 'bg-emerald-600'
                  : 'bg-[#172B49]'
              }`}
              style={{ width: `${batchPercent}%` }}
            />
          </div>
        </div>
      )}

      {/* Batch Product Cards (auto-compact once batch completes cleanly with 0 failures; always shown if expanding or staging) */}
      {(!isBatchTerminal || failedCount > 0 || showStagingSlotsWhenDone) && (
      <div className="space-y-3">
        {slots.map((slot, idx) => {
          const isLocked = slot.status === 'PROCESSING' || slot.status === 'COMPLETED';
          const thumbFile = slot.files.find((f) => f.side === 'front') || slot.files[0];

          return (
            <div
              key={slot.slotId}
              className={`rounded-2xl border p-3.5 space-y-3 transition ${
                slot.isSample
                  ? 'bg-[#F2F5F8] border-[#8DBBE8]/80'
                  : 'bg-white border-[#B9C9D9]'
              }`}
            >
              <div className="flex flex-wrap items-start justify-between gap-3">
                {/* Left: Thumbnail + Editable Product Identity */}
                <div className="flex items-start gap-3 flex-1 min-w-[260px]">
                  <button
                    type="button"
                    disabled={slot.files.length === 0}
                    onClick={() =>
                      slot.files.length > 0 &&
                      setPreviewModalState({ slotId: slot.slotId, initialSide: thumbFile?.side })
                    }
                    title={slot.files.length > 0 ? 'Click to preview product photographs' : 'No images attached'}
                    className={`w-14 h-14 rounded-xl border border-[#B9C9D9] bg-white flex items-center justify-center shrink-0 overflow-hidden p-1 ${
                      slot.files.length > 0 ? 'hover:border-[#101D35] cursor-pointer' : 'cursor-default'
                    }`}
                  >
                    {thumbFile?.previewUrl ? (
                      <img
                        src={thumbFile.previewUrl}
                        alt={slot.productName || `Slot ${idx + 1}`}
                        className="w-full h-full object-contain"
                      />
                    ) : (
                      <Package className="w-5 h-5 text-slate-400" />
                    )}
                  </button>

                  <div className="flex-1 min-w-0 space-y-2">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="px-2 py-0.5 rounded bg-[#101D35] text-[#8DBBE8] font-mono text-[11px] font-bold">
                        #{idx + 1}
                      </span>
                      {slot.slotLabel && (
                        <span className="px-2 py-0.5 rounded-full bg-[#DCEBFA] border border-[#8DBBE8] text-[10px] font-bold text-[#101D35]">
                          {slot.slotLabel}
                        </span>
                      )}
                      {slot.isSample && (
                        <span className="px-2 py-0.5 rounded-full bg-amber-50 border border-amber-300 text-[10px] font-bold text-amber-900">
                          SAMPLE BATCH — DEMONSTRATION
                        </span>
                      )}
                      <span className="text-[11px] text-[#172B49]/75 font-medium">
                        {slot.files.length}/3 surfaces attached
                      </span>
                    </div>

                    <div className="grid grid-cols-1 sm:grid-cols-12 gap-2">
                      <input
                        value={slot.productName}
                        disabled={isLocked}
                        onChange={(e) =>
                          setSlots((prev) =>
                            prev.map((s) =>
                              s.slotId === slot.slotId ? { ...s, productName: e.target.value } : s,
                            ),
                          )
                        }
                        placeholder="Product Name (optional — auto-detected from OCR)"
                        className="nv-input sm:col-span-5 px-2.5 py-1.5 text-xs bg-white"
                      />
                      <input
                        value={slot.brand}
                        disabled={isLocked}
                        onChange={(e) =>
                          setSlots((prev) =>
                            prev.map((s) =>
                              s.slotId === slot.slotId ? { ...s, brand: e.target.value } : s,
                            ),
                          )
                        }
                        placeholder="Brand"
                        className="nv-input sm:col-span-3 px-2.5 py-1.5 text-xs bg-white"
                      />
                      <select
                        aria-label={`Category for batch item ${idx + 1}`}
                        value={slot.category}
                        disabled={isLocked}
                        onChange={(e) =>
                          setSlots((prev) =>
                            prev.map((s) =>
                              s.slotId === slot.slotId ? { ...s, category: e.target.value } : s,
                            ),
                          )
                        }
                        className="nv-select sm:col-span-4 px-2.5 py-1.5 text-xs bg-white"
                      >
                        {ACTIVE_FOOD_CATEGORIES.map((cat) => (
                          <option key={cat.value} value={cat.value}>
                            {cat.label}
                          </option>
                        ))}
                      </select>
                    </div>

                    {(slot.manufacturerOrPacker || slot.packageType || slot.countryOfOrigin) && (
                      <div className="flex flex-wrap items-center gap-x-4 gap-y-0.5 text-[11px] text-[#172B49]/80">
                        {slot.packageType && (
                          <span>
                            Package: <strong>{slot.packageType}</strong>
                          </span>
                        )}
                        {slot.manufacturerOrPacker && (
                          <span>
                            Manufacturer: <strong>{slot.manufacturerOrPacker}</strong>
                          </span>
                        )}
                        {slot.countryOfOrigin && (
                          <span>
                            Origin: <strong>{slot.countryOfOrigin}</strong>
                          </span>
                        )}
                      </div>
                    )}
                  </div>
                </div>

                {/* Right: Per-Slot Actions & Live Status */}
                <div className="flex flex-wrap items-center gap-1.5 text-xs w-full xl:w-auto min-w-0">
                  {slot.status === 'PROCESSING' && (
                    <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-[#DCEBFA] border border-[#8DBBE8] text-[#101D35] font-bold">
                      <Loader2 className="w-3.5 h-3.5 animate-spin" /> {slot.stageText}
                    </span>
                  )}

                  {slot.files.length > 0 && (
                    <button
                      type="button"
                      onClick={() =>
                        setPreviewModalState({ slotId: slot.slotId, initialSide: thumbFile?.side })
                      }
                      className="nv-btn-secondary inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-semibold cursor-pointer"
                    >
                      <ImageIcon className="w-3.5 h-3.5 text-[#172B49]" /> View Images
                    </button>
                  )}

                  {!isLocked && (
                    <button
                      type="button"
                      onClick={() =>
                        setSlots((prev) =>
                          prev.map((s) =>
                            s.slotId === slot.slotId ? { ...s, editingDetails: !s.editingDetails } : s,
                          ),
                        )
                      }
                      className="nv-btn-secondary inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-semibold cursor-pointer"
                    >
                      <Edit3 className="w-3.5 h-3.5 text-[#172B49]" />
                      {slot.editingDetails ? 'Hide Details' : 'Edit Details'}
                    </button>
                  )}

                  {slot.status === 'QUEUED' && slot.files.length > 0 && (
                    <button
                      type="button"
                      disabled={runningBatch}
                      onClick={() => void runSingleSlot(slot)}
                      className="nv-btn-navy inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg font-semibold cursor-pointer disabled:opacity-50"
                    >
                      <Play className="w-3 h-3 text-[#8DBBE8]" /> Analyze
                    </button>
                  )}

                  {slot.status === 'FAILED' && (
                    <button
                      type="button"
                      disabled={runningBatch}
                      onClick={() => void runSingleSlot(slot, batchIdRef.current, idx + 1)}
                      className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-red-700 text-white font-semibold cursor-pointer"
                    >
                      <RefreshCw className="w-3 h-3" /> Retry
                    </button>
                  )}

                  {slot.status === 'COMPLETED' && slot.scanId && (
                    <>
                      <span className="inline-flex items-center gap-1 px-2 py-1 rounded-lg bg-emerald-50 border border-emerald-300 text-emerald-800 font-bold">
                        <CheckCircle2 className="w-3.5 h-3.5" /> {slot.scanId}
                      </span>
                      <button
                        type="button"
                        onClick={() => {
                          setSelectedResultScanId(slot.scanId!);
                          onBatchUrlSync?.(batchIdRef.current, slot.scanId!);
                          resultsAnchorRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
                        }}
                        className="nv-btn-ice inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg font-bold cursor-pointer"
                      >
                        <FileText className="w-3 h-3" /> View Results
                      </button>
                    </>
                  )}

                  {!isLocked && (
                    <button
                      type="button"
                      onClick={() => removeSlot(slot.slotId)}
                      className="p-1.5 rounded-lg border border-red-200 bg-white text-red-700 hover:bg-red-50 cursor-pointer"
                      title="Remove product slot"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  )}
                </div>
              </div>

              {/* Optional Collapsible Manufacturer / Package Details Form (never invents missing values) */}
              {slot.editingDetails && !isLocked && (
                <div className="bg-white border border-[#B9C9D9] rounded-xl p-3 grid grid-cols-1 sm:grid-cols-3 gap-2 text-xs">
                  <div>
                    <label className="block text-[10px] font-bold uppercase text-[#172B49]/75 mb-1">
                      Package Type
                    </label>
                    <input
                      value={slot.packageType}
                      onChange={(e) =>
                        setSlots((prev) =>
                          prev.map((s) =>
                            s.slotId === slot.slotId ? { ...s, packageType: e.target.value } : s,
                          ),
                        )
                      }
                      placeholder="UNKNOWN / Optional"
                      className="nv-input w-full px-2.5 py-1.5 text-xs"
                    />
                  </div>
                  <div>
                    <label className="block text-[10px] font-bold uppercase text-[#172B49]/75 mb-1">
                      Manufacturer / Packer
                    </label>
                    <input
                      value={slot.manufacturerOrPacker}
                      onChange={(e) =>
                        setSlots((prev) =>
                          prev.map((s) =>
                            s.slotId === slot.slotId
                              ? { ...s, manufacturerOrPacker: e.target.value }
                              : s,
                          ),
                        )
                      }
                      placeholder="UNKNOWN / Leave blank for OCR"
                      className="nv-input w-full px-2.5 py-1.5 text-xs"
                    />
                  </div>
                  <div>
                    <label className="block text-[10px] font-bold uppercase text-[#172B49]/75 mb-1">
                      Country of Origin
                    </label>
                    <input
                      value={slot.countryOfOrigin}
                      onChange={(e) =>
                        setSlots((prev) =>
                          prev.map((s) =>
                            s.slotId === slot.slotId ? { ...s, countryOfOrigin: e.target.value } : s,
                          ),
                        )
                      }
                      placeholder="Optional"
                      className="nv-input w-full px-2.5 py-1.5 text-xs"
                    />
                  </div>
                </div>
              )}

              {/* Front / Back / Side Packaging Surface Strip (Preview, Replace, Remove, or Upload Unavailable) */}
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 text-xs">
                {SIDES.map((sideKey) => {
                  const bf = slot.files.find((x) => x.side === sideKey);
                  const replaceKey = `${slot.slotId}_${sideKey}`;
                  const markedUnavailable = (slot.unavailableSides || []).includes(sideKey);

                  return (
                    <div
                      key={sideKey}
                      className={`rounded-xl border px-2.5 py-2 flex items-center justify-between gap-2 ${
                        bf
                          ? 'bg-white border-[#B9C9D9]'
                          : 'bg-white/65 border-dashed border-[#B9C9D9]'
                      }`}
                    >
                      <input
                        ref={(el) => {
                          replaceSideInputsRef.current[replaceKey] = el;
                        }}
                        type="file"
                        accept=".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp"
                        className="hidden"
                        onChange={(e) => {
                          addFilesToSlot(slot.slotId, e.target.files, sideKey);
                          e.target.value = '';
                        }}
                      />

                      {bf ? (
                        <>
                          <button
                            type="button"
                            onClick={() =>
                              setPreviewModalState({ slotId: slot.slotId, initialSide: sideKey })
                            }
                            className="flex items-center gap-2 min-w-0 text-left cursor-pointer group"
                          >
                            <img
                              src={bf.previewUrl}
                              alt={`${slot.productName} ${sideKey}`}
                              className="w-10 h-10 rounded-lg border border-[#B9C9D9]/80 object-contain bg-[#F2F5F8] shrink-0"
                            />
                            <div className="min-w-0">
                              <div className="font-bold text-[#101D35] uppercase text-[11px] group-hover:underline">
                                {sideKey} ✓
                              </div>
                              <div className="text-[10px] text-[#172B49]/70 truncate max-w-[130px]">
                                {bf.file.name}
                              </div>
                            </div>
                          </button>

                          {!isLocked && (
                            <div className="flex items-center gap-1 shrink-0">
                              <button
                                type="button"
                                onClick={() => replaceSideInputsRef.current[replaceKey]?.click()}
                                className="px-2 py-1 rounded border border-[#B9C9D9] bg-[#F2F5F8] hover:bg-[#DCEBFA] text-[10px] font-semibold text-[#101D35] cursor-pointer"
                              >
                                Replace
                              </button>
                              <button
                                type="button"
                                onClick={() => removeFileFromSlot(slot.slotId, bf.id)}
                                title={`Remove ${sideKey} photo`}
                                className="p-1 text-red-600 hover:text-red-800 cursor-pointer"
                              >
                                <Trash2 className="w-3.5 h-3.5" />
                              </button>
                            </div>
                          )}
                        </>
                      ) : (
                        <>
                          <div className="min-w-0">
                            <div className="font-bold uppercase text-[11px] text-slate-600">
                              {sideKey}
                            </div>
                            <div className="text-[10px] text-slate-500">
                              {markedUnavailable ? 'Unavailable (NOT PROVIDED)' : 'Not provided'}
                            </div>
                          </div>
                          {!isLocked && (
                            <div className="flex items-center gap-1 shrink-0">
                              <button
                                type="button"
                                onClick={() => replaceSideInputsRef.current[replaceKey]?.click()}
                                className="inline-flex items-center gap-1 px-2 py-1 rounded border border-[#B9C9D9] bg-white hover:bg-[#EAF3FC] text-[10px] font-semibold text-[#101D35] cursor-pointer"
                              >
                                <Upload className="w-3 h-3 text-[#172B49]" /> Upload
                              </button>
                              <button
                                type="button"
                                onClick={() => setCameraSlotId(slot.slotId)}
                                title="Capture with camera"
                                className="p-1 rounded border border-[#B9C9D9] bg-white hover:bg-[#EAF3FC] text-[#172B49] cursor-pointer"
                              >
                                <Camera className="w-3 h-3" />
                              </button>
                            </div>
                          )}
                        </>
                      )}
                    </div>
                  );
                })}
              </div>

              {!isLocked && slot.files.length < 3 && (
                <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] pt-0.5">
                  <input
                    ref={(el) => {
                      fileInputsRef.current[slot.slotId] = el;
                    }}
                    type="file"
                    multiple
                    accept=".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp"
                    className="hidden"
                    onChange={(e) => {
                      addFilesToSlot(slot.slotId, e.target.files);
                      e.target.value = '';
                    }}
                  />
                  <button
                    type="button"
                    onClick={() => fileInputsRef.current[slot.slotId]?.click()}
                    className="inline-flex items-center gap-1 text-[#172B49] hover:text-[#101D35] font-semibold underline cursor-pointer"
                  >
                    <Upload className="w-3 h-3" /> Quick add multiple sides
                  </button>
                </div>
              )}

              {slot.error && (
                <div className="bg-red-50 border border-red-200 rounded-xl px-3 py-2 text-xs text-red-800 flex flex-wrap items-center justify-between gap-2">
                  <span className="flex items-center gap-1.5">
                    <AlertCircle className="w-4 h-4 shrink-0" /> {slot.error}
                  </span>
                  <label className="flex items-center gap-1.5 text-[11px] shrink-0">
                    <input
                      type="checkbox"
                      checked={slot.allowDuplicate}
                      onChange={(e) =>
                        setSlots((prev) =>
                          prev.map((s) =>
                            s.slotId === slot.slotId ? { ...s, allowDuplicate: e.target.checked } : s,
                          ),
                        )
                      }
                    />
                    Allow re-scan duplicate
                  </label>
                </div>
              )}
            </div>
          );
        })}
      </div>
      )}

      {/* Identical Product-Wise Results Workspace (Same CompletedInspectionResultsView as Single Inspection) */}
      {completedSlots.length > 0 && (
        <div ref={resultsAnchorRef} className="space-y-3">
          <div className="bg-[#EAF3FC] border border-[#B9C9D9] rounded-2xl p-4 space-y-3 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h3 className="text-xs font-extrabold uppercase tracking-wider text-[#101D35]">
                    Batch Inspection Results ({completedSlots.length}/{activeSlots.length} Completed)
                  </h3>
                  {batchId && (
                    <span className="px-2 py-0.5 rounded-full bg-white border border-[#8DBBE8] font-mono text-[10px] font-bold text-[#101D35]">
                      {batchId}
                    </span>
                  )}
                  {batchName && (
                    <span className="text-[11px] font-semibold text-[#172B49]">
                      • {batchName}
                    </span>
                  )}
                </div>
                <p className="text-[11px] text-[#172B49]/80 mt-0.5">
                  Select any product below to inspect its complete OCR declarations, source photographs, Legal Metrology rule findings, and exportable PDF/DOCX report.
                </p>
              </div>
              <button
                type="button"
                disabled={runningBatch}
                onClick={handleStartNewBatch}
                className="nv-btn-secondary inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold cursor-pointer disabled:opacity-50"
              >
                <RotateCcw className="w-3.5 h-3.5" /> Start New Batch
              </button>
            </div>

            {/* Product-Wise Tab Strip */}
            <div className="flex flex-wrap gap-2">
              {completedSlots.map((s) => {
                const isSelected = s.scanId === effectiveSelectedScanId;
                const bundle = s.scanId ? hydratedResultsByScanId[s.scanId] : undefined;
                const ev = bundle?.evidence || s.workspace;
                const slotIdx = slots.findIndex((x) => x.slotId === s.slotId);
                return (
                  <button
                    key={s.slotId}
                    type="button"
                    onClick={() => {
                      if (!s.scanId) return;
                      setSelectedResultScanId(s.scanId);
                      saveSessionBatchState(userEmail, getAuthSessionId(), batchIdRef.current, s.scanId);
                      onBatchUrlSync?.(batchIdRef.current, s.scanId);
                    }}
                    className={`px-3 py-2 rounded-xl border text-left transition cursor-pointer min-w-[200px] ${
                      isSelected
                        ? 'bg-[#101D35] text-white border-[#101D35] shadow-sm'
                        : 'bg-white text-[#101D35] border-[#B9C9D9] hover:border-[#101D35]'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono text-[10px] font-bold opacity-85">
                        #{slotIdx + 1} • {s.inspectionId || s.scanId}
                      </span>
                      {ev && (
                        <span
                          className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${
                            isSelected
                              ? 'bg-[#8DBBE8] text-[#101D35]'
                              : 'bg-[#DCEBFA] text-[#101D35]'
                          }`}
                        >
                          {ev.summary.verified_count}P / {ev.summary.potential_issue_count}I / {ev.summary.review_required_count}R
                        </span>
                      )}
                    </div>
                    <div className="font-bold text-xs truncate mt-0.5">
                      {bundle?.scan.product_context.product_name || s.productName || s.scanId}
                    </div>
                  </button>
                );
              })}

              {slots
                .filter((s) => s.status === 'FAILED')
                .map((s) => {
                  const slotIdx = slots.findIndex((x) => x.slotId === s.slotId);
                  return (
                    <div
                      key={s.slotId}
                      className="px-3 py-2 rounded-xl border border-red-300 bg-red-50 text-red-900 flex items-center justify-between gap-2 min-w-[200px]"
                    >
                      <div className="min-w-0">
                        <div className="font-mono text-[10px] font-bold">#{slotIdx + 1} • FAILED</div>
                        <div className="font-semibold text-xs truncate">{s.productName || s.scanId}</div>
                      </div>
                      <button
                        type="button"
                        disabled={runningBatch}
                        onClick={() => void runSingleSlot(s, batchIdRef.current, slotIdx + 1)}
                        className="px-2 py-1 rounded bg-red-700 text-white text-[11px] font-bold cursor-pointer shrink-0"
                      >
                        Retry
                      </button>
                    </div>
                  );
                })}
            </div>
          </div>

          {selectedBundle ? (
            <CompletedInspectionResultsView
              key={selectedBundle.scan.scan_id}
              scan={selectedBundle.scan}
              ocr={selectedBundle.ocr}
              evidence={selectedBundle.evidence}
              sidesState={selectedSidesState}
              sidePreviewUrls={selectedPreviewUrls}
              onBackToInspections={onBackToInspections}
              onResetNewScan={handleStartNewBatch}
              onOpenOcr={onOpenOcr}
              onOpenEvidence={onOpenWorkspace}
              onOpenReports={onOpenReports}
              onRefreshTerminalScan={async () => {
                await fetchScanBundle(selectedBundle.scan.scan_id);
              }}
              onRefreshResults={async () => {
                await fetchScanBundle(selectedBundle.scan.scan_id);
              }}
            />
          ) : (
            <LoadingCard message="Loading detailed inspection findings, OCR declarations, and Legal Metrology results..." />
          )}
        </div>
      )}

      {previewModalSlot && (
        <BatchImagePreviewModal
          open={Boolean(previewModalSlot)}
          productName={previewModalSlot.productName}
          brand={previewModalSlot.brand}
          isSampleBatch={previewModalSlot.isSample}
          sourcePage={previewModalSlot.sourcePage}
          license={previewModalSlot.license}
          files={previewModalSlot.files.map((f) => ({
            id: f.id,
            side: f.side,
            previewUrl: f.previewUrl,
            filename: f.file.name,
            sourceUrl: f.sourceUrl,
            description: f.description,
          }))}
          initialSide={previewModalState?.initialSide}
          onClose={() => setPreviewModalState(null)}
        />
      )}

      <CameraCaptureModal
        open={Boolean(cameraSlotId)}
        usedSides={activeCameraSlot?.files.map((f) => f.side) || []}
        defaultSide={
          SIDES.find((s) => !(activeCameraSlot?.files || []).some((f) => f.side === s)) || 'front'
        }
        onAcceptCapture={(file, side) => {
          if (cameraSlotId) addCapturedToSlot(cameraSlotId, file, side);
        }}
        onFallbackUpload={() => {
          if (cameraSlotId) fileInputsRef.current[cameraSlotId]?.click();
        }}
        onClose={() => setCameraSlotId(null)}
      />
    </div>
  );
};
