import type { EvidenceWorkspaceResponse } from './evidence';
import type {
  InspectionScanResponse,
  PackageSide,
  ProcessingStageItem,
  ProductContextInput,
  ScanImageRecord,
} from './inspection';
import type { ExtractedDeclaration, ImageOCRResult, ScanOCRResponse } from './ocr';

export type LiveSideStatus = 'PENDING' | 'RUNNING' | 'COMPLETED' | 'FAILED' | 'NOT_PROVIDED';

export interface LiveStagedSideItem {
  image_id: string;
  side: PackageSide;
  original_filename: string;
  mime_type: string;
  file_size_bytes: number;
  sha256: string;
  raw_rel_path: string;
  crop?: Record<string, number> | null;
}

export interface LiveScanInitResponse {
  scan_id: string;
  inspection_id: string;
  product_id: string;
  batch_id?: string | null;
  batch_position?: number | null;
  product_context: ProductContextInput;
  duplicate_warnings: string[];
  ordered_sides: PackageSide[];
  sides_state: Record<string, LiveSideStatus>;
  staged_images: LiveStagedSideItem[];
  stages: ProcessingStageItem[];
}

export interface BatchItemSummary {
  scan_id: string;
  inspection_id?: string | null;
  batch_position: number;
  product_name: string;
  brand?: string | null;
  category: string;
  status: string;
  inspection_status: string;
  item_state?: 'QUEUED' | 'PROCESSING' | 'COMPLETED' | 'FAILED' | 'INTERRUPTED';
  overall_percent?: number;
  active_stage_key?: string | null;
  processing_side?: string | null;
  image_count: number;
  sides: PackageSide[];
  verified_count: number;
  potential_issue_count: number;
  review_required_count: number;
  not_detected_count: number;
  not_applicable_count: number;
  is_sample_batch: boolean;
  failed_stage?: string | null;
  error_message?: string | null;
  created_at?: string | null;
}

export interface BatchRecordResponse {
  batch_id: string;
  batch_name: string;
  is_sample_batch: boolean;
  is_test_record: boolean;
  created_by: string;
  created_at: string;
  updated_at: string;
  total_items: number;
  completed_count: number;
  failed_count: number;
  processing_count: number;
  interrupted_count?: number;
  is_active_in_backend?: boolean;
  items: BatchItemSummary[];
}

export interface LiveIdentifiedSideField {
  field_key: string;
  label: string;
  status: string;
  extracted_value?: string | null;
  confidence?: number | null;
  primary_side?: string | null;
  primary_bbox?: number[] | null;
  primary_original_bbox?: number[] | null;
}

export type LivePipelineEventType =
  | 'pipeline_started'
  | 'pipeline_busy'
  | 'side_restored'
  | 'side_active'
  | 'stage_update'
  | 'side_preprocessed'
  | 'stage_a_initial_results'
  | 'side_ocr_completed'
  | 'side_completed'
  | 'pipeline_completed'
  | 'pipeline_failed';

export interface LivePipelineEvent {
  type: LivePipelineEventType;
  run_id?: string;
  seq?: number;
  timestamp: string;
  scan_id?: string;
  inspection_id?: string;
  ordered_sides?: PackageSide[];
  sides_state?: Record<string, LiveSideStatus>;
  per_side_stages?: Partial<Record<PackageSide, ProcessingStageItem[]>>;
  stages?: ProcessingStageItem[];
  overall_percent?: number;
  side?: PackageSide;
  image_id?: string;
  stage_key?: string;
  status?: string;
  phase_label?: string;
  stage_a_ms?: number;
  per_image_ocr?: ImageOCRResult[];
  image?: ScanImageRecord;
  ocr_result?: ImageOCRResult;
  extracted_declarations?: Record<string, ExtractedDeclaration>;
  identified_on_side?: LiveIdentifiedSideField[];
  failed_side?: PackageSide | null;
  completed_sides?: PackageSide[];
  message?: string;
  log?: string;
  scan?: InspectionScanResponse;
  ocr?: ScanOCRResponse;
  evidence?: EvidenceWorkspaceResponse;
}

export interface LiveActivityLogEntry {
  id: string;
  timestamp: string;
  level: 'info' | 'success' | 'error';
  message: string;
}
