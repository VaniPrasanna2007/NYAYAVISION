import { getStoredToken } from './client';
import type {
  CalibrationInput,
  CropRegion,
  ImageProvenance,
  InspectionAuditTrailResponse,
  InspectionListItem,
  InspectionScanResponse,
  LocationCapture,
  PackageSide,
  PaginatedInspectionsResponse,
  ProductContextInput,
  ScanMetadataUpdatePayload,
  ScanProgressResponse,
} from '../types/inspection';
import type { BatchRecordResponse, LivePipelineEvent, LiveScanInitResponse } from '../types/livePipeline';

export interface UploadMetadataPayload {
  product_context: ProductContextInput;
  calibration: CalibrationInput;
  provenance?: ImageProvenance | null;
  location?: LocationCapture | null;
  assignments: { side: PackageSide; crop?: CropRegion | null }[];
  allow_duplicate_across_scans: boolean;
  is_test_record?: boolean;
  is_sample_batch?: boolean;
  sample_batch_id?: string | null;
  submission_mode?: 'single' | 'batch';
  batch_id?: string | null;
  batch_position?: number | null;
  batch_name?: string | null;
}

function _xhrUploadScan<T>(
  endpoint: string,
  files: File[],
  metadata: UploadMetadataPayload,
  onProgress: (percent: number) => void,
): Promise<T> {
  return new Promise((resolve, reject) => {
    const formData = new FormData();
    formData.append('metadata_json', JSON.stringify(metadata));
    files.forEach((file) => {
      formData.append('files', file);
    });

    const xhr = new XMLHttpRequest();
    xhr.open('POST', endpoint, true);
    const token = getStoredToken();
    if (token) {
      xhr.setRequestHeader('Authorization', `Bearer ${token}`);
    }

    xhr.upload.onprogress = (evt) => {
      if (evt.lengthComputable) {
        onProgress(Math.round((evt.loaded / evt.total) * 100));
      }
    };

    xhr.onload = () => {
      try {
        const parsed = JSON.parse(xhr.responseText || '{}');
        if (xhr.status >= 200 && xhr.status < 300) {
          resolve(parsed as T);
        } else {
          reject(new Error(parsed.detail || `Upload failed with status ${xhr.status}`));
        }
      } catch {
        reject(new Error(`Upload failed with status ${xhr.status}`));
      }
    };

    xhr.onerror = () => reject(new Error('Network error while uploading product images.'));
    xhr.send(formData);
  });
}

export function uploadProductScanWithProgress(
  files: File[],
  metadata: UploadMetadataPayload,
  onProgress: (percent: number) => void,
): Promise<InspectionScanResponse> {
  return _xhrUploadScan<InspectionScanResponse>('/api/v1/inspections/scan', files, metadata, onProgress);
}

export function initLiveScanWithProgress(
  files: File[],
  metadata: UploadMetadataPayload,
  onProgress: (percent: number) => void,
): Promise<LiveScanInitResponse> {
  return _xhrUploadScan<LiveScanInitResponse>('/api/v1/inspections/live-scan/init', files, metadata, onProgress);
}

export async function streamLivePipeline(
  scanId: string,
  onEvent: (event: LivePipelineEvent) => void,
  options: { retryFailedOnly?: boolean; signal?: AbortSignal } = {},
): Promise<void> {
  const token = getStoredToken();
  const retry = options.retryFailedOnly !== false ? 'true' : 'false';
  const res = await fetch(`/api/v1/inspections/${encodeURIComponent(scanId)}/live-scan/stream?retry_failed_only=${retry}`, {
    method: 'POST',
    headers: {
      Accept: 'text/event-stream',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    signal: options.signal,
  });

  if (!res.ok) {
    let msg = `Live stream failed (${res.status})`;
    try {
      const errJson = await res.json();
      msg = errJson.detail || msg;
    } catch {
      // ignore non-JSON body
    }
    throw new Error(msg);
  }
  if (!res.body) {
    throw new Error('Browser did not expose readable stream for live inspection updates.');
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder('utf-8');
  let buffer = '';

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    let sepIdx = buffer.indexOf('\n\n');
    while (sepIdx !== -1) {
      const rawFrame = buffer.slice(0, sepIdx);
      buffer = buffer.slice(sepIdx + 2);
      const dataLines = rawFrame
        .split(/\r?\n/)
        .filter((line) => line.startsWith('data:'))
        .map((line) => line.slice(5).trimStart());
      if (dataLines.length > 0) {
        try {
          const parsed = JSON.parse(dataLines.join('\n')) as LivePipelineEvent;
          onEvent(parsed);
        } catch {
          // ignore malformed SSE chunk
        }
      }
      sepIdx = buffer.indexOf('\n\n');
    }
  }
}

async function authJson<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const res = await fetch(`/api/v1${path}`, {
    ...init,
    headers: {
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(init.headers || {}),
    },
  });
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      msg = data.detail || msg;
    } catch {
      // ignore
    }
    throw new Error(msg);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

export const inspectionsApi = {
  list: (search?: string) => {
    const qs = search ? `?search=${encodeURIComponent(search)}` : '';
    return authJson<InspectionListItem[]>(`/inspections${qs}`);
  },
  categories: () => authJson<{ value: string; label: string }[]>('/inspections/categories'),
  manage: (params: {
    search?: string;
    category?: string;
    inspection_status?: string;
    issue_type?: string;
    reviewer_scope?: string;
    reviewer_assignment?: string;
    date_from?: string;
    date_to?: string;
    date_field?: string;
    sort_by?: string;
    sort_dir?: string;
    page?: number;
    page_size?: number;
  }, signal?: AbortSignal) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== '') qs.set(k, String(v));
    });
    return authJson<PaginatedInspectionsResponse>(`/inspections/manage?${qs.toString()}`, signal ? { signal } : {});
  },
  initLive: initLiveScanWithProgress,
  streamLive: streamLivePipeline,
  createBatch: (payload: { batch_name?: string; is_sample_batch?: boolean; planned_count?: number }) =>
    authJson<BatchRecordResponse>('/inspections/batches', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  listBatches: (includeSample = true) =>
    authJson<BatchRecordResponse[]>(`/inspections/batches?include_sample=${includeSample ? 'true' : 'false'}`),
  getBatch: (batchId: string) =>
    authJson<BatchRecordResponse>(`/inspections/batches/${encodeURIComponent(batchId)}`),
  startBatch: (batchId: string, retryFailedOnly = true) =>
    authJson<BatchRecordResponse>(
      `/inspections/batches/${encodeURIComponent(batchId)}/start?retry_failed_only=${retryFailedOnly ? 'true' : 'false'}`,
      { method: 'POST' },
    ),
  get: (scanId: string) => authJson<InspectionScanResponse>(`/inspections/${encodeURIComponent(scanId)}`),
  getProgress: (scanId: string) =>
    authJson<ScanProgressResponse>(`/inspections/${encodeURIComponent(scanId)}/progress`),
  claimForReview: (scanId: string) =>
    authJson<InspectionScanResponse>(`/inspections/${encodeURIComponent(scanId)}/claim`, {
      method: 'POST',
    }),
  assignReviewer: (scanId: string, reviewerEmail: string) =>
    authJson<InspectionScanResponse>(`/inspections/${encodeURIComponent(scanId)}/assign-reviewer`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ reviewer_email: reviewerEmail }),
    }),
  updateMetadata: (scanId: string, payload: ScanMetadataUpdatePayload) =>
    authJson<InspectionScanResponse>(`/inspections/${encodeURIComponent(scanId)}/metadata`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  addNote: (scanId: string, text: string) =>
    authJson<InspectionScanResponse>(`/inspections/${encodeURIComponent(scanId)}/notes`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text }),
    }),
  complete: (scanId: string, reason: string) =>
    authJson<InspectionScanResponse>(`/inspections/${encodeURIComponent(scanId)}/complete`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ reason }),
    }),
  resubmit: (scanId: string, reason: string) =>
    authJson<InspectionScanResponse>(`/inspections/${encodeURIComponent(scanId)}/resubmit`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ reason }),
    }),
  reopen: (scanId: string, reason: string) =>
    authJson<InspectionScanResponse>(`/inspections/${encodeURIComponent(scanId)}/reopen`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ reason }),
    }),
  approve: (scanId: string, reason: string) =>
    authJson<InspectionScanResponse>(`/inspections/${encodeURIComponent(scanId)}/approve`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ reason }),
    }),
  returnInspection: (scanId: string, reason: string) =>
    authJson<InspectionScanResponse>(`/inspections/${encodeURIComponent(scanId)}/return`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ reason }),
    }),
  getAuditTrail: (scanId: string) =>
    authJson<InspectionAuditTrailResponse>(`/inspections/${encodeURIComponent(scanId)}/audit-trail`),
  remove: (scanId: string) =>
    authJson<void>(`/inspections/${encodeURIComponent(scanId)}`, { method: 'DELETE' }),
  fetchImageBlobUrl: async (
    scanId: string,
    imageId: string,
    variant: 'raw' | 'cropped' | 'preprocessed',
  ): Promise<string> => {
    const token = getStoredToken();
    const res = await fetch(
      `/api/v1/inspections/${encodeURIComponent(scanId)}/images/${encodeURIComponent(imageId)}/${variant}`,
      { headers: token ? { Authorization: `Bearer ${token}` } : {} },
    );
    if (!res.ok) throw new Error(`Unable to load ${variant} image`);
    const blob = await res.blob();
    return URL.createObjectURL(blob);
  },
};
