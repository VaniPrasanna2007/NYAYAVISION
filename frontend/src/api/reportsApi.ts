import { getStoredToken } from './client';
import type { GeneratedReportRecord, ScanReportsOverviewResponse } from '../types/report';

async function repReq<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers = new Headers(init.headers || {});
  if (!headers.has('Content-Type') && !(init.body instanceof FormData) && init.body) {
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

export const reportsApi = {
  list: (scanId: string) => repReq<ScanReportsOverviewResponse>(`/reports/${encodeURIComponent(scanId)}`),
  generate: (scanId: string, reason: string, custom_limitations_note?: string) =>
    repReq<GeneratedReportRecord>(`/reports/${encodeURIComponent(scanId)}/generate`, {
      method: 'POST',
      body: JSON.stringify({ reason, custom_limitations_note: custom_limitations_note || null }),
    }),
  attachPhoto: (scanId: string, file: File, caption: string) => {
    const fd = new FormData();
    fd.append('caption', caption);
    fd.append('file', file);
    return repReq<ScanReportsOverviewResponse>(`/reports/${encodeURIComponent(scanId)}/attachments`, {
      method: 'POST',
      body: fd,
    });
  },
  previewPdf: async (scanId: string, reportId: string) => {
    const token = getStoredToken();
    const res = await fetch(
      `/api/v1/reports/${encodeURIComponent(scanId)}/${encodeURIComponent(reportId)}/download?format=pdf`,
      { headers: token ? { Authorization: `Bearer ${token}` } : {} },
    );
    if (!res.ok) throw new Error('Failed to load PDF preview');
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    window.open(url, '_blank', 'noopener,noreferrer');
    setTimeout(() => URL.revokeObjectURL(url), 60_000);
  },
  download: async (scanId: string, reportId: string, version: number, format: 'pdf' | 'docx') => {
    const token = getStoredToken();
    const res = await fetch(
      `/api/v1/reports/${encodeURIComponent(scanId)}/${encodeURIComponent(reportId)}/download?format=${format}`,
      { headers: token ? { Authorization: `Bearer ${token}` } : {} },
    );
    if (!res.ok) throw new Error(`Failed to download ${format.toUpperCase()} report`);
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${scanId}_${reportId}_v${version}.${format}`;
    a.click();
    URL.revokeObjectURL(url);
  },
};
