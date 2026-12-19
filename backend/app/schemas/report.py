from enum import Enum
from typing import List, Optional
from pydantic import BaseModel, Field

from app.core.datetime_utils import UTCDateTime


class ReportPreliminaryStatus(str, Enum):
    PRELIMINARY_PASS = "Preliminary Pass"
    POTENTIAL_ISSUES_FOUND = "Potential Issues Found"
    MANUAL_REVIEW_REQUIRED = "Manual Review Required"
    INCOMPLETE_INSPECTION = "Incomplete Inspection"


class SupportingAttachmentRecord(BaseModel):
    attachment_id: str
    filename: str
    mime_type: str
    file_size_bytes: int
    sha256: str
    caption: str
    rel_path: str
    uploaded_by: str
    uploaded_at: UTCDateTime


class FontReadabilityObservation(BaseModel):
    field_key: str
    label: str
    side: str
    pixel_height: int
    estimated_mm: Optional[float] = None
    required_min_mm: Optional[float] = None
    contrast_ratio: Optional[float] = None
    note: str


class GeneratedReportRecord(BaseModel):
    report_id: str
    version: int
    scan_id: str
    inspection_id: str
    preliminary_status: ReportPreliminaryStatus
    generation_reason: str
    rule_set_snapshot_id: str
    pdf_rel_path: str
    docx_rel_path: str
    annotated_images_count: int
    supporting_attachments_count: int
    automated_findings_count: int
    reviewer_confirmed_count: int
    generated_by: str
    generated_at: UTCDateTime


class ReportGenerateRequest(BaseModel):
    reason: str = Field(default="Initial compliance screening report", min_length=3, max_length=500)
    custom_limitations_note: Optional[str] = Field(default=None, max_length=1000)


class ScanReportsOverviewResponse(BaseModel):
    scan_id: str
    inspection_id: str
    reports: List[GeneratedReportRecord] = Field(default_factory=list)
    supporting_attachments: List[SupportingAttachmentRecord] = Field(default_factory=list)
