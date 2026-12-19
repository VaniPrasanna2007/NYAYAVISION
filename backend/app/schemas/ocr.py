from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from app.core.datetime_utils import UTCDateTime

from app.schemas.inspection import PackageSide, ProcessingTimings


class FieldExtractionStatus(str, Enum):
    EXTRACTED = "EXTRACTED"
    CONFLICT_DETECTED = "CONFLICT_DETECTED"
    NEEDS_MANUAL_REVIEW = "NEEDS_MANUAL_REVIEW"
    UNREADABLE = "UNREADABLE"
    NOT_FOUND = "NOT_FOUND"


class R1DeclarationStatus(str, Enum):
    DETECTED = "DETECTED"
    NOT_DETECTED = "NOT_DETECTED"
    NOT_APPLICABLE = "NOT_APPLICABLE"
    EVIDENCE_INSUFFICIENT = "EVIDENCE_INSUFFICIENT"
    UNREADABLE = "UNREADABLE"
    CONFLICT = "CONFLICT"
    MANUAL_CHECK = "MANUAL_CHECK"


class ScriptDetectionSummary(BaseModel):
    dominant_script: str = "latin"  # latin | devanagari | telugu | mixed | unknown
    scripts_found: List[str] = Field(default_factory=list)
    non_latin_detected: bool = False
    language_support_status: str = "supported"  # supported | partial_latin_only | missing_hindi_telugu_models
    limitations_note: Optional[str] = None


class OCRWordBox(BaseModel):
    text: str
    confidence: float = Field(..., ge=0.0, le=100.0)
    bbox: List[int] = Field(..., min_length=4, max_length=4)  # [x1, y1, x2, y2]


class OCRLineBlock(BaseModel):
    line_id: str
    image_id: str
    side: PackageSide
    text: str
    confidence: float = Field(..., ge=0.0, le=100.0)
    bbox: List[int] = Field(..., min_length=4, max_length=4)
    original_bbox: Optional[List[int]] = None
    words: List[OCRWordBox] = Field(default_factory=list)


class ImageOCRResult(BaseModel):
    native_text: Optional[str] = None
    image_id: str
    side: PackageSide
    ocr_engine: str
    applied_rotation_deg: int = 0
    canvas_width_px: int
    canvas_height_px: int
    mean_confidence: float
    word_count: int
    raw_full_text: str
    lines: List[OCRLineBlock] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    ocr_duration_ms: float = 0.0
    script_summary: Optional[ScriptDetectionSummary] = None
    ocr_engine_capabilities: Dict[str, Any] = Field(default_factory=dict)
    retry_variants_used: List[str] = Field(default_factory=list)


class DeclarationOccurrence(BaseModel):
    image_id: str
    side: PackageSide
    bbox: List[int]
    original_bbox: Optional[List[int]] = None
    raw_text: str
    normalized_value: str
    confidence: float
    line_ids: List[str] = Field(default_factory=list)


class ExtractedDeclaration(BaseModel):
    field_key: str
    label: str
    status: FieldExtractionStatus
    extracted_value: Optional[str] = None
    normalized_value: Optional[str] = None
    confidence: float = 0.0
    primary_image_id: Optional[str] = None
    primary_side: Optional[PackageSide] = None
    primary_bbox: Optional[List[int]] = None
    primary_original_bbox: Optional[List[int]] = None
    has_conflict: bool = False
    conflict_details: Optional[str] = None
    review_reason: Optional[str] = None
    occurrences: List[DeclarationOccurrence] = Field(default_factory=list)
    meta: Dict[str, str] = Field(default_factory=dict)
    subfields: Dict[str, str] = Field(default_factory=dict)
    r1_status: Optional[R1DeclarationStatus] = None
    extraction_method: Optional[str] = None
    extracted_at: Optional[UTCDateTime] = None


class CorrectedDeclaration(BaseModel):
    field_key: str
    corrected_value: str
    correction_reason: str
    previous_ocr_value: Optional[str] = None
    corrected_by: str
    corrected_at: UTCDateTime


class CorrectionHistoryItem(BaseModel):
    field_key: str
    previous_value: Optional[str] = None
    new_value: str
    correction_reason: str
    corrected_by: str
    corrected_at: UTCDateTime


class DeclarationCorrectionEntry(BaseModel):
    field_key: str
    corrected_value: str = Field(..., min_length=1, max_length=1000)
    correction_reason: str = Field(..., min_length=3, max_length=500)


class DeclarationCorrectionRequest(BaseModel):
    corrections: List[DeclarationCorrectionEntry] = Field(..., min_length=1)


class ScanOCRResponse(BaseModel):
    scan_id: str
    extraction_status: str
    legal_disclaimer: str = (
        "OCR extraction and declaration identification are NOT legal compliance verification. "
        "Extracted or corrected values must still be evaluated against the Legal Metrology Knowledge Base."
    )
    ocr_engine: str
    ran_at: UTCDateTime
    per_image_ocr: List[ImageOCRResult] = Field(default_factory=list)
    extracted_declarations: Dict[str, ExtractedDeclaration] = Field(default_factory=dict)
    corrected_declarations: Dict[str, CorrectedDeclaration] = Field(default_factory=dict)
    correction_history: List[CorrectionHistoryItem] = Field(default_factory=list)
    conflicts_count: int = 0
    manual_review_count: int = 0
    processing_timings: Optional[ProcessingTimings] = None
    ocr_engine_capabilities: Dict[str, Any] = Field(default_factory=dict)
