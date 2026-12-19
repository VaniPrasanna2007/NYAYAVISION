import type { PackageSide } from '../types/inspection';

export interface StagedDraftFile {
  side: PackageSide;
  file: File;
  widthPx: number;
  heightPx: number;
}

export interface SingleScanDraftData {
  productName: string;
  category: string;
  showOptionalFields: boolean;
  brand: string;
  packageType: string;
  manufacturerOrPacker: string;
  batchLotNumber: string;
  countryOfOrigin: string;
  stagedFiles: StagedDraftFile[];
  updatedAt: number;
}

export interface IncompleteBackendScanRef {
  scanId: string;
  productTitle: string;
  stageLabel?: string;
  updatedAt: number;
}

const DB_NAME = 'nyaya_vision_scan_drafts_v1';
const STORE_NAME = 'drafts';
const SINGLE_DRAFT_KEY = 'active_single_form_draft';
const ACTIVE_BACKEND_SCAN_KEY = 'nv_incomplete_single_scan_v1';

// Fast synchronous in-memory mirror so switching routes never drops files even if IDB write is in flight
let memoryDraft: SingleScanDraftData | null = null;

function openDraftDb(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    if (typeof indexedDB === 'undefined') {
      reject(new Error('IndexedDB unavailable'));
      return;
    }
    const req = indexedDB.open(DB_NAME, 1);
    req.onupgradeneeded = () => {
      const db = req.result;
      if (!db.objectStoreNames.contains(STORE_NAME)) {
        db.createObjectStore(STORE_NAME);
      }
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error || new Error('IndexedDB open failed'));
  });
}

export async function saveSingleScanDraft(draft: SingleScanDraftData): Promise<void> {
  memoryDraft = draft;
  try {
    const db = await openDraftDb();
    await new Promise<void>((resolve, reject) => {
      const tx = db.transaction(STORE_NAME, 'readwrite');
      tx.objectStore(STORE_NAME).put(draft, SINGLE_DRAFT_KEY);
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error);
    });
    db.close();
  } catch {
    // Keep in-memory draft if IndexedDB is blocked in private mode
  }
}

export async function loadSingleScanDraft(): Promise<SingleScanDraftData | null> {
  if (memoryDraft) return memoryDraft;
  try {
    const db = await openDraftDb();
    const res = await new Promise<SingleScanDraftData | null>((resolve, reject) => {
      const tx = db.transaction(STORE_NAME, 'readonly');
      const req = tx.objectStore(STORE_NAME).get(SINGLE_DRAFT_KEY);
      req.onsuccess = () => resolve((req.result as SingleScanDraftData | undefined) || null);
      req.onerror = () => reject(req.error);
    });
    db.close();
    if (res) {
      memoryDraft = res;
    }
    return res;
  } catch {
    return memoryDraft;
  }
}

export async function clearSingleScanDraft(): Promise<void> {
  memoryDraft = null;
  try {
    const db = await openDraftDb();
    await new Promise<void>((resolve, reject) => {
      const tx = db.transaction(STORE_NAME, 'readwrite');
      tx.objectStore(STORE_NAME).delete(SINGLE_DRAFT_KEY);
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error);
    });
    db.close();
  } catch {
    // Ignore IDB delete error
  }
}

export function setIncompleteBackendScanRef(ref: IncompleteBackendScanRef | null): void {
  try {
    if (ref && ref.scanId) {
      sessionStorage.setItem(ACTIVE_BACKEND_SCAN_KEY, JSON.stringify(ref));
    } else {
      sessionStorage.removeItem(ACTIVE_BACKEND_SCAN_KEY);
    }
  } catch {
    // Ignore sessionStorage error
  }
}

export function getIncompleteBackendScanRef(): IncompleteBackendScanRef | null {
  try {
    const raw = sessionStorage.getItem(ACTIVE_BACKEND_SCAN_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as IncompleteBackendScanRef;
    return parsed?.scanId ? parsed : null;
  } catch {
    return null;
  }
}

export interface AuthenticatedScanSessionState {
  userEmail: string;
  authSessionId: string;
  mode: 'single' | 'batch';
  completedScanId?: string | null;
  inspectionId?: string | null;
  productName?: string | null;
  completedAt?: number;
  batchId?: string | null;
  batchScanId?: string | null;
  updatedAt: number;
}

const SESSION_SCAN_PREFIX = 'nv_scan_session_v2_';

function _sessionKey(userEmail: string): string {
  return `${SESSION_SCAN_PREFIX}${userEmail.trim().toLowerCase()}`;
}

export function getSessionScanState(
  userEmail?: string | null,
  authSessionId?: string | null,
): AuthenticatedScanSessionState | null {
  if (!userEmail) return null;
  try {
    const raw = sessionStorage.getItem(_sessionKey(userEmail));
    if (!raw) return null;
    const parsed = JSON.parse(raw) as AuthenticatedScanSessionState;
    if (!parsed || parsed.userEmail.trim().toLowerCase() !== userEmail.trim().toLowerCase()) {
      return null;
    }
    if (authSessionId && parsed.authSessionId && parsed.authSessionId !== authSessionId) {
      sessionStorage.removeItem(_sessionKey(userEmail));
      return null;
    }
    return parsed;
  } catch {
    return null;
  }
}

export function saveSessionCompletedScan(
  userEmail: string | null | undefined,
  authSessionId: string | null | undefined,
  payload: {
    completedScanId: string;
    inspectionId?: string | null;
    productName?: string | null;
    completedAt?: number;
  },
): void {
  if (!userEmail || !payload.completedScanId) return;
  try {
    const existing = getSessionScanState(userEmail, authSessionId);
    const nextCompletedAt = payload.completedAt || Date.now();
    // Multi-tab stale-overwrite protection: never let an older tab overwrite a newer completed scan
    if (
      existing?.completedAt &&
      existing.completedScanId &&
      existing.completedScanId !== payload.completedScanId &&
      existing.completedAt > nextCompletedAt
    ) {
      return;
    }
    const next: AuthenticatedScanSessionState = {
      userEmail: userEmail.trim().toLowerCase(),
      authSessionId: authSessionId || existing?.authSessionId || '',
      mode: 'single',
      completedScanId: payload.completedScanId,
      inspectionId: payload.inspectionId ?? existing?.inspectionId ?? null,
      productName: payload.productName ?? existing?.productName ?? null,
      completedAt: nextCompletedAt,
      batchId: existing?.batchId ?? null,
      batchScanId: existing?.batchScanId ?? null,
      updatedAt: Date.now(),
    };
    sessionStorage.setItem(_sessionKey(userEmail), JSON.stringify(next));
  } catch {
    // Ignore storage quota/private mode errors
  }
}

export function saveSessionBatchState(
  userEmail: string | null | undefined,
  authSessionId: string | null | undefined,
  batchId: string | null,
  batchScanId?: string | null,
): void {
  if (!userEmail) return;
  try {
    const existing = getSessionScanState(userEmail, authSessionId);
    const next: AuthenticatedScanSessionState = {
      userEmail: userEmail.trim().toLowerCase(),
      authSessionId: authSessionId || existing?.authSessionId || '',
      mode: 'batch',
      completedScanId: existing?.completedScanId ?? null,
      inspectionId: existing?.inspectionId ?? null,
      productName: existing?.productName ?? null,
      completedAt: existing?.completedAt,
      batchId: batchId || null,
      batchScanId: batchScanId ?? null,
      updatedAt: Date.now(),
    };
    sessionStorage.setItem(_sessionKey(userEmail), JSON.stringify(next));
  } catch {
    // Ignore storage errors
  }
}

export function setSessionActiveMode(
  userEmail: string | null | undefined,
  authSessionId: string | null | undefined,
  mode: 'single' | 'batch',
): void {
  if (!userEmail) return;
  try {
    const existing = getSessionScanState(userEmail, authSessionId);
    const next: AuthenticatedScanSessionState = {
      userEmail: userEmail.trim().toLowerCase(),
      authSessionId: authSessionId || existing?.authSessionId || '',
      mode,
      completedScanId: existing?.completedScanId ?? null,
      inspectionId: existing?.inspectionId ?? null,
      productName: existing?.productName ?? null,
      completedAt: existing?.completedAt,
      batchId: existing?.batchId ?? null,
      batchScanId: existing?.batchScanId ?? null,
      updatedAt: Date.now(),
    };
    sessionStorage.setItem(_sessionKey(userEmail), JSON.stringify(next));
  } catch {
    // Ignore
  }
}

export function clearSessionCompletedScan(userEmail?: string | null): void {
  if (!userEmail) return;
  try {
    const raw = sessionStorage.getItem(_sessionKey(userEmail));
    if (!raw) return;
    const existing = JSON.parse(raw) as AuthenticatedScanSessionState;
    const next: AuthenticatedScanSessionState = {
      ...existing,
      mode: 'single',
      completedScanId: null,
      inspectionId: null,
      productName: null,
      completedAt: undefined,
      updatedAt: Date.now(),
    };
    sessionStorage.setItem(_sessionKey(userEmail), JSON.stringify(next));
  } catch {
    // Ignore
  }
}

export function clearSessionBatch(userEmail?: string | null): void {
  if (!userEmail) return;
  try {
    const raw = sessionStorage.getItem(_sessionKey(userEmail));
    if (!raw) return;
    const existing = JSON.parse(raw) as AuthenticatedScanSessionState;
    const next: AuthenticatedScanSessionState = {
      ...existing,
      mode: 'batch',
      batchId: null,
      batchScanId: null,
      updatedAt: Date.now(),
    };
    sessionStorage.setItem(_sessionKey(userEmail), JSON.stringify(next));
  } catch {
    // Ignore
  }
}

export function clearAllScanSessionState(): void {
  try {
    const keysToDelete: string[] = [];
    for (let i = 0; i < sessionStorage.length; i += 1) {
      const k = sessionStorage.key(i);
      if (
        k &&
        (k.startsWith(SESSION_SCAN_PREFIX) ||
          k.startsWith('nv_results_view_') ||
          k === ACTIVE_BACKEND_SCAN_KEY ||
          k === 'nv_active_completed_scan_v1' ||
          k === 'nv_active_batch_id_v1' ||
          k === 'nv_active_scan_mode_v1')
      ) {
        keysToDelete.push(k);
      }
    }
    keysToDelete.forEach((k) => sessionStorage.removeItem(k));
  } catch {
    // Ignore
  }
}
