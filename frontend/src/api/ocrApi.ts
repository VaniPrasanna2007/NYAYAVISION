import { getStoredToken } from './client';
import type { ScanOCRResponse } from '../types/ocr';

async function ocrRequest<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers = new Headers(init.headers || {});
  if (!headers.has('Content-Type') && init.body) {
    headers.set('Content-Type', 'application/json');
  }
  if (token) {
    headers.set('Authorization', `Bearer ${token}`);
  }
  const res = await fetch(`/api/v1${path}`, { ...init, headers });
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
  return res.json() as Promise<T>;
}

export const ocrApi = {
  runExtraction: (scanId: string) =>
    ocrRequest<ScanOCRResponse>(`/inspections/${encodeURIComponent(scanId)}/ocr`, { method: 'POST' }),
  getExtraction: (scanId: string) =>
    ocrRequest<ScanOCRResponse>(`/inspections/${encodeURIComponent(scanId)}/ocr`),
  saveCorrections: (
    scanId: string,
    corrections: { field_key: string; corrected_value: string; correction_reason: string }[],
  ) =>
    ocrRequest<ScanOCRResponse>(`/inspections/${encodeURIComponent(scanId)}/declarations/correct`, {
      method: 'PATCH',
      body: JSON.stringify({ corrections }),
    }),
};
