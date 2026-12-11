import type { InspectionListItem } from './inspection';

export interface DashboardKPIs {
  total_products_scanned: number;
  total_inspections: number;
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

export interface CategoryDistributionStat {
  category: string;
  count: number;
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

export interface DashboardOverviewResponse {
  kpis: DashboardKPIs;
  recent_inspections: InspectionListItem[];
  manual_review_queue?: InspectionListItem[];
  evidence_availability?: EvidenceAvailabilityStats;
  most_common_missing_declarations: MissingDeclarationStat[];
  product_category_distribution: CategoryDistributionStat[];
  compliance_trends: ComplianceTrendPoint[];
}
