from typing import List, Optional
from pydantic import BaseModel, Field

from app.core.datetime_utils import UTCDateTime
from app.schemas.inspection import InspectionListItem


class DashboardKPIs(BaseModel):
    total_products_scanned: int
    total_inspections: int
    draft_inspections: int = 0
    submitted_inspections: int = 0
    in_review_inspections: int = 0
    approved_inspections: int = 0
    returned_inspections: int = 0
    passed_checks: int
    potential_issues: int
    potential_issue_checks: int = 0
    review_required: int
    not_detected_checks: int = 0
    not_applicable_checks: int = 0
    products_requiring_manual_verification: int


class MissingDeclarationStat(BaseModel):
    field_key: str
    label: str
    count: int


class MissingDeclarationActionItem(BaseModel):
    field_key: str
    declaration_name: str
    product_name: str
    category: str
    scan_id: str
    inspection_id: str
    evidence_status: str
    applicability_note: str


class CategoryDistributionStat(BaseModel):
    category: str
    count: int


class BrandDistributionStat(BaseModel):
    brand: str
    total_inspections: int
    potential_issues: int = 0
    pending_manual_reviews: int = 0
    approved_inspections: int = 0
    returned_inspections: int = 0


class CategoryViolationStat(BaseModel):
    category: str
    total_inspections: int
    potential_issues: int = 0
    pending_manual_reviews: int = 0
    approved_inspections: int = 0
    returned_inspections: int = 0


class ComplianceTrendPoint(BaseModel):
    date: str
    inspections: int
    passed_checks: int
    potential_issues: int
    potential_issue_checks: int = 0
    review_required: int
    not_detected_checks: int = 0
    not_applicable_checks: int = 0


class EvidenceAvailabilityStats(BaseModel):
    scans_with_images: int = 0
    scans_with_ocr: int = 0
    scans_with_evaluated_evidence: int = 0
    scans_with_reports: int = 0


class WeeklyActivityBucket(BaseModel):
    week_index: int
    label: str
    week_start: str
    week_end: str
    range_label: str
    created: int = 0
    submitted: int = 0
    completed: int = 0
    has_recorded_history: bool = True


class WeeklyActivityTotals(BaseModel):
    created: int = 0
    submitted: int = 0
    completed: int = 0


class WeeklyInspectionActivityResponse(BaseModel):
    window_weeks: int = 4
    date_range_label: str
    weeks: List[WeeklyActivityBucket] = Field(default_factory=list)
    totals: WeeklyActivityTotals = Field(default_factory=WeeklyActivityTotals)
    earliest_recorded_date: Optional[str] = None
    active_weeks_with_activity: int = 0
    recorded_span_weeks: int = 0
    has_sufficient_history: bool = False
    supports_eight_weeks: bool = False
    history_notice: Optional[str] = None


class DashboardOverviewResponse(BaseModel):
    kpis: DashboardKPIs
    recent_inspections: List[InspectionListItem]
    manual_review_queue: List[InspectionListItem] = Field(default_factory=list)
    evidence_availability: EvidenceAvailabilityStats = Field(default_factory=EvidenceAvailabilityStats)
    most_common_missing_declarations: List[MissingDeclarationStat]
    missing_declaration_items: List[MissingDeclarationActionItem] = Field(default_factory=list)
    product_category_distribution: List[CategoryDistributionStat]
    brand_distribution: List[BrandDistributionStat] = Field(default_factory=list)
    category_violation_breakdown: List[CategoryViolationStat] = Field(default_factory=list)
    compliance_trends: List[ComplianceTrendPoint]
    weekly_activity: Optional[WeeklyInspectionActivityResponse] = None


class ReviewerOverviewKPIs(BaseModel):
    assigned_to_me: int = 0
    pending_review: int = 0
    in_progress: int = 0
    returned_for_correction: int = 0
    approved_by_me: int = 0


class ReviewerActivitySummary(BaseModel):
    total_decisions_recorded: int = 0
    approvals_recorded: int = 0
    returns_recorded: int = 0
    findings_verified: int = 0
    notes_logged: int = 0


class ReviewerDecisionHistoryEntry(BaseModel):
    scan_id: str
    inspection_id: str
    product_name: str
    category: str
    inspector_email: str
    inspector_name: Optional[str] = None
    decision: str
    decision_date: UTCDateTime
    comments: str
    batch_id: Optional[str] = None
    batch_position: Optional[int] = None


class ReviewerOverviewResponse(BaseModel):
    kpis: ReviewerOverviewKPIs
    my_pending_reviews: List[InspectionListItem] = Field(default_factory=list)
    recently_reviewed: List[ReviewerDecisionHistoryEntry] = Field(default_factory=list)
    activity_summary: ReviewerActivitySummary = Field(default_factory=ReviewerActivitySummary)
