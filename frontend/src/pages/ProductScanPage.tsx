import { useQualityGate } from '../components/inspection/useQualityGate';
import React, { useEffect, useRef, useState } from 'react';
import { useLocation, useNavigate, useSearchParams } from 'react-router-dom';
import {
  AlertCircle,
  Camera,
  ChevronDown,
  ChevronUp,
  History,
  Layers,
  MapPin,
  Play,
  Plus,
  RefreshCw,
  ScanLine,
  Trash2,
  Upload,
  X,
} from 'lucide-react';
import { evidenceApi } from '../api/evidenceApi';
import {
  initLiveScanWithProgress,
  inspectionsApi,
  streamLivePipeline,
} from '../api/inspectionsApi';
import { ocrApi } from '../api/ocrApi';
import { BatchScreeningWorkspace } from '../components/inspection/BatchScreeningWorkspace';
import { CameraCaptureModal } from '../components/inspection/CameraCaptureModal';
import { LiveInspectionWorkspace } from '../components/inspection/LiveInspectionWorkspace';
import { LoadingCard, PageHeader } from '../components/ui/DesignPrimitives';
import { useToast } from '../context/ToastContext';
import { getAuthSessionId } from '../api/client';
import type { LocationCapture, PackageSide } from '../types/inspection';
import { useLanguage } from '../i18n/LanguageContext';
import type { BatchRecordResponse } from '../types/livePipeline';
import type { UserPublic } from '../types/rule';
import { ACTIVE_FOOD_CATEGORIES, DEFAULT_FOOD_CATEGORY } from '../utils/categories';
import { parseUtcTimestamp } from '../utils/dateTime';
import {
  applyLivePipelineEvent,
  createInitialLiveState,
  resumeLiveFollowing,
  selectSideForReview,
  type LiveInspectionProductState,
} from '../utils/livePipelineRunner';
import {
  clearSessionCompletedScan,
  clearSingleScanDraft,
  getIncompleteBackendScanRef,
  getSessionScanState,
  loadSingleScanDraft,
  saveSessionCompletedScan,
  saveSingleScanDraft,
  setIncompleteBackendScanRef,
  setSessionActiveMode,
  type IncompleteBackendScanRef,
  type SingleScanDraftData,
} from '../utils/scanDraftStore';

type ScanMode = 'single' | 'batch';

interface StagedImage {
  localId: string;
  file: File;
  previewUrl: string;
  side: PackageSide;
  widthPx: number;
  heightPx: number;
}

const ALL_SIDES: { value: PackageSide; label: string }[] = [
  { value: 'front', label: 'FRONT' },
  { value: 'back', label: 'BACK' },
  { value: 'side', label: 'SIDE' },
];

const ALLOWED_TYPES = new Set(['image/jpeg', 'image/jpg', 'image/png', 'image/webp']);
const MAX_SIZE_BYTES = 15 * 1024 * 1024;

function readImageDimensions(file: File): Promise<{ url: string; width: number; height: number }> {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file);
    const img = new Image();
    img.onload = () => resolve({ url, width: img.naturalWidth, height: img.naturalHeight });
    img.onerror = () => {
      URL.revokeObjectURL(url);
      reject(new Error(`'${file.name}' could not be decoded as an image.`));
    };
    img.src = url;
  });
}

interface ProductScanPageProps {
  user?: UserPublic | null;
  onOpenOcr?: (scanId: string) => void;
  onOpenEvidence?: (scanId: string) => void;
}

export const ProductScanPage: React.FC<ProductScanPageProps> = ({ user, onOpenOcr, onOpenEvidence }) => {
  const location = useLocation();
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const urlBatchId = searchParams.get('batch_id');
  const urlBatchScan = searchParams.get('batch_scan');
  const urlScanId = searchParams.get('scan_id');
  const urlModeParam = searchParams.get('mode');
  const urlResume = searchParams.get('resume') === '1';
  const freshScanAt = (location.state as { freshScanAt?: number } | null)?.freshScanAt;

  const [mode, setMode] = useState<ScanMode>(() => {
    if (urlModeParam === 'batch' || urlBatchId) return 'batch';
    if (urlModeParam === 'single' || urlScanId || freshScanAt) return 'single';
    const sess = getSessionScanState(user?.email, getAuthSessionId());
    if (sess?.mode === 'batch' && sess.batchId) return 'batch';
    return 'single';
  });

  useEffect(() => {
    if (urlModeParam === 'batch' || urlBatchId) {
      setMode('batch');
    } else if (urlModeParam === 'single' || urlScanId || freshScanAt) {
      setMode('single');
    }
  }, [urlModeParam, urlBatchId, urlScanId, freshScanAt]);

  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const replaceInputRef = useRef<HTMLInputElement | null>(null);
  const sideInputRef = useRef<HTMLInputElement | null>(null);
  const streamAbortRef = useRef<AbortController | null>(null);
  const isStartingRef = useRef<boolean>(false);
  const suppressDraftSaveRef = useRef<boolean>(false);
  const prevFreshScanAtRef = useRef<number | undefined>(freshScanAt);

  const [replacingId, setReplacingId] = useState<string | null>(null);
  const [targetSideForPick, setTargetSideForPick] = useState<PackageSide>('front');
  const toast = useToast();
  const notifiedScanCompletionRef = useRef<string | null>(null);
  const [cameraOpen, setCameraOpen] = useState(false);
  const [cameraDefaultSide, setCameraDefaultSide] = useState<PackageSide>('front');

  // Simplified initial form: ONLY optional Product Name + Category + collapsible optional details
  const [productName, setProductName] = useState('');
  const [category, setCategory] = useState<string>(DEFAULT_FOOD_CATEGORY);
  const [showOptionalFields, setShowOptionalFields] = useState(false);
  const [brand, setBrand] = useState('');
  const [packageType, setPackageType] = useState('');
  const [manufacturerOrPacker, setManufacturerOrPacker] = useState('');
  const [batchLotNumber, setBatchLotNumber] = useState('');
  const [countryOfOrigin, setCountryOfOrigin] = useState('');
  const [staged, setStaged] = useState<StagedImage[]>([]);

  // Live SSE inspection state
  const [running, setRunning] = useState(false);
  const [liveState, setLiveState] = useState<LiveInspectionProductState | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isDuplicateConflict, setIsDuplicateConflict] = useState(false);
  const { t } = useLanguage();
  const [batchHasUnsaved, setBatchHasUnsaved] = useState(false);
  const [scanLocation, setScanLocation] = useState<LocationCapture>({ permission_status: 'not_requested' });

  const handleCaptureLocation = () => {
    if (!('geolocation' in navigator)) {
      setScanLocation({ permission_status: 'unavailable' });
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setScanLocation({
          latitude: Number(pos.coords.latitude.toFixed(6)),
          longitude: Number(pos.coords.longitude.toFixed(6)),
          accuracy_meters: Number(pos.coords.accuracy.toFixed(1)),
          permission_status: 'granted',
        });
      },
      (err) => {
        setScanLocation({
          permission_status: err.code === err.PERMISSION_DENIED ? 'denied' : 'unavailable',
        });
      },
      { enableHighAccuracy: false, timeout: 7000 },
    );
  };

  // Incomplete single scan / active batch resume state (ONLY for genuine incomplete work, never completed)
  const [pendingDraft, setPendingDraft] = useState<SingleScanDraftData | null>(null);
  const [pendingBackendScan, setPendingBackendScan] = useState<IncompleteBackendScanRef | null>(null);
  const [pendingActiveBatch, setPendingActiveBatch] = useState<BatchRecordResponse | null>(null);

  useEffect(() => {
    return () => {
      streamAbortRef.current?.abort();
      staged.forEach((s) => URL.revokeObjectURL(s.previewUrl));
    };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    const hasUnsaved = (staged.length > 0 && liveState?.pipelineStatus !== 'COMPLETED') || batchHasUnsaved;
    if (!hasUnsaved) return;
    const onBeforeUnload = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = '';
    };
    window.addEventListener('beforeunload', onBeforeUnload);
    return () => window.removeEventListener('beforeunload', onBeforeUnload);
  }, [staged.length, liveState?.pipelineStatus, batchHasUnsaved]);

  // Reset cleanly to fresh Single Product Scan form whenever user clicks top-nav Scan & Inspect (even while on /scan)
  useEffect(() => {
    if (freshScanAt == null || freshScanAt === prevFreshScanAtRef.current) return;
    prevFreshScanAtRef.current = freshScanAt;
    suppressDraftSaveRef.current = true;
    streamAbortRef.current?.abort();
    isStartingRef.current = false;
    setRunning(false);
    setMode('single');
    setHydratingScan(false);
    setLiveState(null);
    setError(null);
    setIsDuplicateConflict(false);
    setStaged((prev) => {
      prev.forEach((s) => URL.revokeObjectURL(s.previewUrl));
      return [];
    });
    setProductName('');
    setCategory(DEFAULT_FOOD_CATEGORY);
    setShowOptionalFields(false);
    setBrand('');
    setPackageType('');
    setManufacturerOrPacker('');
    setBatchLotNumber('');
    setCountryOfOrigin('');
    const t = window.setTimeout(() => {
      suppressDraftSaveRef.current = false;
    }, 50);
    return () => window.clearTimeout(t);
  }, [freshScanAt]);

  // Restore the authenticated session's latest completed single scan or active batch when returning to bare /scan
  useEffect(() => {
    if (freshScanAt || urlScanId || urlBatchId || urlModeParam === 'single' || running) return;
    if (liveState?.pipelineStatus === 'COMPLETED') return;
    const sess = getSessionScanState(user?.email, getAuthSessionId());
    if (!sess) return;
    if ((urlModeParam === 'batch' || sess.mode === 'batch') && sess.batchId) {
      setMode('batch');
      const next: Record<string, string> = { mode: 'batch', batch_id: sess.batchId };
      if (sess.batchScanId) next.batch_scan = sess.batchScanId;
      setSearchParams(next, { replace: true });
    } else if (sess.completedScanId && urlModeParam !== 'batch') {
      setMode('single');
      setSearchParams({ scan_id: sess.completedScanId }, { replace: true });
    }
  }, [freshScanAt, urlScanId, urlBatchId, urlModeParam, running, liveState?.pipelineStatus, user?.email, setSearchParams]);

  // Save incomplete single-product form + uploaded files automatically as a recoverable draft
  useEffect(() => {
    if (suppressDraftSaveRef.current || running || liveState || urlScanId || mode !== 'single') return;
    const hasText = Boolean(
      productName.trim() ||
        brand.trim() ||
        packageType.trim() ||
        manufacturerOrPacker.trim() ||
        batchLotNumber.trim() ||
        countryOfOrigin.trim(),
    );
    if (!hasText && staged.length === 0) return;
    const draft: SingleScanDraftData = {
      productName,
      category,
      showOptionalFields,
      brand,
      packageType,
      manufacturerOrPacker,
      batchLotNumber,
      countryOfOrigin,
      stagedFiles: staged.map((s) => ({
        side: s.side,
        file: s.file,
        widthPx: s.widthPx,
        heightPx: s.heightPx,
      })),
      updatedAt: Date.now(),
    };
    const timer = window.setTimeout(() => {
      void saveSingleScanDraft(draft);
    }, 150);
    return () => window.clearTimeout(timer);
  }, [
    mode,
    running,
    liveState,
    urlScanId,
    productName,
    category,
    showOptionalFields,
    brand,
    packageType,
    manufacturerOrPacker,
    batchLotNumber,
    countryOfOrigin,
    staged,
  ]);

  // On completion of a live single scan, persist session completed-scan ref, notify cleanly once, and open completed results
  useEffect(() => {
    if (liveState?.pipelineStatus === 'COMPLETED' && liveState.scanId) {
      saveSessionCompletedScan(user?.email, getAuthSessionId(), {
        completedScanId: liveState.scanId,
        inspectionId: liveState.inspectionId,
        productName: liveState.productTitle,
        completedAt: Date.now(),
      });
      if (notifiedScanCompletionRef.current !== liveState.scanId) {
        notifiedScanCompletionRef.current = liveState.scanId;
        toast.success('OCR processing completed and inspection saved.', {
          dedupKey: `scan-completed-${liveState.scanId}`,
        });
      }
      void clearSingleScanDraft();
      setIncompleteBackendScanRef(null);
      setPendingDraft(null);
      setPendingBackendScan(null);
      if (!urlScanId || urlResume) {
        const dest = `/inspections/${encodeURIComponent(liveState.scanId)}/results`;
        navigate(dest, { replace: false });
      }
    }
  }, [liveState?.pipelineStatus, liveState?.scanId, liveState?.inspectionId, liveState?.productTitle, user?.email, urlScanId, urlResume, navigate, toast]);

  // Check for genuine INCOMPLETE single draft, active backend scan, or active batch ONLY to display compact Resume banner
  useEffect(() => {
    if (mode !== 'single' || urlScanId || urlBatchId || running || liveState) {
      return;
    }
    let cancelled = false;
    (async () => {
      const [draft, batches] = await Promise.all([
        loadSingleScanDraft(),
        inspectionsApi.listBatches(true).catch(() => [] as BatchRecordResponse[]),
      ]);
      if (cancelled) return;

      const hasFormContent = Boolean(
        draft &&
          (draft.stagedFiles.length > 0 ||
            draft.productName.trim() ||
            draft.brand.trim() ||
            draft.packageType.trim() ||
            draft.manufacturerOrPacker.trim() ||
            draft.batchLotNumber.trim() ||
            draft.countryOfOrigin.trim()),
      );
      setPendingDraft(hasFormContent ? draft : null);

      const backendRef = getIncompleteBackendScanRef();
      if (backendRef) {
        try {
          const check = await inspectionsApi.get(backendRef.scanId);
          if (cancelled) return;
          const terminal =
            check.status === 'EVIDENCE_EVALUATED' ||
            ['IN_REVIEW', 'COMPLETED', 'APPROVED', 'RETURNED'].includes(
              String(check.inspection_status || '').toUpperCase(),
            );
          if (terminal) {
            setIncompleteBackendScanRef(null);
            setPendingBackendScan(null);
          } else {
            setPendingBackendScan(backendRef);
          }
        } catch {
          setIncompleteBackendScanRef(null);
          setPendingBackendScan(null);
        }
      } else {
        setPendingBackendScan(null);
      }

      const activeB = batches.find(
        (b) => b.processing_count > 0 || (b.interrupted_count ?? 0) > 0 || Boolean(b.is_active_in_backend),
      );
      setPendingActiveBatch(activeB || null);
    })();
    return () => {
      cancelled = true;
    };
  }, [mode, urlScanId, urlBatchId, running, liveState, freshScanAt]);

  // Hydrate explicit /scan?scan_id=... (saved link) OR resume /scan?scan_id=...&resume=1
  const [hydratingScan, setHydratingScan] = useState(false);
  const resetInProgressRef = useRef(false);
  useEffect(() => {
    if (!urlScanId) {
      resetInProgressRef.current = false;
      setHydratingScan(false);
      return;
    }
    if (resetInProgressRef.current || running || liveState?.scanId === urlScanId) return;
    let cancelled = false;
    setHydratingScan(true);
    (async () => {
      try {
        const scanRes = await inspectionsApi.get(urlScanId);
        if (cancelled) return;
        const isTerminal =
          scanRes.status === 'EVIDENCE_EVALUATED' ||
          ['IN_REVIEW', 'COMPLETED', 'APPROVED', 'RETURNED'].includes(
            String(scanRes.inspection_status || '').toUpperCase(),
          );
        if (!isTerminal && urlResume) {
          setHydratingScan(false);
          const uploadedSides = scanRes.images.map((im) => im.side);
          const hydrated = createInitialLiveState(
            scanRes.product_context.product_name || urlScanId,
            {},
            uploadedSides,
          );
          isStartingRef.current = true;
          setRunning(true);
          streamAbortRef.current?.abort();
          const ctrl = new AbortController();
          streamAbortRef.current = ctrl;
          setLiveState({
            ...hydrated,
            scanId: scanRes.scan_id,
            inspectionId: scanRes.inspection_id || null,
            pipelineStatus: 'RUNNING',
          });
          try {
            await streamLivePipeline(
              scanRes.scan_id,
              (ev) => {
                setLiveState((prev) => (prev ? applyLivePipelineEvent(prev, ev) : prev));
              },
              { retryFailedOnly: true, signal: ctrl.signal },
            );
          } catch (err) {
            if ((err as { name?: string })?.name !== 'AbortError') {
              const msg = err instanceof Error ? err.message : 'Failed to resume scan.';
              setError(msg);
              setLiveState((prev) => (prev ? { ...prev, pipelineStatus: 'FAILED', error: msg } : prev));
            }
          } finally {
            isStartingRef.current = false;
            setRunning(false);
          }
          return;
        }

        const [ocrRes, evRes] = await Promise.all([
          ocrApi.getExtraction(urlScanId).catch(() => null),
          evidenceApi.getWorkspace(urlScanId),
        ]);
        if (cancelled) return;
        if (!isTerminal && evRes.findings.length === 0) return;

        const uploadedSides = scanRes.images.map((im) => im.side);
        const hydrated = createInitialLiveState(
          scanRes.product_context.product_name || urlScanId,
          {},
          uploadedSides,
        );
        const sideStates: Record<string, 'COMPLETED' | 'NOT_PROVIDED'> = {
          front: 'NOT_PROVIDED',
          back: 'NOT_PROVIDED',
          side: 'NOT_PROVIDED',
        };
        uploadedSides.forEach((sd) => {
          sideStates[sd] = 'COMPLETED';
        });
        if (isTerminal || evRes.findings.length > 0) {
          saveSessionCompletedScan(user?.email, getAuthSessionId(), {
            completedScanId: scanRes.scan_id,
            inspectionId: scanRes.inspection_id,
            productName: scanRes.product_context.product_name,
            completedAt: parseUtcTimestamp(scanRes.updated_at || scanRes.created_at)?.getTime() || Date.now(),
          });
        }
        setLiveState({
          ...hydrated,
          scanId: scanRes.scan_id,
          inspectionId: scanRes.inspection_id || null,
          sidesState: sideStates,
          overallPercent: 100,
          pipelineStatus: 'COMPLETED',
          processingSide: null,
          terminalScan: scanRes,
          terminalOcr: ocrRes,
          terminalEvidence: evRes,
          extractedDeclarations: evRes.extracted_declarations || {},
        });
      } catch (err) {
        if (!cancelled) {
          const msg = err instanceof Error ? err.message : `Unable to load scan ${urlScanId}.`;
          const sess = getSessionScanState(user?.email, getAuthSessionId());
          if (sess?.completedScanId === urlScanId) {
            clearSessionCompletedScan(user?.email);
          }
          setError(`${msg} Ready to start a fresh scan.`);
        }
      } finally {
        if (!cancelled) setHydratingScan(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [urlScanId, urlResume, running, liveState?.scanId]);

  const handleResumeSavedScan = () => {
    if (pendingBackendScan) {
      const target = pendingBackendScan.scanId;
      setPendingBackendScan(null);
      navigate(`/scan?scan_id=${encodeURIComponent(target)}&resume=1`);
      return;
    }
    if (!pendingDraft) return;
    suppressDraftSaveRef.current = true;
    setProductName(pendingDraft.productName || '');
    setCategory(pendingDraft.category || DEFAULT_FOOD_CATEGORY);
    setShowOptionalFields(Boolean(pendingDraft.showOptionalFields));
    setBrand(pendingDraft.brand || '');
    setPackageType(pendingDraft.packageType || '');
    setManufacturerOrPacker(pendingDraft.manufacturerOrPacker || '');
    setBatchLotNumber(pendingDraft.batchLotNumber || '');
    setCountryOfOrigin(pendingDraft.countryOfOrigin || '');
    setStaged((prev) => {
      prev.forEach((s) => URL.revokeObjectURL(s.previewUrl));
      return pendingDraft.stagedFiles.map((sf, idx) => ({
        localId: `draft-${Date.now()}-${idx}`,
        file: sf.file,
        previewUrl: URL.createObjectURL(sf.file),
        side: sf.side,
        widthPx: sf.widthPx,
        heightPx: sf.heightPx,
      }));
    });
    setPendingDraft(null);
    window.setTimeout(() => {
      suppressDraftSaveRef.current = false;
    }, 50);
  };

  const handleDiscardSavedDraft = () => {
    void clearSingleScanDraft();
    setIncompleteBackendScanRef(null);
    setPendingDraft(null);
    setPendingBackendScan(null);
  };

  const handleClearSingleStaged = (skipConfirm = false) => {
    if (!skipConfirm && staged.length > 0 && liveState?.pipelineStatus !== 'COMPLETED' && !window.confirm('Discard all staged package photographs for this scan?')) return;
    staged.forEach((s) => URL.revokeObjectURL(s.previewUrl));
    setStaged([]);
    setLiveState(null);
    setError(null);
    if (!skipConfirm) {
      void clearSingleScanDraft();
      setPendingDraft(null);
    }
  };

  const qualityGate = useQualityGate(setError);
  const validateClientFile = async (file: File): Promise<{ url: string; width: number; height: number }> => {
    if (!ALLOWED_TYPES.has(file.type.toLowerCase()) && !/\.(jpe?g|png|webp)$/i.test(file.name)) {
      throw new Error(`Unsupported file type for '${file.name}'. Allowed: JPG, JPEG, PNG, WEBP.`);
    }
    if (file.size === 0) throw new Error(`File '${file.name}' is empty.`);
    if (file.size > MAX_SIZE_BYTES) throw new Error(`File '${file.name}' exceeds 15 MB limit.`);
    const dim = await readImageDimensions(file);
    return dim;
  };

  const addFileAsSide = async (file: File, side: PackageSide) => {
    setError(null);
    setIsDuplicateConflict(false);
    if (!await qualityGate.check(file, side, '', f => void addFileAsSide(f, side))) return;
    const dim = await validateClientFile(file);
    setStaged((prev) => {
      const existingOnSide = prev.find((p) => p.side === side);
      if (existingOnSide) URL.revokeObjectURL(existingOnSide.previewUrl);
      const filtered = prev.filter((p) => p.side !== side);
      return [
        ...filtered,
        {
          localId: `${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
          file,
          previewUrl: dim.url,
          side,
          widthPx: dim.width,
          heightPx: dim.height,
        },
      ];
    });
  };

  const handleAddFiles = async (fileList: FileList | null, preferredSide?: PackageSide) => {
    if (!fileList || fileList.length === 0) return;
    setError(null);
    setIsDuplicateConflict(false);
    const nextList = [...staged];
    const reserved = new Set(nextList.map(s => s.side));

    for (const file of Array.from(fileList)) {
      if (nextList.length >= 3 && !preferredSide) {
        setError('Maximum 3 package surfaces (FRONT, BACK, SIDE) allowed per scan.');
        break;
      }
      const dupInBatch = nextList.find((s) => s.file.name === file.name && s.file.size === file.size);
      if (dupInBatch) {
        setError(`Duplicate file '${file.name}' is already added.`);
        continue;
      }
      try {

        const used = reserved;
        const assignSide =
          preferredSide || ALL_SIDES.find((s) => !used.has(s.value))?.value;
        if (!assignSide) break;

        reserved.add(assignSide);
        if (!await qualityGate.check(file, assignSide, '', f => void addFileAsSide(f, assignSide))) continue;
        const dim = await validateClientFile(file);
        const prevIdx = nextList.findIndex((s) => s.side === assignSide);
        if (prevIdx >= 0) {
          URL.revokeObjectURL(nextList[prevIdx].previewUrl);
          nextList.splice(prevIdx, 1);
        }
        nextList.push({
          localId: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
          file,
          previewUrl: dim.url,
          side: assignSide,
          widthPx: dim.width,
          heightPx: dim.height,
        });
        preferredSide = undefined;
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Invalid image file');
      }
    }
    setStaged(nextList);
  };

  const handleReplaceFile = async (fileList: FileList | null) => {
    if (!fileList || fileList.length === 0 || !replacingId) return;
    setError(null);
    try {
      const side = staged.find(s => s.localId === replacingId)?.side;
      const file = fileList[0];
      if (!side || !await qualityGate.check(file, side, '', f => void addFileAsSide(f, side))) return;
      const dim = await validateClientFile(file);
      setStaged((prev) =>
        prev.map((item) => {
          if (item.localId !== replacingId) return item;
          URL.revokeObjectURL(item.previewUrl);
          return {
            ...item,
            file,
            previewUrl: dim.url,
            widthPx: dim.width,
            heightPx: dim.height,
          };
        }),
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Replacement failed');
    } finally {
      setReplacingId(null);
    }
  };

  const handleRemoveSide = (localId: string) => {
    setStaged((prev) => {
      const target = prev.find((i) => i.localId === localId);
      if (target) URL.revokeObjectURL(target.previewUrl);
      return prev.filter((i) => i.localId !== localId);
    });
  };

  const runInspectionPipeline = async (allowDup = false) => {
    if (isStartingRef.current || running || qualityGate.pending) return;
    setError(null);
    setIsDuplicateConflict(false);
    if (staged.length === 0) {
      setError('Upload or capture at least one package photograph first.');
      return;
    }

    isStartingRef.current = true;
    setRunning(true);
    streamAbortRef.current?.abort();
    const ctrl = new AbortController();
    streamAbortRef.current = ctrl;

    const previewMap: Partial<Record<PackageSide, string>> = {};
    staged.forEach((s) => {
      previewMap[s.side] = s.previewUrl;
    });

    // Stage 0: Initialize live split-screen workspace immediately
    setLiveState(
      createInitialLiveState(
        productName || 'Packaged Commodity Inspection',
        previewMap,
        staged.map((s) => s.side),
      ),
    );

    try {
      const initRes = await initLiveScanWithProgress(
        staged.map((s) => s.file),
        {
          product_context: {
            product_name: productName.trim() || undefined,
            brand: brand.trim() || undefined,
            category,
            package_type: packageType.trim() || undefined,
            manufacturer_or_packer: manufacturerOrPacker.trim() || undefined,
            batch_lot_number: batchLotNumber.trim() || undefined,
            country_of_origin: countryOfOrigin.trim() || undefined,
            is_imported: false,
            is_food: true,
            is_ecommerce: false,
            is_small_pack: false,
            is_pan_masala: false,
          },
          calibration: { mode: 'none' },
          assignments: staged.map((s) => ({ side: s.side, crop: null })),
          allow_duplicate_across_scans: allowDup,
          location: scanLocation,
        },
        (uploadPct) => {
          setLiveState((prev) =>
            prev
              ? {
                  ...prev,
                  stages: prev.stages.map((st) =>
                    st.key === 'image_capture'
                      ? {
                          ...st,
                          status: 'PROCESSING',
                          percent: uploadPct,
                          detail: `Uploading package surfaces (${uploadPct}%)...`,
                        }
                      : st,
                  ),
                }
              : prev,
          );
        },
      );

      setIncompleteBackendScanRef({
        scanId: initRes.scan_id,
        productTitle: initRes.product_context.product_name || productName.trim() || initRes.scan_id,
        updatedAt: Date.now(),
      });

      setLiveState((prev) =>
        prev
          ? {
              ...prev,
              scanId: initRes.scan_id,
              inspectionId: initRes.inspection_id,
              productTitle: initRes.product_context.product_name || prev.productTitle,
              sidesState: initRes.sides_state,
              activeSide: initRes.ordered_sides[0] || prev.activeSide,
              processingSide: initRes.ordered_sides[0] || prev.processingSide,
              stages: initRes.stages,
            }
          : prev,
      );

      await streamLivePipeline(
        initRes.scan_id,
        (ev) => {
          setLiveState((prev) => (prev ? applyLivePipelineEvent(prev, ev) : prev));
        },
        { retryFailedOnly: true, signal: ctrl.signal },
      );
    } catch (err) {
      if ((err as { name?: string })?.name === 'AbortError') return;
      const msg = err instanceof Error ? err.message : 'Product analysis failed.';
      setError(msg);
      toast.error(msg);
      if (msg.toLowerCase().includes('duplicate') || msg.toLowerCase().includes('already uploaded')) {
        setIsDuplicateConflict(true);
      }
      setLiveState((prev) => {
        if (!prev?.scanId) return null; // Keep upload slots open if init upload failed
        return {
          ...prev,
          pipelineStatus: 'FAILED',
          error: msg,
        };
      });
    } finally {
      isStartingRef.current = false;
      setRunning(false);
    }
  };

  const handleRetryLiveStream = async () => {
    if (isStartingRef.current || running || qualityGate.pending) return;
    if (!liveState?.scanId) {
      await runInspectionPipeline(isDuplicateConflict);
      return;
    }
    isStartingRef.current = true;
    setRunning(true);
    setError(null);
    streamAbortRef.current?.abort();
    const ctrl = new AbortController();
    streamAbortRef.current = ctrl;
    setLiveState((prev) =>
      prev
        ? {
            ...prev,
            pipelineStatus: 'RUNNING',
            error: null,
            selectedReviewSide: null,
            activeSide: prev.processingSide ?? prev.activeSide,
          }
        : prev,
    );
    try {
      await streamLivePipeline(
        liveState.scanId,
        (ev) => {
          setLiveState((prev) => (prev ? applyLivePipelineEvent(prev, ev) : prev));
        },
        { retryFailedOnly: true, signal: ctrl.signal },
      );
    } catch (err) {
      if ((err as { name?: string })?.name === 'AbortError') return;
      const msg = err instanceof Error ? err.message : 'Retry failed.';
      setError(msg);
      setLiveState((prev) => (prev ? { ...prev, pipelineStatus: 'FAILED', error: msg } : prev));
    } finally {
      isStartingRef.current = false;
      setRunning(false);
    }
  };

  const handleResetNewScan = () => {
    streamAbortRef.current?.abort();
    isStartingRef.current = false;
    resetInProgressRef.current = true;
    suppressDraftSaveRef.current = true;
    const prevId = liveState?.scanId || searchParams.get('scan_id');
    void clearSingleScanDraft();
    clearSessionCompletedScan(user?.email);
    setIncompleteBackendScanRef(null);
    setPendingDraft(null);
    setPendingBackendScan(null);
    try {
      if (prevId) sessionStorage.removeItem(`nv_results_view_${prevId}`);
    } catch {
      // Ignore storage cleanup errors
    }
    setRunning(false);
    setHydratingScan(false);
    setLiveState(null);
    setError(null);
    setIsDuplicateConflict(false);
    handleClearSingleStaged(true);
    setProductName('');
    setCategory(DEFAULT_FOOD_CATEGORY);
    setShowOptionalFields(false);
    setBrand('');
    setPackageType('');
    setManufacturerOrPacker('');
    setBatchLotNumber('');
    setCountryOfOrigin('');
    window.setTimeout(() => {
      suppressDraftSaveRef.current = false;
    }, 50);
    navigate('/scan', { replace: true, state: { freshScanAt: Date.now() } });
  };

  return (
    <div className="space-y-3 nv-fade-in">
      {qualityGate.modal}
      <PageHeader
        icon={<ScanLine className="w-5 h-5" />}
        title="Scan & Inspect"
        subtitle="Capture or upload Front, Back, and Side photographs for local OCR and Legal Metrology rule evaluation."
        breadcrumbs={[{ label: 'Dashboard', to: '/' }, { label: 'Scan & Inspect' }]}
        actions={
          <div className="inline-flex flex-wrap max-w-full rounded-xl bg-white border border-[#B9C9D9] p-1 text-xs font-semibold gap-1 shadow-2xs">
            <button
              type="button"
              onClick={() => {
                setMode('single');
                setSessionActiveMode(user?.email, getAuthSessionId(), 'single');
                const sess = getSessionScanState(user?.email, getAuthSessionId());
                if (sess?.completedScanId) {
                  setSearchParams({ scan_id: sess.completedScanId }, { replace: true });
                } else if (urlScanId || urlBatchId || urlModeParam) {
                  setSearchParams({}, { replace: true });
                }
              }}
              className={`px-2.5 sm:px-3.5 py-1.5 rounded-lg cursor-pointer transition whitespace-nowrap ${
                mode === 'single' ? 'nv-tab-active' : 'text-[#172B49] hover:bg-[#F2F5F8]'
              }`}
            >
              Single Product Inspection{staged.length > 0 ? ` (${staged.length})` : ''}
            </button>
            <button
              type="button"
              onClick={() => {
                setMode('batch');
                setSessionActiveMode(user?.email, getAuthSessionId(), 'batch');
                const sess = getSessionScanState(user?.email, getAuthSessionId());
                const next: Record<string, string> = { mode: 'batch' };
                const activeBId = urlBatchId || sess?.batchId;
                if (activeBId) next.batch_id = activeBId;
                setSearchParams(next, { replace: true });
              }}
              className={`flex items-center gap-1.5 px-2.5 sm:px-3.5 py-1.5 rounded-lg cursor-pointer transition whitespace-nowrap ${
                mode === 'batch' ? 'nv-tab-active' : 'text-[#172B49] hover:bg-[#F2F5F8]'
              }`}
            >
              <Layers className={`w-3.5 h-3.5 ${mode === 'batch' ? 'text-[#8DBBE8]' : 'text-[#172B49]'}`} /> Batch Package Screening
            </button>
          </div>
        }
      />

      {/* Preserve Batch state seamlessly when toggling modes */}
      <div className={mode === 'batch' ? 'block' : 'hidden'}>
        <BatchScreeningWorkspace
          userEmail={user?.email}
          isActive={mode === 'batch'}
          urlBatchId={urlBatchId}
          urlSelectedScanId={urlBatchScan}
          onBatchUrlSync={(nextBatchId, selectedScanId) => {
            if (mode !== 'batch') return;
            const nextParams: Record<string, string> = { mode: 'batch' };
            if (nextBatchId) nextParams.batch_id = nextBatchId;
            if (selectedScanId) nextParams.batch_scan = selectedScanId;
            setSearchParams(nextParams, { replace: true });
          }}
          onUnsavedChange={setBatchHasUnsaved}
          onBackToInspections={() => navigate('/inspections')}
          onOpenReports={(sid) => navigate(`/reports?scan_id=${encodeURIComponent(sid)}`)}
          onOpenOcr={(scanId) => {
            if (onOpenOcr) onOpenOcr(scanId);
          }}
          onOpenWorkspace={(scanId) => {
            if (onOpenEvidence) onOpenEvidence(scanId);
          }}
        />
      </div>

      <div className={mode === 'single' ? 'space-y-3' : 'hidden'}>
        {/* Compact Resume Controls — ONLY shown when genuine incomplete scan/batch exists (never for completed scans) */}
        {!liveState && !hydratingScan && (pendingBackendScan || pendingDraft || pendingActiveBatch) && (
          <div className="bg-[#EAF3FC] border border-[#8DBBE8] rounded-xl px-3.5 py-2.5 flex flex-wrap items-center justify-between gap-2 text-xs">
            <div className="flex flex-wrap items-center gap-3 min-w-0">
              {(pendingBackendScan || pendingDraft) && (
                <div className="flex items-center gap-2 flex-wrap">
                  <History className="w-3.5 h-3.5 text-[#101D35] shrink-0" />
                  <span className="text-[#101D35]">
                    <strong>Incomplete Scan:</strong>{' '}
                    {pendingBackendScan
                      ? `${pendingBackendScan.productTitle} (${pendingBackendScan.scanId})`
                      : `${pendingDraft?.productName.trim() || 'Unsaved product draft'} (${pendingDraft?.stagedFiles.length || 0} photo${(pendingDraft?.stagedFiles.length || 0) === 1 ? '' : 's'})`}
                  </span>
                  <button
                    type="button"
                    onClick={handleResumeSavedScan}
                    className="nv-btn-navy inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-[11px] font-bold cursor-pointer"
                  >
                    <Play className="w-3 h-3 text-[#8DBBE8]" /> Resume Saved Scan
                  </button>
                  <button
                    type="button"
                    onClick={handleDiscardSavedDraft}
                    title="Discard saved incomplete draft"
                    className="nv-btn-secondary inline-flex items-center gap-1 px-2 py-1 rounded-lg text-[11px] font-semibold cursor-pointer"
                  >
                    <X className="w-3 h-3" /> Discard
                  </button>
                </div>
              )}

              {pendingActiveBatch && (
                <div className="flex items-center gap-2 flex-wrap">
                  <Layers className="w-3.5 h-3.5 text-[#101D35] shrink-0" />
                  <span className="text-[#101D35]">
                    <strong>Active Batch:</strong>{' '}
                    {pendingActiveBatch.batch_name || pendingActiveBatch.batch_id} ({pendingActiveBatch.completed_count}/{pendingActiveBatch.total_items} completed)
                  </span>
                  <button
                    type="button"
                    onClick={() =>
                      navigate(`/scan?mode=batch&batch_id=${encodeURIComponent(pendingActiveBatch.batch_id)}`)
                    }
                    className="nv-btn-ice inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-[11px] font-bold cursor-pointer"
                  >
                    <Play className="w-3 h-3 text-[#101D35]" /> Resume Active Batch
                  </button>
                </div>
              )}
            </div>
          </div>
        )}

        {error && (
          <div className="bg-red-50 border border-red-200 text-red-900 rounded-xl px-3.5 py-2.5 text-xs flex flex-wrap items-center justify-between gap-2">
            <span className="flex items-center gap-2">
              <AlertCircle className="w-4 h-4 shrink-0 text-red-700" /> {error}
            </span>
            {isDuplicateConflict && !running && (
              <button
                type="button"
                onClick={() => void runInspectionPipeline(true)}
                className="nv-btn-navy inline-flex items-center gap-1 px-3 py-1 rounded-lg font-semibold cursor-pointer"
              >
                <RefreshCw className="w-3 h-3 text-[#8DBBE8]" /> Allow Re-Scan &amp; Retry
              </button>
            )}
          </div>
        )}

        {/* Restoring Saved Results State cleanly on Refresh / Browser Back */}
        {!liveState && hydratingScan && (
          <LoadingCard message="Restoring saved inspection results..." />
        )}

        {/* Single Compact Viewport-Fitted Scanning Workspace (hidden cleanly during active/completed live stream) */}
        {!liveState && !hydratingScan && (
          <div className="nv-card p-3.5 space-y-3">
          <div className="grid grid-cols-1 md:grid-cols-12 gap-2.5 items-end">
            <div className="md:col-span-5">
              <label className="block text-[11px] font-semibold text-[#101D35] mb-1">
                Product / Commodity Name <span className="text-[#172B49]/55 font-normal">(optional — auto-detected from OCR)</span>
              </label>
              <input
                value={productName}
                onChange={(e) => setProductName(e.target.value)}
                placeholder="e.g., Classic Salted Potato Chips 50g"
                className="nv-input w-full px-3 py-1.5 text-xs"
              />
            </div>

            <div className="md:col-span-3">
              <label className="block text-[11px] font-semibold text-[#101D35] mb-1">Category of Commodity</label>
              <select
                aria-label="Category of Commodity"
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                className="nv-select w-full px-2.5 py-1.5 text-xs"
              >
                {ACTIVE_FOOD_CATEGORIES.map((cat) => (
                  <option key={cat.value} value={cat.value}>
                    {cat.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="md:col-span-4 flex flex-wrap items-center justify-end gap-2">
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                className="nv-btn-secondary inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold cursor-pointer"
              >
                <Upload className="w-3.5 h-3.5 text-[#172B49]" /> Upload Images
              </button>
              <button
                type="button"
                onClick={() => {
                  const used = new Set(staged.map((s) => s.side));
                  setCameraDefaultSide(ALL_SIDES.find((s) => !used.has(s.value))?.value || 'front');
                  setCameraOpen(true);
                }}
                className="nv-btn-secondary inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold cursor-pointer"
              >
                <Camera className="w-3.5 h-3.5 text-[#172B49]" /> Capture Using Camera
              </button>
            </div>
          </div>

          {/* Collapsible Optional Product Details */}
          <div className="border-t border-[#B9C9D9]/50 pt-2">
            <button
              type="button"
              onClick={() => setShowOptionalFields((v) => !v)}
              className="inline-flex items-center gap-1.5 text-[11px] font-semibold text-[#172B49] hover:text-[#101D35] cursor-pointer"
            >
              {showOptionalFields ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
              <span>Optional Product Details (Brand, Package Type, Manufacturer, Batch/Lot, Origin)</span>
            </button>
            {showOptionalFields && (
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-2 mt-2">
                <input
                  value={brand}
                  onChange={(e) => setBrand(e.target.value)}
                  placeholder="Brand (optional)"
                  className="nv-input px-2.5 py-1.5 text-xs"
                />
                <select
                  value={packageType}
                  onChange={(e) => setPackageType(e.target.value)}
                  className="nv-select px-2.5 py-1.5 text-xs"
                >
                  <option value="">Package Type (optional)</option>
                  <option value="Pouch">Pouch</option>
                  <option value="Box / Carton">Box / Carton</option>
                  <option value="Bottle / Jar">Bottle / Jar</option>
                  <option value="Tin / Can">Tin / Can</option>
                  <option value="Wrapper / Strip">Wrapper / Strip</option>
                  <option value="Multi-pack">Multi-pack</option>
                </select>
                <input
                  value={manufacturerOrPacker}
                  onChange={(e) => setManufacturerOrPacker(e.target.value)}
                  placeholder="Manufacturer / Packer"
                  className="nv-input px-2.5 py-1.5 text-xs"
                />
                <input
                  value={batchLotNumber}
                  onChange={(e) => setBatchLotNumber(e.target.value)}
                  placeholder="Batch / Lot No."
                  className="nv-input px-2.5 py-1.5 text-xs"
                />
                <input
                  value={countryOfOrigin}
                  onChange={(e) => setCountryOfOrigin(e.target.value)}
                  placeholder="Country of Origin"
                  className="nv-input px-2.5 py-1.5 text-xs"
                />
              </div>
            )}
          </div>

          {/* Hidden File Inputs */}
          <input
            ref={fileInputRef}
            type="file"
            multiple
            accept=".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp"
            className="hidden"
            onChange={(e) => {
              void handleAddFiles(e.target.files);
              e.target.value = '';
            }}
          />
          <input
            ref={sideInputRef}
            type="file"
            accept=".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp"
            className="hidden"
            onChange={(e) => {
              void handleAddFiles(e.target.files, targetSideForPick);
              e.target.value = '';
            }}
          />
          <input
            ref={replaceInputRef}
            type="file"
            accept=".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp"
            className="hidden"
            onChange={(e) => {
              void handleReplaceFile(e.target.files);
              e.target.value = '';
            }}
          />

          {/* 3-Slot Package Grid: FRONT, BACK, SIDE (equal width & equal height) */}
          <div
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault();
              void handleAddFiles(e.dataTransfer.files);
            }}
            className="grid grid-cols-1 sm:grid-cols-3 gap-3"
          >
            {ALL_SIDES.map(({ value, label }) => {
              const imgItem = staged.find((s) => s.side === value);
              return (
                <div
                  key={value}
                  onDragOver={(e) => e.preventDefault()}
                  onDrop={(e) => {
                    e.preventDefault();
                    e.stopPropagation();
                    void handleAddFiles(e.dataTransfer.files, value);
                  }}
                  className={`rounded-xl border p-3 flex flex-col justify-between gap-2 text-xs h-full transition ${
                    imgItem
                      ? 'border-[#8DBBE8] bg-[#EBF3FB]/40'
                      : 'border-dashed border-[#B9C9D9] bg-[#F2F5F8]/60 hover:border-[#8DBBE8]'
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-[#101D35] tracking-wide">{label}</span>
                    {imgItem ? (
                      <span className="text-[10px] font-mono text-[#172B49]/70">
                        {imgItem.widthPx}×{imgItem.heightPx}
                      </span>
                    ) : (
                      <span className="text-[10px] text-[#172B49]/50">Optional</span>
                    )}
                  </div>

                  {imgItem ? (
                    <>
                      <img
                        src={imgItem.previewUrl}
                        alt={label}
                        className="w-full h-40 object-contain rounded-lg bg-white border border-[#B9C9D9]/70"
                      />
                      <div className="flex items-center justify-between gap-2">
                        <button
                          type="button"
                          onClick={() => {
                            setReplacingId(imgItem.localId);
                            replaceInputRef.current?.click();
                          }}
                          className="nv-btn-secondary flex-1 px-2.5 py-1.5 rounded-lg text-xs font-semibold cursor-pointer"
                        >
                          Replace
                        </button>
                        <button
                          type="button"
                          aria-label={`Remove ${label} image`}
                          onClick={() => handleRemoveSide(imgItem.localId)}
                          className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-red-200 bg-white text-red-700 hover:bg-red-50 text-xs font-semibold cursor-pointer"
                        >
                          <Trash2 className="w-3.5 h-3.5" /> Remove
                        </button>
                      </div>
                    </>
                  ) : (
                    <div className="h-40 flex flex-col items-center justify-center gap-2 text-center rounded-lg border border-dashed border-[#B9C9D9]/80 bg-white/85 px-3">
                      <button
                        type="button"
                        onClick={() => {
                          setTargetSideForPick(value);
                          sideInputRef.current?.click();
                        }}
                        className="nv-btn-secondary inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-semibold cursor-pointer shadow-2xs"
                      >
                        <Plus className="w-3.5 h-3.5 text-[#172B49]" /> Add Image
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          setCameraDefaultSide(value);
                          setCameraOpen(true);
                        }}
                        className="inline-flex items-center gap-1 text-[11px] font-medium text-[#172B49]/75 hover:text-[#101D35] underline cursor-pointer"
                      >
                        <Camera className="w-3 h-3 text-[#172B49]" /> Capture {label}
                      </button>
                      <span className="text-[10px] text-[#172B49]/50">or drop image here</span>
                    </div>
                  )}
                </div>
              );
            })}
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-[#B9C9D9]/45 text-xs">
            <span className="text-[11px] text-[#172B49]/70">
              Supports JPG, JPEG, PNG, WEBP up to 15 MB per side • Drag &amp; drop supported
            </span>
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={handleCaptureLocation}
                className="nv-btn-secondary inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold cursor-pointer"
                title={t('scan.locationTitle')}
              >
                <MapPin className="w-3.5 h-3.5 text-[#101D35]" />
                <span>
                  {scanLocation.permission_status === 'granted' && scanLocation.latitude != null
                    ? `${t('scan.locationGranted')} (${scanLocation.latitude.toFixed(3)}, ${scanLocation.longitude?.toFixed(3)})`
                    : scanLocation.permission_status === 'denied'
                    ? t('scan.locationDenied')
                    : scanLocation.permission_status === 'unavailable'
                    ? t('scan.locationUnavailable')
                    : t('scan.captureLocation')}
                </span>
              </button>
              {staged.length > 0 && !running && (
                <button
                  type="button"
                  onClick={() => handleClearSingleStaged()}
                  className="nv-btn-secondary px-3 py-1.5 rounded-lg text-xs font-semibold cursor-pointer"
                >
                  Clear All
                </button>
              )}
              <button
                type="button"
                disabled={running || qualityGate.pending > 0 || staged.length === 0}
                onClick={() => void runInspectionPipeline(false)}
                className="nv-btn-ice inline-flex items-center gap-2 px-4 py-2 rounded-lg font-bold text-xs disabled:opacity-45 cursor-pointer"
              >
                <ScanLine className="w-4 h-4 text-[#101D35]" />
                {running ? 'Analyzing Product...' : `Analyze Product (${staged.length} Side${staged.length === 1 ? '' : 's'})`}
              </button>
            </div>
          </div>
          </div>
        )}

        {/* Real-Time Split-Screen Scanner, 6-Stage Pipeline & Terminal Results */}
        {liveState && (
          <LiveInspectionWorkspace
            productTitle={liveState.productTitle}
            scanId={liveState.scanId}
            inspectionId={liveState.inspectionId}
            sidesState={liveState.sidesState}
            activeSide={liveState.activeSide}
            processingSide={liveState.processingSide}
            selectedReviewSide={liveState.selectedReviewSide}
            onSelectSide={(side) =>
              setLiveState((prev) => (prev ? selectSideForReview(prev, side) : prev))
            }
            onResumeLiveView={() =>
              setLiveState((prev) => (prev ? resumeLiveFollowing(prev) : prev))
            }
            sidePreviewUrls={liveState.sidePreviewUrls}
            sidePreprocessedImages={liveState.sidePreprocessedImages}
            sideOcrResults={liveState.sideOcrResults}
            extractedDeclarations={liveState.extractedDeclarations}
            stages={liveState.stages}
            perSideStages={liveState.perSideStages}
            overallPercent={liveState.overallPercent}
            pipelineStatus={liveState.pipelineStatus}
            phaseLabel={liveState.phaseLabel}
            stageAMs={liveState.stageAMs}
            activeStageKey={liveState.activeStageKey}
            error={liveState.error}
            activityLogs={liveState.activityLogs}
            terminalScan={liveState.terminalScan}
            terminalOcr={liveState.terminalOcr}
            terminalEvidence={liveState.terminalEvidence}
            onRetry={() => void handleRetryLiveStream()}
            onResetNewScan={handleResetNewScan}
            onBackToInspections={() => navigate('/inspections')}
            onOpenOcr={onOpenOcr}
            onOpenEvidence={onOpenEvidence}
            onOpenReports={(sid) => navigate(`/reports?scan_id=${encodeURIComponent(sid)}`)}
            onRefreshTerminalScan={async () => {
              if (!liveState.scanId) return;
              const [refreshed, evRes] = await Promise.all([
                inspectionsApi.get(liveState.scanId),
                evidenceApi.getWorkspace(liveState.scanId),
              ]);
              setLiveState((prev) =>
                prev ? { ...prev, terminalScan: refreshed, terminalEvidence: evRes } : prev,
              );
            }}
            onRefreshResults={async () => {
              if (!liveState.scanId) return;
              const [scanRes, ocrRes, evRes] = await Promise.all([
                inspectionsApi.get(liveState.scanId),
                ocrApi.getExtraction(liveState.scanId).catch(() => null),
                evidenceApi.getWorkspace(liveState.scanId),
              ]);
              setLiveState((prev) =>
                prev
                  ? {
                      ...prev,
                      terminalScan: scanRes,
                      terminalOcr: ocrRes ?? prev.terminalOcr,
                      terminalEvidence: evRes,
                      extractedDeclarations: evRes.extracted_declarations || prev.extractedDeclarations,
                    }
                  : prev,
              );
            }}
          />
        )}
      </div>

      <CameraCaptureModal
        open={cameraOpen}
        usedSides={staged.map((s) => s.side)}
        defaultSide={cameraDefaultSide}
        onAcceptCapture={(file, side) => {
          void addFileAsSide(file, side);
        }}
        onFallbackUpload={() => fileInputRef.current?.click()}
        onClose={() => setCameraOpen(false)}
      />
    </div>
  );
};
