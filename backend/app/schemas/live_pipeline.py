from enum import Enum
from typing import Dict, List, Optional

from pydantic import BaseModel, Field

from app.core.datetime_utils import UTCDateTime

from app.schemas.inspection import PackageSide, ProcessingStageItem, ProductContextInput


class LiveSideStatus(str, Enum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    NOT_PROVIDED = "NOT_PROVIDED"


class LiveStagedSideItem(BaseModel):
    image_id: str
    side: PackageSide
    original_filename: str
    mime_type: str
    file_size_bytes: int
    sha256: str
    raw_rel_path: str
    width: Optional[int] = None
    height: Optional[int] = None
    crop: Optional[Dict[str, float]] = None


class LiveScanInitResponse(BaseModel):
    scan_id: str
    inspection_id: str
    product_id: str
    batch_id: Optional[str] = None
    batch_position: Optional[int] = None
    product_context: ProductContextInput
    duplicate_warnings: List[str] = Field(default_factory=list)
    ordered_sides: List[PackageSide] = Field(default_factory=list)
    sides_state: Dict[str, LiveSideStatus] = Field(default_factory=dict)
    staged_images: List[LiveStagedSideItem] = Field(default_factory=list)
    stages: List[ProcessingStageItem] = Field(default_factory=list)


class BatchCreateRequest(BaseModel):
    batch_name: Optional[str] = Field(default=None, max_length=160)
    is_sample_batch: bool = False
    planned_count: int = Field(default=1, ge=1, le=100)


class BatchItemSummary(BaseModel):
    scan_id: str
    inspection_id: Optional[str] = None
    batch_position: int = 1
    product_name: str
    brand: Optional[str] = None
    category: str
    status: str
    inspection_status: str = "OPEN"
    item_state: str = "QUEUED"
    overall_percent: int = 0
    active_stage_key: Optional[str] = None
    processing_side: Optional[str] = None
    image_count: int = 0
    sides: List[PackageSide] = Field(default_factory=list)
    verified_count: int = 0
    potential_issue_count: int = 0
    review_required_count: int = 0
    not_detected_count: int = 0
    not_applicable_count: int = 0
    is_sample_batch: bool = False
    failed_stage: Optional[str] = None
    error_message: Optional[str] = None
    created_at: Optional[UTCDateTime] = None


class BatchRecordResponse(BaseModel):
    batch_id: str
    batch_name: str
    is_sample_batch: bool = False
    is_test_record: bool = False
    created_by: str
    created_at: UTCDateTime
    updated_at: UTCDateTime
    total_items: int = 0
    completed_count: int = 0
    failed_count: int = 0
    processing_count: int = 0
    interrupted_count: int = 0
    is_active_in_backend: bool = False
    items: List[BatchItemSummary] = Field(default_factory=list)
