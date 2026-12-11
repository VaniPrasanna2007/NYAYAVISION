export type ReportPreliminaryStatus =
  | 'Preliminary Pass'
  | 'Potential Issues Found'
  | 'Manual Review Required'
  | 'Incomplete Inspection';

export interface SupportingAttachmentRecord {
  attachment_id: string;
  filename: string;
  mime_type: string;
  file_size_bytes: number;
  sha256: string;
  caption: string;
  rel_path: string;
  uploaded_by: string;
  uploaded_at: string;
}

export interface GeneratedReportRecord {
  report_id: string;
  version: number;
  scan_id: string;
  inspection_id: string;
  preliminary_status: ReportPreliminaryStatus;
  generation_reason: string;
  rule_set_snapshot_id: string;
  pdf_rel_path: string;
  docx_rel_path: string;
  annotated_images_count: number;
  supporting_attachments_count: number;
  automated_findings_count: number;
  reviewer_confirmed_count: number;
  generated_by: string;
  generated_at: string;
}

export interface ScanReportsOverviewResponse {
  scan_id: string;
  inspection_id: string;
  reports: GeneratedReportRecord[];
  supporting_attachments: SupportingAttachmentRecord[];
}
