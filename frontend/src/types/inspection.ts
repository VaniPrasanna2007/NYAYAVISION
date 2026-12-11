import type { GeneratedReportRecord, SupportingAttachmentRecord } from './report';

export type PackageSide = 'front' | 'back' | 'left' | 'right' | 'top' | 'bottom';

export type ReadabilityStatus = 'GOOD' | 'FAIR' | 'POOR';

export type ImageSourceType = 'mobile_camera' | 'public_web_url' | 'physical_scan' | 'user_upload';

export interface ImageProvenance {
  image_source_type: ImageSourceType;
  source_url?: string | null;
  image_owner?: string | null;
  collection_date?: string | null;
  usage_permitted?: boolean | null;
  usage_permission_note?: string | null;
  manually_verified: boolean;
}

export interface CropRegion {
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface ProductContextInput {
  product_name: string;
  brand?: string;
  category: string;
  is_imported: boolean;
  is_food: boolean;
  is_ecommerce: boolean;
  is_small_pack: boolean;
  is_pan_masala: boolean;
}

export interface CalibrationInput {
  mode: 'none' | 'pdp_dimensions' | 'dpi';
  pdp_width_cm?: number;
  pdp_height_cm?: number;
  dpi?: number;
}

export interface ImageQualityMetrics {
  blur_score: number;
  brightness_mean: number;
  contrast_std: number;
  glare_ratio: number;
  skew_angle_deg: number;
  perspective_corrected: boolean;
  auto_cropped: boolean;
  user_cropped: boolean;
  denoised: boolean;
  contrast_enhanced: boolean;
  resized: boolean;
  original_width_px: number;
  original_height_px: number;
  processed_width_px: number;
  processed_height_px: number;
  quality_score: number;
  readability_status: ReadabilityStatus;
  warnings: string[];
}

export interface ScanImageRecord {
  image_id: string;
  side: PackageSide;
  original_filename: string;
  mime_type: string;
  file_size_bytes: number;
  sha256: string;
  raw_rel_path: string;
  cropped_rel_path: string;
  preprocessed_rel_path: string;
  quality: ImageQualityMetrics;
}

export type InspectionStatusEnum = 'OPEN' | 'IN_REVIEW' | 'COMPLETED' | 'APPROVED' | 'RETURNED' | 'REOPENED';

export interface InspectorInfo {
  email: string;
  full_name: string;
  role: string;
}

export interface InspectionNoteItem {
  note_id: string;
  text: string;
  author_email: string;
  author_role: string;
  created_at: string;
}

export interface InspectionScanResponse {
  scan_id: string;
  inspection_id?: string | null;
  product_id?: string | null;
  rule_set_snapshot_id: string;
  status: string;
  inspection_status: InspectionStatusEnum;
  inspector?: InspectorInfo | null;
  inspection_date?: string | null;
  reopen_count: number;
  inspection_notes: InspectionNoteItem[];
  product_context: ProductContextInput;
  calibration: CalibrationInput;
  provenance?: ImageProvenance | null;
  images: ScanImageRecord[];
  overall_image_quality_score: number;
  overall_readability_status: ReadabilityStatus;
  duplicate_warnings: string[];
  generated_reports?: GeneratedReportRecord[];
  supporting_attachments?: SupportingAttachmentRecord[];
  created_by: string;
  created_at: string;
}

export interface InspectionListItem {
  scan_id: string;
  inspection_id?: string | null;
  product_id?: string | null;
  status: string;
  inspection_status: InspectionStatusEnum;
  product_name: string;
  brand?: string;
  category: string;
  image_count: number;
  sides: PackageSide[];
  overall_image_quality_score: number;
  overall_readability_status: ReadabilityStatus;
  verified_count: number;
  potential_issue_count: number;
  unreadable_count: number;
  review_required_count: number;
  not_detected_count?: number;
  not_applicable_count?: number;
  inspector_email?: string | null;
  inspector_name?: string | null;
  reviewer_email?: string | null;
  reopen_count: number;
  rule_set_snapshot_id: string;
  created_by: string;
  created_at: string;
}

export interface PaginatedInspectionsResponse {
  items: InspectionListItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface InspectionAuditTrailResponse {
  scan_id: string;
  inspection_id?: string | null;
  review_history: {
    action_id: string;
    action_type: string;
    summary: string;
    actor_email: string;
    actor_role: string;
    timestamp: string;
  }[];
  system_audit_logs: {
    actor_email: string;
    action: string;
    resource_id: string;
    details: Record<string, unknown>;
    timestamp: string;
  }[];
}
