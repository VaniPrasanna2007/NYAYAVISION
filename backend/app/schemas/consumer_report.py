from enum import Enum
from typing import List, Optional
from pydantic import BaseModel, Field

from app.core.datetime_utils import UTCDateTime
from app.schemas.inspection import LocationCapture


class ConsumerReportStatus(str, Enum):
    SUBMITTED = "SUBMITTED"
    UNDER_REVIEW = "UNDER_REVIEW"
    ESCALATED_TO_INSPECTION = "ESCALATED_TO_INSPECTION"
    RESOLVED = "RESOLVED"
    DISMISSED = "DISMISSED"


class ConsumerReportImageItem(BaseModel):
    image_id: str
    original_filename: str
    mime_type: str
    file_size_bytes: int
    sha256: str
    width_px: int
    height_px: int
    rel_path: str


class ConsumerReportResponse(BaseModel):
    report_id: str
    reference_code: str
    product_name: str
    brand: Optional[str] = None
    category: str = "biscuits_bakery"
    purchase_location: Optional[str] = None
    purchase_date: Optional[str] = None
    price_paid: Optional[float] = None
    mrp_printed: Optional[float] = None
    issue_type: str = "suspected_labeling_issue"
    issue_description: str
    location: Optional[LocationCapture] = None
    images: List[ConsumerReportImageItem] = Field(default_factory=list)
    status: ConsumerReportStatus = ConsumerReportStatus.SUBMITTED
    review_note: Optional[str] = None
    reviewed_by: Optional[str] = None
    reviewed_at: Optional[UTCDateTime] = None
    linked_scan_id: Optional[str] = None
    submitted_by: str
    submitted_by_name: str
    is_test_record: bool = False
    created_at: UTCDateTime
    updated_at: UTCDateTime


class ConsumerReportStatusUpdateRequest(BaseModel):
    status: ConsumerReportStatus
    review_note: Optional[str] = Field(default=None, max_length=1000)
    linked_scan_id: Optional[str] = Field(default=None, max_length=64)
