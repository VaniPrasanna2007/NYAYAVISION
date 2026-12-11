import type { ImageProvenance } from './inspection';

export interface ProductScanHistoryItem {
  scan_id: string;
  inspection_id: string;
  scanned_at: string;
  inspector_email: string;
  inspection_status: string;
  verified_count: number;
  potential_issue_count: number;
  unreadable_count: number;
  review_required_count: number;
}

export interface ProductAttachedImage {
  scan_id: string;
  image_id: string;
  side: string;
  original_filename: string;
}

export interface ProductReportRef {
  inspection_id: string;
  scan_id: string;
  report_type: string;
  generated_at: string;
  generated_by: string;
}

export interface ProductRecord {
  product_id: string;
  product_name: string;
  brand?: string | null;
  category: string;
  manufacturer?: string | null;
  scan_count: number;
  latest_inspection_id?: string | null;
  latest_scan_id?: string | null;
  latest_inspection_status?: string | null;
  latest_summary: Record<string, number>;
  scan_history: ProductScanHistoryItem[];
  attached_images: ProductAttachedImage[];
  reports: ProductReportRef[];
  provenance?: ImageProvenance | null;
  created_by: string;
  created_at: string;
  updated_at: string;
}

export interface PaginatedProductsResponse {
  items: ProductRecord[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}
