import { getStoredToken } from './client';
import type {
  CalibrationInput,
  CropRegion,
  ImageProvenance,
  InspectionAuditTrailResponse,
  InspectionListItem,
  InspectionScanResponse,
  PackageSide,
  PaginatedInspectionsResponse,
  ProductContextInput,
} from '../types/inspection';

export interface UploadMetadataPayload {
  product_context: ProductContextInput;
  calibration: CalibrationInput;
  provenance?: ImageProvenance | null;
  assignments: { side: PackageSide; crop?: CropRegion | null }[];
  allow_duplicate_across_scans: boolean;
}

export function uploadProductScanWithProgress(
  files: File[],
  metadata: UploadMetadataPayload,
  onProgress: (percent: number) => void,
): Promise<InspectionScanResponse> {
  return new Promise((resolve, reject) => {
    const formData = new FormData();
    formData.append('metadata_json', JSON.stringify(metadata));
    files.forEach((file) => {
      formData.append('files', file);
    });

    const xhr = new XMLHttpRequest();
    xhr.open('POST', '/api/v1/inspections/scan', true);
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
          resolve(parsed as InspectionScanResponse);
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
  manage: (params: {
    search?: string;
    category?: string;
    inspection_status?: string;
    issue_type?: string;
    date_from?: string;
    date_to?: string;
    sort_by?: string;
    sort_dir?: string;
    page?: number;
    page_size?: number;
  }) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== '') qs.set(k, String(v));
    });
    return authJson<PaginatedInspectionsResponse>(`/inspections/manage?${qs.toString()}`);
  },
  get: (scanId: string) => authJson<InspectionScanResponse>(`/inspections/${encodeURIComponent(scanId)}`),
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
