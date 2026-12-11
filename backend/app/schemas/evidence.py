from datetime import datetime
from enum import Enum
from typing import Dict, List, Optional
from pydantic import BaseModel, Field, field_validator

from app.schemas.inspection import CalibrationInput, ImageProvenance, PackageSide, ProductContextInput, ScanImageRecord
from app.schemas.ocr import CorrectedDeclaration, ExtractedDeclaration, ImageOCRResult
from app.schemas.rule import SourceReference


class VisualIndicator(str, Enum):
    PASS = "PASS"
    POTENTIAL_ISSUE = "POTENTIAL_ISSUE"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"
    NOT_DETECTED = "NOT_DETECTED"
    NOT_APPLICABLE = "NOT_APPLICABLE"


def normalize_indicator_value(v: object) -> object:
    if isinstance(v, VisualIndicator):
        return v
    if isinstance(v, str):
        up = v.strip().upper().replace(" ", "_")
        if up == "VERIFIED":
            return VisualIndicator.PASS.value
        if up == "UNREADABLE":
            return VisualIndicator.REVIEW_REQUIRED.value
        return up
    return v


class EvidenceOccurrenceRef(BaseModel):
    image_id: str
    side: PackageSide
    bbox_original: List[int]
    bbox_preprocessed: List[int]
    ocr_text: str
    ocr_confidence: float


class EvidenceFinding(BaseModel):
    finding_id: str
    rule_id: str
    rule_number_subrule: str
    rule_title: str
    visual_indicator: VisualIndicator
    automated_indicator: VisualIndicator
    declaration_key: Optional[str] = None
    effective_value: Optional[str] = None
    ocr_text: Optional[str] = None
    ocr_confidence: Optional[float] = None
    evidence_image_id: Optional[str] = None
    evidence_side: Optional[PackageSide] = None
    evidence_bbox_original: Optional[List[int]] = None
    evidence_bbox_preprocessed: Optional[List[int]] = None
    additional_occurrences: List[EvidenceOccurrenceRef] = Field(default_factory=list)
    message: str
    source_reference: SourceReference
    manual_updated_by: Optional[str] = None
    manual_updated_at: Optional[datetime] = None
    manual_reason: Optional[str] = None

    @field_validator("visual_indicator", "automated_indicator", mode="before")
    @classmethod
    def _coerce_legacy_indicator(cls, v: object) -> object:
        return normalize_indicator_value(v)


class InspectorComment(BaseModel):
    comment_id: str
    finding_id: Optional[str] = None
    image_id: Optional[str] = None
    side: Optional[PackageSide] = None
    bbox_original: Optional[List[int]] = None
    text: str
    author_email: str
    author_role: str
    created_at: datetime


class ReviewActionHistoryItem(BaseModel):
    action_id: str
    action_type: str
    summary: str
    actor_email: str
    actor_role: str
    details: Dict[str, str] = Field(default_factory=dict)
    timestamp: datetime


class FindingStatusUpdateRequest(BaseModel):
    visual_indicator: VisualIndicator
    reason: str = Field(..., min_length=3, max_length=500)

    @field_validator("visual_indicator", mode="before")
    @classmethod
    def _coerce_status(cls, v: object) -> object:
        return normalize_indicator_value(v)


class InspectorCommentCreateRequest(BaseModel):
    text: str = Field(..., min_length=2, max_length=1000)
    finding_id: Optional[str] = None
    image_id: Optional[str] = None
    side: Optional[PackageSide] = None
    bbox_original: Optional[List[int]] = Field(default=None, min_length=4, max_length=4)


class EvidenceSummaryCounts(BaseModel):
    total_findings: int = 0
    verified_count: int = 0
    potential_issue_count: int = 0
    unreadable_count: int = 0
    review_required_count: int = 0
    not_detected_count: int = 0
    not_applicable_count: int = 0


class EvidenceWorkspaceResponse(BaseModel):
    scan_id: str
    status: str
    rule_set_snapshot_id: str
    product_context: ProductContextInput
    calibration: CalibrationInput
    provenance: Optional[ImageProvenance] = None
    images: List[ScanImageRecord]
    per_image_ocr: List[ImageOCRResult] = Field(default_factory=list)
    extracted_declarations: Dict[str, ExtractedDeclaration] = Field(default_factory=dict)
    corrected_declarations: Dict[str, CorrectedDeclaration] = Field(default_factory=dict)
    findings: List[EvidenceFinding] = Field(default_factory=list)
    summary: EvidenceSummaryCounts = Field(default_factory=EvidenceSummaryCounts)
    comments: List[InspectorComment] = Field(default_factory=list)
    review_history: List[ReviewActionHistoryItem] = Field(default_factory=list)
