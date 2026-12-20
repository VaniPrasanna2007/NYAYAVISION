import { getStoredToken, request } from './client';
import type { LocationCapture } from '../types/inspection';

export type ConsumerReportStatus =
  | 'SUBMITTED'
  | 'UNDER_REVIEW'
  | 'ESCALATED_TO_INSPECTION'
  | 'RESOLVED'
  | 'DISMISSED';

export interface ConsumerReportImageItem {
  image_id: string;
  original_filename: string;
  mime_type: string;
  file_size_bytes: number;
  sha256: string;
  width_px: number;
  height_px: number;
  rel_path: string;
}

export interface ConsumerReportRecord {
  report_id: string;
  reference_code: string;
  product_name: string;
  brand?: string | null;
  category: string;
  purchase_location?: string | null;
  purchase_date?: string | null;
  price_paid?: number | null;
  mrp_printed?: number | null;
  issue_type: string;
  issue_description: string;
  location?: LocationCapture | null;
  images: ConsumerReportImageItem[];
  status: ConsumerReportStatus;
  review_note?: string | null;
  reviewed_by?: string | null;
  reviewed_at?: string | null;
  linked_scan_id?: string | null;
  submitted_by: string;
  submitted_by_name: string;
  created_at: string;
  updated_at: string;
}

export const consumerReportsApi = {
  list: (statusFilter?: string) => {
    const qs = statusFilter ? `?status_filter=${encodeURIComponent(statusFilter)}` : '';
    return request<ConsumerReportRecord[]>(`/consumer-reports${qs}`);
  },

  submit: (payload: {
    product_name: string;
    brand?: string;
    category: string;
    purchase_location?: string;
    purchase_date?: string;
    price_paid?: string;
    mrp_printed?: string;
    issue_type: string;
    issue_description: string;
    location?: LocationCapture | null;
    files: File[];
  }) => {
    const fd = new FormData();
    fd.append('product_name', payload.product_name);
    if (payload.brand) fd.append('brand', payload.brand);
    fd.append('category', payload.category);
    if (payload.purchase_location) fd.append('purchase_location', payload.purchase_location);
    if (payload.purchase_date) fd.append('purchase_date', payload.purchase_date);
    if (payload.price_paid) fd.append('price_paid', payload.price_paid);
    if (payload.mrp_printed) fd.append('mrp_printed', payload.mrp_printed);
    fd.append('issue_type', payload.issue_type);
    fd.append('issue_description', payload.issue_description);
    if (payload.location) fd.append('location_json', JSON.stringify(payload.location));
    payload.files.forEach((f) => fd.append('files', f));
    return request<ConsumerReportRecord>('/consumer-reports', {
      method: 'POST',
      body: fd,
    });
  },

  updateStatus: (
    reportId: string,
    payload: { status: ConsumerReportStatus; review_note?: string; linked_scan_id?: string },
  ) =>
    request<ConsumerReportRecord>(`/consumer-reports/${encodeURIComponent(reportId)}/status`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),

  fetchImageUrl: async (reportId: string, imageId: string): Promise<string> => {
    const token = getStoredToken();
    const res = await fetch(
      `/api/v1/consumer-reports/${encodeURIComponent(reportId)}/images/${encodeURIComponent(imageId)}`,
      {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      },
    );
    if (!res.ok) throw new Error('Failed to load report image');
    const blob = await res.blob();
    return URL.createObjectURL(blob);
  },
};
