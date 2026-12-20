from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, model_validator

from app.core.datetime_utils import UTCDateTime


class PackageSide(str, Enum):
    FRONT = "front"
    BACK = "back"
    SIDE = "side"
    # Historical sides retained for backwards-compatible display of older inspections
    LEFT = "left"
    RIGHT = "right"
    TOP = "top"
    BOTTOM = "bottom"


class ReadabilityStatus(str, Enum):
    GOOD = "GOOD"
    FAIR = "FAIR"
    POOR = "POOR"


class QualityCondition(str, Enum):
    GOOD = "GOOD"
    ACCEPTABLE = "ACCEPTABLE"
    BLURRED = "BLURRED"
    TOO_DARK = "TOO_DARK"
    OVEREXPOSED = "OVEREXPOSED"
    LOW_RESOLUTION = "LOW_RESOLUTION"
    ANGLED_DISTORTED = "ANGLED_DISTORTED"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"


class ProcessingTimings(BaseModel):
    upload_ms: float = 0.0
    preprocess_ms: float = 0.0
    stage_a_ms: float = 0.0
    stage_b_ms: float = 0.0
    ocr_ms: float = 0.0
    rule_engine_ms: float = 0.0
    total_ms: float = 0.0


class ImageSourceType(str, Enum):
    MOBILE_CAMERA = "mobile_camera"
    PUBLIC_WEB_URL = "public_web_url"
    PHYSICAL_SCAN = "physical_scan"
    USER_UPLOAD = "user_upload"


class ImageProvenance(BaseModel):
    image_source_type: ImageSourceType = ImageSourceType.USER_UPLOAD
    source_url: Optional[str] = Field(default=None, max_length=1000)
    image_owner: Optional[str] = Field(default=None, max_length=200)
    collection_date: Optional[str] = Field(default=None, max_length=40)
    usage_permitted: Optional[bool] = None
    usage_permission_note: Optional[str] = Field(default=None, max_length=500)
    manually_verified: bool = False


class CropRegion(BaseModel):
    """Normalized [0..1] optional crop region supplied by user before preprocessing."""

    x: float = Field(..., ge=0.0, lt=1.0)
    y: float = Field(..., ge=0.0, lt=1.0)
    width: float = Field(..., gt=0.05, le=1.0)
    height: float = Field(..., gt=0.05, le=1.0)

    @model_validator(mode="after")
    def check_bounds(self) -> "CropRegion":
        if self.x + self.width > 1.001 or self.y + self.height > 1.001:
            raise ValueError("Crop region exceeds normalized image bounds [0, 1]")
        return self


class ProductContextInput(BaseModel):
    product_name: Optional[str] = Field(default=None, max_length=200)
    brand: Optional[str] = Field(default=None, max_length=120)
    category: str = Field(default="biscuits_bakery", max_length=80)
    manufacturer_or_packer: Optional[str] = Field(default=None, max_length=200)
    batch_lot_number: Optional[str] = Field(default=None, max_length=120)
    country_of_origin: Optional[str] = Field(default=None, max_length=120)
    package_type: Optional[str] = Field(default=None, max_length=100)
    is_imported: bool = False
    is_food: bool = True
    is_ecommerce: bool = False
    is_small_pack: bool = False
    is_agricultural_farm_produce: Optional[bool] = None
    is_pan_masala: bool = False
    name_auto_generated: bool = False


class ProcessingStageStatus(str, Enum):
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"
    FAILED = "FAILED"


class ProcessingStageItem(BaseModel):
    key: str
    label: str
    description: str
    status: ProcessingStageStatus = ProcessingStageStatus.PENDING
    percent: int = Field(default=0, ge=0, le=100)
    detail: Optional[str] = None
    started_at: Optional[UTCDateTime] = None
    completed_at: Optional[UTCDateTime] = None


class ScanProgressResponse(BaseModel):
    scan_id: str
    overall_percent: int = Field(default=0, ge=0, le=100)
    current_stage: str = "image_capture"
    status: str = "OPEN"
    stages: List[ProcessingStageItem] = Field(default_factory=list)


class ScanMetadataUpdateRequest(BaseModel):
    product_context: Optional[ProductContextInput] = None
    calibration: Optional["CalibrationInput"] = None
    provenance: Optional[ImageProvenance] = None


class CalibrationInput(BaseModel):
    mode: str = Field(default="none", pattern=r"^(none|pdp_dimensions|dpi)$")
    pdp_width_cm: Optional[float] = Field(default=None, gt=0.0, le=200.0)
    pdp_height_cm: Optional[float] = Field(default=None, gt=0.0, le=200.0)
    dpi: Optional[float] = Field(default=None, gt=50.0, le=2400.0)


class ImageAssignmentItem(BaseModel):
    side: PackageSide
    crop: Optional[CropRegion] = None
    provenance: Optional[ImageProvenance] = None


class InspectionStatusEnum(str, Enum):
    DRAFT = "DRAFT"
    OPEN = "OPEN"
    SUBMITTED = "SUBMITTED"
    IN_REVIEW = "IN_REVIEW"
    COMPLETED = "COMPLETED"
    APPROVED = "APPROVED"
    RETURNED = "RETURNED"
    REOPENED = "REOPENED"


class InspectorInfo(BaseModel):
    email: str
    full_name: str
    role: str


class InspectionNoteItem(BaseModel):
    note_id: str
    text: str
    author_email: str
    author_role: str
    created_at: UTCDateTime


class InspectionNoteRequest(BaseModel):
    text: str = Field(..., min_length=2, max_length=1000)


class InspectionTransitionRequest(BaseModel):
    reason: str = Field(..., min_length=3, max_length=500)


class LocationCapture(BaseModel):
    """Honest optional geolocation metadata captured at inspection time (never fabricated)."""

    latitude: Optional[float] = Field(default=None, ge=-90.0, le=90.0)
    longitude: Optional[float] = Field(default=None, ge=-180.0, le=180.0)
    accuracy_meters: Optional[float] = Field(default=None, ge=0.0, le=100000.0)
    location_label: Optional[str] = Field(default=None, max_length=200)
    permission_status: str = Field(
        default="not_requested",
        pattern=r"^(granted|denied|unavailable|not_requested)$",
    )


class ScanCreateMetadata(BaseModel):
    product_id: Optional[str] = None
    product_context: ProductContextInput
    calibration: CalibrationInput = Field(default_factory=CalibrationInput)
    assignments: List[ImageAssignmentItem] = Field(..., min_length=1, max_length=6)
    allow_duplicate_across_scans: bool = False
    is_test_record: bool = False
    is_sample_batch: bool = False
    sample_batch_id: Optional[str] = None
    submission_mode: str = Field(default="single", pattern=r"^(single|batch)$")
    batch_id: Optional[str] = Field(default=None, max_length=64)
    batch_position: Optional[int] = Field(default=None, ge=1, le=200)
    batch_name: Optional[str] = Field(default=None, max_length=160)
    provenance: Optional[ImageProvenance] = None
    location: Optional[LocationCapture] = None


class ImageQualityMetrics(BaseModel):
    blur_score: float
    brightness_mean: float
    contrast_std: float
    glare_ratio: float
    skew_angle_deg: float
    perspective_corrected: bool
    auto_cropped: bool
    user_cropped: bool
    denoised: bool
    contrast_enhanced: bool
    resized: bool
    original_width_px: int
    original_height_px: int
    processed_width_px: int
    processed_height_px: int
    quality_score: float = Field(..., ge=0.0, le=100.0)
    readability_status: ReadabilityStatus
    quality_condition: QualityCondition = QualityCondition.ACCEPTABLE
    retake_required: bool = False
    retake_recommended: bool = False
    retake_reason: Optional[str] = None
    retake_guidance: List[str] = Field(default_factory=list)
    preprocess_ms: float = 0.0
    warnings: List[str] = Field(default_factory=list)


class ImageGeometryMeta(BaseModel):
    """Tracks exact transformations from unmodified EXIF-normalized original image to preprocessed OCR canvas."""

    crop_x: int = 0
    crop_y: int = 0
    cropped_width_px: int
    cropped_height_px: int
    scale_x: float = 1.0
    scale_y: float = 1.0
    skew_angle_deg: float = 0.0
    perspective_corrected: bool = False
    inv_perspective_matrix: Optional[List[List[float]]] = None


class ScanImageRecord(BaseModel):
    image_id: str
    side: PackageSide
    original_filename: str
    mime_type: str
    file_size_bytes: int
    sha256: str
    raw_rel_path: str
    cropped_rel_path: str
    preprocessed_rel_path: str
    quality: ImageQualityMetrics
    geometry: Optional[ImageGeometryMeta] = None
    provenance: Optional[ImageProvenance] = None


class WorkflowExplanation(BaseModel):
    status: str
    summary: str
    assigned_reviewer: str = "REVIEWER NOT ASSIGNED"
    reviewer_assigned: bool = False
    submitted_or_evaluated_at: Optional[UTCDateTime] = None
    pending_action: str
    workflow_stage: str
    return_reason: Optional[str] = None
    approval_date: Optional[UTCDateTime] = None
    reviewer_notes: List[str] = Field(default_factory=list)


class AssignReviewerRequest(BaseModel):
    reviewer_email: str = Field(..., min_length=3, max_length=160)


class InspectionScanResponse(BaseModel):
    scan_id: str
    inspection_id: Optional[str] = None
    product_id: Optional[str] = None
    rule_set_snapshot_id: str
    status: str
    inspection_status: InspectionStatusEnum = InspectionStatusEnum.OPEN
    assigned_reviewer_email: Optional[str] = None
    last_decision: Optional[str] = None
    last_decision_by: Optional[str] = None
    last_decision_at: Optional[UTCDateTime] = None
    last_decision_comments: Optional[str] = None
    inspector: Optional[InspectorInfo] = None
    inspection_date: Optional[UTCDateTime] = None
    submitted_at: Optional[UTCDateTime] = None
    reviewer_assigned_at: Optional[UTCDateTime] = None
    review_started_at: Optional[UTCDateTime] = None
    resubmitted_at: Optional[UTCDateTime] = None
    reopen_count: int = 0
    inspection_notes: List[InspectionNoteItem] = Field(default_factory=list)
    product_context: ProductContextInput
    calibration: CalibrationInput
    provenance: Optional[ImageProvenance] = None
    location: Optional[LocationCapture] = None
    images: List[ScanImageRecord]
    overall_image_quality_score: float
    overall_readability_status: ReadabilityStatus
    duplicate_warnings: List[str] = Field(default_factory=list)
    generated_reports: List[Dict[str, Any]] = Field(default_factory=list)
    supporting_attachments: List[Dict[str, Any]] = Field(default_factory=list)
    is_test_record: bool = False
    record_classification: str = "REAL"
    submission_mode: str = "single"
    batch_id: Optional[str] = None
    batch_position: Optional[int] = None
    batch_name: Optional[str] = None
    is_sample_batch: bool = False
    processing_stages: List[ProcessingStageItem] = Field(default_factory=list)
    ocr_confidence_score: Optional[float] = None
    evidence_confidence_score: Optional[float] = None
    rule_assessment_confidence_score: Optional[float] = None
    complaint_confidence_status: str = "NOT AVAILABLE – VALIDATED COMPLAINT SCORING NOT IMPLEMENTED"
    workflow_explanation: Optional[WorkflowExplanation] = None
    processing_timings: Optional[ProcessingTimings] = None
    created_by: str
    created_at: UTCDateTime
    updated_at: Optional[UTCDateTime] = None


class InspectionListItem(BaseModel):
    scan_id: str
    inspection_id: Optional[str] = None
    product_id: Optional[str] = None
    status: str
    inspection_status: InspectionStatusEnum = InspectionStatusEnum.OPEN
    product_name: str
    brand: Optional[str] = None
    category: str
    image_count: int
    sides: List[PackageSide]
    first_image_id: Optional[str] = None
    first_image_side: Optional[PackageSide] = None
    overall_image_quality_score: float
    overall_readability_status: ReadabilityStatus
    verified_count: int = 0
    potential_issue_count: int = 0
    unreadable_count: int = 0
    review_required_count: int = 0
    not_detected_count: int = 0
    not_applicable_count: int = 0
    ocr_confidence_score: Optional[float] = None
    evidence_confidence_score: Optional[float] = None
    rule_assessment_confidence_score: Optional[float] = None
    complaint_confidence_status: str = "NOT AVAILABLE – VALIDATED COMPLAINT SCORING NOT IMPLEMENTED"
    inspector_email: Optional[str] = None
    inspector_name: Optional[str] = None
    reviewer_email: Optional[str] = None
    assigned_reviewer_email: Optional[str] = None
    submitted_at: Optional[UTCDateTime] = None
    reviewer_assigned_at: Optional[UTCDateTime] = None
    review_started_at: Optional[UTCDateTime] = None
    resubmitted_at: Optional[UTCDateTime] = None
    total_declarations: int = 0
    last_decision: Optional[str] = None
    last_decision_by: Optional[str] = None
    last_decision_at: Optional[UTCDateTime] = None
    last_decision_comments: Optional[str] = None
    workflow_explanation: Optional[WorkflowExplanation] = None
    reopen_count: int = 0
    rule_set_snapshot_id: str
    is_test_record: bool = False
    record_classification: str = "REAL"
    submission_mode: str = "single"
    batch_id: Optional[str] = None
    batch_position: Optional[int] = None
    batch_name: Optional[str] = None
    is_sample_batch: bool = False
    processing_stages: List[ProcessingStageItem] = Field(default_factory=list)
    created_by: str
    created_at: UTCDateTime
    updated_at: Optional[UTCDateTime] = None


class PaginatedInspectionsResponse(BaseModel):
    items: List[InspectionListItem]
    total: int
    page: int
    page_size: int
    total_pages: int
