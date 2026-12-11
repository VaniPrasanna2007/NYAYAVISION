from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, model_validator


class PackageSide(str, Enum):
    FRONT = "front"
    BACK = "back"
    LEFT = "left"
    RIGHT = "right"
    TOP = "top"
    BOTTOM = "bottom"


class ReadabilityStatus(str, Enum):
    GOOD = "GOOD"
    FAIR = "FAIR"
    POOR = "POOR"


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
    product_name: str = Field(..., min_length=2, max_length=200)
    brand: Optional[str] = Field(default=None, max_length=120)
    category: str = Field(default="retail_non_food", max_length=80)
    is_imported: bool = False
    is_food: bool = False
    is_ecommerce: bool = False
    is_small_pack: bool = False
    is_pan_masala: bool = False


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
    OPEN = "OPEN"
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
    created_at: datetime


class InspectionNoteRequest(BaseModel):
    text: str = Field(..., min_length=2, max_length=1000)


class InspectionTransitionRequest(BaseModel):
    reason: str = Field(..., min_length=3, max_length=500)


class ScanCreateMetadata(BaseModel):
    product_id: Optional[str] = None
    product_context: ProductContextInput
    calibration: CalibrationInput = Field(default_factory=CalibrationInput)
    assignments: List[ImageAssignmentItem] = Field(..., min_length=1, max_length=6)
    allow_duplicate_across_scans: bool = False
    is_test_record: bool = False
    provenance: Optional[ImageProvenance] = None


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


class InspectionScanResponse(BaseModel):
    scan_id: str
    inspection_id: Optional[str] = None
    product_id: Optional[str] = None
    rule_set_snapshot_id: str
    status: str
    inspection_status: InspectionStatusEnum = InspectionStatusEnum.OPEN
    inspector: Optional[InspectorInfo] = None
    inspection_date: Optional[datetime] = None
    reopen_count: int = 0
    inspection_notes: List[InspectionNoteItem] = Field(default_factory=list)
    product_context: ProductContextInput
    calibration: CalibrationInput
    provenance: Optional[ImageProvenance] = None
    images: List[ScanImageRecord]
    overall_image_quality_score: float
    overall_readability_status: ReadabilityStatus
    duplicate_warnings: List[str] = Field(default_factory=list)
    generated_reports: List[Dict[str, Any]] = Field(default_factory=list)
    supporting_attachments: List[Dict[str, Any]] = Field(default_factory=list)
    is_test_record: bool = False
    record_classification: str = "REAL"
    created_by: str
    created_at: datetime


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
    overall_image_quality_score: float
    overall_readability_status: ReadabilityStatus
    verified_count: int = 0
    potential_issue_count: int = 0
    unreadable_count: int = 0
    review_required_count: int = 0
    not_detected_count: int = 0
    not_applicable_count: int = 0
    inspector_email: Optional[str] = None
    inspector_name: Optional[str] = None
    reviewer_email: Optional[str] = None
    reopen_count: int = 0
    rule_set_snapshot_id: str
    is_test_record: bool = False
    record_classification: str = "REAL"
    created_by: str
    created_at: datetime


class PaginatedInspectionsResponse(BaseModel):
    items: List[InspectionListItem]
    total: int
    page: int
    page_size: int
    total_pages: int
