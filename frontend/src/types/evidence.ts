import type { CalibrationInput, ImageProvenance, PackageSide, ProductContextInput, ScanImageRecord } from './inspection';
import type { CorrectedDeclaration, ExtractedDeclaration, ImageOCRResult } from './ocr';

export type VisualIndicator =
  | 'PASS'
  | 'POTENTIAL_ISSUE'
  | 'REVIEW_REQUIRED'
  | 'NOT_DETECTED'
  | 'NOT_APPLICABLE'
  | 'VERIFIED'
  | 'UNREADABLE';

export interface SourceReference {
  rule_id: string;
  rule_version: number;
  rule_set_snapshot_id: string;
  rule_number_subrule: string;
  rule_title: string;
  requirement_type: string;
  notification_number?: string | null;
  publication_date?: string | null;
  effective_from_date: string;
  effective_until_date?: string | null;
  official_source_url: string;
  source_document_name: string;
  source_page_number: string;
  verification_status: string;
}

export interface EvidenceOccurrenceRef {
  image_id: string;
  side: PackageSide;
  bbox_original: [number, number, number, number];
  bbox_preprocessed: [number, number, number, number];
  ocr_text: string;
  ocr_confidence: number;
}

export interface EvidenceFinding {
  finding_id: string;
  rule_id: string;
  rule_number_subrule: string;
  rule_title: string;
  visual_indicator: VisualIndicator;
  automated_indicator: VisualIndicator;
  declaration_key?: string | null;
  effective_value?: string | null;
  ocr_text?: string | null;
  ocr_confidence?: number | null;
  evidence_image_id?: string | null;
  evidence_side?: PackageSide | null;
  evidence_bbox_original?: [number, number, number, number] | null;
  evidence_bbox_preprocessed?: [number, number, number, number] | null;
  additional_occurrences: EvidenceOccurrenceRef[];
  message: string;
  source_reference: SourceReference;
  manual_updated_by?: string | null;
  manual_updated_at?: string | null;
  manual_reason?: string | null;
}

export interface InspectorComment {
  comment_id: string;
  finding_id?: string | null;
  image_id?: string | null;
  side?: PackageSide | null;
  bbox_original?: [number, number, number, number] | null;
  text: string;
  author_email: string;
  author_role: string;
  created_at: string;
}

export interface ReviewActionHistoryItem {
  action_id: string;
  action_type: string;
  summary: string;
  actor_email: string;
  actor_role: string;
  details: Record<string, string>;
  timestamp: string;
}

export interface EvidenceSummaryCounts {
  total_findings: number;
  verified_count: number;
  potential_issue_count: number;
  unreadable_count: number;
  review_required_count: number;
  not_detected_count?: number;
  not_applicable_count?: number;
}

export interface EvidenceWorkspaceResponse {
  scan_id: string;
  status: string;
  rule_set_snapshot_id: string;
  product_context: ProductContextInput;
  calibration: CalibrationInput;
  provenance?: ImageProvenance | null;
  images: ScanImageRecord[];
  per_image_ocr: ImageOCRResult[];
  extracted_declarations: Record<string, ExtractedDeclaration>;
  corrected_declarations: Record<string, CorrectedDeclaration>;
  findings: EvidenceFinding[];
  summary: EvidenceSummaryCounts;
  comments: InspectorComment[];
  review_history: ReviewActionHistoryItem[];
}
