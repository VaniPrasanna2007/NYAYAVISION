from typing import List
from pydantic import BaseModel, Field

from app.schemas.inspection import InspectionListItem


class DashboardKPIs(BaseModel):
    total_products_scanned: int
    total_inspections: int
    passed_checks: int
    potential_issues: int
    review_required: int
    not_detected_checks: int = 0
    not_applicable_checks: int = 0
    products_requiring_manual_verification: int


class MissingDeclarationStat(BaseModel):
    field_key: str
    label: str
    count: int


class CategoryDistributionStat(BaseModel):
    category: str
    count: int


class ComplianceTrendPoint(BaseModel):
    date: str
    inspections: int
    passed_checks: int
    potential_issues: int
    review_required: int
    not_detected_checks: int = 0
    not_applicable_checks: int = 0


class EvidenceAvailabilityStats(BaseModel):
    scans_with_images: int = 0
    scans_with_ocr: int = 0
    scans_with_evaluated_evidence: int = 0
    scans_with_reports: int = 0


class DashboardOverviewResponse(BaseModel):
    kpis: DashboardKPIs
    recent_inspections: List[InspectionListItem]
    manual_review_queue: List[InspectionListItem] = Field(default_factory=list)
    evidence_availability: EvidenceAvailabilityStats = Field(default_factory=EvidenceAvailabilityStats)
    most_common_missing_declarations: List[MissingDeclarationStat]
    product_category_distribution: List[CategoryDistributionStat]
    compliance_trends: List[ComplianceTrendPoint]
