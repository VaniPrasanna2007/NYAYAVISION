import type { GeneratedReportRecord, SupportingAttachmentRecord } from './report';

export type PackageSide = 'front' | 'back' | 'side' | 'left' | 'right' | 'top' | 'bottom';

export type ReadabilityStatus = 'GOOD' | 'FAIR' | 'POOR';

export type QualityCondition =
  | 'GOOD'
  | 'ACCEPTABLE'
  | 'BLURRED'
  | 'TOO_DARK'
  | 'OVEREXPOSED'
  | 'LOW_RESOLUTION'
  | 'ANGLED_DISTORTED'
  | 'INSUFFICIENT_EVIDENCE';

export interface ProcessingTimings {
  upload_ms: number;
  preprocess_ms: number;
  stage_a_ms?: number;
  stage_b_ms?: number;
  ocr_ms: number;
  rule_engine_ms: number;
  total_ms: number;
}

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

export interface LocationCapture {
  latitude?: number | null;
  longitude?: number | null;
  accuracy_meters?: number | null;
  location_label?: string | null;
  permission_status: 'granted' | 'denied' | 'unavailable' | 'not_requested';
}

export interface CropRegion {
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface ProductContextInput {
  product_name?: string;
  brand?: string;
  category: string;
  manufacturer_or_packer?: string;
  batch_lot_number?: string;
  country_of_origin?: string;
  package_type?: string;
  is_imported: boolean;
  is_food: boolean;
  is_ecommerce: boolean;
  is_small_pack: boolean;
  is_pan_masala: boolean;
  name_auto_generated?: boolean;
}

export type ProcessingStageStatus = 'PENDING' | 'PROCESSING' | 'COMPLETED' | 'REVIEW_REQUIRED' | 'FAILED';

export interface ProcessingStageItem {
  key: string;
  label: string;
  description: string;
  status: ProcessingStageStatus;
  percent: number;
  detail?: string | null;
  started_at?: string | null;
  completed_at?: string | null;
}

export interface ScanProgressResponse {
  scan_id: string;
  overall_percent: number;
  current_stage: string;
  status: string;
  stages: ProcessingStageItem[];
}

export interface ScanMetadataUpdatePayload {
  product_context?: ProductContextInput;
  calibration?: CalibrationInput;
  provenance?: ImageProvenance;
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
  quality_condition?: QualityCondition;
  retake_recommended?: boolean;
  retake_reason?: string | null;
  retake_guidance?: string[];
  preprocess_ms?: number;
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

export type InspectionStatusEnum =
  | 'DRAFT'
  | 'OPEN'
  | 'SUBMITTED'
  | 'IN_REVIEW'
  | 'COMPLETED'
  | 'APPROVED'
  | 'RETURNED'
  | 'REOPENED';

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

export interface WorkflowExplanation {
  status: string;
  summary: string;
  assigned_reviewer: string;
  reviewer_assigned: boolean;
  submitted_or_evaluated_at?: string | null;
  pending_action: string;
  workflow_stage: string;
  return_reason?: string | null;
  approval_date?: string | null;
  reviewer_notes: string[];
}

export interface InspectionScanResponse {
  scan_id: string;
  inspection_id?: string | null;
  product_id?: string | null;
  rule_set_snapshot_id: string;
  status: string;
  inspection_status: InspectionStatusEnum;
  assigned_reviewer_email?: string | null;
  last_decision?: string | null;
  last_decision_by?: string | null;
  last_decision_at?: string | null;
  last_decision_comments?: string | null;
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
  is_test_record?: boolean;
  submission_mode?: 'single' | 'batch' | string;
  batch_id?: string | null;
  batch_position?: number | null;
  batch_name?: string | null;
  is_sample_batch?: boolean;
  processing_stages?: ProcessingStageItem[];
  ocr_confidence_score?: number | null;
  evidence_confidence_score?: number | null;
  rule_assessment_confidence_score?: number | null;
  complaint_confidence_status?: string;
  workflow_explanation?: WorkflowExplanation | null;
  processing_timings?: ProcessingTimings | null;
  created_by: string;
  created_at: string;
  updated_at?: string | null;
  submitted_at?: string | null;
  reviewer_assigned_at?: string | null;
  review_started_at?: string | null;
  resubmitted_at?: string | null;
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
  first_image_id?: string | null;
  first_image_side?: PackageSide | null;
  overall_image_quality_score: number;
  overall_readability_status: ReadabilityStatus;
  verified_count: number;
  potential_issue_count: number;
  unreadable_count: number;
  review_required_count: number;
  not_detected_count?: number;
  not_applicable_count?: number;
  ocr_confidence_score?: number | null;
  evidence_confidence_score?: number | null;
  rule_assessment_confidence_score?: number | null;
  complaint_confidence_status?: string;
  inspector_email?: string | null;
  inspector_name?: string | null;
  reviewer_email?: string | null;
  assigned_reviewer_email?: string | null;
  submitted_at?: string | null;
  reviewer_assigned_at?: string | null;
  review_started_at?: string | null;
  resubmitted_at?: string | null;
  total_declarations?: number;
  last_decision?: string | null;
  last_decision_by?: string | null;
  last_decision_at?: string | null;
  last_decision_comments?: string | null;
  workflow_explanation?: WorkflowExplanation | null;
  reopen_count: number;
  rule_set_snapshot_id: string;
  is_test_record?: boolean;
  submission_mode?: 'single' | 'batch' | string;
  batch_id?: string | null;
  batch_position?: number | null;
  batch_name?: string | null;
  is_sample_batch?: boolean;
  processing_stages?: ProcessingStageItem[];
  created_by: string;
  created_at: string;
  updated_at?: string | null;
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
