import type { InspectionListItem } from './inspection';

export interface DashboardKPIs {
  total_products_scanned: number;
  total_inspections: number;
  draft_inspections?: number;
  submitted_inspections?: number;
  in_review_inspections?: number;
  approved_inspections?: number;
  returned_inspections?: number;
  passed_checks: number;
  potential_issues: number;
  review_required: number;
  not_detected_checks: number;
  not_applicable_checks: number;
  products_requiring_manual_verification: number;
}

export interface MissingDeclarationStat {
  field_key: string;
  label: string;
  count: number;
}

export interface MissingDeclarationActionItem {
  field_key: string;
  declaration_name: string;
  product_name: string;
  category: string;
  scan_id: string;
  inspection_id: string;
  evidence_status: string;
  applicability_note: string;
}

export interface CategoryDistributionStat {
  category: string;
  count: number;
}

export interface BrandDistributionStat {
  brand: string;
  total_inspections: number;
  potential_issues: number;
  pending_manual_reviews: number;
  approved_inspections: number;
  returned_inspections: number;
}

export interface CategoryViolationStat {
  category: string;
  total_inspections: number;
  potential_issues: number;
  pending_manual_reviews: number;
  approved_inspections: number;
  returned_inspections: number;
}

export interface ComplianceTrendPoint {
  date: string;
  inspections: number;
  passed_checks: number;
  potential_issues: number;
  review_required: number;
  not_detected_checks: number;
  not_applicable_checks: number;
}

export interface EvidenceAvailabilityStats {
  scans_with_images: number;
  scans_with_ocr: number;
  scans_with_evaluated_evidence: number;
  scans_with_reports: number;
}

export interface WeeklyActivityBucket {
  week_index: number;
  label: string;
  week_start: string;
  week_end: string;
  range_label: string;
  created: number;
  submitted: number;
  completed: number;
  has_recorded_history: boolean;
}

export interface WeeklyActivityTotals {
  created: number;
  submitted: number;
  completed: number;
}

export interface WeeklyInspectionActivityResponse {
  window_weeks: number;
  date_range_label: string;
  weeks: WeeklyActivityBucket[];
  totals: WeeklyActivityTotals;
  earliest_recorded_date?: string | null;
  active_weeks_with_activity: number;
  recorded_span_weeks: number;
  has_sufficient_history: boolean;
  supports_eight_weeks: boolean;
  history_notice?: string | null;
}

export interface DashboardOverviewResponse {
  kpis: DashboardKPIs;
  recent_inspections: InspectionListItem[];
  manual_review_queue?: InspectionListItem[];
  evidence_availability?: EvidenceAvailabilityStats;
  most_common_missing_declarations: MissingDeclarationStat[];
  missing_declaration_items?: MissingDeclarationActionItem[];
  product_category_distribution: CategoryDistributionStat[];
  brand_distribution?: BrandDistributionStat[];
  category_violation_breakdown?: CategoryViolationStat[];
  compliance_trends: ComplianceTrendPoint[];
  weekly_activity?: WeeklyInspectionActivityResponse | null;
}

export interface ReviewerOverviewKPIs {
  assigned_to_me: number;
  pending_review: number;
  in_progress: number;
  returned_for_correction: number;
  approved_by_me: number;
}

export interface ReviewerActivitySummary {
  total_decisions_recorded: number;
  approvals_recorded: number;
  returns_recorded: number;
  findings_verified: number;
  notes_logged: number;
}

export interface ReviewerDecisionHistoryEntry {
  scan_id: string;
  inspection_id: string;
  product_name: string;
  category: string;
  inspector_email: string;
  inspector_name?: string | null;
  decision: 'APPROVED' | 'RETURNED' | string;
  decision_date: string;
  comments: string;
  batch_id?: string | null;
  batch_position?: number | null;
}

export interface ReviewerOverviewResponse {
  kpis: ReviewerOverviewKPIs;
  my_pending_reviews: InspectionListItem[];
  recently_reviewed: ReviewerDecisionHistoryEntry[];
  activity_summary: ReviewerActivitySummary;
}
