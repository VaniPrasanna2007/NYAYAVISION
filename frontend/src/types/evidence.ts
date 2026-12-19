import type {
  CalibrationInput,
  ImageProvenance,
  PackageSide,
  ProcessingTimings,
  ProductContextInput,
  ScanImageRecord,
  WorkflowExplanation,
} from './inspection';
import type { CorrectedDeclaration, ExtractedDeclaration, ImageOCRResult } from './ocr';

export type VisualIndicator =
  | 'PASS'
  | 'POTENTIAL_ISSUE'
  | 'REVIEW_REQUIRED'
  | 'NOT_DETECTED'
  | 'NOT_APPLICABLE'
  | 'VERIFIED'
  | 'UNREADABLE';

export type R2RuleClassification =
  | 'APPEARS_CORRECT'
  | 'POTENTIAL_ISSUE'
  | 'NOT_DETECTED'
  | 'UNREADABLE'
  | 'CONFLICT_DETECTED'
  | 'MANUAL_CHECK'
  | 'NOT_APPLICABLE'
  | 'EVIDENCE_INSUFFICIENT';

export interface StructuredRuleExplanation {
  declaration_name: string;
  detected_value?: string | null;
  expected_requirement: string;
  flag_reason: string;
  applicable_category: string;
  rule_number: string;
  legal_source_ref: string;
  evidence_image_id?: string | null;
  evidence_text?: string | null;
  confidence?: number | null;
  manual_check_status: string;
  next_action: string;
  legal_review_notice: string;
  evidence_side?: string | null;
  evidence_region?: number[] | null;
  limitations?: string | null;
}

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

export type ConflictStatus =
  | 'No conflict detected in available evidence'
  | 'Conflict detected'
  | 'Required declaration not detected'
  | 'Evidence insufficient'
  | 'Not applicable';

export interface Level1DeclarationDetection {
  expected_declaration: string;
  extracted_text?: string | null;
  ocr_confidence?: number | null;
  image_side?: PackageSide | null;
  evidence_bbox?: [number, number, number, number] | null;
  status: string;
}

export interface Level2LegalVerification {
  rule_number_subrule: string;
  official_legal_source: string;
  applicable_version: string;
  effective_date: string;
  expected_requirement: string;
  validation_result: string;
  rule_verification_status: string;
}

export interface Level3EvidenceConflictVerification {
  effective_value?: string | null;
  conflict_status: ConflictStatus;
  conflicting_values: string[];
  missing_evidence?: string | null;
  ocr_ambiguity?: string | null;
  cross_field_conflicts: string[];
  manual_review_required: boolean;
  preliminary_assessment: VisualIndicator;
  status: string;
}

export interface ThreeLevelVerificationMatrix {
  level_1_detection: Level1DeclarationDetection;
  level_2_legal: Level2LegalVerification;
  level_3_evidence: Level3EvidenceConflictVerification;
  note: string;
}

export interface ConflictAnalysisItem {
  conflict_status: ConflictStatus;
  conflict_type?: string | null;
  first_value?: string | null;
  second_value?: string | null;
  relevant_sides: string[];
  evidence_locations: string[];
  ocr_confidence?: number | null;
  related_rule_id: string;
  explanation: string;
  requires_manual_review: boolean;
}

export interface ConfidenceComponent {
  key: string;
  title: string;
  score?: number | null;
  status: string;
  available: boolean;
  explanation: string;
  supporting_evidence: string[];
  missing_evidence: string[];
  limitations: string;
}

export interface ConfidenceAssessment {
  ocr_confidence: ConfidenceComponent;
  evidence_confidence: ConfidenceComponent;
  rule_assessment_confidence: ConfidenceComponent;
  complaint_evidence_confidence: ConfidenceComponent;
  scoring_disclaimer: string;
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
  verification_matrix?: ThreeLevelVerificationMatrix | null;
  conflict_analysis?: ConflictAnalysisItem | null;
  manual_updated_by?: string | null;
  manual_updated_at?: string | null;
  manual_reason?: string | null;
  applicability_group?: string;
  r2_classification?: R2RuleClassification | null;
  rule_version?: number;
  structured_explanation?: StructuredRuleExplanation | null;
  targeted_rerun_at?: string | null;
}

export interface PrioritizedDeclarationRow {
  field_key: string;
  label: string;
  priority_group: 'important' | 'conditional' | 'special' | string;
  applicable: boolean;
  applicability_reason: string;
  extracted_value?: string | null;
  original_ocr_value?: string | null;
  corrected_value?: string | null;
  is_manually_corrected: boolean;
  detection_status: string;
  preliminary_assessment: string;
  ocr_confidence?: number | null;
  primary_side?: PackageSide | null;
  primary_image_id?: string | null;
  primary_bbox?: [number, number, number, number] | null;
  conflict_details?: string | null;
  review_reason?: string | null;
  related_rule_number?: string | null;
  meta?: Record<string, string>;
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
  evidence_insufficient_count?: number;
  applicable_rules_count?: number;
  declarations_total_count?: number;
  declarations_detected_count?: number;
  declarations_not_detected_count?: number;
  declarations_conflict_count?: number;
  declarations_review_required_count?: number;
  declarations_unreadable_count?: number;
  declarations_not_applicable_count?: number;
}

export interface EvidenceWorkspaceResponse {
  scan_id: string;
  inspection_id?: string | null;
  status: string;
  inspection_status?: string;
  reviewer_email?: string | null;
  workflow_explanation?: WorkflowExplanation | null;
  rule_set_snapshot_id: string;
  product_context: ProductContextInput;
  calibration: CalibrationInput;
  provenance?: ImageProvenance | null;
  images: ScanImageRecord[];
  missing_surfaces?: string[];
  per_image_ocr: ImageOCRResult[];
  extracted_declarations: Record<string, ExtractedDeclaration>;
  corrected_declarations: Record<string, CorrectedDeclaration>;
  prioritized_declarations?: PrioritizedDeclarationRow[];
  findings: EvidenceFinding[];
  summary: EvidenceSummaryCounts;
  confidence_assessment?: ConfidenceAssessment | null;
  comments: InspectorComment[];
  review_history: ReviewActionHistoryItem[];
  processing_timings?: ProcessingTimings | null;
  rule_engine_version?: string;
}
