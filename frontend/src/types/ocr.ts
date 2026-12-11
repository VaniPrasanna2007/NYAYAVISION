import type { PackageSide } from './inspection';

export type FieldExtractionStatus =
  | 'EXTRACTED'
  | 'CONFLICT_DETECTED'
  | 'NEEDS_MANUAL_REVIEW'
  | 'UNREADABLE'
  | 'NOT_FOUND';

export interface OCRWordBox {
  text: string;
  confidence: number;
  bbox: [number, number, number, number];
}

export interface OCRLineBlock {
  line_id: string;
  image_id: string;
  side: PackageSide;
  text: string;
  confidence: number;
  bbox: [number, number, number, number];
  original_bbox?: [number, number, number, number] | null;
  words: OCRWordBox[];
}

export interface ImageOCRResult {
  image_id: string;
  side: PackageSide;
  ocr_engine: string;
  applied_rotation_deg: number;
  canvas_width_px: number;
  canvas_height_px: number;
  mean_confidence: number;
  word_count: number;
  raw_full_text: string;
  lines: OCRLineBlock[];
  warnings: string[];
}

export interface DeclarationOccurrence {
  image_id: string;
  side: PackageSide;
  bbox: [number, number, number, number];
  raw_text: string;
  normalized_value: string;
  confidence: number;
  line_ids: string[];
}

export interface ExtractedDeclaration {
  field_key: string;
  label: string;
  status: FieldExtractionStatus;
  extracted_value?: string | null;
  normalized_value?: string | null;
  confidence: number;
  primary_image_id?: string | null;
  primary_side?: PackageSide | null;
  primary_bbox?: [number, number, number, number] | null;
  primary_original_bbox?: [number, number, number, number] | null;
  has_conflict: boolean;
  conflict_details?: string | null;
  review_reason?: string | null;
  occurrences: DeclarationOccurrence[];
  meta: Record<string, string>;
}

export interface CorrectedDeclaration {
  field_key: string;
  corrected_value: string;
  correction_reason: string;
  previous_ocr_value?: string | null;
  corrected_by: string;
  corrected_at: string;
}

export interface CorrectionHistoryItem {
  field_key: string;
  previous_value?: string | null;
  new_value: string;
  correction_reason: string;
  corrected_by: string;
  corrected_at: string;
}

export interface ScanOCRResponse {
  scan_id: string;
  extraction_status: string;
  legal_disclaimer: string;
  ocr_engine: string;
  ran_at: string;
  per_image_ocr: ImageOCRResult[];
  extracted_declarations: Record<string, ExtractedDeclaration>;
  corrected_declarations: Record<string, CorrectedDeclaration>;
  correction_history: CorrectionHistoryItem[];
  conflicts_count: number;
  manual_review_count: number;
}
