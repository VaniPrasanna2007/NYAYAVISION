import { getStoredToken } from './client';
import type { EvidenceWorkspaceResponse, VisualIndicator } from '../types/evidence';
import type { PackageSide } from '../types/inspection';

async function evReq<T>(path: string, init: RequestInit = {}): Promise<T> {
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

export const evidenceApi = {
  evaluate: (scanId: string) =>
    evReq<EvidenceWorkspaceResponse>(`/inspections/${encodeURIComponent(scanId)}/evaluate`, {
      method: 'POST',
    }),
  getWorkspace: (scanId: string) =>
    evReq<EvidenceWorkspaceResponse>(`/inspections/${encodeURIComponent(scanId)}/evidence`),
  updateFindingStatus: (
    scanId: string,
    findingId: string,
    visual_indicator: VisualIndicator,
    reason: string,
  ) =>
    evReq<EvidenceWorkspaceResponse>(
      `/inspections/${encodeURIComponent(scanId)}/findings/${encodeURIComponent(findingId)}`,
      {
        method: 'PATCH',
        body: JSON.stringify({ visual_indicator, reason }),
      },
    ),
  addComment: (
    scanId: string,
    payload: {
      text: string;
      finding_id?: string | null;
      image_id?: string | null;
      side?: PackageSide | null;
      bbox_original?: number[] | null;
    },
  ) =>
    evReq<EvidenceWorkspaceResponse>(`/inspections/${encodeURIComponent(scanId)}/comments`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
};
