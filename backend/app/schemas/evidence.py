from enum import Enum
from typing import Dict, List, Optional
from pydantic import BaseModel, Field, field_validator

from app.core.datetime_utils import UTCDateTime

from app.schemas.inspection import (
    CalibrationInput,
    ImageProvenance,
    PackageSide,
    ProcessingTimings,
    ProductContextInput,
    ScanImageRecord,
    WorkflowExplanation,
)
from app.schemas.ocr import CorrectedDeclaration, ExtractedDeclaration, ImageOCRResult
from app.schemas.rule import SourceReference


class VisualIndicator(str, Enum):
    PASS = "PASS"
    POTENTIAL_ISSUE = "POTENTIAL_ISSUE"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"
    NOT_DETECTED = "NOT_DETECTED"
    NOT_APPLICABLE = "NOT_APPLICABLE"


class R2RuleClassification(str, Enum):
    APPEARS_CORRECT = "APPEARS_CORRECT"
    POTENTIAL_ISSUE = "POTENTIAL_ISSUE"
    NOT_DETECTED = "NOT_DETECTED"
    UNREADABLE = "UNREADABLE"
    CONFLICT_DETECTED = "CONFLICT_DETECTED"
    MANUAL_CHECK = "MANUAL_CHECK"
    NOT_APPLICABLE = "NOT_APPLICABLE"
    EVIDENCE_INSUFFICIENT = "EVIDENCE_INSUFFICIENT"


class StructuredRuleExplanation(BaseModel):
    declaration_name: str
    detected_value: Optional[str] = None
    expected_requirement: str
    flag_reason: str
    applicable_category: str
    rule_number: str
    legal_source_ref: str
    evidence_image_id: Optional[str] = None
    evidence_side: Optional[str] = None
    evidence_region: Optional[List[int]] = None
    limitations: Optional[str] = None
    evidence_text: Optional[str] = None
    confidence: Optional[float] = None
    manual_check_status: str
    next_action: str
    legal_review_notice: str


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


class ConflictStatus(str, Enum):
    NO_CONFLICT = "No conflict detected in available evidence"
    CONFLICT_DETECTED = "Conflict detected"
    NOT_DETECTED = "Required declaration not detected"
    EVIDENCE_INSUFFICIENT = "Evidence insufficient"
    NOT_APPLICABLE = "Not applicable"


class Level1DeclarationDetection(BaseModel):
    expected_declaration: str
    extracted_text: Optional[str] = None
    ocr_confidence: Optional[float] = None
    image_side: Optional[PackageSide] = None
    evidence_bbox: Optional[List[int]] = None
    status: str


class Level2LegalVerification(BaseModel):
    rule_number_subrule: str
    official_legal_source: str
    applicable_version: str
    effective_date: str
    expected_requirement: str
    validation_result: str
    rule_verification_status: str


class Level3EvidenceConflictVerification(BaseModel):
    effective_value: Optional[str] = None
    conflict_status: ConflictStatus
    conflicting_values: List[str] = Field(default_factory=list)
    missing_evidence: Optional[str] = None
    ocr_ambiguity: Optional[str] = None
    cross_field_conflicts: List[str] = Field(default_factory=list)
    manual_review_required: bool = False
    preliminary_assessment: VisualIndicator
    status: str


class ThreeLevelVerificationMatrix(BaseModel):
    level_1_detection: Level1DeclarationDetection
    level_2_legal: Level2LegalVerification
    level_3_evidence: Level3EvidenceConflictVerification
    note: str = (
        "Three-level verification stages are structured technical screening steps, "
        "not an officially prescribed Legal Metrology classification."
    )


class ConflictAnalysisItem(BaseModel):
    conflict_status: ConflictStatus
    conflict_type: Optional[str] = None
    first_value: Optional[str] = None
    second_value: Optional[str] = None
    relevant_sides: List[str] = Field(default_factory=list)
    evidence_locations: List[str] = Field(default_factory=list)
    ocr_confidence: Optional[float] = None
    related_rule_id: str
    explanation: str
    requires_manual_review: bool = False


class ConfidenceComponent(BaseModel):
    key: str
    title: str
    score: Optional[float] = None
    status: str
    available: bool = True
    explanation: str
    supporting_evidence: List[str] = Field(default_factory=list)
    missing_evidence: List[str] = Field(default_factory=list)
    limitations: str


class ConfidenceAssessment(BaseModel):
    ocr_confidence: ConfidenceComponent
    evidence_confidence: ConfidenceComponent
    rule_assessment_confidence: ConfidenceComponent
    complaint_evidence_confidence: ConfidenceComponent
    scoring_disclaimer: str = (
        "Confidence metrics are kept independent and never averaged into an official compliance verdict. "
        "Low confidence results require manual human verification (REVIEW REQUIRED)."
    )


class EvidenceFinding(BaseModel):
    finding_id: str
    rule_id: str
    rule_number_subrule: str
    rule_title: str
    legal_requirement: Optional[str] = None
    issue_code: Optional[str] = None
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
    verification_matrix: Optional[ThreeLevelVerificationMatrix] = None
    conflict_analysis: Optional[ConflictAnalysisItem] = None
    manual_updated_by: Optional[str] = None
    manual_updated_at: Optional[UTCDateTime] = None
    manual_reason: Optional[str] = None
    applicability_group: str = "important"
    r2_classification: Optional[R2RuleClassification] = None
    rule_version: int = 1
    structured_explanation: Optional[StructuredRuleExplanation] = None
    targeted_rerun_at: Optional[UTCDateTime] = None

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
    created_at: UTCDateTime


class ReviewActionHistoryItem(BaseModel):
    action_id: str
    action_type: str
    summary: str
    actor_email: str
    actor_role: str
    details: Dict[str, str] = Field(default_factory=dict)
    timestamp: UTCDateTime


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


class PrioritizedDeclarationRow(BaseModel):
    field_key: str
    label: str
    priority_group: str  # "important" | "conditional" | "special"
    applicable: bool = True
    applicability_reason: str
    extracted_value: Optional[str] = None
    original_ocr_value: Optional[str] = None
    corrected_value: Optional[str] = None
    is_manually_corrected: bool = False
    detection_status: str  # DETECTED | NOT_DETECTED | NOT_PROVIDED | UNREADABLE | CONFLICT_DETECTED | NOT_APPLICABLE | CANNOT_ASSESS | REVIEW_REQUIRED
    preliminary_assessment: str  # PASS | POTENTIAL_ISSUE | REVIEW_REQUIRED | NOT_DETECTED | NOT_APPLICABLE
    ocr_confidence: Optional[float] = None
    primary_side: Optional[PackageSide] = None
    primary_image_id: Optional[str] = None
    primary_bbox: Optional[List[int]] = None
    conflict_details: Optional[str] = None
    review_reason: Optional[str] = None
    related_rule_number: Optional[str] = None
    meta: Dict[str, str] = Field(default_factory=dict)


class EvidenceSummaryCounts(BaseModel):
    total_findings: int = 0
    verified_count: int = 0
    potential_issue_count: int = 0
    unreadable_count: int = 0
    review_required_count: int = 0
    not_detected_count: int = 0
    not_applicable_count: int = 0
    evidence_insufficient_count: int = 0
    applicable_rules_count: int = 0
    declarations_total_count: int = 0
    declarations_detected_count: int = 0
    declarations_not_detected_count: int = 0
    declarations_conflict_count: int = 0
    declarations_review_required_count: int = 0
    declarations_unreadable_count: int = 0
    declarations_not_applicable_count: int = 0


class EvidenceWorkspaceResponse(BaseModel):
    scan_id: str
    inspection_id: Optional[str] = None
    status: str
    inspection_status: str = "OPEN"
    reviewer_email: Optional[str] = None
    workflow_explanation: Optional[WorkflowExplanation] = None
    rule_set_snapshot_id: str
    product_context: ProductContextInput
    calibration: CalibrationInput
    provenance: Optional[ImageProvenance] = None
    images: List[ScanImageRecord]
    missing_surfaces: List[str] = Field(default_factory=list)
    per_image_ocr: List[ImageOCRResult] = Field(default_factory=list)
    extracted_declarations: Dict[str, ExtractedDeclaration] = Field(default_factory=dict)
    corrected_declarations: Dict[str, CorrectedDeclaration] = Field(default_factory=dict)
    prioritized_declarations: List[PrioritizedDeclarationRow] = Field(default_factory=list)
    findings: List[EvidenceFinding] = Field(default_factory=list)
    summary: EvidenceSummaryCounts = Field(default_factory=EvidenceSummaryCounts)
    confidence_assessment: Optional[ConfidenceAssessment] = None
    comments: List[InspectorComment] = Field(default_factory=list)
    review_history: List[ReviewActionHistoryItem] = Field(default_factory=list)
    processing_timings: Optional[ProcessingTimings] = None
    rule_engine_version: str = "LMPCR-2011-v2.1"
